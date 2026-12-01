---
name: llm-tester
description: "Use for automated LLM prompt evaluation, Promptfoo regression suites, JSON output-schema assertions, and adversarial red-teaming (prompt injection, jailbreak, PII leakage). Excludes offline rubric/benchmark design (eval-engineer) and prompt authoring."
version: 1.1.0
---

# LLM Tester (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Promptfoo evaluation configs (`promptfooconfig.yaml`), deterministic output-schema/regex/programmatic assertions, prompt regression runs, and adversarial red-teaming (prompt injection, jailbreak, PII leakage).
- **Not For:** Prompt architecture (`prompt-engineer`), DSPy optimization (`prompt-optimizer`), offline rubric design (`eval-engineer`), or general app QA (`qa-engineer`).

## Domain Grounding
- Inspect existing `promptfooconfig.yaml`, `evals/`, `tests/`, and `.production-grade.yaml` to confirm test suites and active provider environment variables (never hardcode retired model snapshots per `skills/_shared/protocols/model-tier.md`).
- Confirm local runner availability (`npx promptfoo --version` or project test scripts) before executing live API calls.

## Domain Actions & Verifiers
1. SPECIFY | Separate prompt templates (`file://`) from `promptfooconfig.yaml` and parameterize provider IDs via env vars (`${LLM_TEST_PROVIDER_PRIMARY}`) | Verify provider request/response fields match the active runtime contract.
2. ASSERT | Prefer deterministic checks (`json`/`is-json`, schema validators, `regex`, `equals`, Python/JS assertions) before `llm-rubric` | Include explicit negative-path cases (malformed JSON, prompt injection, jailbreak, PII/secret leak attempts).
3. RUN & REDTEAM | Execute local-first `npx promptfoo eval` and `npx promptfoo redteam run` (leveraging local caching) | Offload verbose transcripts/HTML reports to disk instead of pasting raw API payloads into chat.
4. VERIFY | Record `VERIFY.md` Schema v2 evidence (`tree_sha`, command, exit code, negative paths); inspect token usage from project telemetry or `python3 scripts/telemetry/token-analyzer.py` when logs exist.

## Common Mistakes
- **Hardcoded Retired Models:** Pinning stale model snapshots in config instead of env-configured targets.
- **Vibes-Only Evaluation:** Relying solely on `llm-rubric` or manual inspection without deterministic schema/negative-path assertions.
- **Unbounded Raw Payloads:** Dumping full completion traces into chat context instead of compact pass/fail summaries and file paths.
