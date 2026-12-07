# A real historical diff, in 15 edited seconds

![Edited transcript of the mcp-slim historical mutation trial](demo.gif)

This is a **15-second edited transcript**, not a real-time recording. The actual
mutation command took **209.797 seconds** on Windows Python 3.12.7. Paths were
replaced with relative demo paths; command arguments, counts and mutant IDs were
retained. The transcript records the initial trial with tool **0.1.0**, before
the package version became **0.1.0a1**. Release-package acceptance is a separate
check, recorded with the release.

## What was tested

The input was a real [mcp-slim historical fix](https://github.com/LeeJUNhao791/mcp-slim/commit/e97d35a2d1ae8ca5e6ec1ad9d65d99e51c066a6f),
not a synthetic fixture. It accepts optional first-page `tools/list` parameters
and rejects invalid cursors or metadata.

| Input | Frozen value |
|---|---|
| Base | `22567a95dcf714ffa09aec050639399bef250f6f` |
| Target | `e97d35a2d1ae8ca5e6ec1ad9d65d99e51c066a6f` |
| Mutated file | `mcp_slim/gateway.py`, three added production lines |
| Generator | Fang 0.1.0, revision `fdd4c5a422bffb4b9ca464976371dc3c24d8678b` |
| Mutation test selection | Three historical test methods; 13 additional pytest subtests |
| Execution | All 14 generated mutants, no `--limit`, 30-second timeout per process |

The separate full historical baseline passed 30 tests and 31 subtests. Mutation
execution used the focused selection below, not the full suite. No physical
device, paid API or external service was used.

## Recorded command and result

The target was a clean retained clone checked out at the target SHA. After
installing its dependencies into the tool environment, the command was:

```sh
python -B -m mutant_capsule run \
  --project mcp-slim-target \
  --base 22567a95dcf714ffa09aec050639399bef250f6f \
  --output capsules/mcp-slim-discovery --timeout 30 \
  -- tests/test_gateway.py \
  -k "first_tool_page or frontend_initialization_order" --tb=short
```

The path-substituted stdout was:

```json
{"output": "capsules/mcp-slim-discovery", "complete": true, "counts": {"killed": 13, "survived": 1}}
```

Exit code: `0`. There were no `invalid`, `timeout` or `not_run` results. All 14
mutant origin records matched the expected imported source path and hash. The
original repository and retained input clone had matching before/after source
and working-tree records.

The full command's 209.797 seconds includes Git, snapshot extraction, logging and
cleanup. Its baseline process took 9.047 seconds; the 14 mutant processes summed
to 41.591 seconds. Process timings include startup and pytest, but exclude source
extraction. These are observations from one run, not benchmark results.

## Why the survivor matters

Mutant `5daab2063d6f` replaces the error message at `mcp_slim/gateway.py:141`:

```diff
-raise RpcError(-32602, "Unknown cursor or invalid tools/list parameters")
+raise RpcError(-32602, "")
```

The historical rejection test asserts `response["error"]["code"] == -32602`.
It does not assert the message, so this mutant survived. This is a concrete
assertion gap to inspect; it does not by itself establish a production defect or
a requirement to freeze exact error wording.

The 13 kills are test-call failures. Some arithmetic edits can fail with
`TypeError`, so `killed` does not mean every failure came from an assertion.
Imported source evidence also does not prove that a particular function or
assertion executed. There is no mutation score or general test-quality claim.

## Provenance and reproduction

The public [edited evidence summary](demo-evidence.json) contains the frozen
refs, timings, selection, counts and source-record names. The maintainer retains
the original command records, raw stdout/stderr, capsule, origin audit and
before/after records under the listed relative evidence names. Those originals
contain local paths and are not bundled in this repository. The edited summary
and GIF are not raw capsules or independently authenticated evidence.

To reproduce the historical case, clone the linked repository at the target SHA,
install its dependencies, and run the recorded selection with a fresh output
directory outside that clone. Use the [quickstart](quickstart.md) for a smaller
install/run/replay example. Timings can change with environment and storage.

Fang supplies the mutation engine; mutant-capsule is the evidence adapter.
Tests are trusted code with inherited privileges and environment. Hashes detect
changes relative to a manifest; they are not signatures or authenticated
provenance. Source-copy isolation is not a security sandbox. A partial run stays
incomplete; it must not be presented as the complete result above.
