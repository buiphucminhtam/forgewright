# Game 2D VFX Flipbook & Effect Sheet Prompt Template

## Contract inputs

- **Approved Style DNA:** [APPROVED_STYLE_DNA]
- **Reference-role map:** [REFERENCE_ROLE_MAP]
- **Observed or credible drift:** [OBSERVED_OR_CREDIBLE_DRIFT]
- **Asset family:** [ASSET_FAMILY]
- **Real-scale context:** [REAL_SCALE_CONTEXT]
- **Platform and production constraints:** [PLATFORM_AND_PRODUCTION_CONSTRAINTS]
- **Game type:** [GAME_TYPE]
- **Art style:** [ART_STYLE]

## Style and technical bindings

- **Effect gameplay role:** [EFFECT_GAMEPLAY_ROLE]
- **Camera / projection:** [CAMERA_ANGLE]
- **Shape, silhouette, and edge language:** [SHAPE_SILHOUETTE_EDGE_RULES]
- **Value hierarchy and emissive core vs dissipation:** [VALUE_AND_COLOR_PROGRESSION]
- **Blend mode & background separation:** [BLEND_AND_CONTRAST_RULES]
- **Protected gameplay and UI regions:** [PROTECTED_REGIONS]
- **First-read scale:** [FIRST_READ_SCALE]
- **Required negative constraints:** [PROHIBITED_DRIFT]

The bindings above are family-specific. Do not import a fixed palette ratio,
particle count, flash duration, or universal hue meaning from this template.
Treat `[PROHIBITED_DRIFT]` as evidence-backed prohibited drift for this family
and review context only.

## Generation prompt

Generate a real-time 2D VFX flipbook or effect sheet for `[ASSET_FAMILY]` that
matches the approved Style DNA and reference roles. Preserve instant silhouette
and directional readability at `[REAL_SCALE_CONTEXT]` against both bright and
dark gameplay fields, and verify timing progression across frames without
obscuring active characters or hitboxes. Keep packing, transparency, and
sampling compatible with `[PLATFORM_AND_PRODUCTION_CONSTRAINTS]`.

### VFX temporal progression

- **Anticipation / telegraph frames:** [ANTICIPATION_FRAMES_SPEC]
- **Peak impact / core silhouette frames:** [PEAK_IMPACT_FRAMES_SPEC]
- **Erosion / dissipation & residue frames:** [DISSIPATION_FRAMES_SPEC]
- **Alpha bleed padding & clean exterior margin:** [BLEED_MARGIN_RULES]
- **Observed/credible drift correction:** [DRIFT_CORRECTION_MECHANISM]

### Flipbook sheet format

```text
Canvas size: [CANVAS_WIDTH]×[CANVAS_HEIGHT]px (power-of-two atlas preferred when required by engine)
Grid layout: [COLS]×[ROWS] ([FRAME_COUNT] frames, [FRAME_WIDTH]×[FRAME_HEIGHT]px per cell)
Pivot / origin per cell: [PIVOT_ORIGIN] (consistent across all frames, no auto-recentering drift)
Playback contract: [PLAYBACK_FPS_AND_LOOP_CONTRACT]
Alpha & blend treatment: [ALPHA_AND_BLEND_TREATMENT]
```

Non-default examples: 4×4 (16-frame) slash-arc burst, 8×8 (64-frame) smoke
erosion loop, or grayscale luminance mask meant for shader color-ramp tinting
are illustrative production patterns only. Use them only when the VFX spec and
engine contracts call for them.

## Output and review

- **Format and transparency:** [OUTPUT_FORMAT_AND_TRANSPARENCY]
- **Naming:** [NAMING_CONVENTION]
- **Deterministic QC gate:** Run `sprite-anim-qc.py` (border clip, pivot drift, alpha bleed, loop seam if looping, luminance flash telemetry)
- **Temporal review strip:** [TEMPORAL_STRIP_ARTIFACT]
- **Real-scale readability result (color + grayscale):** [REAL_SCALE_REVIEW_RESULT]
- **Acceptance owner and next test:** [REVIEW_OWNER_AND_NEXT_TEST]
