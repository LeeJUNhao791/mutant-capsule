"""Private pytest worker, launched in an isolated interpreter and source copy."""
import hashlib
import json
from pathlib import Path
import sys

import pytest


class Evidence:
    def __init__(self, targets, output):
        self.targets = targets
        self.output = output
        self.counts = dict(collected=0, call_failures=0, setup_failures=0,
                           teardown_failures=0, collection_errors=0,
                           executed_calls=0, finished=False)

    def save(self):
        origins = []
        modules = [(name, Path(module.__file__).resolve())
                   for name, module in list(sys.modules.items())
                   if isinstance(getattr(module, '__file__', None), str)]
        for target, expected_hash in self.targets.items():
            path = Path(target).resolve()
            matches = [name for name, origin in modules if origin == path]
            digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            origins.append(dict(target=str(path), expected_sha256=expected_hash,
                                actual_sha256=digest, modules=matches,
                                verified=bool(matches) and digest == expected_hash))
        data = dict(verified=all(item['verified'] for item in origins),
                    targets=origins, **self.counts)
        self.output.write_text(json.dumps(data, indent=2), encoding='utf-8')

    def pytest_collection_finish(self, session):
        self.counts['collected'] = len(session.items)
        self.save()

    def pytest_collectreport(self, report):
        if report.failed:
            self.counts['collection_errors'] += 1

    def pytest_runtest_logreport(self, report):
        if report.when == 'call' and not report.skipped:
            self.counts['executed_calls'] += 1
        if report.failed:
            self.counts[f'{report.when}_failures'] += 1

    def pytest_sessionfinish(self, session, exitstatus):
        self.counts['finished'] = True
        self.save()


def main():
    targets_file, output, *args = sys.argv[1:]
    root = Path.cwd()
    sys.path[:0] = [str(root / 'src'), str(root)]
    plugin = Evidence(json.loads(Path(targets_file).read_text(encoding='utf-8')), Path(output))
    return int(pytest.main(['-x', '-q', '-p', 'no:cacheprovider', *args], plugins=[plugin]))


if __name__ == '__main__':
    raise SystemExit(main())
