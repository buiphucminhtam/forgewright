---
id: game-art-production-pipeline
title: Game Art Production Pipeline
summary: Per-asset stage gates for characters, environments, props and VFX, from brief to locked in-engine asset, with tiered evidence and an Asset Card state file.
status: active
version: 1.2.0
owners: [core]
triggers: [make a character, make an environment, make a prop, make a spell or VFX, làm nhân vật, làm môi trường, làm hiệu ứng, art production]
used_by: [art-director, concept-artist, technical-artist, animation-engineer, game-asset-vfx, level-designer, vision-review, game-designer]
related: [game-studio-pipeline, game-evaluation-rubric, game-test-protocol, visual-grounding]
supersedes: []
superseded_by: null
---

# Game Art Production Pipeline

[Game Studio Control Plane](game-studio-pipeline.md) runs the game through
seven phases. This protocol runs **one asset** (a character, an environment, a
prop or a VFX effect) through its own production stages. Skills supply the
craft; this protocol fixes the order, the owner of each stage, and the evidence
that has to exist before the next stage starts.

Machine sources of truth:

| File | Role |
|---|---|
| `skills/art-director/contracts/game-art-production-tracks.v1.json` | Stage order, owners, evidence kinds per tier |
| `schemas/game-asset-card.schema.json` | Asset Card (`game-asset-card/v1`) |
| `scripts/art-direction/asset-card.py` | Only writer of Asset Cards: `init`, `advance`, `promote`, `status`, `verify` |

If this prose and the tracks file disagree, the tracks file wins and the prose
is a bug (`tests/unit_tests/test_asset_card.py` checks that every stage id is
documented here).

## When It Activates

- The request asks for a character, creature, environment, level art, prop or
  spell/weapon/impact effect, at any size above a throwaway sketch.
- A game build reaches a phase that produces art (Concept onward in the studio
  pipeline). Each asset family gets cards; one card per asset that will be
  reviewed or shipped on its own.
- UI and HUD stay on the `ui-designer` + `unslop` path; they do not get cards.

Prerequisites from the existing creative chain still apply: grounded visual
basis (`visual-grounding.md`), Concept Packet, and an approved Style DNA
contract (`game-art-contract/v2`). Cards above `prototype` bind that contract's
hash, so a contract change makes the card's lock stale.

## Quality Tiers

Pick the lowest tier that matches the request. Ceremony scales with the tier;
evidence never becomes optional inside a tier.

| Tier | Use for | What it skips |
|---|---|---|
| `prototype` | Greybox, game jam, "is this fun" builds | Every stage whose `min_tier` is above prototype. Card is `placeholder: true`; the asset must be tagged as a placeholder in the build. |
| `slice` | Vertical slice; the one character/area that proves target fidelity | Production-only evidence (expression sheet, 3D budget receipt, polish strip, post/grade, perf budget for VFX) |
| `production` | Content that ships | Nothing |

`promote` raises a tier and rewinds the card to the first stage whose gate does
not already hold the higher tier's evidence. A lower-tier `PASS` that already
holds every required kind carries over; `N/A` and `CONCERNS` must be re-gated.
Tiers never go down; start a new card instead.

## Gate Rules

`asset-card.py advance` enforces these; agents must not hand-edit cards.

1. Only the current stage can be gated. Stages run in track order.
2. `PASS` and `CONCERNS` need every evidence kind required for the card's tier
   and representation. Evidence files must sit under `--root` and are hashed.
3. `CONCERNS` needs at least one `risk|owner|accepted_by` entry. The accepting
   person is a user decision, never the implementer approving themselves.
4. `N/A` is allowed only on stages flagged `na_allowed` and needs a rationale
   (for example a frame-by-frame sprite has no rig).
5. `FAIL` is recorded and the stage stays current. Fix and re-gate.
6. The `lock` stage above prototype needs `inventory` evidence: a
   `game-art-inventory/v1` file where this asset's latest version was registered
   against the same contract hash (`asset-lifecycle.py register`). Every gate
   records the card's contract hash; a lock holds only for the tier and
   contract it was recorded against, so any promotion reopens `lock` and the
   registered version must postdate the current tier's work. A card without a
   contract cannot bind inventory, and an inventory that lists the asset twice
   is rejected.
7. `verify` exits 1 when any evidence file changed, vanished or points outside
   `--root`, the stored stage disagrees with the gates, a locked card's
   inventory no longer matches its contract, or (with `--contract`) the
   approved contract changed. Every write validates the card against its schema
   first, so a rejected command leaves the card as it was.

A gate proves the process ran and the files exist. It does not prove the art
is good. Aesthetic judgment comes from the reviewing skill (`art-director`,
`vision-review`) looking at the evidence at real scale.

```bash
python3 scripts/art-direction/asset-card.py init --card art/cards/knight.json \
  --asset-id character/knight --track character --representation 2d \
  --tier slice --contract .forgewright/art-direction/game-art-contract.json
python3 scripts/art-direction/asset-card.py status --card art/cards/knight.json
python3 scripts/art-direction/asset-card.py advance --card art/cards/knight.json \
  --stage brief --verdict PASS --reviewer art-director \
  --evidence brief=art/knight/brief.md
python3 scripts/art-direction/asset-card.py verify --card art/cards/knight.json \
  --contract .forgewright/art-direction/game-art-contract.json
```

## Character Track

| Stage | Owner | Craft requirement | Evidence kinds |
|---|---|---|---|
| `brief` | game-designer + art-director | Gameplay role, camera distance, on-screen pixel height, move list draft, faction/family | `brief` |
| `silhouette` | concept-artist | At least 3 structurally different silhouettes, judged filled black at the real gameplay size; read must survive grayscale | `thumbnails`, `scale-read` |
| `resolve` | concept-artist | Costume/anatomy callouts, color variants inside the palette roles, what is locked vs free | `callouts` |
| `model-sheet` | art-director | Turnaround (front, 3/4, side, back) on one baseline; scale lineup against other characters; expression sheet at production tier. This sheet is the identity anchor every later generation is conditioned on and checked against | `turnaround`, `scale-lineup`, `expression-sheet` |
| `production-asset` | technical-artist | 2D: key poses or layered parts. 3D: blockout → sculpt → retopology → UV → bake → texture → LODs. Compare identity against the model sheet before anything else | `source-asset`, `identity-check`, `import-receipt`, `budget-receipt` (3D, production) |
| `rig` | animation-engineer | 2D bones/Spine or 3D skeleton; range-of-motion pose set without broken deformation | `rom-poses` (N/A for frame-by-frame) |
| `animation-set` | animation-engineer | Move list from `game-motion-vfx-contract/v1`; each clip goes blocking (stepped keys, poses and timing only) → spline → polish; anticipation, contact and settle are readable | `move-list`, `blocking-strip`, `anim-qc` (`sprite-anim-qc.py` or import receipt), `polish-strip` |
| `hookup` | game-asset-vfx + game-audio-engineer | VFX/SFX bound to motion-contract markers; markers stay cosmetic and never grant gameplay outcomes | `marker-map` |
| `in-engine-review` | vision-review | The character in the real scene at the gameplay camera, in grayscale, lined up with the rest of the cast, and on target hardware at production | `gameplay-camera-capture`, `grayscale-capture`, `lineup-capture`, `perf-receipt` |
| `lock` | art-director | Register the version against the contract hash | `inventory` |

Character failure modes the stages exist to stop: identity drift between
generated poses (fixed by the model sheet anchor), hero-frame bias (fixed by
the gameplay-camera capture), a cast that only works one at a time (fixed by
the lineup), and animating before the design is settled (rig and animation come
after the model sheet).

## Environment Track

| Stage | Owner | Craft requirement | Evidence kinds |
|---|---|---|---|
| `brief-metrics` | level-designer + art-director | Gameplay metrics before art: character size, jump height/distance, corridor width, cover height, camera framing, tile or grid unit | `brief`, `metrics` |
| `greybox` | level-designer | Playable blockout with untextured primitives; it must play well before anyone paints it | `greybox-capture`, `playtest-note` |
| `paintover` | concept-artist | Paint over a greybox screenshot from the gameplay camera to set mood, landmarks, light and value grouping | `paintover` |
| `kit-spec` | art-director + technical-artist | Modular grid, unit size, pivot rules, trim sheets, texel density; 2D: tileset size, autotile rule set (for example 47-tile blob), collision layer, parallax layers | `kit-spec` |
| `kit-production` | technical-artist | Build landmarks and hero pieces first, then the repeating kit; every piece snaps to the spec | `kit-assets`, `import-receipt` |
| `set-dressing` | level-designer + art-director | Landmarks for orientation, leading lines toward goals, three depth layers, density rhythm (busy vs rest), break visible repetition | `composition-capture` |
| `lighting` | technical-artist | Lighting and atmosphere per area following the color script; gameplay elements keep their value separation from the background | `lighting-capture` |
| `post-ambient` | technical-artist + game-asset-vfx | Grade, fog, ambient particles; none of it may hide telegraphs | `post-capture` |
| `optimize-readability` | performance-engineer + vision-review | Draw calls, texture memory, LODs, occlusion; grayscale check that interactive objects, hazards and paths read against the set | `gameplay-camera-capture`, `grayscale-capture`, `perf-receipt` |
| `lock` | art-director | Register against the contract hash | `inventory` |

Environment failure modes: painting before the space plays, a kit that does not
snap, and lighting or post that buries interactive elements. Greybox first,
paintover second, kit third is the order that prevents them.

## Prop Track

| Stage | Owner | Craft requirement | Evidence kinds |
|---|---|---|---|
| `brief` | game-designer + art-director | What the player does with it, interaction points, scale against the character | `brief` |
| `callout` | concept-artist | Function sequence, construction logic, orthographic views where 3D | `callouts` |
| `production-asset` | technical-artist | Built to the kit's texel density and pivot rules | `source-asset`, `import-receipt`, `budget-receipt` (3D, production) |
| `material-wear` | technical-artist | Material and wear tell the prop's history in the same material vocabulary as the set | `material-capture` |
| `in-engine-review` | vision-review | In scene, at gameplay camera, in grayscale | `gameplay-camera-capture`, `grayscale-capture` |
| `lock` | art-director | Register against the contract hash | `inventory` |

## VFX Track

| Stage | Owner | Craft requirement | Evidence kinds |
|---|---|---|---|
| `brief` | game-designer + game-asset-vfx | Effect bound to an action in `game-motion-vfx-contract/v1`: committed event, timing frames, what the player must learn | `motion-contract` |
| `concept-sheet` | concept-artist + game-asset-vfx | Keyframe sheet of the beats below; silhouette distinct from every other effect in the family | `keyframe-sheet` |
| `recipe` | game-asset-vfx + technical-artist | Chosen technique per layer, engine port plan, budget share | `recipe-card` |
| `build` | game-asset-vfx | Shader/particle/flipbook build; `validate-shaders.py` and `sprite-anim-qc.py` clean | `source-asset`, `shader-qc` |
| `temporal-review` | vision-review | Ordered strip across all beats, grayscale at peak overlap, reduced-motion and no-flash variant | `temporal-strip`, `grayscale-capture`, `reduced-motion-capture` |
| `perf` | performance-engineer | Draw calls, overdraw and bloom cost inside the budget under real overlap | `perf-receipt` |
| `lock` | art-director | Register against the contract hash | `inventory` |

### Hero spell and weapon choreography

For spells, weapon swings and impacts the craft rules in
`skills/game-asset-vfx/references/vfx-craft-and-antislop.md` apply, plus the
choreography and budget pattern in its section "Hero Spell & Weapon
Choreography": five beats (buildup, telegraph, a short hold, the hit, cooling
aftermath), no two effects in a family sharing a silhouette, depth-softened
particles, and HDR bloom only on the hottest cores. Numbers there are a
starting profile; the project's own budgets in the art contract and the
measured device baseline replace them.

### Shader technique library

`skills/game-asset-vfx/references/glsl-studies-recipe-map.md` maps effect needs
to studies in the MIT-licensed `gokayfem/glsl-studies` repository, pinned to a
commit. Use those studies as look references and technique sources: extract the
technique into a mesh/particle shader for the target engine, keep the license
notice, and never ship a full-screen raymarching study as a game effect.

## Stage Prompt Templates

Draft each stage sheet from its template in
`skills/art-director/prompt-templates/game-production/`. Every template binds
the approved Style DNA and reference roles and names the Asset Card stage and
evidence kinds it produces.

| Stage | Template | Evidence kinds |
|---|---|---|
| `character/model-sheet` | `character-model-sheet.md` | `turnaround`, `scale-lineup` |
| `character/model-sheet` (production) | `character-expression-sheet.md` | `expression-sheet` |
| `environment/paintover` | `environment-paintover.md` | `paintover` |
| `environment/kit-spec` (3D) | `environment-modular-kit.md` | `kit-spec` |
| `environment/kit-spec` (2D) | `environment-tileset.md` | `kit-spec` |

The `metrics` evidence for `environment/brief-metrics` is level-designer's
`blockout-specs/metrics.md` with its art-facing values (character height,
opening widths, storey and cover height, jump reach, gameplay camera, grid
unit). Once a character's model sheet passes, it is the `SUBJECT` reference for
every later prompt for that character, and `identity-check` is a side-by-side
against it at the same view and scale.

## Studio Pipeline Integration

| Studio phase | Art pipeline work |
|---|---|
| Concept | Card `brief` stages for the hero character and first area; silhouette and paintover exploration feed the Concept Packet |
| Systems Design | Environment `brief-metrics` comes from level design; VFX `brief` comes from the action cards |
| Technical Setup | Kit spec, import pipeline, `asset-card.py` card directory chosen and recorded in studio state |
| Pre-Production | `prototype` cards for every placeholder; one character and one area promoted to `slice` and walked to `lock` as the vertical slice |
| Production | `production` cards; a story touching art cites its card and the stage it closes |
| Polish | `verify` across all cards; stale evidence or contract drift is a Polish blocker |
| Release | Every shipped asset has a locked card at `production`, or a recorded user decision to ship it at a lower tier |

Record the card directory in the resolved studio state file. Gate records in
`game-studio.md` cite card status (`asset-card.py status`) instead of copying
card contents.

## Evidence Kinds

Evidence is a file the reviewer can open. Captures are PNG/JPG/strip images
from the real build or render; receipts are JSON output of a repository
checker; notes are short Markdown. Name files so a reviewer can find them; the
card stores path and hash.

| Kind | What it is |
|---|---|
| `brief`, `metrics`, `move-list`, `kit-spec`, `recipe-card`, `playtest-note`, `marker-map` | Short written specs or notes |
| `thumbnails`, `callouts`, `turnaround`, `expression-sheet`, `paintover`, `keyframe-sheet` | Concept images |
| `scale-read` | Solid black silhouette scaled to gameplay pixel height via `scripts/art-direction/read-check.py --silhouette --target-height` |
| `scale-lineup` | Scale comparison image against other cast members on one baseline |
| `identity-check` | Side-by-side `reference \| candidate \| overlay/diff` pre-filter PNG from `scripts/art-direction/identity-drift.py` (visual review of the side-by-side image still governs) |
| `source-asset`, `kit-assets` | The asset or kit source file (or an archive/manifest of it) |
| `import-receipt`, `anim-qc`, `shader-qc`, `budget-receipt`, `perf-receipt` | Output of `game_asset_import.py`, `sprite-anim-qc.py`, `validate-shaders.py`, or a profiler capture |
| `rom-poses`, `blocking-strip`, `polish-strip`, `temporal-strip` | Ordered pose or frame strips |
| `gameplay-camera-capture`, `lineup-capture` | Still captures (`gameplay-camera.png`, `lineup.png`) from `scripts/art-direction/capture-motion-strip.mjs --mode still --shots gameplay,lineup` (or an engine render) |
| `grayscale-capture` | ITU-R BT.709 luminance grayscale capture from `scripts/art-direction/read-check.py --grayscale-out` (also callable via `capture-motion-strip.mjs --mode still --read-check`) |
| `greybox-capture`, `composition-capture`, `lighting-capture`, `post-capture`, `material-capture`, `reduced-motion-capture` | Captures from the running game or engine render |
| `motion-contract` | A `game-motion-vfx-contract/v1` document |
| `inventory` | A `game-art-inventory/v1` document holding this asset |

## Host-Native Image Generation & Post-Processing

Forgewright remains provider-neutral, but **when the active host runtime exposes
a native image-generation or image-editing capability** (for example, an
`image-generator` subagent or built-in image-generation tool such as
`gemini-nano-banana-3`), use it directly instead of substituting throwaway
Canvas/SVG drawings or exporting manual text prompt sheets for the user to paste
into external web tools. Emit text-only prompt kits only when no host image
generator is available or the user explicitly asks for external manual
generation.

Under `$0` studio spend lock, route raster generation in strict priority order:
1. Antigravity built-in `image-generator` (`gemini-nano-banana-3`, `$0` incremental spend);
2. Consumer Gemini app (`$0` subscription);
3. ChatGPT Web via `browser` subagent as `503`/capacity fallback.
Direct paid Gemini API calls remain gated behind `OWNER_GATE`.

### Raster Generation vs Procedural Code

| Asset / visual need | Default execution path | Rules |
|---|---|---|
| Key art, splash/gacha illustrations, character portraits, concept thumbnails, model sheets, environment paintovers, layer-decomposed store screenshot cards | **Host-native image generator (`gemini-nano-banana-3`)** (reference-anchored + `#RRGGBB` Hex-code Style DNA lock) | Required above `prototype` tier whenever a host image generator is exposed; never fake illustrated hero art or store key art with flat SVG/Canvas shapes. Use layer decomposition (background / foreground graphics / typography) for Store Marketing Screenshot Cards. |
| 2D sprites, props, icons, badges, crests, crafted material HUD frames/panels (woodcraft, watercolor, metal, parchment, ceramic), seamless 2K/4K PBR/Toy-Voxel textures, painterly backgrounds/skyboxes, store banners | **Host-native image generator -> `postprocess-gen-asset.py`** | Request **Native-Alpha PNG** output from `gemini-nano-banana-3` for isolated sprites/icons/HUD frames (`--bg none`), or a high-contrast solid backdrop (`#FFFFFF` or `#00FF00` for hollow frames) when keying is needed; always run `postprocess-gen-asset.py` before engine import. Use masked object editing for local revisions up to 8K without regenerating the whole scene. |
| Hitboxes, dynamic particles, slash trails/ribbons, real-time bloom/glow, procedural shaders, responsive layout containers, tile/grid math, parametric 3D mechanics | **Engine code / shaders** | Keep runtime simulation, responsive layout, and interactive states deterministic in code. |

### Reference-Anchored Generation (Anti-Drift)

- Once a `style-frame` passes, pass it as the `STYLE` reference image (alongside explicit `#RRGGBB` Style DNA Hex codes) into every
  subsequent image-generation/edit call in the same family rather than
  generating blind from text alone.
- Once a character `model-sheet` passes, pass it as the `SUBJECT` reference
  image for every portrait, pose, or variant of that character, and verify the
  result with `scripts/art-direction/identity-drift.py`.
- For multi-agent or swarm builds, run an explicit art-generation and
  post-process pass (invoking the host's native image generator) so coding
  workers bind real post-processed assets instead of authoring temporary
  Canvas/SVG stand-ins.

### Master Concept -> Multi-Layer Decomposition (Zero-Drift Asset Extraction)

- **Default production sequence for `gemini-nano-banana-3`:** ALWAYS lock a
  cohesive full-screen **Master Concept** (9:16 gameplay / home / store card)
  first, then feed that approved Master Concept back into `gemini-nano-banana-3`
  image-to-image / layer-decomposition passes to isolate production-ready
  layers with **100% identical lighting, material finish, specular highlights,
  and palette** (zero style drift):
  1. **Backdrop / Environment Layer:** Clean sky/studio/world plate with HUD,
     board, and characters cleanly removed.
  2. **Empty Playfield / Board / Pedestal Layer:** Clean interactive stage
     plate extracted verbatim from the concept.
  3. **Isolated UI Kit Layer:** Buttons, HUD pills, boosters, frames, and icons
     extracted on native alpha or pure `#FFFFFF` studio background.
  4. **Isolated Character / Prop / Block Layers:** Alpha-ready cutouts matching
     the exact concept shading, ready for `postprocess-gen-asset.py`.

### Game-Ready Post-Processing Bridge

Raw generator images may arrive with native alpha (zero-alpha black fringes,
loose margins) or opaque/chroma backgrounds, and store banners may contain stray
alpha channels. Process and check every generated raster with
`scripts/art-direction/postprocess-gen-asset.py` before wiring it into the
engine or advancing its Asset Card:

```bash
# Native-Alpha PNG sprite / icon from gemini-nano-banana-3 (skips background removal;
# enforces RGB edge-bleed to prevent bilinear halos, tight trim, safe padding, and pivot framing)
python3 scripts/art-direction/postprocess-gen-asset.py process art/raw/knight-alpha.png \
  -o assets/sprites/knight.png --preset sprite --bg none --size 512x512 --pivot bottom-center \
  --bleed-px 4 --json-out art/knight/postprocess-receipt.json

# Solid-backdrop sprite / icon (exterior flood-fill preserves interior highlights;
# adds RGB edge-bleed, tight trim, safe padding, and pivot framing)
python3 scripts/art-direction/postprocess-gen-asset.py process art/raw/knight.png \
  -o assets/sprites/knight.png --preset sprite --size 512x512 --pivot bottom-center \
  --bleed-px 4 --json-out art/knight/postprocess-receipt.json

# Hollow UI frame keyed on solid chroma backdrop
python3 scripts/art-direction/postprocess-gen-asset.py process art/raw/hud-frame.png \
  -o assets/ui/hud-frame.png --preset ui-frame --bg chroma --bg-color "#00FF00" --bleed-px 4

# Opaque store banner / background (strict 24-bit RGB 0-alpha, aspect-preserving cover crop)
python3 scripts/art-direction/postprocess-gen-asset.py process art/raw/feature.png \
  -o store/feature-1024x500.png --preset banner --size 1024x500 --fit cover --flatten-bg "#12100E"

# Read-only hygiene audit before engine import & P3 visual gates
python3 scripts/art-direction/postprocess-gen-asset.py check assets/sprites/knight.png --preset sprite --size 512x512
```

Chain post-processing directly into the in-context review harness below
(`read-check.py` for silhouette/grayscale/squint, `identity-drift.py` for
character consistency, `sprite-anim-qc.py` for sheets/flipbooks, and
`asset-card.py advance` for locked provenance).

## In-Context Review Harness

Five in-context review evidence kinds have repository tools so gates check
reproducible artifacts instead of ad-hoc screenshots:

| Evidence kind | Tool & flags | Artifact |
|---|---|---|
| `scale-read` | `scripts/art-direction/read-check.py <image.png> --silhouette --target-height <px> --silhouette-out <path>` | Tight-cropped black silhouette on white canvas at exact gameplay pixel height |
| `grayscale-capture` | `scripts/art-direction/read-check.py <capture.png> --grayscale-out <path> [--squint-out <path>] [--regions <json>]` (also callable via `capture-motion-strip.mjs --mode still --read-check`) | ITU-R BT.709 luminance grayscale PNG, optional squint pass, value histogram, and region contrast JSON |
| `identity-check` | `scripts/art-direction/identity-drift.py --reference <model-sheet.png> --candidate <render.png> --out <path>` | 3-panel side-by-side PNG (`reference \| candidate \| overlay/diff`) plus deterministic drift metrics JSON |
| `gameplay-camera-capture` | `scripts/art-direction/capture-motion-strip.mjs --url <local-url> --out-dir <dir> --mode still --shots gameplay,lineup` | `gameplay-camera.png` captured after `window.__forgewrightCapture.setShot("gameplay")` (or explicit `--shot-fallback query\|hash`) |
| `lineup-capture` | `scripts/art-direction/capture-motion-strip.mjs --url <local-url> --out-dir <dir> --mode still --shots gameplay,lineup` | `lineup.png` captured after `window.__forgewrightCapture.setShot("lineup")` (or explicit `--shot-fallback query\|hash`) |

Review authority and threshold boundaries:

- `scripts/art-direction/identity-drift.py` is a deterministic pre-filter for
  gross drift (wrong proportions, recolor, missing major shapes, or value
  inversion). It does not replace `art-director` or `vision-review` visual
  judgment of the side-by-side image, which still governs the gate.
- CLI thresholds in `read-check.py` and `identity-drift.py` (`--min-contrast`,
  `--min-iou`, `--max-aspect-drift`, `--max-profile-drift`,
  `--max-palette-delta-e`, `--min-value-corr`) are documented starting values,
  not universal aesthetic rules. Override them to match the approved Style DNA
  and gameplay camera.
- In `--mode still`, `capture-motion-strip.mjs` refuses to capture unswitched
  frames: if `window.__forgewrightCapture.setShot` is absent and no explicit
  `--shot-fallback query|hash` is passed, it exits `2` (`UNVERIFIED`).

Record the generated artifacts on the Asset Card with `asset-card.py advance`:

```bash
# character/silhouette: scale-read from read-check.py
python3 scripts/art-direction/read-check.py art/knight/silhouette-pick.png \
  --silhouette --target-height 64 --silhouette-out art/knight/scale-read.png
python3 scripts/art-direction/asset-card.py advance --card art/cards/knight.json \
  --stage silhouette --verdict PASS --reviewer concept-artist \
  --evidence thumbnails=art/knight/thumbnails.png \
  --evidence scale-read=art/knight/scale-read.png

# character/production-asset: identity-check from identity-drift.py
python3 scripts/art-direction/identity-drift.py \
  --reference art/knight/model-sheet-front.png \
  --candidate art/knight/render-front.png \
  --out art/knight/identity-check.png
python3 scripts/art-direction/asset-card.py advance --card art/cards/knight.json \
  --stage production-asset --verdict PASS --reviewer art-director \
  --evidence source-asset=art/knight/knight.png \
  --evidence identity-check=art/knight/identity-check.png \
  --evidence import-receipt=art/knight/import-receipt.json

# character/in-engine-review: gameplay-camera-capture, grayscale-capture, lineup-capture
node scripts/art-direction/capture-motion-strip.mjs \
  --url http://127.0.0.1:4173 --out-dir art/knight/review \
  --mode still --shots gameplay,lineup --read-check
python3 scripts/art-direction/asset-card.py advance --card art/cards/knight.json \
  --stage in-engine-review --verdict PASS --reviewer vision-review \
  --evidence gameplay-camera-capture=art/knight/review/gameplay-camera.png \
  --evidence grayscale-capture=art/knight/review/gameplay-camera-grayscale.png \
  --evidence lineup-capture=art/knight/review/lineup.png
```
