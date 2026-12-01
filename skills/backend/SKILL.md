---
name: backend
description: "Use when the user asks generically for backend server, API, middleware, authentication, or service implementation; delegates directly to software-engineer."
version: 1.0.0
tags: [backend, alias, routing]
type: alias
alias_target: software-engineer
---

# Backend (Routing Alias)

> **This is a routing alias.** All backend work is handled by the
> [software-engineer](../software-engineer/SKILL.md) skill.

## When This Skill Is Selected

The orchestrator may route here when the user's request mentions "backend"
generically (e.g., "build the backend", "backend API"). Rather than
duplicating logic, this alias immediately delegates:

1. **Read** `skills/software-engineer/SKILL.md` and follow its full protocol.
2. **Apply** backend-specific GROUND slots from `skills/backend/LITE.md`.
3. **Execute** using the software-engineer's SOLVE loop.

## Delegation Protocol

```
IF selected_skill == "backend":
    LOAD skills/software-engineer/SKILL.md
    MERGE skills/backend/LITE.md  (domain-specific GROUND slots)
    EXECUTE software-engineer workflow
```

## Why an Alias?

- Prevents skill duplication between "backend" and "software-engineer"
- Keeps the skill directory enumerable (every dir has a SKILL.md)
- The LITE.md in this directory provides backend-specific domain slots
  (framework checks, DB config, API router, auth strategy) that augment
  the generic software-engineer workflow

## Scope, Verification & Guardrail Contract

- **Out of Scope (Not For):** standalone API schema governance (`api-designer`), deep OLTP query tuning (`database-engineer`), or formal security audits (`security-engineer`).
- **Deterministic Verifier:** Delegate to `skills/software-engineer/SKILL.md` and verify with project build/test commands + Schema v2 evidence (`VERIFY.md`).
