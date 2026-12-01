---
name: goal-driven
description: "Use for autonomous multi-step goal pursuit with verifiable end states, progress checkpoints, blocker handling, and requirement-locked verification gates. Excludes open-ended ideation (polymath) and parallel worktree dispatch (parallel-dispatch)."
version: 1.1.0
---

# Goal-Driven (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Multi-turn autonomous execution toward a verifiable end state with progress checkpoints, blocker handling, and requirement-locked verification.
- **Not For:** Open-ended exploration (`polymath`), parallel worktree fan-out (`parallel-dispatch`), or local 1–2 step `QUICK` edits.

## Domain Grounding
- Read `.forgewright/project-profile.json`, active task/plan files, and the exact runnable verification command that proves the goal condition (`python3 scripts/runtime/goal-evaluate.py` when configured).
- Confirm no ambiguous requirements exist before beginning autonomous iterations.

## Domain Actions & Verifiers
1. DEFINE | Bind a concrete, verifiable end state and explicit out-of-scope boundary | Reject vague targets like "make it work".
2. DECOMPOSE | Split into sequential checkpoints (`ACTION | TARGET | CHECK`) | Each checkpoint has a deterministic check command.
3. EXECUTE & VERIFY | Implement one checkpoint at a time and record `VERIFY.md` Schema v2 evidence (`tree_sha`, command, exit code, output SHA-256) | Never advance past a failing check.
4. RECOVER | If the same step fails twice, STOP (`SOLVE.md` Step 8): isolate the failing assumption, inspect workspace/docs, reset context if polluted, or escalate with evidence.

## Common Mistakes
- **Green-suite goal hacking:** Treating "all tests pass" as permission to rewrite the tests. Behavioral test cases stay requirement-locked and change only after an explicit current requirement change; missing/ambiguous expected behavior blocks the step and requires user/product-owner clarification.
- **Sentinel Goal Budget:** Never pass a fake positive budget such as `1` when a Codex Goal bridge requires one. Use objective-only goals when supported; otherwise continue with the normal task plan without creating an app goal.
- **Brute-Force Looping:** Retrying the same failed fix >2 times without isolating the assumption or escalating.
- **Unverified Checkpoints:** Marking tasks done from prose without current Schema v2 verification output.
