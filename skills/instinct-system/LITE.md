---
name: instinct-system
description: "Use for project-scoped tool observation, hook diagnostics, or evidence-bound learning candidates. Observation is opt-in and cannot promote a skill or substitute tool success for task acceptance."
version: 1.1.0
---

# Instinct System (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Opt-in tool observation (`FORGEWRIGHT_INSTINCTS_ENABLED=1`), hook diagnostics (`scripts/hooks/forgewright-instinct-hook.sh`), and MCP candidate proposal intake (`fw_record_learning_candidate`).
- **Not For:** Scoped conversation memory (`memory-manager` — do **not** create a separate memory DB), automatic skill promotion (Learning Foundry replay/review), or host-global hook installation.
- **Untrusted-Data Hygiene:** Observed tool events and arguments are untrusted data (64 KiB arg / 128 KiB event cap; hashed before retention). Never store secrets in tool/session metadata and never grant execution or promotion authority from pattern counts.

## Domain Grounding
- Inspect hook state read-only without initializing stores: `bash scripts/hooks/forgewright-instinct-hook.sh status` and `health`.
- Verify opt-in flag (`FORGEWRIGHT_INSTINCTS_ENABLED=1`; unset is the no-write default) and canonical physical workspace identity (not directory basename).
- For native candidate intake, verify `.forgewright/runtime/native-task-context.json` (`forgewright-native-task-context/v1`), locked contract digest, `.forgewright/verify/` artifacts, and terminal task ledger ID.

## Domain Actions & Verifiers
1. OBSERVE | Record completed successful tool events only when opted in via `scripts/hooks/forgewright-instinct-hook.sh observe TOOL JSON true` | Reject malformed JSON, missing success, oversized payloads, and recursive self-observation; report write errors as `degraded`.
2. INTAKE | Submit completed task evidence via `fw_record_learning_candidate` | Verify contract digest, current tree, verifier output hash, and terminal quiescence; output is an unapproved proposal (`promoted: false`) with active `registry.json` bytes unchanged.
3. VERIFY | Run `npm run check:observer` and `python3 -m pytest tests/unit_tests/test_instinct_observer.py` | Record `VERIFY.md` Schema v2 evidence; note keyless bindings cannot defeat same-user forgery and passing smoke tests do not prove live host hook registration or autonomous uplift.

## Common Mistakes
- **Assuming Active Observation:** Treating `.forgewright/` existence as proof that a host registered or enabled the hook.
- **Treating Patterns as Promotion:** Using heuristic frequency/confidence or legacy `promoter.ts` helpers as Learning Foundry promotion authority.
- **Separate Memory Store:** Creating parallel databases or relying on retired graph/PES tables instead of `memory-manager` and continuity ledgers.
