---
name: autonomous-testing
description: "Use for property-based testing (PBT), mutation testing, automated test-suite execution, and headless browser or mobile E2E harnesses via Vitest, Pytest, Stryker, fast-check, Playwright, or Maestro."
version: 2.0.0
---

# Autonomous Testing (LITE)

## Scope & Exclusions
Own automated test-execution depth: property-based testing (fast-check/Hypothesis), mutation testing (Stryker/mutmut), and deterministic E2E/regression automation. **Not for** overall QA test-strategy planning (`qa-engineer`), offline LLM rubric design (`eval-engineer`), or static code review (`code-reviewer`).

## Payment & Schema v2 Verification Gates
- **Mandatory Payment/Billing `HARD`/`DEEP`:** Any test scope touching payment, billing, IAP/receipt validation, entitlements, subscription, or checkout is `HARD` and `DEEP` regardless of file count; require observed `RED → pre-mutation GREEN → mutation fail → exact final GREEN` plus independent keyless `review-2` bound to exact `tree_sha` (`VERIFY.md`).
- **Schema v2 Evidence:** Record exact invoked command `argv`, `tree_sha`, `output_sha256`, and mapped `acceptance_criteria` + `negative_path_bindings` via `run-check`; never report prose-only passes.

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Installed test/PBT/mutation runners | Read `package.json`, `pyproject.toml`, `Cargo.toml`, or `go.mod` | ... | Verified installed runner versions and exact test scripts |
| Existing test suites & configs | Inspect `tests/`, `vitest.config.*`, `playwright.config.*`, `pytest.ini` | ... | Confirmed active test paths, fixtures, and browser/headless caps |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. AUDIT | Existing suites, coverage gaps, and negative paths | Identify untested edge cases, invariants, and mutation blind spots without altering locked assertions.
2. AUTHOR | Deterministic unit, PBT (`fast-check`/`Hypothesis`), or E2E specs under project test dirs | Prove each new test fails on a real defect and asserts observable behavior, not implementation-mirroring mocks.
3. EXECUTE | Run local unit/PBT/mutation/E2E commands (`vitest`, `pytest`, `stryker`, `playwright` with `PLAYWRIGHT_HTML_OPEN=never`) | Verify zero leaked browser/daemon handles (`guardrail.md` Rule 15) and capture Schema v2 evidence.

## Common Mistakes
- **Green-suite goal hacking**: Rewriting assertions, expected outputs, snapshots/goldens, eval labels, skips, or scenarios to match the current implementation. Behavioral test oracles are requirement-locked; if the requirement is insufficient or contradictory, ask the user/product owner instead of changing the test.
- **Line Coverage Without Mutation/Negative Paths:** Shipping high-coverage tests that pass even when core branches or error rejections are inverted.
- **Leaked Test Resources:** Leaving headless browsers, test servers, or DB sockets open after failures or timeouts.
