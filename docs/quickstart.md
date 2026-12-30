# Five-minute install, run and replay

This guide uses the tiny committed boundary fixture. Allow extra time for Git and
dependency downloads; five minutes is a walkthrough target, not a speed benchmark.
Use Python 3.11+ and Git. Tests run with your privileges and inherited environment,
so use trusted code. No account, device or paid API is needed.

## 1. Install the stable release

```sh
git clone --branch v0.1.0 --depth 1 https://github.com/LeeJUNhao791/mutant-capsule.git
cd mutant-capsule
python -m venv .venv
```

Choose the command for your shell so `python` uses that environment:

```powershell
# Windows PowerShell
$env:Path = "$PWD\.venv\Scripts;$env:Path"
```

```sh
# macOS/Linux
export PATH="$PWD/.venv/bin:$PATH"
```

```sh
python -m pip install .
python -c "from importlib.metadata import version; import mutant_capsule; assert version('mutant-capsule') == mutant_capsule.__version__ == '0.1.0'; print(mutant_capsule.__version__)"
python -m mutant_capsule --help
```

The version prints `0.1.0` (`mutant-capsule --version` prints `mutant-capsule 0.1.0`). Installation needs network access and Git because Fang
is a VCS dependency pinned to `fdd4c5a422bffb4b9ca464976371dc3c24d8678b`.
This also applies to the release wheel; it is not an offline bundle.

## 2. Make two fixture commits

Keep the output outside the new fixture repository. The commit identity below is
local to each demo command; it does not change your Git configuration.

```sh
python -c "import shutil; shutil.copytree('examples/boundary', '../capsule-demo')"
cd ../capsule-demo
git init -b demo
git add .
git -c user.name="Capsule demo" -c user.email=demo@example.invalid commit -m "before boundary change"
python -c "from pathlib import Path; p=Path('demo/__init__.py'); p.write_text(p.read_text(encoding='utf-8').replace('age > 18', 'age >= 18'), encoding='utf-8')"
git add .
git -c user.name="Capsule demo" -c user.email=demo@example.invalid commit -m "include boundary"
```

## 3. Run the committed diff

```sh
python -m mutant_capsule run --base HEAD~1 --output ../capsules/preview-weak --timeout 5
python -c "import json; from pathlib import Path; r=json.loads(Path('../capsules/preview-weak/report.json').read_text(encoding='utf-8')); print('complete:', r['complete']); print(r['counts']); print('survivor:', next(x['id'] for x in r['results'] if x['status'] == 'survived'))"
```

For this fixture and pinned Fang revision, the weak return-type test gives
`complete: True`, one `killed` and two `survived`, with exit `0`. Counts describe
only these three generated mutants. They are not a quality score or proof that
every function executed. Inspect `report.json`, the raw logs and origin records.

## 4. Replay one survivor

Replace `MUTANT_ID` with the survivor ID printed above:

```sh
python -m mutant_capsule replay ../capsules/preview-weak MUTANT_ID --output ../capsules/preview-replay
```

Replay uses the saved snapshot and mutant, checks the recorded artifact hashes,
and writes new evidence. For the selected survivor, expect `complete: true` and
`{"survived": 1}`. The original capsule is left intact. Hashes are relative to the
manifest; they are not signatures or authenticated provenance.

## Read failures before sharing

Output directories are create-only. On a second walkthrough, choose new names or
move the old evidence aside. Do not put output inside the source repository.

Exit `1`, `complete: false`, `timeout` or `not_run` means incomplete execution.
Exit `2` means invalid input, setup or evidence. Neither counts as a completed
mutation result. See the [status and trust boundaries](../README.md#read-the-evidence).

Before opening an issue, review files and logs for private code, paths and secrets.
Use the [preview feedback template](../.github/ISSUE_TEMPLATE/preview-feedback.md)
with a small trusted reproduction rather than a private capsule.
