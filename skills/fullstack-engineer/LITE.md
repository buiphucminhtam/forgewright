---
name: fullstack-engineer
description: "Use for end-to-end vertical-slice web features spanning UI components, API routes, shared TypeScript/schema types, server business logic, and database persistence."
version: 1.0.0
---

# Fullstack Engineer (LITE)

## Scope & Exclusions
Own cohesive vertical slices spanning frontend UI, server routes, shared request/response types, and persistence wiring. **Not for** large independent multi-team backend/frontend splits (route separately to `software-engineer` + `frontend-engineer`), greenfield brand design (`ui-designer` / `unslop`), or deep OLTP query-plan tuning (`database-engineer`).

## Payment & Schema v2 Verification Gates
- **Mandatory Payment/Billing `HARD`/`DEEP`:** Any slice touching payment, billing, IAP/receipt validation, entitlements, subscription, or checkout is `HARD` and `DEEP` regardless of file count; require server-authoritative verification, negative-path tests, mutation backcheck on fixes, and independent keyless `review-2` (`VERIFY.md`).
- **Secret Isolation:** Never expose database URLs, server signing keys, or bearer secrets in client bundles or public env prefixes (`NEXT_PUBLIC_*`, `VITE_*`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Stack, scripts & workspace layout | Read `package.json`, `tsconfig.json`, and route/API directories | ... | Verified client/server framework, build, and test commands |
| Shared schema & DB layer | Inspect ORM/schema files (`prisma/`, `drizzle/`, `migrations/`, shared types) | ... | Confirmed single source of truth for client/server contracts |
| Symbol blast radius | Use `gitnexus` `impact` MCP tool or caller search on shared models/routes | ... | Recorded direct callers and risk level before editing |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. CONTRACT | Shared schema/DTOs across API and UI | Validate untrusted inputs at server boundary; keep client and server types synchronized.
2. IMPLEMENT | Server endpoint/persistence + frontend data flow & UI states | Handle loading, empty, validation error, and authz rejection paths cleanly; obey existing design system + `unslop` gate.
3. VERIFY | Typecheck, build, API integration tests, and UI/E2E checks | Run local verifiers unchanged and record Schema v2 evidence (`VERIFY.md`: exact `argv`, `tree_sha`, negative paths).

## Common Mistakes & Runtime Lifecycle
- Editing shared API/DB schemas without checking upstream callers (`gitnexus` `impact`).
- Trusting client-submitted prices, roles, or ownership IDs without server-side authz/validation.
- Start long-running dev servers/databases via `bash scripts/runtime/dev-run.sh --role <role> -- <command>` so leases and cleanup stay observable (ADR-010); report PID/cleanup in the runtime ledger.
