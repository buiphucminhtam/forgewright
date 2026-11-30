# Environment Modular Kit Spec Prompt Template (3D)

## Contract inputs

- **Approved Style DNA:** [APPROVED_STYLE_DNA]
- **Reference-role map:** [REFERENCE_ROLE_MAP]
- **Observed or credible drift:** [OBSERVED_OR_CREDIBLE_DRIFT]
- **Asset family:** [ASSET_FAMILY]
- **Real-scale context:** [REAL_SCALE_CONTEXT]
- **Platform and production constraints:** [PLATFORM_AND_PRODUCTION_CONSTRAINTS]
- **Approved paintover:** [APPROVED_PAINTOVER]
- **Environment metrics:** [ENVIRONMENT_METRICS]

## Asset Card binding

- **Asset Card stage:** `environment/kit-spec`
- **Evidence kinds:** `kit-spec`

The kit spec turns the approved paintover into a reusable set of pieces before
any piece is modelled. For 2D environments use the tileset template instead.

## Style and technical bindings

- **Grid unit and snapping:** [GRID_UNIT]
- **Piece dimensions as multiples of the grid:** [PIECE_DIMENSIONS]
- **Pivot placement rule:** [PIVOT_RULE]
- **Texel density target:** [TEXEL_DENSITY]
- **Trim sheets and tiling materials:** [TRIM_AND_TILING_MATERIALS]
- **Shape language and bevel/edge treatment:** [SHAPE_AND_EDGE_RULES]
- **LOD and collision policy:** [LOD_AND_COLLISION_POLICY]
- **Required negative constraints:** [PROHIBITED_DRIFT]

Derive the grid from `[ENVIRONMENT_METRICS]` (door width, corridor width,
storey height, cover height), not from a habit. Treat `[PROHIBITED_DRIFT]` as
evidence-backed prohibited drift for this family only.

## Generation prompt

Write a modular kit spec for `[ASSET_FAMILY]` that rebuilds the approved
paintover `[APPROVED_PAINTOVER]` from reusable pieces in the approved Style DNA
and reference roles. List every piece with its grid footprint, pivot, open
edges and which trim or tiling material it uses. Show a sheet of the pieces
side by side and one test assembly that recreates the paintover's key view at
`[REAL_SCALE_CONTEXT]`. Every piece must snap on `[GRID_UNIT]` without gaps or
z-fighting and fit `[PLATFORM_AND_PRODUCTION_CONSTRAINTS]`.

### Kit contents

- **Structural pieces (walls, floors, corners, openings):** [STRUCTURAL_PIECES]
- **Transition and edge pieces:** [TRANSITION_PIECES]
- **Hero / landmark pieces that are not modular:** [HERO_PIECES]
- **Dressing props reused from the prop track:** [DRESSING_PROPS]
- **Variation strategy (decals, vertex color, material swaps):** [VARIATION_STRATEGY]
- **Observed/credible drift correction:** [DRIFT_CORRECTION_MECHANISM]

```text
Piece list: [PIECE_LIST] (name, grid footprint, pivot, open edges, material)
Naming: [NAMING_CONVENTION]
Test assembly: [TEST_ASSEMBLY_VIEW]
```

Non-default examples: a 1 m or 4 m grid, pivots at the bottom-left corner,
one shared trim sheet per material family, or a 3-wall-height set are common
starting points only. Keep them when the metrics and engine contract support
them.

## Output and review

- **Piece sheet and test assembly:** [KIT_SHEET_ARTIFACT]
- **Snap and seam check:** [SNAP_SEAM_RESULT]
- **Texel density check:** [TEXEL_DENSITY_RESULT]
- **Repetition read at real-scale:** [REPETITION_REVIEW_RESULT]
- **Acceptance owner and next test:** [REVIEW_OWNER_AND_NEXT_TEST]
