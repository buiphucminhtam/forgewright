---
name: parallel-dispatch
description: "Use for planning or running bounded parallel AI worker scopes with disjoint path ownership, explicit budgets, provider consent, and independent reviewer isolation. Excludes small, coupled, or serial edits (handle in the current agent)."
version: 2.0.0
---

# Parallel Dispatch (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Bounded parallel dispatch via `scripts/parallel-dispatch-runner.py` (dry-run by default; never creates worktrees, branches, commits, or recursive agents itself) for genuinely independent, path-disjoint scopes.
- **Not For:** Small, coupled, or sequential tasks (`0` workers — keep in parent agent), or mutating decentralized peer meshes.

## Domain Grounding
- Validate manifest JSON v1 (`python3 -m json.tool <manifest>`), disjoint scope paths, positive token/concurrency/deadline limits, and same-invocation runtime model capabilities (`agy models` only when explicitly executing; manifest capability files are untrusted).

## Decision Contract
- **Sizing:** Small/serial → `0` workers; mechanical inventory → `<= 1` scout; independent disjoint scopes → `2–3` workers max (hard cap `3`; requested reviewer reserves one advisory budget slot first).
- **Roles & Review:** Default role is `builder`; security, schema, public API, concurrency, payment, or disagreement route to `expert`. Independent reviewer receives only immutable requirements, diff, and raw evidence (no implementer CoT).
- **Stop & Isolation:** Stop on duplicate findings, scope covered, same blocker twice, advisory token budget, or deadline cap (`hard_token_cap: true` fails closed since AGY has no runtime token limiter). Recursive spawning is forbidden. Path scopes are advisory read-only boundaries (`--sandbox --mode plan`; write manifests fail closed).

## Dry Run & External Execution Gate
- Dry-run plan (default): `python3 scripts/parallel-dispatch-runner.py --manifest <manifest.json>` — reports `provider-managed`, `unavailable`, or `verified` model selection.
- External execution (AGY only) requires **both** flags: `--execute --allow-external-code-sharing`.
- Safety invariants: `shell=False` argv array, `--sandbox --mode plan`, binary resolved only from `~/.local/bin`, `/opt/homebrew/bin`, or `/usr/local/bin`, allowlisted env + `FORGEWRIGHT_WORKSPACE`, and fail-closed verification that `~/.gemini/config/hooks.json` enables the exact `forgewright-policy` `PreToolUse` hook. Never bypass a denial via shell wrappers.

## Deterministic Verifiers
Run `python3 -m pytest -q tests/unit_tests/test_parallel_dispatch_runner.py` and `python3 scripts/parallel-dispatch-runner.py --manifest <manifest.json>`; record `VERIFY.md` Schema v2 evidence.
