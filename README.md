# mutant-capsule

[English](README.md) · [简体中文](README.zh-CN.md)

[![CI](https://github.com/LeeJUNhao791/mutant-capsule/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/LeeJUNhao791/mutant-capsule/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/LeeJUNhao791/mutant-capsule?include_prereleases)](https://github.com/LeeJUNhao791/mutant-capsule/releases)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Keep the evidence behind a Python mutation result, then rerun it without the
original checkout.

`mutant-capsule` is a small **Fang adapter**, using Fang's existing diff parser and
AST mutation generator. It adds committed source snapshots, complete stdout and
stderr, checks that pytest imported each target from the expected source copy,
and hash-checked replay. It does not implement another mutation engine.

![15-second edited transcript of an existing historical mutation run, not a live or new run](docs/demo.gif)

This reuses the [existing historical run](docs/demo.md): **15 edited seconds**
from an actual **209.797-second** command, with 13 killed and one survived mutant.
It is not a live recording or a new run. The historical tool version was 0.1.0;
published snapshots are listed on [Releases](https://github.com/LeeJUNhao791/mutant-capsule/releases).

## Why an adapter?

In a tiny local experiment, strong tests killed Fang's three generated mutants.
When the same tests were redirected to an unchanged external source copy, Fang
reported three survivors. The adapter treats a missing target import as invalid
and keeps the evidence. **mutmut already detects missing mutant coverage**; this
is not a claim of a new mutation-testing technique or superiority over mutmut.
See [the bounded comparison](docs/comparison.md).

## Install

Alpha preview: **0.1.0a2**, release tag `v0.1.0a2`. Start with the
[five-minute install/run/replay guide](docs/quickstart.md), or view the
[edited real-history demo and its evidence boundaries](docs/demo.md).

Requires Git, Python 3.11+, network access for installation, and a trusted
pure-Python pytest project. Fang is installed from its pinned Git revision,
including when installing the release wheel. Local
validation of the original preview passed 29 tests each on Windows Python 3.12.7 and 3.13.15. CI covers
Python 3.11–3.13 on Windows and Linux; Linux and Python 3.11 have not been tested
locally.

```sh
git clone --branch v0.1.0a2 --depth 1 https://github.com/LeeJUNhao791/mutant-capsule.git
cd mutant-capsule
python -m venv .venv
# Windows: .venv\Scripts\python -m pip install .
# macOS/Linux: .venv/bin/python -m pip install .
```

Use that interpreter below. Install the target project's dependencies into the
same environment first. Fang is pinned to source revision
`fdd4c5a422bffb4b9ca464976371dc3c24d8678b`. Its Python APIs are not a declared stable
public integration surface; updating the pin requires the regression tests.

## Run a committed diff

Commit source and tests first. Run from the target repository root, with an output
directory **outside** it:

```sh
python -m mutant_capsule run --base HEAD~1 --output ../capsules/check-001 --timeout 5
# Optional: cap execution; remaining mutants are recorded as not_run.
python -m mutant_capsule run --base HEAD~1 --output ../capsules/check-002 --limit 20 --timeout 8 -- tests/test_api.py
```

The default pytest selection is `tests`. Pass pytest arguments after `--`. Installed
pytest plugins are not automatically loaded; opt in with `-- -p plugin_name tests`.
Each process starts with only the snapshot root and `src` added to its import path.

The baseline runs in its own snapshot copy. Every executed mutant gets a fresh
copy. Neither step runs pytest inside the input checkout. Output directories are
create-only, including existing dangling links. Untracked input and dirty tracked
files are refused; Git-ignored files
and environment variables are not bundled. Git archive rules such as
`export-ignore` still apply. Symlinks, submodule-dependent projects, tracked
bytecode and non-UTF-8 Python source are outside this MVP's supported input.

## Read the evidence

```text
check-001/
  report.json                 # full HEAD/base SHAs, status, command, exit, timings
  snapshot.zip                # committed tracked input selected by git archive
  mutants/<id>.py             # exact source after each Fang edit
  baseline.stdout.log         # complete process output, including successful runs
  baseline.stderr.log
  baseline.origin.json        # imported target paths, expected/actual hashes
  <id>.stdout.log
  <id>.stderr.log
  <id>.origin.json
```

`report.json` also records Python/package versions, Fang's dependency revision and
hashes of the installed Fang Python files. `generator_revision` is the dependency
pin; `generator_files_sha256` fingerprints code actually loaded from the installed
package. It does not authenticate a locally modified installation.

| Status | Meaning |
|---|---|
| `killed` | A pytest test-call failed, the session finished, and the target origin/hash matched. |
| `survived` | Pytest passed with at least one executed call and a verified target origin/hash. |
| `timeout` | The configured per-process wall-time limit expired. Origin evidence may be partial. |
| `invalid` | Missing/wrong target import, incomplete session, no executed calls, or collection/setup/runner failure. |
| `not_run` | Baseline blocked execution or the explicit limit excluded this mutant. |

After a timeout, Windows tree termination gets at most 10 seconds, followed by at
most one second to drain output pipes. If a child still holds a pipe,
`output_complete` is `false` and the logs may be partial. Child termination and
temporary-copy cleanup are best effort; the recorded `cwd` locates the copy if a
child kept it open. No claim is made that every descendant was stopped.

Baseline states are `passed`, `failed`, `invalid`, or `timeout`. Exit `0` means all
selected mutants have conclusive killed/survived outcomes; `1` means incomplete
execution, including timeouts or a limit; `2` means invalid input/setup/evidence.
Survivors are findings to inspect, so they do not themselves change the exit code.
There is no mutation score and timeouts are never counted as assertion kills.

Origin checking observes the pytest process's imported module paths and source
hashes at collection/session completion. It checks each mutated source file, not
every dependency. It does **not** prove that a particular function executed, that
a failure came from an assertion, or that subprocesses imported the same file.
An imported target without a matching assertion can still survive.

## Replay one result

Get an ID from `report.json`, then use a new output directory outside the capsule:

```sh
python -m mutant_capsule replay ../capsules/check-001 MUTANT_ID --output ../capsules/replay-001
```

Replay verifies all recorded artifact hashes, extracts the saved snapshot into a
fresh directory, reruns its baseline and the saved mutant, and leaves the original
evidence untouched. Original-checkout edits do not affect it. A changed snapshot,
payload, raw log, or missing origin file is refused before creating replay output.
An interrupted report without a completed hash manifest cannot be replayed.

The hashes detect changes relative to the manifest; they are **not signatures or
authenticated provenance**. Someone able to rewrite the manifest can rewrite its
hashes. Tests are trusted code running with your user privileges and inherited
environment; this is source-copy isolation, not a security sandbox. Test logs and
committed files may contain sensitive data: inspect capsules before sharing them.
Dependencies, OS and external services are not bundled. Replay records environment
differences and makes no guarantee of reproducing a different machine.

## Try the tiny fixture

From this repository, copy the example into a new sibling directory:

```sh
python -c "import shutil; shutil.copytree('examples/boundary', '../capsule-demo')"
cd ../capsule-demo
git init -b demo
git add .
git commit -m "before boundary change"
python -c "from pathlib import Path; p=Path('demo/__init__.py'); p.write_text(p.read_text().replace('age > 18', 'age >= 18'))"
git add .
git commit -m "include boundary"
python -m mutant_capsule run --base HEAD~1 --output ../capsules/demo-weak --timeout 5
```

The weak test checks only the return type: expect one kill and two survivors with
the pinned Fang revision. Replace its test with the following, commit it, then run
against the **same source base commit** (use its SHA instead of `HEAD~1`):

```python
from demo import eligible

def test_boundary():
    assert eligible(17) is False
    assert eligible(18) is True
```

Expect three kills. Counts refer only to this fixture and pinned revision.

## Development

```sh
python -m pip install .
python -m pytest tests -q
```

See [CONTRIBUTING.md](CONTRIBUTING.md). MIT; Fang attribution is retained in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
