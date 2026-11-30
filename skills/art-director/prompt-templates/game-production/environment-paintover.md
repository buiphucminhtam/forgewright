# Environment Paintover Prompt Template

## Contract inputs

- **Approved Style DNA:** [APPROVED_STYLE_DNA]
- **Reference-role map:** [REFERENCE_ROLE_MAP]
- **Observed or credible drift:** [OBSERVED_OR_CREDIBLE_DRIFT]
- **Asset family:** [ASSET_FAMILY]
- **Real-scale context:** [REAL_SCALE_CONTEXT]
- **Platform and production constraints:** [PLATFORM_AND_PRODUCTION_CONSTRAINTS]
- **Greybox capture (source image):** [GREYBOX_CAPTURE]
- **Environment metrics:** [ENVIRONMENT_METRICS]

## Asset Card binding

- **Asset Card stage:** `environment/paintover`
- **Evidence kinds:** `paintover`

Paint over the `greybox` stage's capture, taken from the real gameplay camera.
The greybox must already have passed its gate: painting a space that does not
play yet wastes the paintover.

## Style and technical bindings

- **Camera:** the greybox capture's gameplay camera, unchanged
- **Value grouping (foreground / play space / background):** [VALUE_GROUPING]
- **Landmarks and orientation cues:** [LANDMARK_RULES]
- **Light direction, key and fill:** [LIGHTING_RULES]
- **Mood and atmosphere:** [MOOD_AND_ATMOSPHERE]
- **Material families for later kit work:** [MATERIAL_FAMILIES]
- **Required negative constraints:** [PROHIBITED_DRIFT]

Treat `[PROHIBITED_DRIFT]` as evidence-backed prohibited drift for this
environment family and review context only.

## Generation prompt

Paint over `[GREYBOX_CAPTURE]` for `[ASSET_FAMILY]`, matching the approved
Style DNA and reference roles. Keep every playable surface, opening, cover
piece and route in the exact place and size the greybox shows; the paintover
may add mood, landmarks, light and material intent, never new walkable space or
blockers. Honour `[ENVIRONMENT_METRICS]` (character height, jump reach,
corridor width, cover height) so the art still fits the gameplay at
`[REAL_SCALE_CONTEXT]`. Group values so the play space reads first and the
critical path is lit or framed, within `[PLATFORM_AND_PRODUCTION_CONSTRAINTS]`.

### Paintover checks

- **Critical path and interactables stay readable:** [READABILITY_RULES]
- **Landmark visible from the entry point:** [ENTRY_LANDMARK]
- **Silhouette of the play space vs background:** [PLAY_SPACE_SEPARATION]
- **What must later become kit pieces:** [KIT_CANDIDATES]
- **Observed/credible drift correction:** [DRIFT_CORRECTION_MECHANISM]

Non-default examples: three value groups, a warm critical path against a cool
background, or a lit landmark at the far end of the route are common patterns
only. Use them when the color script and level intent support them.

## Output and review

- **Side-by-side with the greybox capture:** [OVERLAY_COMPARISON]
- **Grayscale read of the paintover:** [GRAYSCALE_REVIEW_RESULT]
- **Metrics unchanged (overlay check):** [METRICS_OVERLAY_RESULT]
- **Acceptance owner and next test:** [REVIEW_OWNER_AND_NEXT_TEST]
