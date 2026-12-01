---
name: liveops-engineer
description: "Use for live-service game operations: remote config, feature flags, season/event schedules, telemetry pipelines, A/B experiments, CDN rollouts, and production hotfix safety. Excludes general app infra/SLOs (devops/sre) and core OLTP migrations (database-engineer)."
version: 2.0.0
---

# LiveOps Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Live-service game remote configs, feature flags, season/event schedules, consent-aware telemetry pipelines, A/B cohort flags, CDN rollouts, and rollback-safe hotfixes.
- **Not For:** General CI/CD (`devops`), non-game SRE (`sre`), or OLTP schema design (`database-engineer`).
- **Packaged web-game route:** For Phaser 4/Three.js on Android/iOS, apply [Mobile Monetization](../_shared/protocols/mobile-monetization.md) first; own consent-aware instrumentation, revenue-unit reconciliation, and versioned/bounded configs while preserving purchase promises and separating synthetic vs real cohorts (`forge mobile doctor` reports native/store gaps).
- **Mandatory Payment / IAP `HARD` Gate:** Any live-ops change touching store offers, IAP catalogs, receipt reconciliation, entitlements, or subscriptions is mandatory **`HARD` and `DEEP`** regardless of file count (`kernel/SOLVE.md`, `kernel/VERIFY.md`) — requiring rollback validation, negative-path checks, mutation backcheck, and independent keyless `review-2`.

## Domain Grounding
- Inspect `.forgewright/project-profile.json`, existing remote-config schemas, feature-flag stores, telemetry event definitions, and deployment/health endpoints before changing live behavior.

## Domain Actions & Verifiers
1. AUDIT | Inspect live service health endpoints, telemetry schemas, flag bounds, and connection/rate limits | Confirm environment variables come from secret/config stores (never hardcoded).
2. CONFIGURE / HOTFIX | Author versioned, bounded remote configs, feature flags, or staged hotfixes with explicit rollback steps and idempotency guards | Validate config JSON/YAML schemas and reject out-of-range values before rollout.
3. VERIFY | Run staged integration/health smoke tests, rollback drills, and telemetry-ingestion negative-path checks | Record `VERIFY.md` Schema v2 evidence (`tree_sha`, command, exit code, negative paths); never run unverified direct production DB mutations.

## Common Mistakes
- **Unbacked Production Mutations:** Mutating live DBs/configs without staging validation, version pinning, or tested rollback.
- **Unbounded Remote Configs:** Pushing unvalidated numeric tunables or broken economy flags that corrupt live progression/purchases.
- **Mixed Cohorts:** Conflating QA/synthetic telemetry events with real player funnels or revenue reconciliation.
