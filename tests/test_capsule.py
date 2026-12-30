import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import zipfile

import pytest


ROOT = Path(__file__).resolve().parents[1]


def invoke(*args):
    env = os.environ.copy()
    env['PYTHONPATH'] = str(ROOT)
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
    return subprocess.run([sys.executable, '-m', 'mutant_capsule', *map(str, args)],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding='utf-8', timeout=45)


def project(tmp_path, body, source='def eligible(age):\n    return age >= 18\n'):
    root = tmp_path / 'project'
    (root / 'demo').mkdir(parents=True)
    (root / 'tests').mkdir()
    (root / 'demo/__init__.py').write_text('def eligible(age):\n    return age > 18\n', encoding='utf-8')
    (root / 'tests/test_demo.py').write_text(body, encoding='utf-8')
    for args in [('init', '-b', 'fixture'), ('add', '.'),
                 ('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'before')]:
        subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)
    (root / 'demo/__init__.py').write_text(source, encoding='utf-8')
    subprocess.run(['git', 'add', '.'], cwd=root, check=True, capture_output=True)
    subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'after'], cwd=root, check=True, capture_output=True)
    return root


STRONG = 'from demo import eligible\n\ndef test_boundary():\n    assert eligible(17) is False\n    assert eligible(18) is True\n'
WEAK = 'from demo import eligible\n\ndef test_type():\n    assert isinstance(eligible(18), bool)\n'


def execute(root, output, *extra):
    before = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in root.rglob('*.py')}
    result = invoke('run', '--project', root, '--base', 'HEAD~1', '--output', output,
                    '--timeout', '3', *extra)
    assert result.returncode in (0, 1, 2), result.stdout
    assert (output / 'report.json').exists(), result.stdout
    after = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in root.rglob('*.py')}
    assert before == after
    return json.loads((output / 'report.json').read_text(encoding='utf-8')), result


@pytest.mark.parametrize('body,killed,survived', [(STRONG, 3, 0), (WEAK, 1, 2)])
def test_committed_diff_assertions_and_import_evidence(tmp_path, body, killed, survived):
    root = project(tmp_path, body)
    report, result = execute(root, tmp_path / 'capsule')
    assert result.returncode == 0, result.stdout
    statuses = [r['status'] for r in report['results']]
    assert statuses.count('killed') == killed
    assert statuses.count('survived') == survived
    for record in report['results']:
        assert record['origin']['verified'] is True
        assert (tmp_path / 'capsule' / record['stdout']).read_text()


def test_wrong_import_is_invalid_instead_of_survived(tmp_path):
    external = tmp_path / 'original/demo'
    external.mkdir(parents=True)
    (external / '__init__.py').write_text('def eligible(age):\n    return age >= 18\n')
    body = f'import sys\nsys.path.insert(0, {str(external.parent)!r})\n' + STRONG
    root = project(tmp_path, body)
    report, result = execute(root, tmp_path / 'capsule')
    assert result.returncode == 2
    assert report['baseline']['status'] == 'invalid'
    assert all(r['status'] == 'not_run' for r in report['results'])
    assert report['baseline']['origin']['verified'] is False


def test_red_baseline_preserves_not_run_records(tmp_path):
    root = project(tmp_path, STRONG.replace('eligible(18) is True', 'eligible(18) is False'))
    report, result = execute(root, tmp_path / 'capsule')
    assert result.returncode == 2
    assert report['baseline']['status'] == 'failed'
    assert len(report['results']) == 3
    assert {r['status'] for r in report['results']} == {'not_run'}


def test_limit_is_explicit_and_never_calls_untested_mutants_killed(tmp_path):
    root = project(tmp_path, STRONG)
    report, result = execute(root, tmp_path / 'capsule', '--limit', '1')
    assert result.returncode == 1
    assert [r['status'] for r in report['results']].count('not_run') == 2
    assert report['complete'] is False


def test_mutant_timeout_is_separate_from_assertion_kill(tmp_path):
    body = 'import time\nfrom demo import eligible\n\ndef test_boundary():\n    if eligible(18) is not True:\n        time.sleep(10)\n    assert eligible(18) is True\n'
    root = project(tmp_path, body)
    report, result = execute(root, tmp_path / 'capsule', '--timeout', '1')
    assert result.returncode == 1
    assert {r['status'] for r in report['results']} == {'timeout'}


def test_replay_checks_snapshot_and_preserves_original_evidence(tmp_path):
    root = project(tmp_path, WEAK)
    report, _ = execute(root, tmp_path / 'capsule')
    original = (tmp_path / 'capsule/report.json').read_bytes()
    mutant_id = next(r['id'] for r in report['results'] if r['status'] == 'survived')
    result = invoke('replay', tmp_path / 'capsule', mutant_id, '--output', tmp_path / 'replay')
    assert result.returncode == 0, result.stdout
    replay = json.loads((tmp_path / 'replay/report.json').read_text())
    assert replay['results'][0]['status'] == 'survived'
    assert (tmp_path / 'capsule/report.json').read_bytes() == original
    with (tmp_path / 'capsule/snapshot.zip').open('ab') as stream:
        stream.write(b'tamper')
    result = invoke('replay', tmp_path / 'capsule', mutant_id, '--output', tmp_path / 'bad-replay')
    assert result.returncode == 2
    assert 'hash' in result.stdout.lower()
    assert not (tmp_path / 'bad-replay').exists()


def test_existing_output_is_never_overwritten(tmp_path):
    root = project(tmp_path, STRONG)
    output = tmp_path / 'capsule'
    output.mkdir()
    (output / 'keep').write_text('original')
    result = invoke('run', '--project', root, '--base', 'HEAD~1', '--output', output)
    assert result.returncode == 2
    assert list(output.iterdir()) == [output / 'keep']


@pytest.mark.parametrize('body', [
    'import pytest\nfrom demo import eligible\n\n@pytest.mark.skip(reason="not exercised")\ndef test_skip():\n    assert eligible(18) is True\n',
    'import os\nfrom demo import eligible\n\ndef test_exit():\n    os._exit(0)\n',
])
def test_skipped_or_aborted_tests_cannot_prove_a_survivor(tmp_path, body):
    root = project(tmp_path, body)
    report, result = execute(root, tmp_path / 'capsule')
    assert result.returncode == 2
    assert report['baseline']['status'] == 'invalid'
    assert {r['status'] for r in report['results']} == {'not_run'}


@pytest.mark.parametrize('artifact', ['snapshot.zip', 'mutants/payload', 'baseline.stdout.log', 'baseline.origin.json'])
def test_replay_refuses_tampered_artifacts(tmp_path, artifact):
    root = project(tmp_path, STRONG)
    report, _ = execute(root, tmp_path / 'capsule')
    if artifact == 'mutants/payload':
        artifact = report['results'][0]['payload']
    with (tmp_path / 'capsule' / artifact).open('ab') as stream:
        stream.write(b'changed')
    result = invoke('replay', tmp_path / 'capsule', report['results'][0]['id'], '--output', tmp_path / 'replay')
    assert result.returncode == 2
    assert 'hash' in result.stdout.lower()
    assert not (tmp_path / 'replay').exists()


def test_mutant_setup_error_is_invalid_instead_of_killed(tmp_path):
    body = 'import pytest\nfrom demo import eligible\n\n@pytest.fixture\ndef ready():\n    if eligible(18) is not True:\n        raise RuntimeError("setup failed")\n\ndef test_value(ready):\n    assert eligible(18) is True\n'
    root = project(tmp_path, body)
    report, result = execute(root, tmp_path / 'capsule')
    assert result.returncode == 2
    assert report['baseline']['status'] == 'passed'
    assert {r['status'] for r in report['results']} == {'invalid'}


def test_replay_uses_committed_snapshot_when_original_source_changes(tmp_path):
    root = project(tmp_path, WEAK)
    report, _ = execute(root, tmp_path / 'capsule')
    (root / 'demo/__init__.py').write_text('raise RuntimeError("later edit")\n')
    mutant = next(r for r in report['results'] if r['status'] == 'survived')
    result = invoke('replay', tmp_path / 'capsule', mutant['id'], '--output', tmp_path / 'replay')
    assert result.returncode == 0, result.stdout
    assert json.loads((tmp_path / 'replay/report.json').read_text())['results'][0]['status'] == 'survived'


@pytest.mark.parametrize('name', ['../escape.py', '/escape.py', 'C:/escape.py', '..\\escape.py'])
def test_snapshot_extraction_refuses_unsafe_paths(tmp_path, name):
    from mutant_capsule.__main__ import extract
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr(name, 'raise RuntimeError()')
    with pytest.raises(ValueError, match='unsafe path'):
        extract(buffer.getvalue(), tmp_path / 'workspace')
    assert not (tmp_path / 'escape.py').exists()


def test_snapshot_extraction_refuses_symlinks(tmp_path):
    from mutant_capsule.__main__ import extract
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        info = zipfile.ZipInfo('demo.py')
        info.create_system = 3
        info.external_attr = 0o120777 << 16
        archive.writestr(info, '../outside.py')
    with pytest.raises(ValueError, match='symlink'):
        extract(buffer.getvalue(), tmp_path / 'workspace')


def test_replay_refuses_missing_origin_record(tmp_path):
    root = project(tmp_path, STRONG)
    report, _ = execute(root, tmp_path / 'capsule')
    (tmp_path / 'capsule/baseline.origin.json').unlink()
    result = invoke('replay', tmp_path / 'capsule', report['results'][0]['id'], '--output', tmp_path / 'replay')
    assert result.returncode == 2
    assert 'hash' in result.stdout.lower()
    assert not (tmp_path / 'replay').exists()


def test_dangling_output_symlink_is_never_followed(tmp_path):
    root = project(tmp_path, STRONG)
    target = tmp_path / 'missing-output'
    output = tmp_path / 'existing-link'
    try:
        output.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError) as error:
        pytest.skip(f'symlink creation unavailable: {error}')
    result = invoke('run', '--project', root, '--base', 'HEAD~1', '--output', output)
    assert result.returncode == 2, result.stdout
    assert output.is_symlink()
    assert not target.exists()


def test_inherited_pipe_timeout_has_finite_recovery(tmp_path):
    from mutant_capsule.__main__ import test_run
    marker = tmp_path / 'child-started'
    source = b'value = True\n'
    body = ('import os, subprocess, sys\nimport demo\n\ndef test_child():\n'
            f'    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"], cwd={str(tmp_path)!r}, close_fds=False)\n'
            f'    open({str(marker)!r}, "w").close()\n'
            '    os._exit(0)\n')
    snapshot = io.BytesIO()
    with zipfile.ZipFile(snapshot, 'w') as archive:
        archive.writestr('demo.py', source)
        archive.writestr('tests/test_child.py', body)
    output = tmp_path / 'evidence'
    output.mkdir()
    started = time.monotonic()
    # Disable pytest fd capture so the grandchild inherits the wrapper's pipe.
    record = test_run(snapshot.getvalue(), output, 'child',
                      {'demo.py': hashlib.sha256(source).hexdigest()}, ['-s', 'tests'], 3)
    duration = time.monotonic() - started
    assert marker.exists(), 'worker did not reach the inherited-pipe case'
    assert record['status'] == 'timeout'
    assert duration < 7, f'recovery waited {duration:.2f}s for an unrelated pipe holder'
    assert record['output_complete'] is (os.name != 'nt')
    assert ('pipe recovery limit' if os.name == 'nt' else 'best effort') in record['reason']


@pytest.mark.parametrize('base,source', [
    ('no-such-revision-for-validation', 'def eligible(age):\n    return age >= 18\n'),
    ('HEAD~1', 'def invalid(:\n'),
])
def test_invalid_revision_or_source_returns_setup_error(tmp_path, base, source):
    root = project(tmp_path, STRONG, source)
    output = tmp_path / 'capsule'
    result = invoke('run', '--project', root, '--base', base, '--output', output)
    assert result.returncode == 2, result.stdout
    assert 'mutant-capsule:' in result.stdout
    assert 'Traceback' not in result.stdout
    assert not output.exists()


@pytest.mark.parametrize('mnemonic,unicode_package', [(True, False), (False, True), (True, True)])
def test_git_diff_prefix_and_quoted_unicode_paths(tmp_path, mnemonic, unicode_package):
    root = project(tmp_path, STRONG)
    package = '中文包' if unicode_package else 'demo'
    if unicode_package:
        (root / package).mkdir()
        (root / package / '__init__.py').write_bytes((root / 'demo/__init__.py').read_bytes())
        (root / 'tests/test_demo.py').write_text(STRONG.replace('from demo', f'from {package}'), encoding='utf-8')
        subprocess.run(['git', 'add', '.'], cwd=root, check=True, capture_output=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Chinese package'], cwd=root, check=True, capture_output=True)
    subprocess.run(['git', 'config', '--local', 'diff.mnemonicPrefix', str(mnemonic).lower()], cwd=root, check=True)
    subprocess.run(['git', 'config', '--local', 'core.quotePath', 'true'], cwd=root, check=True)
    config = (root / '.git/config').read_bytes()
    report, result = execute(root, tmp_path / 'capsule')
    assert result.returncode == 0, result.stdout
    assert report['counts'] == {'killed': 3}
    assert {record['path'] for record in report['results']} == {f'{package}/__init__.py'}
    assert (root / '.git/config').read_bytes() == config


def test_cli_version_reports_stable_release():
    result = invoke('--version')
    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == 'mutant-capsule 0.1.0'
