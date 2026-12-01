---
name: interaction-designer
description: "Use for behavioral UI interaction specs: component state machines, micro-interactions, focus restoration, zero-layout-shift transitions, keyboard navigation, and user flows. Excludes visual styling/tokens (ui-designer) and runtime motion coding (motion-director)."
version: 2.0.0
---

# Interaction Designer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Component state machines, reachable states, triggers/acknowledgement/feedback loops, zero-layout-shift mechanics (`N1–N12`, `I1–I32`), keyboard navigation, focus traps/restoration, and user flow contracts.
- **Not For:** Visual brand/tokens (`ui-designer`), user research (`ux-researcher`), or runtime motion/game animation coding (`motion-director`, `frontend-engineer`, `animation-engineer`).

## Domain Grounding
- Inspect `package.json`, existing UI primitives (buttons, modals, inputs, disclosures), stylesheets, and Playwright/VRT configs before proposing new interaction patterns.
- Read `skills/ui-designer/references/app-ui-ux-mindset.md` and emit an `Audit:` line of reusable interactive primitives plus applicable `N1–N12` / `I1–I32` rules.
- Consume `PIPELINE_CONTEXT.visual_basis` and coordinate with `unslop` Pass 9 (`Motion`) so transitions never introduce layout shift or decorative loops.

## Domain Actions & Verifiers
1. AUDIT | Component states, responsive breakpoints, keyboard focus order, and ARIA roles (`aria-expanded`, `aria-controls`, contrast AA/AAA) | Confirm every interactive control is reachable via keyboard and touch (`>= 44x44px` hit targets, `N9`).
2. SPECIFY | Define reachable states (default/hover/focus/pressed/disabled/loading/error-recovery), zero-shift transitions (`N1`), smooth disclosure (`grid-rows`), and modal backdrop/Escape/focus-restoration rules (`I20–I31`) | Route runtime motion implementation to `frontend-engineer` / `motion-director` / `animation-engineer`.
3. VERIFY | Run `node scripts/art-direction/ui-dom-probe.mjs <url> --hover-focus --fail-on-broken` and Playwright keyboard/focus/CLS checks across desktop + mobile viewports | Record `VERIFY.md` Schema v2 evidence; build success alone never proves interaction correctness.

## Common Mistakes
- **Keyboard Traps & Lost Focus:** Opening modals/drawers without focus trapping, Escape dismissal, or focus restoration to the opener.
- **Cumulative Layout Shift (CLS):** Animating `height`/`width` or injecting banners without reserved space, shifting adjacent controls.
- **Color-Only Feedback:** Signaling validation errors or status without paired icons, labels, or ARIA announcements.
- **Invented Timing Without Grounding:** Treating example durations as universal mandates instead of grounding in project tokens and reduced-motion rules.
