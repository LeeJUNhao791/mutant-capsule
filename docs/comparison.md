# Bounded competitor experiment

Run on 2026-12-06 with Python 3.12.7 on Windows, in an isolated virtual environment.
This is a tiny behavioral experiment, not a benchmark or ecosystem-wide novelty
claim.

| Tool | Pinned source | Project version |
|---|---|---|
| [Fang](https://github.com/Coisini-cyber/fang/tree/fdd4c5a422bffb4b9ca464976371dc3c24d8678b) | `fdd4c5a422bffb4b9ca464976371dc3c24d8678b` | 0.1.0 |
| [mutmut](https://github.com/boxed/mutmut/tree/8d48e0945a2d7250b5bf61ded582d6f2d7648a3e) | `8d48e0945a2d7250b5bf61ded582d6f2d7648a3e` | 3.10.0 |

The committed source change was `return age > 18` → `return age >= 18` in
`demo/__init__.py`. Each tool received separate copies of the same source/tests.
Fang ran the committed diff; mutmut ran the one-function package, with one child.
Their engines generated different mutant sets, so counts and scores cannot be
used to rank them.

| Case | Fang observed result | mutmut observed result |
|---|---|---|
| Strong assertions at 17, 18 and 21 | 3 killed, 0 survived | 2 killed, 0 survived |
| Weak `isinstance(eligible(18), bool)` assertion | 1 killed, 2 survived | 0 killed, 2 survived |
| Strong assertions forced via `sys.path` to import an external unchanged copy | 0 killed, 3 survived; survivor output empty | Stopped with exit 1: no test case found for any mutant |
| Red baseline | Stopped with exit 2 | Stopped with exit 1 |

All eight original source-file hashes were unchanged after the runs.

Commands, using each fixture as the working directory:

```sh
python -m fang run . --diff HEAD~1 --jobs 1 --no-cache --json-out report.json --no-report --ascii --no-color
mutmut run --max-children 1
mutmut results --all true
```

mutmut configuration used `paths_to_mutate = ["demo/"]` and
`tests_dir = ["tests/"]`; 3.10.0 warned that these are deprecated names. They did
not prevent successful execution. `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` was set for
these minimal fixtures. Each individual tool run had an outer 90-second bound;
none reached it.

Fang's existing [worker](https://github.com/Coisini-cyber/fang/blob/fdd4c5a422bffb4b9ca464976371dc3c24d8678b/fang/engine.py)
copies a project, applies/restores an edit, removes the copy, and returns empty
output for survivors. Its JSON includes mutation descriptions and failing output;
this adapter adds committed snapshot replay and full success logs, with strict
target-origin checks. It borrows Fang's generator and diff mapping rather than
reimplementing them. A smaller alternative is an upstream patch adding similar
evidence hooks; this adapter keeps the experiment separate while those APIs are
unstable.

The full local command records, raw logs, package freeze and fixture repositories
are retained by the implementer as review evidence. These artifacts contain local
absolute paths; they are not bundled as public sample output. The public example
and integration tests reproduce the useful core without those paths.

No speed comparison, production-project validation, paid API test, AI-quality
certification, or claim of unique import checking is made.
