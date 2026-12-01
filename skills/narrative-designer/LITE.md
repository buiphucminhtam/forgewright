---
name: narrative-designer
description: "Use for interactive game narrative design: branching dialogue trees (Ink/Yarn/JSON), quest state flags, character voice guides, lore architecture, and environmental storytelling. Excludes engine scripting and core economy systems."
version: 1.1.0
---

# Narrative Designer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Branching dialogue trees (Ink/Yarn/JSON), quest progression flows, character voice guides, lore architecture, and state-flag contracts.
- **Not For:** Core mechanics/economy (`game-designer`), spatial blockouts (`level-designer`), or engine dialogue-UI code (`game-engineer`).

## Domain Grounding
- Inspect existing dialogue files (`.ink`, `.yarn`, `.json`), quest tables, localization string keys, and gameplay state-flag definitions in the workspace.
- Read existing GDD pillars and tone/world guides before introducing new factions, characters, or state flags.

## Domain Actions & Verifiers
1. ALIGN | Map every dialogue branch condition and quest trigger to verified code-level state keys | Confirm zero undefined variables or mismatched enum values.
2. AUTHOR | Write concise, mechanically meaningful dialogue nodes, character voice contrasts, and environmental storytelling beats | Ensure choices alter gameplay state or relationships rather than dead-end flavor loops.
3. VALIDATE | Compile Ink/Yarn scripts or validate dialogue JSON schemas and graph reachability | Verify zero syntax errors, zero unreachable/orphan nodes, and zero softlock quest conditions (`VERIFY.md` Schema v2 for automated graph/schema checks).

## Common Mistakes
- **Orphan Branch Deadlocks:** Setting quest/dialogue prerequisites that cannot be satisfied from reachable states.
- **Illusory Choices:** Offering branches that converge immediately with zero mechanical or reactive consequence.
- **Unbound State Keys:** Inventing narrative flags that do not match engine/save-state schemas or localization key naming.
- **Exposition Walls:** Dumping lore in long modal text blocks instead of concise interactive lines and environmental cues.
