---
name: unslop
description: "Use for auditing vibecoded or AI-looking UI, locking a 5-line Direction or Keep-Brand Color Role Table, and applying the 9-pass craft redline and Template Check. Excludes backend logic or unapproved product-feature changes."
version: 1.1.0
---

# Unslop — UI Craft & Redline Specialist (LITE)

> Adapted from `heydamir/unslop` (`CC-BY-4.0`, Damir Sokolovsky `@heydamir`). Active on every UI design and design-planning task alongside `ui-designer`.

## Domain Authority & Scope
Own the **UI Craft & Redline Gate** (Slop Triage, 5-line Direction or Keep-Brand Color Role Table, 9-pass Redline, Template Check). User requirements, `PIPELINE_CONTEXT.visual_basis` / `ui_style_profile`, brand tokens (`Color Role Table`), and WCAG outrank defaults. Coordinate with `ui-designer` (Passes 1–7), `art-director` (Pass 8 visuals), `interaction-designer`/`motion-director` (Pass 9, `N1`, `N9`, `prefers-reduced-motion: reduce`), `frontend-engineer` (clean stack code, no `.s1`/`.swap`), and `vision-review` (Gate 3).

**Not For:** backend/API logic, inventing features/claims, renaming products, or redesigning **No Slop** screens.

## SOLVE Step 2: GROUND
| Specialist input | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Screen baseline | Inspect code or capture via `node scripts/art-direction/unslop-snapshot.mjs <url-or-file> <out.html> [label] [--dark\|--light]` | ... | `Audit:` line + rendered `.live.png` baseline |
| Slop Triage | Audit vs `skills/unslop/references/signs.md` and `skills/ui-designer/references/unslop/signs-tokens-and-visuals.md` | ... | **Heavy Slop** (5-line Direction + 9 passes), **Light Slop / Keep-Brand** (preserve brand, fix slop), or **No Slop** (<=3 refinements) |
| 5-line Direction | Derive `Product`, `Character` (no `clean/modern/sleek/minimal/premium`), `World`, `Moments` (1–2 focal items), `Signature` (1 product detail) | ... | Locked Direction or Brand Color Role Table before coding |

## SOLVE Step 3: DECOMPOSE (9-Pass Redline & Verify)
1. TRIAGE & DIRECTION | Design brief / screen | Lock 5-line Direction (Heavy Slop) or Color Role Table (Light Slop); confirm before edits if open.
2. PASS 1–3 (SPACING, COLOR, ICONS) | 4px/project rhythm, neutral ramp (`Graphite`/`Warm`/`Ink`), 3 text roles, 1 >=4.5:1 accent, 16–18px `1.5`-stroke icons | Zero emoji labels, hue gradients, glows, or stray margins.
3. PASS 4–7 (COPY, TYPE, LAYOUT, DETAILS) | Specific copy (`+X% vs period`, no `!`/hype), 400–600 weights + `tabular-nums`, desktop/mobile proportions, nested radius (`inner = outer - padding >= 4px`), 1 lead chart | Sentence case, edge-case data (`S6–S8`), distinct row/focus states (`N2`, `N9`).
4. PASS 8–9 (VISUALS, MOTION) & VERIFY | Coded preview/hero, `transform`/`opacity`/color (`cubic-bezier(0.22, 1, 0.36, 1)`), `node scripts/art-direction/ui-dom-probe.mjs <url> --sweep` | Pass **Template Check** (name swap fails to fit another product), zero 375–1920px overflow, Schema v2 evidence.
