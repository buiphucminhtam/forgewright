# Character Expression Sheet Prompt Template

## Contract inputs

- **Approved Style DNA:** [APPROVED_STYLE_DNA]
- **Reference-role map:** [REFERENCE_ROLE_MAP]
- **Observed or credible drift:** [OBSERVED_OR_CREDIBLE_DRIFT]
- **Asset family:** [ASSET_FAMILY]
- **Real-scale context:** [REAL_SCALE_CONTEXT]
- **Platform and production constraints:** [PLATFORM_AND_PRODUCTION_CONSTRAINTS]
- **Representation:** [2D_OR_3D]
- **Reviewed turnaround (same stage):** [REVIEWED_TURNAROUND]

## Asset Card binding

- **Asset Card stage:** `character/model-sheet`
- **Evidence kinds:** `expression-sheet`

Required at the production tier, inside the same `model-sheet` stage as the
turnaround. Draw it from the art-director-reviewed turnaround of this same
stage, used as the SUBJECT reference role: every expression must stay
recognisably the same face and head construction. The stage passes only when
turnaround, scale lineup and expression sheet are all approved together.

## Style and technical bindings

- **Expression set:** [EXPRESSION_SET]
- **Where expressions are seen in game:** [EXPRESSION_USE_CONTEXT]
- **Head angle(s):** [HEAD_ANGLES]
- **Deformation range and construction rules:** [FACIAL_DEFORMATION_RULES]
- **Shape and line language:** [SHAPE_AND_LINE_RULES]
- **Color roles (blush, glow, effect overlays):** [FACIAL_COLOR_ROLES]
- **Required negative constraints:** [PROHIBITED_DRIFT]

Pick expressions from gameplay and narrative needs (dialogue portraits, hit
reactions, victory, idle boredom), not from a generic emotion wheel. Treat
`[PROHIBITED_DRIFT]` as evidence-backed prohibited drift for this family only.

## Generation prompt

Produce an expression sheet for `[ASSET_FAMILY]` conditioned on the reviewed
turnaround `[REVIEWED_TURNAROUND]` and the approved Style DNA and reference
roles. Draw each expression in `[EXPRESSION_SET]` at `[HEAD_ANGLES]` with the
same skull, eye spacing, hair mass and accessory placement as the turnaround;
only the parts named in `[FACIAL_DEFORMATION_RULES]` may move. Each expression
must read at `[REAL_SCALE_CONTEXT]` (portrait size or in-world head size) and
stay compatible with `[PLATFORM_AND_PRODUCTION_CONSTRAINTS]` (sprite swaps,
blend shapes or bone-driven face rig).

### Expression construction

- **Brows / eyes / mouth key shapes:** [KEY_SHAPES]
- **Exaggeration limit:** [EXAGGERATION_LIMIT]
- **Symmetry and asymmetry per expression:** [EXPRESSION_ASYMMETRY_RULES]
- **Swappable parts (2D) or blend-shape targets (3D):** [PART_OR_TARGET_MAP]
- **Observed/credible drift correction:** [DRIFT_CORRECTION_MECHANISM]

```text
Canvas size: [CANVAS_WIDTH]×[CANVAS_HEIGHT]px
Grid: [COLS]×[ROWS], one expression per cell, same head scale and anchor point
Labels: expression name under each cell
```

Non-default examples: a 3×3 grid of neutral, happy, angry, sad, surprised,
hurt, determined, smug and exhausted, or a separate mouth-shape row for
lip-sync, are common production patterns only.

## Output and review

- **Format and naming:** [OUTPUT_FORMAT_AND_NAMING]
- **Identity check against the turnaround:** [IDENTITY_CHECK_RESULT]
- **Read at real-scale:** [REAL_SCALE_REVIEW_RESULT]
- **Acceptance owner and next test:** [REVIEW_OWNER_AND_NEXT_TEST]
