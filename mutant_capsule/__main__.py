"""Small Fang adapter: committed snapshot, import evidence, raw logs and replay."""
import argparse
from collections import Counter
import hashlib
from importlib import metadata
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

from . import __version__

FANG_REVISION = 'fdd4c5a422bffb4b9ca464976371dc3c24d8678b'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def git(project, *args):
    result = subprocess.run(['git', '-C', str(project), *args], capture_output=True, check=False)
    if result.returncode:
        raise ValueError(result.stderr.decode('utf-8', 'replace').strip())
    return result.stdout


def environment():
    return dict(python=sys.version, executable=sys.executable, platform=sys.platform,
                packages=sorted(f'{d.metadata["Name"]}=={d.version}'
                                for d in metadata.distributions()))


def generator_fingerprint():
    import fang
    package = Path(fang.__file__).parent
    return {p.name: sha(p.read_bytes()) for p in sorted(package.glob('*.py'))}


def within(root, relative):
    path = (root / relative).resolve()
    if ('\\' in relative or ':' in relative or not path.is_relative_to(root.resolve())
            or path == root.resolve()):
        raise ValueError('artifact contains an unsafe path')
    return path


def extract(snapshot, workspace):
    with zipfile.ZipFile(io.BytesIO(snapshot)) as archive:
        for info in archive.infolist():
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError('snapshot symlinks are unsupported')
            path = workspace / info.filename
            if ('\\' in info.filename or ':' in info.filename
                    or not path.resolve().is_relative_to(workspace.resolve())):
                raise ValueError('snapshot contains an unsafe path')
            if info.is_dir():
                path.mkdir(parents=True, exist_ok=True)
            else:
                if path.suffix in ('.pyc', '.pyo'):
                    raise ValueError('tracked bytecode is unsupported; remove it from Git')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(archive.read(info))


def test_run(snapshot, output, label, targets, pytest_args, timeout, mutant=None):
    with tempfile.TemporaryDirectory(prefix='mutant-capsule-', ignore_cleanup_errors=True) as temporary:
        workspace = Path(temporary)
        extract(snapshot, workspace)
        if mutant:
            path, content = mutant
            within(workspace, path).write_bytes(content)
        expected = {str(within(workspace, path)): digest for path, digest in targets.items()}
        targets_path = output / f'{label}.targets.json'
        origin_path = output / f'{label}.origin.json'
        write_json(targets_path, expected)
        argv = [sys.executable, '-I', '-B', str(Path(__file__).with_name('_worker.py')),
                str(targets_path), str(origin_path), *pytest_args]
        env = os.environ.copy()
        env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHONIOENCODING='utf-8')
        env.pop('PYTEST_ADDOPTS', None)
        env.pop('PYTEST_PLUGINS', None)
        options = ({'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
                   if os.name == 'nt' else {'start_new_session': True})
        started = time.monotonic()
        process = subprocess.Popen(argv, cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options)
        timed_out = False
        output_complete = True
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            if os.name == 'nt':
                try:
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            else:
                import signal
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                process.kill()
            except OSError:
                pass
            try:
                stdout, stderr = process.communicate(timeout=1)
            except subprocess.TimeoutExpired as error:
                output_complete = False
                stdout, stderr = error.output or b'', error.stderr or b''
        duration = time.monotonic() - started
        (output / f'{label}.stdout.log').write_bytes(stdout)
        (output / f'{label}.stderr.log').write_bytes(stderr)
        origin = (json.loads(origin_path.read_text(encoding='utf-8')) if origin_path.exists()
                  else dict(verified=False, targets=[], reason='worker produced no origin record'))
        if timed_out:
            status, reason = 'timeout', ('time limit exceeded; child cleanup is best effort; origin evidence may be partial'
                                         if output_complete else
                                         'time limit exceeded; pipe recovery limit reached; output and child cleanup unverified')
        elif not origin['verified']:
            status, reason = 'invalid', 'target was not imported from the expected source copy and hash'
        elif not origin.get('finished') or not origin.get('executed_calls'):
            status, reason = 'invalid', 'pytest did not finish with an executed test call'
        elif process.returncode == 0 and origin['collected'] > 0:
            status, reason = 'survived', 'pytest passed with verified target origin'
        elif (process.returncode == 1 and origin.get('call_failures', 0)
              and not any(origin.get(k, 0) for k in ('setup_failures', 'teardown_failures', 'collection_errors'))):
            status, reason = 'killed', 'pytest test-call failure with verified target origin'
        else:
            status, reason = 'invalid', 'pytest collection/setup/runner failure or no tests'
        return dict(status=status, reason=reason, returncode=process.returncode,
                    duration_seconds=duration, timeout_seconds=timeout, origin=origin,
                    output_complete=output_complete,
                    argv=argv, cwd=str(workspace), stdout=f'{label}.stdout.log',
                    stderr=f'{label}.stderr.log')


def prepare_output(output, project=None):
    if os.path.lexists(output):
        raise ValueError('output already exists; choose a new directory')
    output = output.resolve()
    if project and output.is_relative_to(project):
        raise ValueError('output must be outside the source project')
    output.mkdir(parents=True)
    return output


def evaluate(output, report, snapshot, candidates, timeout, limit):
    active = candidates[:limit] if limit is not None else candidates
    targets = {r['path']: r['original_sha256'] for r in candidates}
    for item in candidates:
        item.update(status='not_run', reason='baseline has not passed')
    report.update(baseline={'status': 'not_run'}, results=candidates, complete=False)
    write_json(output / 'report.json', report)
    baseline = test_run(snapshot, output, 'baseline', targets, report['pytest_args'], timeout)
    baseline['status'] = {'survived': 'passed', 'killed': 'failed'}.get(baseline['status'], baseline['status'])
    report['baseline'] = baseline
    for item in candidates:
        item.update(status='not_run', reason='baseline did not pass' if baseline['status'] != 'passed' else 'execution limit')
        if baseline['status'] == 'passed' and item in active:
            content = (output / item['payload']).read_bytes()
            item.update(test_run(snapshot, output, item['id'], {item['path']: item['mutated_sha256']},
                                 report['pytest_args'], timeout, (item['path'], content)))
        report['results'] = candidates
        write_json(output / 'report.json', report)
    report['complete'] = baseline['status'] == 'passed' and all(r['status'] in ('killed', 'survived') for r in candidates)
    report['counts'] = dict(Counter(r['status'] for r in candidates))
    report['artifact_sha256'] = {p.relative_to(output).as_posix(): sha(p.read_bytes())
                                for p in sorted(output.rglob('*')) if p.is_file() and p.name != 'report.json'}
    write_json(output / 'report.json', report)
    print(json.dumps(dict(output=str(output), complete=report['complete'], counts=report['counts'])))
    if baseline['status'] != 'passed' or any(r['status'] == 'invalid' for r in candidates):
        return 2
    return 0 if report['complete'] else 1


def run(args):
    from fang.diffmap import parse_unified_diff
    from fang.discovery import is_test_path
    from fang.mutators import generate_mutants
    from fang.source import SourceFile

    project = args.project.resolve()
    toplevel = Path(git(project, 'rev-parse', '--show-toplevel').decode().strip()).resolve()
    if project != toplevel:
        raise ValueError('--project must be the Git repository root')
    if git(project, 'status', '--porcelain', '--untracked-files=all'):
        raise ValueError('commit source and tests first; the working tree must be clean')
    head = git(project, 'rev-parse', '--verify', 'HEAD^{commit}').decode().strip()
    base = git(project, 'rev-parse', '--verify', '--end-of-options', f'{args.base}^{{commit}}').decode().strip()
    diff = git(project, '-c', 'core.quotePath=false', 'diff', '-U0', '--no-color',
               '--no-ext-diff', '--no-textconv', '--no-renames', '--src-prefix=a/',
               '--dst-prefix=b/', base, head, '--')
    scope = parse_unified_diff(diff.decode('utf-8'))
    snapshot = git(project, 'archive', '--format=zip', head)
    candidates = []
    with zipfile.ZipFile(io.BytesIO(snapshot)) as archive:
        for path, lines in sorted(scope.files.items()):
            if not path.endswith('.py') or is_test_path(path) or not lines:
                continue
            original = archive.read(path)
            source = original.decode('utf-8')
            for mutant in generate_mutants(SourceFile(path, source), only_lines=lines):
                mutated = (source[:mutant.start] + mutant.replacement + source[mutant.end:]).encode('utf-8')
                candidates.append(dict(id=mutant.id, path=path, line=mutant.line,
                                       operator=mutant.operator, description=mutant.description,
                                       original_sha256=sha(original), mutated_sha256=sha(mutated),
                                       payload=f'mutants/{mutant.id}.py', content=mutated))
    if not candidates:
        raise ValueError('no eligible mutants in committed diff; no coverage conclusion')
    output = prepare_output(args.output, project)
    (output / 'snapshot.zip').write_bytes(snapshot)
    (output / 'mutants').mkdir()
    for record in candidates:
        (output / record['payload']).write_bytes(record.pop('content'))
    report = dict(schema_version=1, tool='mutant-capsule', version=__version__,
                  generator='fang-mutation', generator_version=metadata.version('fang-mutation'),
                  generator_revision=FANG_REVISION, generator_files_sha256=generator_fingerprint(),
                  git_head=head, diff_base=base,
                  pytest_args=args.pytest_args or ['tests'], environment=environment(),
                  complete=False, results=candidates)
    return evaluate(output, report, snapshot, candidates, args.timeout, args.limit)


def replay(args):
    capsule = args.capsule.resolve()
    report = json.loads((capsule / 'report.json').read_text(encoding='utf-8'))
    for name, expected in report['artifact_sha256'].items():
        path = within(capsule, name)
        if not path.is_file() or sha(path.read_bytes()) != expected:
            raise ValueError(f'artifact hash mismatch: {name}')
    selected = next((r for r in report['results'] if r['id'] == args.mutant_id), None)
    if selected is None:
        raise ValueError('mutant ID not found in evidence')
    if 'snapshot.zip' not in report['artifact_sha256'] or selected['payload'] not in report['artifact_sha256']:
        raise ValueError('snapshot/payload hash is missing')
    snapshot = (capsule / 'snapshot.zip').read_bytes()
    payload = within(capsule, selected['payload'])
    if sha(payload.read_bytes()) != selected['mutated_sha256']:
        raise ValueError('mutant payload hash mismatch')
    with zipfile.ZipFile(io.BytesIO(snapshot)) as archive:
        if sha(archive.read(selected['path'])) != selected['original_sha256']:
            raise ValueError('original source hash mismatch')
    output = prepare_output(args.output, capsule)
    (output / 'snapshot.zip').write_bytes(snapshot)
    (output / 'mutants').mkdir()
    record = {key: selected[key] for key in ('id', 'path', 'line', 'operator', 'description', 'original_sha256', 'mutated_sha256', 'payload')}
    shutil.copyfile(payload, within(output, record['payload']))
    current = environment()
    report.update(replay_of=str(capsule), environment_matches=current == report['environment'],
                  environment=current, complete=False, results=[record])
    return evaluate(output, report, snapshot, [record], args.timeout or selected.get('timeout_seconds', 5.0), None)


def positive(value):
    number = float(value)
    if not 0 < number < float('inf'):
        raise argparse.ArgumentTypeError('must be positive and finite')
    return number


def main():
    parser = argparse.ArgumentParser(prog='mutant-capsule', description=__doc__)
    parser.add_argument('--version', action='version', version=f'mutant-capsule {__version__}')
    commands = parser.add_subparsers(dest='command', required=True)
    check = commands.add_parser('run', help='collect evidence for a committed Git diff')
    check.add_argument('--project', type=Path, default=Path('.'))
    check.add_argument('--base', required=True)
    check.add_argument('--output', type=Path, required=True)
    check.add_argument('--timeout', type=positive, default=5.0, help='per pytest process, including baseline (seconds)')
    check.add_argument('--limit', type=int)
    check.add_argument('pytest_args', nargs=argparse.REMAINDER)
    again = commands.add_parser('replay', help='verify evidence hashes and rerun one mutant')
    again.add_argument('capsule', type=Path)
    again.add_argument('mutant_id')
    again.add_argument('--output', type=Path, required=True)
    again.add_argument('--timeout', type=positive)
    args = parser.parse_args()
    if args.command == 'run' and args.limit is not None and args.limit < 0:
        parser.error('--limit must be non-negative')
    if hasattr(args, 'pytest_args') and args.pytest_args[:1] == ['--']:
        args.pytest_args = args.pytest_args[1:]
    try:
        return run(args) if args.command == 'run' else replay(args)
    except (ValueError, OSError, KeyError, SyntaxError, zipfile.BadZipFile) as error:
        print(f'mutant-capsule: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
