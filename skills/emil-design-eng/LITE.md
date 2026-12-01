---
name: emil-design-eng
description: "Use when a game menu, HUD control, or web app component works functionally but feels stiff, laggy, or cheap and needs micro-interaction polish (press, hover, easing, springs, popovers, drag)."
version: 1.0.0
---

# Emil Design Engineering — Interaction Polish (LITE)

> Vendored from `emilkowalski/skills` (MIT, Emil Kowalski, `https://github.com/emilkowalski/skills`, skill `emil-design-eng`, commit `64eb3de`), unmodified.

## Scope & Exclusions (Domain Authority)
Owns per-control interaction feel: press/hover/open/close/drag response, transition timing, easing curves, spring feel, and popover origin. **Not for** overall motion systems or stack choice (`unslop` Pass 9 + `motion-director`), state-machine graphs (`interaction-designer`), in-world particles/VFX (`game-asset-vfx`), or layout/brand architecture (`ui-designer`). Input stays immediate: no animation delays a keypress, tap, or gamepad action.

## SOLVE Step 2: GROUND
| Input | Check | Result | Script-produced evidence |
|---|---|---|---|
| Control under review | Read component styles and states (idle, hover, pressed, focus, disabled) | ... | List of states with current timing/easing |
| Interaction cost | Measure input-to-visual latency and frame stability during transitions | ... | Recorded timing, trace, or `ui-dom-probe.mjs --hover-focus` output |
| Reduced motion | Inspect `prefers-reduced-motion: reduce` behavior | ... | Rendered result with motion reduced |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. AUDIT | Each interactive control | Name the concrete feel defect (timing, transform-origin, easing curve, missing pressed state, layout-thrashing property).
2. FIX | Control styles in the project's existing styling system | Animate GPU-composited `transform`/`opacity` only; keep frequent-action durations crisp.
3. VERIFY | Render on pointer, touch, and keyboard + `prefers-reduced-motion: reduce` | Confirm same-frame input response, clean reduced-motion fallback, and compliance with the mandatory `unslop` gate.
