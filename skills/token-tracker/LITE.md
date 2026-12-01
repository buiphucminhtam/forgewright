---
name: token-tracker
description: "Use for LLM token usage analysis, local JSONL telemetry inspection, budget threshold checks, cost-attribution reports, and token-efficiency reviews. Excludes live billing integration or hardcoded model pricing tables."
version: 2.1.0
---

# Token Tracker (LITE)

## Scope & Exclusions (Not For)
Own **LLM token telemetry analysis, project/skill attribution, budget monitoring, and token-efficiency diagnostics** using Forgewright's local telemetry tools (`scripts/telemetry/token-analyzer.py`).

**Not For:** production payment/billing gateways (mandatory `HARD`/`DEEP`), static model pricing tables, or hardcoding provider model snapshots (follow `skills/_shared/protocols/model-tier.md`: verify live official provider pricing or mark cost estimates `UNVERIFIED`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Token analyzer CLI exists | `python3 scripts/telemetry/token-analyzer.py --help` | ... | verified CLI flags (`--project`, `--period`, `--format`, `--list-projects`, `--output`, `--days`, `--dashboard-data`) |
| Usage telemetry logs exist | `ls -la ~/.forgewright/usage/ 2>/dev/null \|\| true` | ... | tracked project directories and daily `.jsonl` log files |
| Budget & tracking config | Inspect `.forgewright/budget.yaml` and `.production-grade.yaml` (if present) | ... | declared budget caps, alert thresholds, and retention settings |

## SOLVE Step 3: DECOMPOSE & VERIFY
1. ANALYZE USAGE | Run `python3 scripts/telemetry/token-analyzer.py --project "$(pwd)" --period week --format table` (or `--list-projects`) | Capture observed token totals, calls, and breakdown; never fabricate usage stats when logs are absent (`UNVERIFIED`).
2. AUDIT BUDGET & EFFICIENCY | Compare observed usage against `.forgewright/budget.yaml`; inspect high-cost skills, context bloat, and prompt-cache reuse | Verify live official provider rates before dollar estimates (`model-tier.md`).
3. EXPORT (WHEN REQUESTED) | Run `python3 scripts/telemetry/token-analyzer.py --project "$(pwd)" --period month --format markdown --output <path>` or inspect `scripts/telemetry/token-dashboard.html` | Sanitize file paths/prompts/secrets before external sharing; follow `documentation-governance.md`.

## Failure Modes
- Invoking nonexistent CLIs or deprecated root-level shim scripts instead of `scripts/telemetry/token-analyzer.py`.
- Relying on stale/hardcoded 2024–2025 model snapshots or static pricing tables instead of live official rates.
- Dumping raw JSONL usage logs into chat context or leaking sensitive prompts/paths in shared reports.
