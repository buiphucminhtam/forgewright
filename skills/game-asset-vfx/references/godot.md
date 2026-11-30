# Godot 4 VFX Integration (`GPUParticles`, `GDShader`, Glow & Pooling)

Read only for an observed Godot 4 project (`project.godot`). Record exact Godot 4.x minor version and active renderer (`Forward+`, `Mobile`, or `Compatibility`/GLES3) before choosing GPU particles or screen-reading shaders.

## 1. Particles & Representation Choice
- **`GPUParticles2D` / `GPUParticles3D`:** Default for high-count ambient or burst effects on Forward+ / Mobile when supported; pair with `ParticleProcessMaterial` curves (`scale_curve`, `color_ramp`, `alpha_curve`) or a custom `shader_type particles` script.
  - Set explicit **`visibility_rect` (2D) / `visibility_aabb` (3D)** on GPU emitters so wide bursts never pop out prematurely when the origin leaves the frustum.
- **`CPUParticles2D` / `CPUParticles3D`:** Prefer for Web/HTML5 Compatibility targets or small bursts (<80 particles) where GPU readback/sync or WebGL2 driver quirks hurt frame pacing.
- **Ribbons & Trails:** Use `Line2D` (with width/gradient curves) in 2D or a pooled `ImmediateMesh` / ribbon shader in 3D; **clear trail points on pool release and respawn** (`line.clear_points()`) to avoid teleport streaks.

## 2. Godot 4 Shader Guardrails (`.gdshader`)
- Use `TEXTURE_PIXEL_SIZE` (never invalid `texture_size(TEXTURE)`) in `canvas_item` shaders.
- Use **`instance uniform float hit_flash = 0.0;`** (`set_instance_shader_parameter("hit_flash", 1.0)`) for per-entity hit flashes and dissolves so dozens of enemies share one `ShaderMaterial` without allocating `ShaderMaterial.new()` per hit!
- Screen-reading distortion/refraction uses `uniform sampler2D screen_texture : hint_screen_texture, filter_linear_mipmap;` (note: extra screen copy pass costs mobile fill-rate — disable under reduced-motion or low quality tier).
- Validate `.gdshader` syntax & static rules via `python3 scripts/art-direction/validate-shaders.py` (which invokes `godot --headless --import --quit` when Godot binary is installed).

## 3. Shader Pre-Warming & Pooling
- **Eliminate first-hit shader hitch:** Place one hidden/tiny instance of every critical combat particle & shader material inside a short boot **Shader Pre-Warm Scene** (rendering 2–3 frames behind loading UI) before gameplay begins.
- **Pooling + Active Admission Cap:** Maintain a `VfxPool` node holding pre-instantiated scenes (`emitting = false`, `one_shot = true`) plus an independent `max_active` counter (`essential > secondary > ambient`). Track a per-play integer token so stale `finished` signals or scene reloads never release an actively reused emitter.

## 4. `WorldEnvironment` Glow & Readability
- Calibrate `glow_hdr_threshold` above `1.0` so only deliberate emissive cores bloom; avoid low thresholds (`< 0.8`) that turn daylight UI and player silhouettes muddy.
- Test peak combat overlap in grayscale and with `reduced_motion` enabled (replacing screen shake/flashes with crisp non-flashing icons/silhouettes).
