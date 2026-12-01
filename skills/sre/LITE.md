---
name: sre
description: "Use for production reliability engineering, SLI/SLO and error-budget design, burn-rate alerting, chaos resilience testing, incident runbooks, and capacity planning. Excludes cloud IaC provisioning or local feature debugging."
version: 2.1.0
---

# SRE (LITE)

## Scope & Exclusions (Not For)
Own **production reliability**: SLI/SLO definitions, error budgets, burn-rate alerts, readiness reviews, chaos scenarios, incident runbooks, and capacity models.

**Not For:** cloud infrastructure provisioning (`devops`), local application bug debugging (`debugger`), or live-service game economy hotfixes (`liveops-engineer`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Observability & infra configs | Inspect `infrastructure/`, `monitoring/`, `docker-compose*.yml`, `scripts/ci/` | ... | verified monitoring stack, health probes, resource limits, rollback scripts |
| Service boundaries & SLAs | Read ADRs, service manifests, and existing SLO/alert rules | ... | user-facing critical journeys, existing alert rules, uptime tiers |
| Load/chaos tooling availability | Check installed local tools (`k6 version`, `promtool --version`, `docker compose version` as applicable) | ... | available deterministic verification tools (mark absent tools `UNVERIFIED`) |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. READINESS AUDIT | Health probes (`/healthz`, `/readyz`), timeouts, resource bounds, backup/rollback paths | Identify single points of failure and missing graceful-shutdown hooks.
2. DEFINE SLOs & ALERTS | User-facing SLIs, mathematically checked error budgets (30d/daily), multi-window burn-rate alerts | Tie every alert to actionable user impact (avoid noisy infra-only paging).
3. AUTHOR RUNBOOKS & LOAD/CHAOS CHECKS | Staging-only k6 load scripts, failure-injection drills, recovery playbooks | Validate rule/config syntax (`promtool check rules`, `docker compose config`, `k6 inspect`/`run` against staging — never unthrottled prod).
4. VERIFY | Record observed config-validation/load-test outputs (`VERIFY.md` Schema v2 `tree_sha`, `output_sha256`; release/failover changes are `HARD`/`DEEP` requiring rollback proof + `review-2`).

## Failure Modes
- Running unthrottled load or chaos tests against live production without blast-radius guards.
- Alerting on noisy CPU/memory spikes instead of user-impacting SLO burn rates.
- Unbounded container CPU/memory limits or missing `/readyz` dependency checks.
- Embedding secrets/tokens in alert configs, compose manifests, or runbooks.
