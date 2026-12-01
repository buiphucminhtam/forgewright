---
name: prompt-engineer
description: "Use for production AI prompt design: system prompt architecture, few-shot examples, structured output contracts, prompt versioning, prompt-injection guardrails, and cost/latency tuning. Excludes DSPy compilation (prompt-optimizer) and Promptfoo CI (llm-tester)."
version: 2.1.0
---

# Prompt Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Versioned system/user prompt design, few-shot examples, JSON output contracts, prompt-injection/secret-redaction guardrails, immutable cache-friendly prefixes, and cost/latency measurement.
- **Not For:** Algorithmic DSPy compilation (`prompt-optimizer`), Promptfoo red-team CI suites (`llm-tester`), or benchmark rubric design (`eval-engineer`).

## Domain Grounding
- Inspect `.production-grade.yaml`, existing prompt files (`prompts/`, `src/**/*prompt*`), output schemas, and evaluation datasets before changing instructions.
- Follow `skills/_shared/protocols/model-tier.md`: route by capability tier (`fast`, `balanced`, `capable`) resolved from the active runtime/env — never hardcode retired model snapshots or unverified parameters.

## Domain Actions & Verifiers
1. AUDIT | Scan prompts for prompt-injection surfaces, secret/PII leakage, unreplaced template vars, and dynamic prefix churn (timestamps/UUIDs) that invalidates KV prompt caches | Keep untrusted external data cleanly delimited from system instructions.
2. DESIGN | Version prompts as code with explicit JSON output schemas, minimal high-signal few-shot examples, and explicit `max_tokens` ceilings | Preserve provider-required payload fields across adapters.
3. EVALUATE & VERIFY | Measure baseline vs candidate prompts on held-out eval sets (accuracy, schema compliance, latency, token cost) and negative-path injection tests | Record `VERIFY.md` Schema v2 evidence; never ship unmeasured "feels better" rewrites.

## Common Mistakes
- **Hardcoding Retired Models or Unverified Params:** Pinning obsolete snapshots or forcing temperature/thinking flags unsupported by the active runtime.
- **Prefix Cache Busting:** Injecting timestamps or random IDs into static system prompt prefixes.
- **Secrets in Examples:** Embedding real tokens, credentials, or PII inside system prompts or few-shot demos.
- **Unvalidated Structured Outputs:** Parsing LLM JSON without schema validation and error-recovery handling.
