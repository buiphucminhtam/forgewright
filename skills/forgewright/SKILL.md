---
name: forgewright
description: "Use when doing substantive software engineering, debugging, testing, review, release, or multi-step product work with the Forgewright plugin installed."
version: 1.0.0
tags: [forgewright, orchestrator, plugin, entrypoint, alias, routing]
---

# Forgewright — Plugin Entry Workflow

Use this skill as the provider-neutral entrypoint for Forgewright. Do not recreate a second specification system and do not add ceremony merely because this plugin exists.

## Automatic project bootstrap preflight

Before substantive work **inside a repository**, run one cheap local preflight. Prefer `forge` from `PATH`; otherwise use the launcher created by the one-time opt-in at `${FORGEWRIGHT_BOOTSTRAP_HOME:-$HOME/.config/forgewright}/bin/forge` (or `forge.cmd` on Windows) when it exists:

```bash
forge bootstrap preflight . --json
```

- The trusted native hook owns automatic mutation. If preflight says `action=ensure`, do not invoke setup yourself: the enabled, trusted host hook must perform it. Global policy alone does not authorize an agent to bypass missing or revoked native hook trust. Continue the original task plugin-only when safe; explicit user-requested setup is a separate operation.
- If the result is `ready`, continue immediately; do not repeat heavy setup.
- If it is `state_degraded`, `state_blocked`, `state_busy`, `root_denied`, or `root_not_allowed`, do **not** loop or bypass policy. Continue plugin-only when the requested work can still be done safely; surface the bootstrap limitation only when it materially blocks the requested task.
- If `forge` is not available, continue plugin-only. Never improvise a clone, submodule, credential lookup, paid provider fallback, MCP edit, or global runtime install.
- Pure conversation, factual questions, and work outside a repository do not run bootstrap preflight.

Plugin installation itself remains side-effect-free. Automatic bootstrap requires both one-time global user opt-in and the host's current native-hook approval; do not replace a disabled/untrusted hook with a direct CLI call.

Plugin-only continuation preserves applicable prerequisites. When missing tooling
blocks the mandatory Docs Hub baseline for a material edit, continue independent
read-only investigation or eligible local QUICK work and report that prerequisite;
do not start the blocked material edit or waive its gate.

## Core flow

1. **Frame the outcome** — state the objective, observable acceptance, material constraints/non-goals, and unresolved decisions that could change the solution.
2. **Ground before editing** — inspect the current workspace/runtime and relevant references. Current evidence outranks stale prose or model memory.
3. **Right-size execution** — use `QUICK` for clear/local/reversible work, `STANDARD` for normal bounded features/debugging/refactors, and `DEEP` for public contracts, security, concurrency, release, migration, irreversible/high-blast or repeated-failure work.
4. **Load only the specialist needed** — select at most one primary `skills/<name>/SKILL.md` workflow for the current task unless a bounded independent review/parallel contract explicitly requires more roles.
5. **Lock requirements, not implementation guesses** — behavioral tests and acceptance criteria trace to current requirements. Never weaken an oracle just to get green.
6. **Execute in bounded scope** — protect user edits, avoid unrelated changes, use worktrees/task contracts only when independence or risk justifies them.
7. **Verify with observed evidence** — a build/test/tool result must prove the material behavior on the current tree/runtime. Report failures; do not narrate them into success.
8. **Audit proportionally** — inspect the final diff and acceptance coverage; `DEEP` work also requires adversarial/independent review where material.

## Failure discipline

After the same approach fails twice, stop varying the same fix. Classify the failure as one of `hypothesis_wrong`, `implementation_wrong`, `environment_wrong`, or `architecture_wrong`; isolate the failed assumption, then replan only when evidence justifies it.

## Bundled references

The plugin package also includes the canonical Forgewright kernel and specialist skills. When more detail is required, consult `kernel/ENTRY.md`, `kernel/SOLVE.md`, `kernel/VERIFY.md`, and the selected specialist `SKILL.md` rather than expanding this entry skill.

## Surface boundary

Plugin installation guarantees the bundled skills and trusted lifecycle guidance only. Automatic local setup is permitted only when the user-owned global bootstrap policy is enabled; otherwise the plugin remains skills-only. MCP, Pi, runtime guards, credentials, deploy/publish, billing and other machine-local or sensitive actions keep their own trust/configuration boundaries. Never claim those capabilities merely because the plugin appears installed.

## Scope, Verification & Guardrail Contract

- **Out of Scope (Not For):** trivial conversational Q&A or bypassing host-owned bootstrap/policy guardrails.
- **Deterministic Verifier:** Follow `kernel/VERIFY.md` Schema v2 (`tree_sha`, `output_sha256`, and independent keyless `review-2` for `HARD`/payment scopes) and `kernel/AUDIT.md`.
