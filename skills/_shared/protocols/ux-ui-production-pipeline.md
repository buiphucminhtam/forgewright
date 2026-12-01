---
id: ux-ui-production-pipeline
title: UX/UI Production Pipeline
summary: Proportional 9-stage (Stage 0–8) UX/UI production pipeline from JTBD and complete state matrix through DTCG tokens, accessible engineering, WCAG 2.2 AA, and multi-viewport CWV/visual verification.
status: active
version: 1.0.0
owners: [core, design]
triggers: [ui, ux, design system, frontend, component, redesign, layout, accessibility, unslop]
used_by: [ux-researcher, ui-designer, interaction-designer, frontend-engineer, unslop, motion-director, accessibility-engineer, emil-design-eng, frontend-design, ui-ux-pro-max, vision-review]
related: [ux-protocol, visual-grounding, ui-style-diversity, design-mindset-and-rules, quality-gate, verification]
supersedes: []
superseded_by: null
---

# UX/UI Production Pipeline

Canonical stage-gated workflow for all web, mobile, desktop, and product UI/UX work in Forgewright. It sequences the 10 UX/UI skills cleanly from user discovery to verified delivery without duplicating cross-cutting rules owned by:

- `skills/_shared/protocols/ux-protocol.md` (structured user-prompt rules),
- `skills/_shared/protocols/visual-grounding.md` (Visual Source Precedence, Modes `U/V/L/D`, Layer A/B review),
- `skills/_shared/protocols/ui-style-diversity.md` (9-axis greenfield `ui-style-profile.json`), and
- `skills/_shared/protocols/design-mindset-and-rules.md` (3-tier `Audit:` line, `N1–N12` operational self-tests, Gate 3).

## Authority & Anti-Template Guardrail

For every material UX/UI decision, authority follows:

1. Explicit user/product requirement and brand contract;
2. Existing project design system, shipped tokens, and component primitives;
3. Applicable standards (**WCAG 2.2 Level AA**, Core Web Vitals, platform HIG);
4. Validated Visual Basis / Visual Evidence Cards and `ui-style-profile.json`;
5. Specialist craft heuristics (`unslop`, `emil-design-eng`, `frontend-design`);
6. Discovery-only lookup (`ui-ux-pro-max`, `can_ground_without_card: false`);
7. Model prior (`hypothesis-only; used_as_evidence=false`, weight zero).

Numeric thresholds in this protocol come strictly from accessibility, ergonomics, and performance standards (WCAG 2.2 AA, Core Web Vitals, NN/g latency perception). This protocol imposes **zero universal aesthetic rules** — never override an approved brand or Visual Basis with generic palette, font, theme, or grid folklore.

## Proportional Scaling Matrix (`QUICK` / `STANDARD` / `DEEP`)

Choose the smallest tier that matches task risk (`kernel/SOLVE.md` §2.5). Verification evidence is always required; only upstream ceremony scales:

| Stage | Name | `QUICK` (local fix, 1–2 components) | `STANDARD` (screen / feature / keep-brand polish) | `DEEP` (new app / redesign / design system / payment UI) |
|---|---|---|---|---|
| **Stage 0** | User Intent, JTBD, Task Flows & Content Reality | Inline 1-line objective + affected flow check | Compact Task Brief + Screen Job Table (`U1`/`U2`) + edge-case data | Full JTBD, task flows, persona/edge-case data & research brief |
| **Stage 1** | IA, Screen Inventory & Complete State Matrix | Affected reachable component states only | Screen/region State Matrix + NN/g latency feedback map | Full IA, routes/deep links, complete State Matrix across screens |
| **Stage 2** | Visual Grounding, Direction, DTCG Tokens & Anti-Slop Pre-Check | Targeted `Audit:` of touched tokens/primitives | Full 3-tier `Audit:`, Color Role Table or 5-line Direction, DTCG delta | Grounded Visual Basis, `ui-style-profile.json`, 3-tier DTCG (`oklch`), Slop Triage |
| **Stage 3** | Layout Architecture, Breakpoints & `@container` Spec | Local overflow/grid check (`min-w-0`) | Layout rationale, Breakpoint & `@container` spec, Typography roles | 2–3 distinct wireframes (`U3`) or System-first (`D`), full responsive/RTL/safe-area matrix |
| **Stage 4** | Interaction, Motion Choreography & Microcopy Contract | Affected interaction states + copy check | Trigger-Rules-Feedback, motion tokens/reduced-motion, microcopy | Full state machines, spring interruptibility, Motion Packet, recovery copy matrix |
| **Stage 5** | Accessible Component Engineering | Bounded edit reusing primitives (`N5`/`N10`) | Full state wiring on headless primitives + semantic HTML + logical CSS | System primitives + multi-screen build + static demo states (`inert data-demo-state`) |
| **Stage 6** | Accessibility, Keyboard, Focus & Contrast Verification | Focused contrast + keyboard/focus check | `ui-dom-probe.mjs --hover-focus` + `axe-core` (`wcag22aa`) + keyboard pass | Full WCAG 2.2 AA audit + ARIA snapshots + live regions + 2.5.7/2.5.8/2.4.11 |
| **Stage 7** | Multi-Viewport Visual, Responsive, Motion & CWV Audit | `ui-dom-probe.mjs --quick` on affected widths | `ui-dom-probe.mjs --sweep` (375–1920) + 200% zoom + reduced-motion + CWV + 9-pass unslop | Full sweep + light/dark/HC + `unslop-snapshot.mjs` + `verify_motion_drawer_artifact.mjs` + `vision-review` |
| **Stage 8** | Usability Heuristic Sign-Off & Token Sync | Confirm acceptance + diff (`QUICK` Schema v2) | NN/g heuristic check + token/primitive drift check | Full NN/g 10-heuristic sign-off, DTCG token sync, Schema v2 bundle |

## Stage-by-Stage Contracts (Stage 0 → Stage 8)

### Stage 0 — User Intent, JTBD, Task Flows & Content/Data Reality
- **Owner:** `ux-researcher` (+ `product-manager` when scope/KPI is ambiguous).
- **Output:** Task Brief (`U1`/`U2` Screen Job Table: primary job, comparison criteria leading hierarchy, final CTA, frequency tier) + realistic edge-case data contract (2-line wrapping names, large numbers, `0`, missing avatars, overdue/attention states, +35% i18n expansion).
- **Exit Gate:** Primary job, frequency tier, and data bounds trace to user request or verified codebase contracts; empirical gaps labeled `UNVERIFIED`.

### Stage 1 — Information Architecture, Screen Inventory & Complete State Matrix
- **Owner:** `ux-researcher` + `interaction-designer`.
- **Output:** Route/deep-link inventory, progressive disclosure tiers, **Complete UX State Matrix** (specify every *reachable* state without fabricating unreachable ones): `populated`, `true empty` (starter CTA), `zero-results` (clear-filters reset), `loading/skeleton` (layout-matched geometry), `inline pending` (zero-shift icon swap), `optimistic-rollback` (revert + toast + retry), `error & recovery` (near field, preserves input), `offline/degraded`, `permission/RBAC`, and `overflow/i18n/RTL`.
- **Latency-Budget Feedback Map (NN/g):** `<= 100ms` instant (no spinner), `100ms–1.0s` subtle inline/optimistic, `1.0s–10.0s` skeleton or spinner, `> 10.0s` determinate progress + cancel + background notification.
- **Exit Gate:** Every async/interactive view maps all reachable states, latency feedback tier, and escape hatches (`N6`, WCAG `3.3.7` Redundant Entry).

### Stage 2 — Visual Grounding, Aesthetic Direction, DTCG Tokens & Anti-Slop Pre-Check
- **Owner:** `ui-designer` + `unslop` *(optional: `ui-ux-pro-max` as `discovery_only` lookup; `frontend-design` for greenfield editorial divergence)*.
- **Output:** 3-tier `Audit:` line; Slop Triage (`Heavy Slop` → 5-line Direction `Product / Character / World / Moments / Signature`; `Light Slop` → Mode `V` Keep-Brand Color Role Table; `No Slop` → preserve and offer <=3 refinements); Visual Contract (`visual-grounding.md` §4); **W3C DTCG 2025.10** token contract (`$value`, `$type`, `$description`) in 3 tiers: Primitive (`oklch()` perceptual ramps) → Semantic (`surface.*`, `ink.*`, `border.*`, `action.*`, `status.*`, `focus.*` with Light/Dark/High-Contrast parity) → Component.
- **Deterministic Oracle:** `python3 scripts/art-direction/ui_style_profile.py validate-profile .forgewright/visual-evidence/ui-style-profile.json --visual-basis .forgewright/visual-evidence/visual-basis.json --cards-dir .forgewright/visual-evidence/cards` (`DEEP` greenfield); semantic contrast pre-check (`>= 4.5:1` normal text, `>= 3:1` large text/UI; optional APCA `Lc` advisory); `node scripts/art-direction/unslop-snapshot.mjs <url-or-file> <out.html> "baseline" [--dark|--light]` for external screens.
- **Exit Gate:** Visual direction and DTCG semantic tokens pass WCAG 2.2 AA contrast in all target themes.

### Stage 3 — Layout Architecture, Breakpoints, Container Queries & Typography
- **Owner:** `ui-designer` (+ `frontend-design` for greenfield layout critique).
- **Output:** Layout spec (2–3 distinct wireframes `U3` for `DEEP` Mode `U`), responsive breakpoint matrix (`375, 768, 1024, 1280, 1440` + `200%` zoom reflow per WCAG `1.4.10`), modern Baseline CSS spec (**`@container` queries**, **CSS Subgrid** for repeated-block alignment `N12`, `:has()`, Anchor Positioning, logical properties `margin-inline`/`padding-block` for RTL, `env(safe-area-inset-*)`, `scroll-padding-top/bottom`), and semantic typography roles (`rem`/`clamp()`, `tabular-nums`, `text-wrap: balance/pretty`, `min-w-0`, mobile `grid-cols-1`, `>=16px` mobile inputs).
- **Deterministic Oracle:** If HTML wireframe exists, run `node scripts/art-direction/ui-dom-probe.mjs <wireframe-url> --quick --widths 375,768,1280,1440`.
- **Exit Gate:** Reading hierarchy, container/viewport matrix, typography roles, and occlusion budget are locked with zero overflow contradictions.

### Stage 4 — Interaction Design, Motion Choreography & Microcopy Contract
- **Owner:** `interaction-designer` + `motion-director` (+ `emil-design-eng` for micro-craft polish review).
- **Output:** Reachable state machines, keyboard/focus lifecycle (`Tab`, `Enter`, `Space`, `Escape`, roving tabindex, focus restore on modal close/row delete `I31`, input modals blocked from backdrop close `I20`, single-pointer drag alternatives per WCAG `2.5.7`), zero-shift mechanics (`N1`), **Motion Packet** (frequency restraint: `0ms` for 100+/day keyboard actions; spring physics/interruptible transitions; GPU-composited `transform`/`opacity` only, zero `transition: all`; popover `transform-origin`; `@media (hover: hover) and (pointer: fine)`; `@media (prefers-reduced-motion: reduce)` stripping spatial motion while keeping brief opacity feedback `<=150ms`), and active-voice **Microcopy Contract** (`N6`, `N7`, Unslop Pass 4).
- **Exit Gate:** Behavioral transitions, lightest motion stack, interruption/reduced-motion paths, and error/empty copy are concrete and unambiguous.

### Stage 5 — Accessible Component Engineering
- **Owner:** `frontend-engineer`.
- **Output:** Stack-idiomatic production components & pages reusing project primitives (`S9`/`N5`), native HTML first (`<button>`, `<dialog>`, `<label>`), headless accessible primitives (**Base UI**, **Radix UI**, or **React Aria**) for composite widgets, DTCG CSS variables, all Stage 1 states wired, Baseline CSS + logical properties, unit/component tests, and zero leaked `unslop-story` classes (`.s1`, `.swap`, `data-slop`).
- **Deterministic Oracle:** Project typecheck, lint, unit/component tests, and production build pass cleanly.
- **Exit Gate:** Build and component tests green; all Stage 1 reachable states wired without breaking existing props/handlers (`N10`).

### Stage 6 — Accessibility, Keyboard, Focus & Contrast Verification
- **Owner:** `accessibility-engineer` + `unslop`.
- **Output:** WCAG 2.2 Level AA audit report covering `2.4.11` Focus Not Obscured, `2.5.7` Dragging Movements (AA), `2.5.8` Target Size (`>= 24×24px` min; `>= 44×44px` primary touch), `3.3.7` Redundant Entry, `3.3.8` Accessible Authentication, roving tabindex, `aria-live` dynamic announcements, and grayscale/color-independence (`N4`).
- **Deterministic Oracle:**
  - `node scripts/art-direction/ui-dom-probe.mjs <local-url> --hover-focus --widths 375,768,1280` (use `--interactive` only on controlled fixtures).
  - Playwright `@axe-core/playwright` (`withTags(['wcag2a', 'wcag2aa', 'wcag22aa'])` → `0` violations) + Playwright ARIA Snapshot (`toMatchAriaSnapshot`) + keyboard/Escape assertions.
- **Exit Gate:** `0` WCAG 2.2 AA critical/serious violations and `0` `Broken (P)` focus/contrast/target findings.

### Stage 7 — Multi-Viewport Rendered Visual, Responsive, Motion & Core Web Vitals Audit
- **Owner:** `vision-review` + `unslop` + `performance-engineer` (+ `motion-director` when motion is material).
- **Output:** Multi-viewport sweep report (`375, 768, 1024, 1280, 1440, 1920` + continuous `1440->375` sweep, `0` horizontal overflow), `200%` zoom reflow check, Core Web Vitals measurement (**`LCP <= 2500ms`**, **`INP <= 200ms`**, **`CLS <= 0.1`**), `prefers-reduced-motion: reduce` & mid-transition interruption check, Unslop 9-pass redline & Template Check, and Layer B `vision-review` findings (`USABILITY/ACCESSIBILITY`, `REFERENCE_DEVIATION`, `TECHNICAL_ARTIFACT`, `SUBJECTIVE_PREFERENCE`).
- **Deterministic Oracle:**
  - `node scripts/art-direction/ui-dom-probe.mjs <local-url> --sweep --widths 375,768,1024,1280,1440,1920 [--dark]` (plus `--wireframe <url>` when Mode `U`).
  - `node scripts/runtime/verify_motion_drawer_artifact.mjs` (or project Playwright motion/CWV/reduced-motion suite).
  - `node scripts/art-direction/unslop-snapshot.mjs <local-url> <after.html> "after"` (when redlining or Mode `L`).
- **Exit Gate:** `0` unresolved `Broken (P)` / `USABILITY/ACCESSIBILITY` defects, `0` material `REFERENCE_DEVIATION`s, CWV within budget, and `PASS` verdict.

### Stage 8 — Usability Heuristic Sign-Off & Design-System Token Sync
- **Owner:** `ui-designer` + `ux-researcher`.
- **Output:** NN/g 10-heuristic sign-off against Stage 0 JTBD, canonical DTCG/CSS token & primitive sync, disambiguation/defaults note (`S10`, `S15`), preview process/tab cleanup (`guardrail.md` Rule 15), and `kernel/VERIFY.md` Schema v2 evidence record bound to `tree_sha`.
- **Exit Gate:** All proportional stage gates passed, tokens synced, no scratch/story leakage, and Schema v2 evidence recorded.

## 10-Skill Role & Dispatch Precedence Map

| Skill | Owned Stage(s) | Exact Ownership | Explicit Exclusions (Not For) |
|---|---|---|---|
| **`ux-researcher`** | Stage 0, 1, 8 | JTBD, research/usability studies, IA, Screen Job Table (`U1`/`U2`), NN/g heuristic sign-off. | No visual styling/tokens (`ui-designer`), no roadmap prioritization (`product-manager`), no fabricated user metrics. |
| **`ui-designer`** | Stage 2, 3, 8 | Lead visual-system architect: 3-tier `Audit:`, Visual Contract, DTCG `oklch` tokens, Modes `U/V/L/D`, layout/`@container`/type spec, token sync. | No state/API plumbing (`frontend-engineer`), no study execution (`ux-researcher`), no ungrounded market discovery. |
| **`unslop`** | Stage 2, 6, 7 | Always-on anti-slop craft redline: triage (`Heavy`/`Light`/`No Slop`), 5-line Direction, 9-pass redline, Template Check, `unslop-snapshot.mjs`. | No backend/API work, no inventing features/claims, never redesigns `No Slop`, never overrides Keep-Brand in `Light Slop`. |
| **`frontend-design`** | Stage 2, 3 *(optional)* | Greenfield editorial/brand visual divergence critique and active-voice UI copywriting. | Never overrides existing project design system or `GROUNDED` Visual Basis; does not own DTCG token governance. |
| **`ui-ux-pro-max`** | Stage 2 *(discovery_only)* | Local dataset lookup for candidate styles, palettes, fonts, icons, charts, RTL caveats (`can_ground_without_card: false`). | Never authority; never adopts/persists `MASTER.md` as project truth without `ui-designer` contract + deterministic checks. |
| **`interaction-designer`** | Stage 1, 4 | Behavioral specs: Complete UX State Matrix (reachable states only), state machines, keyboard/focus lifecycle (`N1`, `N9`, `I1–I32`), latency map. | No visual tokens (`ui-designer`), no animation runtime selection (`motion-director`), no production coding (`frontend-engineer`). |
| **`motion-director`** | Stage 4, 7 | Motion intent, lightest stack selection, timing/easing tokens, interruption & `prefers-reduced-motion` contracts, rubric QA. | No backend/CLI/static docs, no game VFX shaders (`game-asset-vfx`), no unjustified heavy animation libraries. |
| **`emil-design-eng`** | Stage 4, 5 *(micro-polish)* | Tactile component micro-craft: frequency restraint, spring interruptibility, popover origin, `:active` press feedback, Before/After polish tables. | Not a full design-system architect (`ui-designer`) or stack selector (`motion-director`); bypasses greeting prompt in pipeline dispatch. |
| **`frontend-engineer`** | Stage 5 | Stack-idiomatic production UI, headless accessible primitives (Base UI / Radix / React Aria), DTCG CSS vars, full state wiring, Baseline CSS, tests. | Does not invent visual direction (`ui-designer`), never overrides verified brownfield stack, never leaks `.s1`/`.swap`/`data-slop`. |
| **`accessibility-engineer`** | Stage 6 | WCAG 2.2 AA/AAA audits, native HTML & WAI-ARIA APG patterns, `@axe-core/playwright`, ARIA snapshots, keyboard/focus/AT verification. | Does not own visual aesthetic direction (`ui-designer`) or feature state plumbing (`frontend-engineer`). |
