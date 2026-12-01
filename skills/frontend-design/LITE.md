---
name: frontend-design
description: "Use when a game title screen, menu, store page, or web UI needs a distinct aesthetic identity, palette, typography, and layout tailored to the brief instead of templated defaults."
version: 1.0.0
---

# Frontend Design — Aesthetic Direction (LITE)

> Vendored from `anthropics/skills` (Apache-2.0, Anthropic, `https://github.com/anthropics/skills`, skill `frontend-design`, commit `e4bb5d9`), unmodified; `LICENSE.txt` kept.

## Scope & Exclusions (Domain Authority)
Proposes the visual/aesthetic point of view for interface layers (title screens, menus, settings, store pages, web overlays) so they fit the product's world instead of generic web templates. **Not for** in-game world/character art (`art-director` / `concept-artist`), per-control micro-interaction physics (`emil-design-eng`), or frontend data/hydration engineering (`frontend-engineer`). `unslop` remains the mandatory craft gate: its 5-line Direction and Template Check decide whether a proposal ships, and existing brand tokens always win.

## SOLVE Step 2: GROUND
| Input | Check | Result | Script-produced evidence |
|---|---|---|---|
| Brief & world | Inspect game/product genre, audience, platform, and existing brand/art tokens | ... | One-paragraph grounded brief + extracted token summary |
| Current UI | Capture rendered screenshots of screens in scope | ... | Baseline viewport captures (mobile + desktop) |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. PLAN | Compact token system (color, type, layout) anchored to the brief | Every token decision names the brief or brand evidence behind it.
2. BUILD | Spend visual boldness on one memorable focal element; keep supporting chrome quiet | Remove decorative bloat that does not serve hierarchy.
3. VERIFY | Render target screens across project viewports (375px–1920px) | Passes `unslop` Template Check, zero horizontal overflow, and text contrast >= 4.5:1.
