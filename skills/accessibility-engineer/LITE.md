---
name: accessibility-engineer
description: "Use for web WCAG 2.1/2.2 AA accessibility audits, ARIA semantics, keyboard navigation, focus management, contrast verification, and automated axe-core remediation."
version: 2.0.0
---

# Accessibility Engineer (LITE)

## Scope & Exclusions
Own web/DOM accessibility compliance (WCAG 2.1/2.2 AA, semantic HTML, ARIA, keyboard focus, contrast, screen-reader announcements). **Not for** game-engine accessibility (`game-accessibility-engineer`), brand visual direction (`ui-designer` / `unslop`), or backend API contracts (`api-designer`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Installed a11y/browser test tools | Read `package.json` (`@axe-core/playwright`, `jest-axe`, `playwright`) | ... | Exact installed packages and test script names |
| Target routes & interactive components | Locate affected pages, dialogs, forms, and nav components | ... | Verified file paths and reachable UI states |
| Existing a11y baseline / probe | Run project a11y tests or `node scripts/art-direction/ui-dom-probe.mjs <url> --hover-focus` | ... | Observed violations, unmarked focus stops, and exit code |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. AUDIT | Affected routes & interactive widgets | Run axe-core / Playwright a11y suite or `ui-dom-probe.mjs --hover-focus` and classify WCAG violations by severity.
2. REMEDIATE | Non-semantic controls, missing labels, focus traps, contrast gaps | Replace clickable `<div>`/`<span>` with native `<button>`/`<a>`, wire modal focus trap + trigger restoration on Escape/close, and meet contrast >= 4.5:1 (normal) / 3:1 (large).
3. VERIFY | Keyboard-only flow, reduced-motion, & automated a11y suite | Re-run the unchanged test/probe command and record observed Schema v2 evidence (`VERIFY.md`: exact command, `tree_sha`, observed output).

## Common Mistakes
- **Broken Modal Focus:** Opening dialogs without moving focus inside, trapping Tab, handling Escape, and restoring focus to the opener on close.
- **ARIA Over Native HTML:** Reaching for `role="button"` + manual key handlers when native `<button>` gives semantics and keyboard support free.
- **Color-Only State Cues:** Relying solely on hue for error/status states without text, icon, or `aria-invalid`/`aria-live` semantics.
- **Hidden Focus Indicators:** Suppressing `:focus-visible` outlines without an accessible visible replacement.
