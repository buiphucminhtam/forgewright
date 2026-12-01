---
name: frontend
description: "Use when the user asks generically for web frontend pages, React/Next.js components, state management, or UI client integration; delegates directly to frontend-engineer."
version: 2.0.0
tags: [frontend, alias, routing]
type: alias
alias_target: frontend-engineer
---

# Frontend (Routing Alias)

> **This is a routing alias.** All frontend work is handled by the
> [frontend-engineer](../frontend-engineer/SKILL.md) skill.

## When This Skill Is Selected

The orchestrator may route here when the user's request mentions "frontend"
generically (e.g., "build the frontend", "frontend components"). Rather than
duplicating logic, this alias immediately delegates:

1. **Read** `skills/frontend-engineer/SKILL.md` and follow its full protocol.
2. **Apply** frontend-specific GROUND slots from `skills/frontend/LITE.md`.
3. **Execute** using the frontend-engineer's SOLVE loop.

## Delegation Protocol

```
IF selected_skill == "frontend":
    LOAD skills/frontend-engineer/SKILL.md
    MERGE skills/frontend/LITE.md  (domain-specific GROUND slots)
    EXECUTE frontend-engineer workflow
```

## Why an Alias?

- Prevents skill duplication between "frontend" and "frontend-engineer"
- Keeps the skill directory enumerable (every dir has a SKILL.md)
- The LITE.md in this directory provides frontend-specific domain slots
  (framework detection, styling config, API base URLs, a11y audit) that
  augment the generic frontend-engineer workflow

## Scope, Verification & Guardrail Contract

- **Out of Scope (Not For):** greenfield visual direction (`ui-designer` / `unslop`), standalone WCAG audits (`accessibility-engineer`), or backend APIs (`software-engineer`).
- **Deterministic Verifier:** Delegate to `skills/frontend-engineer/SKILL.md` and verify with build/typecheck/tests + `ui-dom-probe.mjs` and Schema v2 evidence (`VERIFY.md`).
