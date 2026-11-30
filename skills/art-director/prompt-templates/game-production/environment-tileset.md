# Environment Tileset Spec Prompt Template (2D)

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

The tileset spec is the 2D form of the kit spec. Write it before painting
tiles. For 3D environments use the modular kit template instead.

## Style and technical bindings

- **Tile size and pixel scale:** [TILE_SIZE]
- **Projection:** [PROJECTION]
- **Autotile rule set:** [AUTOTILE_RULE_SET]
- **Terrain types and transitions between them:** [TERRAIN_TRANSITIONS]
- **Collision layer and one-way platforms:** [COLLISION_RULES]
- **Parallax layers:** [PARALLAX_LAYERS]
- **Edge and outline treatment:** [EDGE_AND_OUTLINE_RULES]
- **Required negative constraints:** [PROHIBITED_DRIFT]

Derive tile size from `[ENVIRONMENT_METRICS]` (character height in tiles, jump
height and gap width in tiles) so gameplay distances land on whole tiles.
Treat `[PROHIBITED_DRIFT]` as evidence-backed prohibited drift for this family
only.

## Generation prompt

Write a tileset spec for `[ASSET_FAMILY]` that rebuilds the approved paintover
`[APPROVED_PAINTOVER]` in the approved Style DNA and reference roles. List each
terrain, its full autotile set under `[AUTOTILE_RULE_SET]`, its transitions to
other terrains, decoration tiles and their placement rules. Paint a small test
map that uses every tile once and recreates the paintover's key view at
`[REAL_SCALE_CONTEXT]`. Tiles must repeat without visible seams or obvious
pattern grids and fit `[PLATFORM_AND_PRODUCTION_CONSTRAINTS]` (atlas size,
filtering, padding).

### Tileset contents

- **Ground and wall terrains:** [TERRAINS]
- **Transition tiles between terrains:** [TRANSITION_TILES]
- **Decoration and breakup tiles:** [DECORATION_TILES]
- **Animated tiles (water, lava, foliage):** [ANIMATED_TILES]
- **Variation per tile (alternates and weights):** [TILE_VARIANTS]
- **Observed/credible drift correction:** [DRIFT_CORRECTION_MECHANISM]

```text
Atlas size: [ATLAS_WIDTH]×[ATLAS_HEIGHT]px, padding [PADDING]px, extrusion [EXTRUSION]px
Tile layout: [TILE_LAYOUT] (index map attached)
Engine import: [ENGINE_TILESET_IMPORT]
Test map: [TEST_MAP]
```

Non-default examples: 16×16 or 32×32 pixel tiles, a 47-tile blob or 16-tile
wang set, or three parallax layers are common patterns only. Use them when the
camera, metrics and engine tooling call for them.

## Output and review

- **Tile atlas and index map:** [TILESET_ARTIFACT]
- **Seam and repeat test on the test map:** [SEAM_REPEAT_RESULT]
- **Collision overlay check:** [COLLISION_OVERLAY_RESULT]
- **Grayscale read of play space vs background:** [GRAYSCALE_REVIEW_RESULT]
- **Acceptance owner and next test:** [REVIEW_OWNER_AND_NEXT_TEST]
