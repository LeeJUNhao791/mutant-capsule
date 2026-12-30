# Changelog

## 0.1.0 — 2026-12-30

- Promote `mutant-capsule` from alpha preview (`0.1.0a2`) to stable release `0.1.0` (`v0.1.0`).
- Add `--version` CLI support (`mutant-capsule 0.1.0`) with lazy Fang imports so CLI version and help checks run without loading mutation dependencies.
- Add GitHub Actions PyPI and TestPyPI OIDC Trusted Publishing workflow (`.github/workflows/publish-pypi.yml`) with distribution validation and isolated wheel CLI smoke testing.
- Update bilingual READMEs and quickstart guide to stable `v0.1.0` while keeping mutation execution/replay behavior and the pinned Fang revision unchanged.

## 0.1.0a2 — 2026-12-09

- Show the existing edited historical demo on the project homepage, with its actual 209.797-second runtime and historical version kept explicit.
- Add a standalone Chinese README, links to the real CI workflow and published preview, and a pull request checklist.
- Include the Chinese README, changelog and pull request checklist in source distributions.
- Keep mutation execution/replay behavior and the pinned Fang revision unchanged from 0.1.0a1.

## 0.1.0a1 — 2026-12-07

- First preview of the Fang evidence adapter: committed source snapshots, per-mutant source and complete process logs, imported-source checks, and hash-checked replay.
- Record killed/survived/timeout/invalid/not_run separately; retain incomplete execution without a mutation score.
- Include the boundary quickstart, bounded comparison and edited real-history demo with documented provenance limits.
