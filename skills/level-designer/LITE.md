---
name: level-designer
description: "Use for game level layouts, spatial blockouts, pacing, encounters, wayfinding, environmental storytelling, navigation/camera bounds, and metrics handoffs for environment Asset Cards. Excludes engine rendering code and final 3D/2D art asset production."
version: 1.1.0
---

# Level Designer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Level layouts, spatial blockout metrics, encounter pacing, wayfinding, navigation/camera bounds, and greybox playtest handoffs.
- **Not For:** Core economy/GDD systems (`game-designer`), engine code (`game-engineer`), or final art assets (`art-director`, `technical-artist`).
- **Packaged web-game route:** For Phaser 4/Three.js on Android/iOS, apply [Mobile Monetization](../_shared/protocols/mobile-monetization.md) before generic examples; own introduce/practice/demonstrate, retry/leave, and reward interactions using actual genre mechanics (`forge mobile doctor` reports native/store gaps).

## Domain Grounding
- Inspect `.forgewright/project-profile.json` and engine manifests to identify the active engine, grid/world unit, and existing scene/tilemap files (`*.tscn`, `*.unity`, `*.umap`, `*.json`).
- Verify player movement metrics (walk/jump reach, height, opening widths, camera FOV/zoom) from code or GDD before blocking geometry.

## Domain Actions & Verifiers
1. AUDIT | Visual grids, spawn coordinates, and collision layers | Verify zero overlapping colliders, out-of-bounds spawns, or unreachable gaps against verified player metrics.
2. GENERATE | Modular level grids, encounter waves, or tilemap layouts | Validate layout JSON/scene syntax and pacing transitions (entry → rising → peak → release → exit).
3. CONSTRAIN | Navigation bounds, camera containment zones, sightlines, and win/fail triggers | Verify players cannot escape bounds or softlock progression.
4. HAND OFF METRICS | `blockout-specs/metrics.md` → environment Asset Card | Include character height, opening widths, storey/cover height, jump reach, gameplay camera and grid unit; record it as `brief-metrics` `metrics` evidence and the playtested greybox as `greybox-capture` + `playtest-note`.
5. VERIFY | Run layout/bounds schema validation checks and gameplay-camera greybox playtests (`VERIFY.md` Schema v2 for automated geometry/bounds checks).
6. SCALE (CONTENT FACTORY TRIO) | Parametric level generator + deterministic solver + difficulty curve evaluator | Before producing >= 10 levels (Stage 6 of [commercial-game-factory.md](../_shared/protocols/commercial-game-factory.md)), prove 100% solvability, 0% softlock rate, and sawtooth difficulty pacing without churn-cliff spikes (`VERIFY.md` Schema v2).

## Common Mistakes
- **Out-of-Bounds Spawning:** Placing spawns or collectibles outside physics/camera bounds.
- **Collider Overlap Bloat:** Stacking redundant overlapping collision volumes that hurt physics performance or snag movement.
- **Hardcoded Pixel Scales:** Locking tile/viewport layouts to fixed pixel sizes instead of responsive world/grid units.
- **Unplaytested Paintovers:** Handing greybox layouts to art before verifying jump/sightline/pacing metrics in playtests.
- **Manual Level Spam Without Solver:** Generating >= 10 levels before proving the Stage 6 Generator + Deterministic Solver + Difficulty Evaluator trio.
