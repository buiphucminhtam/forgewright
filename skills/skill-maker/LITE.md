---
name: skill-maker
description: "Use when scaffolding, authoring, auditing, or upgrading Forgewright skills, LITE overlays, or Cursor .mdc rules. Excludes one-off typo fixes to an existing skill or runtime orchestration code."
version: 2.1.0
---

# Skill Maker (LITE)

## Scope & Exclusions (Not For)
Own **creating, auditing, and upgrading Forgewright skills** (`SKILL.md`, `LITE.md`, `references/`, `evals/`) and Cursor `.mdc` rules per `skills/_shared/protocols/skill-specialization-contract.md` and `agentskills.io` progressive-disclosure conventions.

**Not For:** one-off typo edits in an existing skill, duplicating pipeline operating loops into specialist skills (specialist, not mini-orchestrator), or modifying core runtime scripts outside skill creation.

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Existing skills & registry | `ls skills/ && rg -n "name:" skills/skills-registry.yaml` | ... | existing skill names, types, and collision check |
| Skill validators work | `python3 scripts/runtime/skill_metadata.py --strict-all` and `python3 scripts/lite/validate-overlays.py` | ... | current metadata and overlay validation baselines |
| Auto-generator script path | `ls -la scripts/skills/forgewright-skill-create.sh` | ... | verified canonical git-history generator script |

## SOLVE Step 3: DECOMPOSE & VERIFY
1. DESIGN BOUNDARY | Define Domain Authority, Exclusions (`Not For`), Specialist Heuristics, Failure Modes, Verifiers, and Handoff Contract | Keep `SKILL.md <= 500` lines (overflow in `references/`), `LITE.md <= 3,200 B`, zero eager Claude-only shell-cat macros, zero host-tool leaks.
2. FRONTMATTER (`agentskills.io`) | `name == dirname` (kebab-case), trigger-only `description <= 280` chars starting with `Use when`/`Use for` + explicit negative triggers (`Excludes:`), synced `version:` on `SKILL.md` + `LITE.md`, `tags:` on `SKILL.md` | Zero workflow verbs (`first`, `then`, `must`, `should`, `includes`, `routed via`).
3. REGISTER & VALIDATE | Register in `skills/skills-registry.yaml`, `.forgewright/skills-config.json`, `product-factory/instruction-inventory.v1.json`, and `kernel/INDEX.md`; run `python3 scripts/runtime/skill_metadata.py --strict-all`, `python3 scripts/lite/validate-overlays.py`, and `python3 scripts/ci/slop-check.py` | Observe 0 errors across all validators (`VERIFY.md` Schema v2).

## Agent / Skill Card Contract (6-Field Boundary)
For native multi-agent teams (Antigravity, Claude Code, Codex), define each role with:
1. **JOB** (single clear responsibility) · 2. **INPUT** (required artifacts/context) · 3. **OUTPUT** (schema + handoff recipient) · 4. **DONE WELL** (3–5 verifiable checks) · 5. **NEVER** (exclusions & forbidden shortcuts) · 6. **ASK ME FIRST** (irreversible/external-effect actions).
