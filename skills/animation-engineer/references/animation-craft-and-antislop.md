# Game Animation Craft & Anti-Slop Redline

Real-time game animation differs fundamentally from film: **responsiveness, silhouette clarity at gameplay camera scale, and clean state interruption outrank smooth passive interpolation**.

## 1. Interactive Translation of the 12 Animation Principles

| Principle | Film / Passive Meaning | Interactive Game Translation |
|---|---|---|
| **Anticipation** | Slow wind-up before action | **Player actions:** compress to 1–3 frames (16–50ms @ 60fps) so input feels instant. **Enemy / Boss attacks:** stretch anticipation deliberately as a readable parry/dodge telegraph. |
| **Staging & Silhouette** | Clear pose composition | Test poses filled solid black at gameplay camera zoom. Weapon, limbs, and torso must separate cleanly without tangents overlapping the torso mass. |
| **Exaggeration & Smear** | Stretched motion blurs | Replace fast mid-swing in-betweens with a **1–2 frame smear silhouette** (arc trail + stretched limb/weapon) to communicate speed cleanly without expensive motion-blur passes. |
| **Spacing & Slow-In / Slow-Out** | Non-linear frame spacing | Never space keyframes linearly across an entire clip. Cluster frames near anticipation holds and settle extremes; leave huge pose jumps across the active strike frame. |
| **Follow-Through & Overlapping Action** | Loose parts trail the core | Drive capes, scarves, hair, weapon tassels, and backpacks via **Second-Order Spring Dynamics** or **Verlet chains** instead of rigid keyframes so turns and stops feel alive. |
| **Squash & Stretch** | Volume-preserving deformation | Preserve area/volume (`scaleX * scaleY ≈ 1` in 2D; `scaleX * scaleY * scaleZ ≈ 1` in 3D) on jump launch, landing impact, and hit-reacts. Never distort gameplay hitboxes with visual squash. |
| **Secondary Action & Phase Offset** | Supporting motion detail | Stagger idle cycle start phase (`phase = hash(entityId)`) across cloned enemies/NPCs so crowds never breathe or bob in robotic unison. |
| **Timing & Asymmetric Holds** | Rhythm conveys mass | Light attacks: fast startup, brief active, quick cancelable recovery. Heavy attacks: visible wind-up, heavy impact hitstop, held follow-through with deliberate cancel window. |

## 2. Animation Anti-Slop Redline (Symptom → Cause → Exact Fix)

Audit every new character clip, sprite sheet, or procedural controller against these concrete failure modes:

| # | AI / Amateur Slop Symptom | Root Cause | Concrete Corrective Fix |
|---|---|---|---|
| **1** | **Pivot / Foot Jitter** (character vibrates or hops during idle/walk) | Auto-trimming frames to each frame's individual alpha bounding box and re-centering | Lock a shared ground-contact bottom-center pivot across the full sheet, or store exact trim offsets (`spriteSourceSize`/`pivot`) in JSON metadata. Verify with `sprite-anim-qc.py`. |
| **2** | **Loop Seam Pop** (visible snap when idle/run restarts) | Frame `N-1` duplicates Frame `0` (creating a 2-frame stall) OR jumps abruptly without matching pose velocity | Exclude the duplicate wrap pose and match limb velocity/arc between `N-1 → 0`. Verify loop-seam ratio via `sprite-anim-qc.py`. |
| **3** | **Alpha Halo / Dark Fringe** around 2D sprites | Transparent pixels (`alpha = 0`) carry black/background RGB that bleeds under bilinear filtering/mipmaps | Apply RGB color bleeding (extrude edge RGB into adjacent transparent pixels) and >=1–2px cell extrusion padding in atlas packer. Verify via `sprite-anim-qc.py`. |
| **4** | **Border Clipping** (weapon tip or jump apex sliced flat) | Canvas cell too tight around extended poses or smears | Expand uniform cell margin or use trimmed atlas packing with preserved pivot; flag any opaque pixel touching frame borders (`sprite-anim-qc.py`). |
| **5** | **Linear Robotic Easing** | Constant interpolation from pose A to pose B with identical timing on startup/active/recovery | Apply asymmetric easing curves (fast-out for attacks, spring overshoot on settle) and explicit hold/smear frames. |
| **6** | **Framerate-Dependent `lerp`** | `pos = lerp(pos, target, 0.1)` inside variable-delta `update(dt)` runs 2× faster at 120Hz than 60Hz | Use `1 - Math.exp(-lambda * dt)` for first-order damping or `SecondOrderDynamics` for spring motion; unit-test 30/60/120Hz convergence. |
| **7** | **3D Foot-Sliding / Moonwalking** | Walk/run animation authored stride speed does not match character controller movement speed | Measure authored clip stride (`m/s`), tune BlendSpace thresholds to match, scale play-rate proportionally within `[0.8, 1.25]`, or use Root Motion + Foot IK. |
| **8** | **Animation-Owned Damage / Rewards** | Applying hit damage, healing, or loot grant inside `ANIMATION_COMPLETE` or `AnimNotify` | Move hit windows and rewards to authoritative fixed-tick gameplay state; treat animation markers as strictly cosmetic VFX/SFX triggers. |
| **9** | **Input Lock / Sluggish Recovery** | Entire recovery clip blocks movement/dodge with zero cancel window or input buffer | Define explicit `cancel_windows` and `input_buffer_frames` in `game-motion-vfx-contract/v1`; allow clean mid-blend interruption. |
| **10** | **Crowd Sync Slop** | All identical enemies start idle/walk at `t = 0` | Seed each entity's initial animation time offset deterministically from entity ID and apply subtle `±4%` playback variance for ambient idles. |
| **11** | **Broken `SkinnedMesh` Clone (Three.js)** | Calling `gltf.scene.clone()` shares original skeleton bones across instances | Clone via `SkeletonUtils.clone(gltf.scene)` and create one `THREE.AnimationMixer` per instance. |
| **12** | **Static-Only Approval** | Declaring animation "done" from a single screenshot or clean compile | Always inspect an ordered temporal strip (`Anticipation | Peak/Smear | Overlap | Recovery`) via `vision-review.sh --type animation` plus deterministic QC receipts. |
