---
name: backend
description: "Use when the user asks generically for backend server, API, middleware, authentication, or service implementation; delegates directly to software-engineer."
type: alias
alias_target: software-engineer
version: 1.0.0
tags: [backend, alias, routing]
---

# Backend (Routing Alias — LITE)

> **Routing alias:** Load and follow [`skills/software-engineer/LITE.md`](../software-engineer/LITE.md) as the canonical execution overlay.

## Scope & Exclusions
Delegates all backend service, API implementation, middleware, auth, and persistence wiring to `software-engineer`. **Not for** standalone API schema governance (`api-designer`), deep OLTP query/index tuning (`database-engineer`), or formal security audits (`security-engineer`).

## Backend Grounding Augmentation
When applying `software-engineer/LITE.md` to backend code, verify:
- **Runtime & framework:** Inspect `package.json` / `go.mod` / `pyproject.toml` / `Cargo.toml` and server entrypoint.
- **Config & boundaries:** Inspect `.env.example`, DB/ORM config, router registration, and auth middleware without logging secrets.
- **Verification:** Run the project's exact build, typecheck, and backend unit/integration tests and record Schema v2 evidence (`VERIFY.md`).
