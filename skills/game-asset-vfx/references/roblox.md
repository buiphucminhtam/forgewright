# Roblox VFX Integration (`ParticleEmitter`, `Beam`, `Trail`, `PartCache`)

Read only for an observed Roblox/Rojo project (`default.project.json` or `.rbxl`/`.rbxlx`).

## 1. Server-Authoritative, Client-Rendered VFX Architecture
- **Never render or tween cosmetic VFX on the server.** The server validates hits/abilities, mutates authoritative state/rewards, and broadcasts compact `RemoteEvent` payloads (`{ eventId, effectType, origin, direction, playToken }`) to clients within relevance range.
- **Client-side presentation observes committed events:** Clients respect local quality tier, distance culling, `reducedMotion` user toggle, and independent active concurrency caps.

## 2. Native Roblox VFX Primitives
- **`ParticleEmitter`:**
  - Prefer deterministic bursts via **`emitter:Emit(count)`** instead of toggling `Enabled = true/false` with fragile `task.wait` loops.
  - Use **`FlipbookLayout`** (`Grid2x2`, `Grid4x4`, `Grid8x8`) + `FlipbookMode` (`OneShot`, `Loop`, `PingPong`, `Random`) + `Squash` / `Size` / `Transparency` `NumberSequence` curves for crisp animated smoke, splashes, and impacts.
  - Use `LightEmission` (`0` = alpha-blended dark smoke, `1` = full additive glow) — stack `LightEmission = 0` dark under-layers beneath `LightEmission = 1` bright sparks so daytime maps stay readable.
- **`Beam` & `Trail`:** Attach between two `Attachment` instances on weapons/projectiles for slash arcs and energy rays; set `trail.Enabled = false` and call **`trail:Clear()`** before recycling or teleporting a pooled part.
- **`Highlight`:** Crisp hit-flash / target outline effect — **strictly respect Roblox's concurrent `Highlight` limit (~31 active per client)** by pooling and prioritizing focal gameplay actors only.
- **Post-Processing (`Lighting`):** Calibrate `BloomEffect.Threshold` and `Intensity` once globally; never stack per-hit full-screen `ColorCorrectionEffect` flashes without XAG 118 clamping.

## 3. Pooling (`PartCache`) & Clean Cancellation
- Never call `Instance.new("Part")` + `Debris:AddItem` inside high-frequency combat loops — pool reusable VFX anchor parts (`PartCache` or ring-buffer pool moving unused parts off-map at CFrame `(0, -1e5, 0)`).
- Cancel overlapping `TweenService` tweens and guard `task.delay` cleanup callbacks with a monotonic per-instance play token (`if partToken ~= activeToken then return end`).
- Preload critical VFX textures/flipbooks via `ContentProvider:PreloadAsync(assetIds)` during loading to eliminate first-cast invisible particle pops.
