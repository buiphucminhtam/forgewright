# 2D Sprite-Sheet & 2D Skeletal Animation Guide

## 1. Frame-by-Frame Spritesheets & Atlas Packing

### Production Packing Rules
- **Power-of-Two Atlases:** Pack related character clips into power-of-two texture sheets (`512×512`, `1024×1024`, `2048×2048`) to reduce draw calls and satisfy mobile/WebGL mipmap & compression (ASTC/ETC2/BC7) alignment.
- **Bleed Padding & Extrusion:** Always reserve **1–2px transparent margin + 1px edge-pixel extrusion** between packed frames so bilinear filtering and sub-pixel camera pans never bleed adjacent sprites or dark halos.
- **Locked Pivot / Ground Contact:**
  - *Uniform grids:* Place every frame's ground-contact foot origin at the exact same normalized anchor (commonly `[0.5, 0.92..1.0]`). Never auto-center each frame around its opaque bounding box.
  - *Trimmed JSON atlases (Aseprite / TexturePacker):* Preserve `sourceSize`, `spriteSourceSize`, and `pivot` metadata so the engine restores the exact authored anchor while saving atlas area.
- **Pixel-Art Sampling Discipline:** Set nearest-neighbor filtering (`NEAREST` / `pixelArt: true` / `FilterMode.Point`), disable mipmaps on crisp pixel art, and snap character render transforms (or render at native virtual resolution then integer-scale) to avoid shimmering "mixels."

### Illustrative Cadence Starting Points (Hypotheses to Playtest, Not Universal Rules)

| Action Family | Typical Authored Cadence | Suggested Pose Breakdown |
|---|---|---|
| **Idle / Breathing** | 6–8 fps (4–6 frames, looping) | Subtle chest/cloth wave with 1-frame offset between body and secondary gear; no duplicate wrap frame. |
| **Walk / Run Cycle** | 10–12 fps (6–8 frames, looping) | Contact → Down (squash) → Passing → Up (stretch) mirrored for both legs; emit footstep SFX/dust marker on Contact frames. |
| **Light Melee Attack** | 12–16 fps (4–6 frames, one-shot) | 1f Anticipation → 1–2f Exaggerated Smear/Active → 2–3f Follow-through/Recovery (cancelable late). |
| **Heavy / Boss Attack** | 12 fps (8–12 frames, one-shot) | 3–5f Telegraph hold (clear silhouette + VFX charge) → 1f Smear → 1f Impact (pair with hitstop) → 3–4f Heavy Recovery. |
| **Hit-React / Knockback** | 12 fps (3–4 frames, one-shot) | 1f Sharp recoil extreme (pair with 1–2f hit-flash shader) → 2–3f settle back to stance. |

> Always verify pixel-level pivot drift, border clipping, loop seam continuity, and alpha bleed automatically with `python3 scripts/art-direction/sprite-anim-qc.py <sheet.png> --cols <C> --rows <R> --contact-sheet <out.png>`.

---

## 2. Web 2D Runtimes (Phaser 4 & PixiJS v8)

### Phaser 4 (`anims` + Aseprite Atlas)
```typescript
// Preload once; guard animation registration against scene restarts.
this.load.aseprite('hero', 'assets/sprites/hero.png', 'assets/sprites/hero.json');

// In Boot/Preload create():
if (!this.anims.exists('hero-attack')) {
  // Creates animations from Aseprite frame tags automatically
  this.anims.createFromAseprite('hero');
}

// Playback observes authoritative gameplay state; never grant damage inside animationcomplete!
sprite.setOrigin(0.5, 1.0); // Ground-contact foot anchor
sprite.play('hero-attack', true);
sprite.on(Phaser.Animations.Events.ANIMATION_UPDATE, (_anim: Phaser.Animations.Animation, frame: Phaser.Animations.AnimationFrame) => {
  if (frame.index === 2) {
    vfxService.emitCosmeticSlash(entityId, playToken);
  }
});
// Always remove listener on scene SHUTDOWN / entity pool release.
```

### PixiJS v8 (`Spritesheet` + `AnimatedSprite`)
```typescript
import { Assets, AnimatedSprite, Spritesheet } from 'pixi.js';

const sheet = await Assets.load<Spritesheet>('assets/sprites/hero.json');
const anim = new AnimatedSprite(sheet.animations['attack']);
anim.anchor.set(0.5, 1.0);
anim.animationSpeed = 12 / 60; // 12 authored fps relative to 60Hz ticker
anim.loop = false;
anim.onFrameChange = (currentFrame: number) => {
  if (currentFrame === 2) vfxService.emitCosmeticSlash(entityId, playToken);
};
// Never rely on anim.onComplete to commit damage or reward transactions.
```

---

## 3. 2D Skeletal Runtimes (Spine, Rive, Godot `Skeleton2D`, Unity 2D)

### Spine 2D Best Practices
- **Setup Pose Integrity:** Keep a clean neutral setup pose; every animation keys only the channels it modifies.
- **Crossfade Mixing (`AnimationStateData`):** Configure explicit `setMix(from, to, duration)` pairs (e.g., `walk → run: 0.15s`, `any → attack: 0.04s` snappy, `attack → idle: 0.12s`). When clearing an upper-body or aim overlay track (`track 1+`), call `state.setEmptyAnimation(1, mixOutDuration)` so bones smoothly blend back to the base track instead of snapping.
- **Track Layering:** Track 0 = full-body locomotion/stance; Track 1 = upper-body attack/aim; Track 2 = facial expression / hit-react additive.
- **Mesh Weight Hygiene:** Limit vertex bone weights (`<= 3–4` bones per vertex), prune unused hull vertices, and use Spine 4.2+ **Physics Constraints** (spring/damping) for hair, capes, and weapon pendants instead of hand-keying every bounce.
- **Attachment & Skin Swapping:** Reuse one skeleton rig across armor/weapon variants via Spine Skins (`skeleton.setSkin(...)` + `skeleton.setSlotsToSetupPose()`).

### Rive Game State Machines (`.riv`)
- Ideal for stylized vector characters, reactive companions, diegetic HUD/world emblems, and fluid elastic transitions.
- Drive transitions exclusively through typed **State Machine Inputs** (`Boolean`, `Number`, `Trigger`) synchronized from gameplay state — never let Rive timers own authoritative gameplay cooldowns.
- Dispose Rive instances and stop RAF tickers on scene teardown or off-screen culling.

### Godot 4 2D (`AnimatedSprite2D` / `Skeleton2D` + `AnimationTree`)
- For pixel/hand-drawn 2D sprites: pair `Sprite2D` (or `AnimatedSprite2D`) with an `AnimationPlayer` + `AnimationTree` (`AnimationNodeStateMachine`) so frame index tracks, cosmetic Call Method VFX/SFX markers, and hitbox-debug overlays stay locked on one timeline.
- For 2D rigged characters: build `Skeleton2D` + `Bone2D` + `Polygon2D` meshes + `SkeletonModificationStack2D` (`SkeletonModification2DTwoBoneIK` for limbs) and drive state transitions via `AnimationTree`.

### Unity 2D Animation
- Import `.psb` character layers via `com.unity.2d.psdimporter` + `com.unity.2d.animation` (`SpriteSkin`), set up `IKManager2D` (`LimbSolver2D` / `FABRIKSolver2D`), and swap equipment with `SpriteLibraryAsset` + `SpriteResolver` (zero duplicate rigs).
- Pack frame-by-frame sprites into `SpriteAtlas` with `Padding >= 2` and `Allow Rotation = false` if shaders rely on UV orientation.
