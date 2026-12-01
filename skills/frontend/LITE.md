---
name: frontend
description: "Use when the user asks generically for web frontend pages, React/Next.js components, state management, or UI client integration; delegates directly to frontend-engineer."
type: alias
alias_target: frontend-engineer
version: 2.0.0
tags: [frontend, alias, routing]
---

# Frontend (Routing Alias — LITE)

> **Routing alias:** Load and follow [`skills/frontend-engineer/LITE.md`](../frontend-engineer/LITE.md) as the canonical execution overlay.

## Scope & Exclusions
Delegates all frontend component architecture, rendering/data-fetching, state ownership, hydration, accessibility wiring, and frontend testing to `frontend-engineer`. **Not for** greenfield visual direction (`ui-designer` / `unslop`), standalone WCAG audits (`accessibility-engineer`), or backend APIs (`software-engineer`).

## Frontend Grounding Augmentation
When applying `frontend-engineer/LITE.md`, verify:
- **Framework & styling:** Inspect `package.json`, route structure (`frontend/` or `src/`), and existing styling/token config.
- **API & auth clients:** Inspect typed API clients, base URL env refs, and error/loading states.
- **Verification:** Run build, typecheck, component/E2E tests, and `node scripts/art-direction/ui-dom-probe.mjs <url> --sweep` when a live route is available (`VERIFY.md` Schema v2).
