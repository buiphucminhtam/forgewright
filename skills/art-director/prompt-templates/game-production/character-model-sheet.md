# Character Model Sheet (Turnaround + Scale Lineup) Prompt Template

## Contract inputs

- **Approved Style DNA:** [APPROVED_STYLE_DNA]
- **Reference-role map:** [REFERENCE_ROLE_MAP]
- **Observed or credible drift:** [OBSERVED_OR_CREDIBLE_DRIFT]
- **Asset family:** [ASSET_FAMILY]
- **Real-scale context:** [REAL_SCALE_CONTEXT]
- **Platform and production constraints:** [PLATFORM_AND_PRODUCTION_CONSTRAINTS]
- **Representation:** [2D_OR_3D]
- **Approved resolve/callout sheet:** [APPROVED_CALLOUT_SHEET]

## Asset Card binding

- **Asset Card stage:** `character/model-sheet`
- **Evidence kinds:** `turnaround`, `scale-lineup`

This sheet becomes the identity anchor. Every later generation for this
character (sprites, expressions, poses, 3D sculpt or retopo references) is
conditioned on it as the SUBJECT reference role, and the production stage's
`identity-check` compares output against it. Do not start it before the
`resolve` gate passed: a turnaround of an unresolved design locks in the wrong
identity.

## Style and technical bindings

- **Views:** [TURNAROUND_VIEWS]
- **Shared baseline and height lines:** [BASELINE_AND_HEIGHT_LINES]
- **Projection:** [ORTHOGRAPHIC_OR_GAME_CAMERA]
- **Pose:** [NEUTRAL_POSE_RULE]
- **Shape, proportion, and silhouette rules:** [SHAPE_PROPORTION_SILHOUETTE_RULES]
- **Color roles and material zones:** [COLOR_ROLES_AND_MATERIAL_ZONES]
- **Lighting for the sheet:** [SHEET_LIGHTING_RULE]
- **Required negative constraints:** [PROHIBITED_DRIFT]

The bindings above are specific to this character family. Do not import a
fixed view count, head-height canon, or pose from this template. Treat
`[PROHIBITED_DRIFT]` as evidence-backed prohibited drift for this family and
review context only.

## Generation prompt

Produce a model sheet for `[ASSET_FAMILY]` that matches the approved Style DNA
and reference roles and the approved callout sheet `[APPROVED_CALLOUT_SHEET]`.
Draw every view in `[TURNAROUND_VIEWS]` of the same character, at the same
scale and in `[ORTHOGRAPHIC_OR_GAME_CAMERA]`, standing on the shared baseline
in `[NEUTRAL_POSE_RULE]`, with `[BASELINE_AND_HEIGHT_LINES]` drawn across all
views so landmark heights (eyes, shoulders, belt, knees, weapon tip) line up
from view to view. Light the sheet by `[SHEET_LIGHTING_RULE]` so material zones
read without cast-shadow noise hiding construction. The sheet must stay usable
as a `[2D_OR_3D]` production reference under
`[PLATFORM_AND_PRODUCTION_CONSTRAINTS]`.

### Consistency rules across views

- **Landmark heights that must match:** [LANDMARK_HEIGHTS]
- **Asymmetric details and which side they live on:** [SIDED_DETAILS]
- **Equipment placement per view:** [EQUIPMENT_PER_VIEW]
- **Hidden-view resolution (back, underside):** [HIDDEN_VIEW_RULES]
- **Observed/credible drift correction:** [DRIFT_CORRECTION_MECHANISM]

### Scale lineup

Place the character beside `[LINEUP_COMPARISON_SET]` (other cast members, a
door or tile unit from the environment metrics, and the player character) on
one baseline at real-scale. The lineup proves relative size and silhouette
distinctness before production; it is the `scale-lineup` evidence.

```text
Canvas size: [CANVAS_WIDTH]×[CANVAS_HEIGHT]px
View order and spacing: [VIEW_ORDER_AND_SPACING]
Height reference unit: [HEIGHT_UNIT] (tiles, metres or game units from the environment metrics)
Lineup members: [LINEUP_COMPARISON_SET]
Background: [SHEET_BACKGROUND]
```

Non-default examples: front, three-quarter, side and back views; flat, even
sheet lighting; a lineup that adds a door frame; or a separate weapon callout
strip are common production patterns only. Use them when the game camera and
rig plan call for them.

## Output and review

- **Format and naming:** [OUTPUT_FORMAT_AND_NAMING]
- **View-to-view landmark check:** [LANDMARK_ALIGNMENT_RESULT]
- **Silhouette read at real-scale (color + grayscale):** [REAL_SCALE_REVIEW_RESULT]
- **Lineup distinctness result:** [LINEUP_REVIEW_RESULT]
- **Acceptance owner and next test:** [REVIEW_OWNER_AND_NEXT_TEST]
