# Contributing

Use a virtual environment and install the package with `python -m pip install .`.
Run `python -m pytest tests -q` before proposing a change. Tests create tiny Git
repositories and launch real pytest processes; no service credentials are needed.

Keep this a small evidence adapter. Reuse Fang for mutation generation and diff
mapping. A Fang revision update must pass the behavior tests and retain attribution.
Distinguish test-call failures from setup errors, timeouts and unevaluated mutants.

For a bug report, include Python/OS versions, the command, expected/observed status,
and a minimal trusted fixture. Review artifacts for secrets and private code before
sharing. Do not attach a whole private project or environment-variable dump.

Hash validation is relative to the saved manifest. Do not describe it as signed,
authenticated or tamper-proof. Source-copy isolation does not restrict test code's
permissions or external side effects.
