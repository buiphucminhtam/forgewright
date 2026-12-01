---
name: ui-ux-pro-max
description: "Use when searching local UI/UX reference datasets for candidate styles, game-genre palettes, font pairings, UX rules, charts, or stack notes. Excludes production visual direction, backend logic, or unvalidated default adoption."
version: 1.1.0
---

# UI UX Pro Max — Design Data Lookup (LITE)

> Vendored from `nextlevelbuilder/ui-ux-pro-max-skill` (MIT, Next Level Builder, `https://github.com/nextlevelbuilder/ui-ux-pro-max-skill`, commit `e59ff37`). Script paths use `<skill folder>/scripts/`.

## Domain Authority & Scope
Supplies searchable reference candidates, not visual direction or evidence. `skills/ui-designer/data/reference-registry.json` classifies this source as `discovery_only` / `inspiration_only` (`can_ground_without_card: false`): never accept its product-to-style, palette, or font recommendations as evidence-backed defaults, and never copy generated output into production without independent project evidence. `unslop` owns the mandatory UI craft gate and Direction; `ui-designer` owns hierarchy, tokens, and states; `game-designer` + `ui-designer` own in-game HUD layout.

**Not For:** replacing project brand tokens or Visual Basis, backend/API logic, infrastructure, or writing files without `--output-dir`.

## SOLVE Step 2: GROUND
| Input | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Candidate design system | `python3 <skill folder>/scripts/search.py "<genre> game <platform>" --design-system -p "<Name>"` | ... | Printed style, CSS variables, font pairs, contrast notes |
| Domain / stack lookup | `python3 <skill folder>/scripts/search.py "<keyword>" --domain <domain>` or `--stack <stack>` | ... | Ranked CSV rows from `data/*.csv` |
| Token export | Add `--tokens css` or `--tokens dtcg` to `--design-system` | ... | `:root` CSS vars or DTCG JSON |

## SOLVE Step 3: DECOMPOSE & VERIFY
1. LOOKUP | Genre + platform query | Record candidate palettes/fonts and retry once if 0 matches; do not fabricate results.
2. VALIDATE | Candidates vs brief, brand tokens, direct references, and `unslop` Direction | Keep only evidence-supported choices; drop pairs failing 4.5:1 text contrast.
3. VERIFY | Rendered UI & persistence safety | Pass `--output-dir <dir>` on `--persist`/`--preview` (never pollute CWD); verify adopted tokens in rendered viewports via `ui-dom-probe.mjs --sweep` (`VERIFY.md` Schema v2).

Python 3 stdlib only, offline. Plain lookup prints only; `--persist` writes `MASTER.md` under `--output-dir`.
