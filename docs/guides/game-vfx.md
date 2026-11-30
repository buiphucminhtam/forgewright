---
title: Game VFX & Animation skill selection
status: active
owner: Game skill maintainers
scope: Real-time game VFX, game animation, engine-companion routing, and deterministic QC evidence
last_reviewed: 2026-11-29
canonical: false
---

# Game VFX & Animation skill selection

Audience: users building or upgrading real-time game feedback, VFX, and character/combat animation. Canonical workflows:

- **Real-time VFX, shaders, particles, flipbooks & juice:** `skills/game-asset-vfx/SKILL.md` (v5.0) + `LITE.md` + craft/shader/engine references (`web-rendering.md` for Three.js/Phaser 4/PixiJS/Canvas, `unity.md`, `godot.md`, `unreal.md`, `roblox.md`).
- **2D/3D/procedural game animation & combat frame data:** `skills/animation-engineer/SKILL.md` (v2.0) + `LITE.md` + 5 specialized references (`animation-craft-and-antislop.md`, `2d-sprite-and-skeletal.md`, `3d-skeletal-ik-and-retargeting.md`, `procedural-and-combat-feel.md`, `providerless-tool-bridges.md`).
- **Shared event & frame-data sync contract:** `schemas/game-motion-vfx-contract.schema.json`.
- **Deterministic QC & temporal visual gates:** `scripts/art-direction/sprite-anim-qc.py`, `scripts/art-direction/validate-shaders.py`, `scripts/art-direction/capture-motion-strip.mjs`, and `scripts/art-direction/vision-review.sh --type animation|vfx`.

## When it is called / Khi nào skill được gọi

| Request family | English example | Ví dụ tiếng Việt |
|---|---|---|
| Particles | Add game particles for tile clear | Thêm hạt particle khi xóa ô trong trò chơi |
| Game feel | Improve drag/drop game feel | Làm cảm giác thao tác trong game rõ hơn |
| Combo | Add combo effects to the puzzle game | Thêm hiệu ứng combo cho game puzzle |
| Win | Design a level-win celebration | Làm hiệu ứng ăn mừng thắng màn |
| Environment | Animate the game environment | Thêm hoạt ảnh môi trường trong game |
| Optimization | Optimize game VFX on a phone | Tối ưu VFX cho game trên điện thoại |

Native plugin hosts use the skill description and semantic game context. State
the actual game engine and scene when available; the skill verifies them before
choosing implementation. It also handles sprite/asset quality in that context.
Video editing, video ads/trailers, footage compositing and standalone image/photo
editing are excluded. A mixed game/video request needs separate task scopes.

Các trigger trên dành cho hiệu ứng chạy trực tiếp trong game. Dựng video,
quảng cáo video, trailer và sửa ảnh đơn thuần không thuộc skill này. Skill kiểm
tra engine thực tế trước; game Canvas hoặc Capacitor không phải đổi sang Three.js.

## Local runtime and installation

The existing local mode classifier selects modes, not individual semantic skills.
The `game-build` preset includes `game-asset-vfx`, `animation-engineer`, and
`vision-review` alongside engine-aware selection (`unity`, `unreal`, `godot`,
`roblox`, `phaser4`, `phaser3`, `threejs`, `pixijs`) plus matched shader
companions (`unity-shader-artist` for Unity, `unreal-technical-artist` for
Unreal). Its VFX-only boundary filter omits auto-loaded game VFX/animation
overlays for explicit video/image-editing intent even when a prompt contains
“game”. For explicit VFX or animation intent inside a selected preset,
`game-asset-vfx` and `animation-engineer` are hoisted after `art-director` so
unrelated engine overlays do not consume the context budget first. The same caps
and enablement controls still apply. Ambiguous or multi-family requests can
abstain as before; a controller can explicitly select the contextual game preset:

```bash
python3 scripts/runtime/skill_routing.py --mode game-build --prompt 'Tối ưu VFX cho game Capacitor'
python3 scripts/runtime/skill_routing.py --prompt 'Build a Godot 4 GPUParticles slash VFX and AnimationTree'
```

This resolves file paths; it does not execute effects or certify semantic host
selection. A host-owned `enabled=true` or `auto_detect=false` preset remains an
explicit configuration override. `enabled=false` still excludes the skill.

Native Codex/Claude packaging discovers the existing `skills/` tree. The existing
full installer profile includes `game-asset-vfx` and its references; minimal/core
profiles do not gain a new dependency. No global setup, heavy graphics package or
renderer migration is required by this change. Use the full profile or the native
plugin to discover it, then request it by name when automatic context is unclear.

## What the skill produces

An effect spec, layered timeline, appropriate atlas/flipbook/ribbon/mesh choice,
reuse and independent active cap, event revision/scene generation/play-token
lifecycle, reduced-motion/no-flash treatment and acceptance evidence. Gameplay
and rewards commit independently of effect completion. Phone profiling separates
CPU/GPU, frame p95/p99, thermal behavior and transparent overdraw.

Recipe milliseconds and counts are proposed starting points, not measured
budgets. Routing fixtures and install checks prove package behavior; rendered
quality, live model selection and physical-phone performance require their own
evidence. No retention gain, best-visuals claim or accessibility certification is
implied. Primary technical and practitioner sources are in the skill's
`skills/game-asset-vfx/references/sources.md` source map.
