# Providerless & Local-First Animation Tool Bridges

Forgewright never requires paid cloud animation APIs or proprietary host plugins. Detect which local tools or MCP servers exist in the current environment and use them as **optional production accelerators**, keeping deterministic verification (`sprite-anim-qc.py`, `game_asset_import.py`, `vision-review.sh`) as the canonical gate.

---

## 1. AutoSprite MCP (When Connected in Host)

AutoSprite is a **providerless** sprite animation workflow MCP server. Before generating new frames, always inspect existing approved assets and local recipes:

1. **Reuse & Ground First:** Call `list_reusable_sprite_assets`, `list_art_style_presets`, and `list_local_asset_recipes` to avoid regenerating solved assets.
2. **Lock Character Identity & Motion Plan:**
   - `create_sprite_project` → `create_character_spec` → `create_character_identity_pack` + `attach_identity_reference` → `review_character_identity_pack`.
   - `list_motion_templates` → `create_motion_plan` (binding `expected_frames`, `frame_durations_ms`, `anchors`, `contacts`, `phases`, `events`, `loop`) → `review_motion_plan`.
3. **Compile Brief & Submit Candidate Artifacts:**
   - `create_generation_brief` / `compile_providerless_generation_plan` → generate frames into the returned staging directory using the host's image/video capabilities → `submit_animation_artifact` → `process_submitted_artifact`.
4. **Quality Compiler & Visual Verification:**
   - Run `evaluate_animation_artifact` → inspect `get_animation_quality_report` and `get_animation_quality_evidence`.
   - When defects appear, inspect `get_animation_repair_plan` and patch targeted frames with `replace_animation_frames` (never regenerate an entire passing clip blindly!).
   - Replay dynamically via `replay_animation_in_pixi`, open `open_review_site` for explicit human sign-off (`record_review_decision`), and run `export_sprite_asset` / `integrate_sprite_asset` **only after human approval**.
5. **Forgewright Gate Handshake:** After export into the target engine directory (Phaser 4, PixiJS v8, Godot 4, Unity), still run `python3 scripts/art-direction/sprite-anim-qc.py` and `game_asset_import.py` so the project's own CI verifies exact bytes, pivot anchor, and loop continuity.

---

## 2. Aseprite CLI (Headless 2D Atlas & Frame Tag Export)

When `aseprite` is installed locally, automate deterministic spritesheet exports from `.aseprite` source files instead of manual UI exports:

```bash
# Export trimmed atlas with 1px extruded bleed padding + JSON array metadata + frame tags
aseprite -b assets/source/hero.aseprite \
  --sheet assets/sprites/hero.png \
  --data assets/sprites/hero.json \
  --format json-array \
  --sheet-pack \
  --trim \
  --border-padding 2 \
  --shape-padding 2 \
  --extrude \
  --list-tags \
  --list-slices
```
- **Slice markers (`--list-slices`):** Author consistent `pivot` and hurtbox/hitbox reference boxes directly inside `.aseprite` files so code reads exact authored coordinates instead of hardcoding magic pixel offsets.
- **Post-export QC:** Immediately pipe the exported PNG + JSON into `python3 scripts/art-direction/sprite-anim-qc.py` and `game_asset_import.py`.

---

## 3. Blender Headless CLI (3D Rig Bake, glTF 2.0 & 3D-to-2D Flipbook Baking)

When `blender` is installed locally, drive repeatable asset export and pre-rendered 2D/isometric sprite or VFX flipbook bakes via headless Python (`blender -b scene.blend --python bake.py`):

- **3D glTF 2.0 Export Guardrails:**
  - Apply transforms (`Scale = 1.0`), verify **+Y Up** export option for Unity/Godot/Three.js/Roblox (or **Z-up** / FBX cm-scale for Unreal), bake NLA animation strips with exact contract clip names (`idle`, `run`, `attack_light`), and limit skinning influences to `<= 4` bones per vertex.
  - Validate exported `.glb` header, clip names, and up-axis with `scripts/art-direction/game_asset_import.py`.
- **3D-to-2D Pre-Rendered Sprite / VFX Flipbook Baking:**
  - Lock an orthographic camera rig on a turntable (4/8 directions), disable motion jitter, render transparent RGBA PNG frames (`Cycles` or `EEVEE`), pack frames into a uniform power-of-two grid contact sheet, and validate pivot/bleed/loop continuity with `sprite-anim-qc.py`.

---

## 4. Spine & Rive CLI Automation

- **Spine CLI (`spine -i project.spine -o export/ -e export.json`):** Version export settings JSON in git (`padding: 2`, `bleed: true`, `pot: true`, `stripWhitespaceX/Y: true`) so re-exports never drift atlas packing or alpha premultiplication.
- **Rive (`.riv`):** Commit exported `.riv` binaries alongside a typed input-contract manifest enumerating every State Machine name, input name/type, and expected trigger behavior so engine tests verify bindings deterministically.
