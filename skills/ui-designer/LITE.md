---
name: ui-designer
description: "Use for information hierarchy, layout, typography, semantic tokens, component states, responsive behavior, accessibility, or UI visual-system contracts. Excludes game mechanics, backend logic, or visual-basis discovery."
version: 3.1.0
---

# UI Designer (LITE)

## Domain Authority & Scope
Own the **UI contract** (information hierarchy, layout, semantic tokens, typography, component states, responsive behavior, a11y). Consume validated `PIPELINE_CONTEXT.visual_basis` + card IDs (plus `PIPELINE_CONTEXT.ui_style_profile` for greenfield UI); missing `GROUNDED` basis returns `NEEDS_PIPELINE_GROUNDING`. Model prior is hypothesis-only.

**Not For:** game mechanics (`game-designer`), market/visual-basis discovery (pipeline-owned), or framework plumbing (`frontend-engineer`).

## SOLVE Step 2: GROUND
| Specialist input | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Visual basis & task | Read `PIPELINE_CONTEXT.visual_basis`, cards, BRD/UX findings | ... | basis ID, MUST MATCH / PROHIBITED DRIFT, scan priority |
| Tokens & anatomy | Inspect theme/token/component files (`rg "token\|theme" src/`) | ... | semantic tokens + Component anatomy & reachable states |
| Responsive & a11y | Inspect breakpoints, safe areas, focus order, contrast targets | ... | viewport/input matrix + WCAG/platform thresholds |

## Mandatory UI/HUD Gate & Craft
- **Hierarchy & tokens:** rank primary/secondary/tertiary actions; bind container/border/elevation roles via semantic tokens (no one-off hex/glow defaults); pair color with text/icon/shape cues.
- **Typography & a11y:** verify display scale, locale wrapping, 200% scaling, and calculated contrast (`skills/_shared/protocols/visual-grounding.md`).
- **Mobile/game UI:** follow [mobile UI/HUD guidance](references/game-ui-kit.md#mobile-game-ui-and-hud) and [game UI kit](references/game-ui-kit.md) (`templates/game/ui-kit/`). New 2D browser uses Phaser 4; 3D uses Three.js. For crafted material game UI surfaces (wood/metal/parchment frames, badges, crests, icons, store banners), use the host's native image generator (e.g. `image-generator`) anchored to Style DNA + `scripts/art-direction/postprocess-gen-asset.py --preset ui-frame|icon|banner` instead of crude hand-drawn SVG/Canvas stand-ins.
- **App mindset & Unslop:** follow [references/app-ui-ux-mindset.md](references/app-ui-ux-mindset.md) (`Audit:`, `U/V/L/D`, `unslop` 9-pass redline, Color Role Table, `N1–N12`). Optional canvases: [Baoyu tools](SKILL.md#optional-baoyu-design-tools).

## SOLVE Step 3: DECOMPOSE & VERIFY
1. HIERARCHY & LAYOUT | Screen/grid primitives | Align scan order to task priority; verify wrapping/safe-area/overflow.
2. TOKENS & STATES | Component anatomy + variants | Specify default/hover/pressed/focus/disabled/loading/empty/error states with zero shift.
3. VERIFY | Rendered DOM + contract | Run `node scripts/art-direction/ui-dom-probe.mjs <url> --sweep` + contrast/viewport checks (`VERIFY.md` Schema v2). Static frames never prove motion/state; escalate scope issues as `DOMAIN_FINDING`.

## Failure Modes
Decoration replacing hierarchy; token fragmentation; state drift; desktop density on mobile; locale overflow; focus vs visual order mismatch; safe-area/thumb collision; HUD-as-dashboard occlusion.
