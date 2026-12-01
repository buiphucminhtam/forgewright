---
name: strategic-compaction
description: "Use when detecting logical conversation breakpoints to compact context, preserving PLAN_LOCKED invariants across long sessions, or running memory-hygiene cleanup. Excludes mid-thought interruption or deleting active task state."
version: 1.1.0
---

# Strategic Compaction (LITE)

## Scope & Exclusions (Not For)
Own **breakpoint-driven context compaction and memory hygiene**: detect milestones (research complete, architecture locked, 3+ failed attempts, 5+ modified files, >30 tool calls) and preserve durable task invariants before overflow.

**Not For:** interrupting mid-thought edits, compacting right after a casual acknowledgment (`thanks`/`ok` with no milestone), or deleting active uncommitted state or raw verification evidence.

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Memory hygiene script exists | `ls -la scripts/memory/memory-hygiene.sh` | ... | verified script path and executable status |
| Active session & offload footprint | `ls -la .forgewright/offload/ 2>/dev/null \|\| true` | ... | count/size of offloaded trace refs (if present) |
| Compaction eval suite | `ls -la skills/strategic-compaction/evals/run-tests.sh` | ... | verified local compaction trigger eval harness |

## SOLVE Step 3: DECOMPOSE & VERIFY
1. EVALUATE BREAKPOINT | Inspect turn/tool-call count, modified files, and consecutive failures | Trigger only on genuine milestones or saturation; apply false-positive guard against casual replies.
2. CAPTURE INVARIANTS | Summarize objective, `PLAN_LOCKED` scope, verified evidence paths, modified files, and open blockers | Strip secrets/tokens before writing any handoff/summary; keep active work reversible.
3. RUN HYGIENE (WHEN REQUESTED) | Execute `bash scripts/memory/memory-hygiene.sh` (no extra flags) | Observe GC archived counts, duplicate analysis, and post-hygiene stats (`VERIFY.md` Schema v2).
4. VERIFY TRIGGERS | Run `bash skills/strategic-compaction/evals/run-tests.sh` when modifying compaction heuristics | Observe exact pass/fail exit code.

## Failure Modes
- Pruning active episodic decisions, `PLAN_LOCKED` constraints, or current failing test traces.
- Re-triggering compaction immediately after a prior compaction with no new milestone.
- Leaking credentials, API keys, or connection URIs into compacted summaries or handoffs.
