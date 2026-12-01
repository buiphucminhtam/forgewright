# Middleware 10 — GracefulFailure

> **Source:** `skills/_shared/protocols/graceful-failure.md` and `kernel/SOLVE.md` (Step 8 Stuck Rule)
> **Hook:** `on_error()`
> **Purpose:** Stuck detection, 2-attempt retry ceiling, and graceful exit. **Knowledge-gap recovery is handled by RecoveryResearch (`middleware/11` / `skills/_shared/protocols/research-gate.md`); never auto-mutate shared skills.**

## Execution

```
1. Retry management (SOLVE.md Step 8)
   → After a failed attempt: isolate the failing assumption before retrying
   → Stop repeating the same approach after 2 failed attempts (a variant of a failed fix is still the same fix)

2. Stuck detection
   → Monitor for repeated failed attempts or unchanged error fingerprints
   → If the same step fails twice → STOP and run recovery/escalation

3. Escalation triggers
   → After 2 failed attempts → isolate assumption, search workspace, invoke RecoveryResearch only if a material knowledge gap remains, or escalate with:
     - What failed (exact command/exit/error)
     - What was tried
     - Isolated assumption / root cause
     - Remaining options

4. Delegate knowledge gaps to RecoveryResearch
   → Read `skills/_shared/protocols/research-gate.md` only when a verified knowledge/evidence gap blocks the next step
   → Record durable lessons project-locally; never auto-mutate shared Forgewright skills

5. Graceful exit format
   → Structured report with observed evidence and context for handoff
   → Saved to `.forgewright/session-log.json` when session tracking is active
```

## Failure Categories

| Category | Behavior |
|----------|---------|
| Transient | Retry with bounded backoff (max 2) |
| Configuration | Fix config, verify once |
| External | Log, fallback if safe, or escalate |
| Impossible | Stop after 2 attempts and report evidence-backed blocker |

## Stuck Detection

| Pattern | Detection | Action |
|---------|-----------|--------|
| Same action loop | Same step fails 2 times | STOP immediately (`SOLVE.md` Step 8) |
| Oscillation | A→B→A edit ping-pong | STOP immediately |
| No progress | Repeated reads/checks without new evidence | STOP and reset context |
| Error cascade | Unchanged error fingerprint across 2 attempts | STOP and escalate |

## Note

This prevents skills from looping indefinitely on impossible tasks. Knowledge-gap research is delegated to `skills/_shared/protocols/research-gate.md` without automatic framework self-mutation.
