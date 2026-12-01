---
name: devops
description: "Use for local-first CI/CD, build or release gates, containers, packaging, deployment scripts, publishing, or operational automation."
version: 1.1.0
---

# DevOps (LITE)

## Scope & Exclusions
Own local-first CI/CD scripts, Docker/containerization, reproducible packaging, environment/secret boundaries, and operational automation. **Not for** SLO/error-budget/incident postmortem design (`sre`), app-store EAS/Fastlane uploads (`auto-publish`), or game-engine multi-platform asset packaging (`build-release-engineer`).

## Local-First, Release & Schema v2 Invariants
- **Local-First Gate Truth:** Project-owned automation under `scripts/ci/` is the source of truth. Hosted CI (GitHub Actions, GitLab CI, etc.) may call these local commands only when explicitly requested, never duplicate or own gate logic.
- **Release & Payment `HARD` Gate:** Live deploys, container pushes, tags, or infrastructure touching billing/checkout are `HARD`/approval-gated (`guardrail.md` Rule 4); capture Schema v2 evidence (`tree_sha`, exact `argv`, observed output) and independent `review-2` where `HARD` applies (`VERIFY.md`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Project stack & local CI surface | Inspect `scripts/ci/`, package manifests, and `.forgewright/project-profile.json` | ... | Verified local scripts, runtimes, and gate commands |
| Container & deploy artifacts | Find `Dockerfile*`, `docker-compose*.yml`, IaC/deploy scripts | ... | Confirmed existing deployment definitions and secret injection boundaries |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. AUDIT | Existing local gates, Dockerfiles, and env boundaries | Zero plaintext secrets, unpinned `latest` base images, or hidden hosted-only dependencies.
2. CONSTRUCT | Provider-neutral scripts under `scripts/ci/` and reproducible container builds | Commands run directly on developer/agent hosts with deterministic exit codes.
3. VERIFY | Run local CI gates (`node scripts/ci/local-ci.mjs quick|security|compat|review|all` or project equivalents) + negative paths | Record observed Schema v2 evidence (`VERIFY.md`); reclaim any started containers/daemons.
4. ADAPT | Hosted provider YAML only if explicitly requested | Adapter invokes the exact local entrypoint without duplicating logic.

## Common Mistakes & Runtime Lifecycle
- Duplicating build/test logic into hosted CI YAML or treating remote badges as stronger than local verification.
- Hardcoding tokens/passwords instead of injecting credentials at the command boundary.
- Pulling mutable `latest` tags or leaving unbounded background containers/watchers running.
- Start long-running services with `bash scripts/runtime/dev-run.sh --role <role> -- <command>` so leases and cleanup stay observable (ADR-010).
