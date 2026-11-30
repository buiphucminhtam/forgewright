# 3D Skeletal Animation, Blend Trees, IK & Retargeting (Engine-Verified)

Never write cross-engine pseudocode. Match the actual project engine, coordinate system, and verified runtime APIs below.

## 1. Universal 3D Rigging & Locomotion Invariants
- **Coordinate System Grounding:**
  - **Unity:** Y-up, left-handed, `1 unit = 1 meter`.
  - **Godot 4 & Three.js:** Y-up, right-handed (`-Z` forward), `1 unit = 1 meter`.
  - **Unreal Engine 5:** **Z-up**, left-handed (`+X` forward), `1 unit = 1 cm`.
  - **Roblox:** Y-up, right-handed (`-Z` forward), `1 stud ≈ 0.28 m`.
- **Root Motion vs In-Place Locomotion:**
  - *In-place (capsule-driven):* Best for snappy competitive action, multiplayer prediction, and responsive platformers. Eliminate foot-sliding by matching BlendSpace velocity thresholds to the clip's authored stride speed (`m/s`).
  - *Root motion:* Best for weighty melee commitments, vaults, climbs, and cinematic attacks. Keep collision resolution authoritative in physics/capsule sweep — never let root motion tunnel through walls.
- **Animation LOD & Culling:** Reduce update frequency or disable secondary IK/cloth/spring solvers for distant or off-screen actors (`AnimatorCullingMode.CullUpdateTransforms`, Unreal `URO` Update Rate Optimizations, Godot `VisibilityEnabler3D`).

---

## 2. Unity (Animator, Playables, Animation Rigging)

- **Always cache parameter hashes** (`Animator.StringToHash`) — never pass raw strings inside `Update`.
- **Upper-Body Layering:** Place locomotion (1D/2D Blend Tree) on Base Layer (`index 0`) and upper-body aim/attack/reload on Layer `1` with an **Avatar Mask** (`Override` or `Additive` blend mode).
- **Dynamic Runtime Clips:** Use the **Playables API** (`AnimationClipPlayable`, `AnimationMixerPlayable`) when swapping hundreds of weapon combos without creating a giant spider-web Animator Controller.
- **IK & Aiming:** Use `com.unity.animation.rigging` (`TwoBoneIKConstraint`, `MultiAimConstraint`, `RigBuilder`) instead of mutating bone transforms directly in `LateUpdate`.

```csharp
using UnityEngine;

public sealed class CharacterAnimDriver : MonoBehaviour
{
    [SerializeField] private Animator animator;
    [SerializeField] private float dampTime = 0.08f;

    private static readonly int SpeedXHash = Animator.StringToHash("SpeedX");
    private static readonly int SpeedZHash = Animator.StringToHash("SpeedZ");
    private static readonly int GroundedHash = Animator.StringToHash("IsGrounded");
    private static readonly int AttackTriggerHash = Animator.StringToHash("Attack");

    public void SyncLocomotion(Vector3 localVelocity, bool isGrounded, float dt)
    {
        animator.SetFloat(SpeedXHash, localVelocity.x, dampTime, dt);
        animator.SetFloat(SpeedZHash, localVelocity.z, dampTime, dt);
        animator.SetBool(GroundedHash, isGrounded);
    }

    public void TriggerCosmeticAttack() => animator.SetTrigger(AttackTriggerHash);
}
```
- **Humanoid Retargeting:** Set Rig → `Humanoid`, validate T-pose bone mapping and muscle limits once in the Avatar Inspector, and reuse locomotion/combat clips across characters of different heights (enable Foot IK on clips to prevent hovering).

---

## 3. Unreal Engine 5 (AnimBP, Montages, GAS, Control Rig, Motion Warping)

- **AnimInstance & Thread-Safe Updates:** Compute locomotion data (ground speed, acceleration, slope angle, aim pitch/yaw) inside `NativeThreadSafeUpdateAnimation(float DeltaSeconds)` rather than expensive Blueprint property-access chains on the game thread.
- **Combat & GAS Integration:** Drive attack/dodge/hit-react animations via **`UAnimMontage`** slots (`DefaultSlot` / `UpperBody` via `Layered blend per bone`) played through **`UAbilityTask_PlayMontageAndWait`**. Emit **cosmetic-only** VFX/SFX from `UAnimNotify` / `UGameplayCueNotify_Burst`; keep hitboxes and damage inside authoritative Gameplay Ability / fixed-tick combat state.
- **Foot & Aim IK:** Author Foot IK (capsule trace + pelvis Z drop = `min(leftDeltaZ, rightDeltaZ)` + Full Body IK / Two-Bone IK node) inside **Control Rig** rather than raw transform hacks.
- **Target Alignment:** Use **Motion Warping** (`UMotionWarpingComponent`) to align melee finishers, ledges, or vaults cleanly to live world targets without sliding.
- **Retargeting:** Configure `IK Rig` chains + `IK Retargeter` to retarget skeletons across UE4 Mannequin, Manny/Quinn, Mixamo, and custom rigs.

---

## 4. Godot 4 (`AnimationPlayer` + `AnimationTree` + `SkeletonIK3D`)

- **Do not use bare `AnimationPlayer.play()` for complex characters** — attach an **`AnimationTree`** backed by `AnimationNodeStateMachine` + `BlendSpace1D`/`BlendSpace2D` + `OneShot` (for attacks/hit-reacts) + `Blend2` with bone filter masks for upper-body actions.
- **Cache `StringName` parameter paths** (`const PARAM_BLEND := &"parameters/Locomotion/blend_position"`) to avoid per-frame string allocations.
- **Cosmetic Markers:** Place Call Method tracks in `AnimationPlayer` for footstep SFX/dust and weapon trail enable/disable; ensure interrupt transitions cleanly reset trail state.

```gdscript
extends Node3D

@onready var anim_tree: AnimationTree = $AnimationTree
@onready var playback: AnimationNodeStateMachinePlayback = anim_tree.get("parameters/playback")

const LOCOMOTION_BLEND := &"parameters/Locomotion/blend_position"
const ATTACK_ONESHOT := &"parameters/AttackOneShot/request"

func update_locomotion(local_vel: Vector2, max_speed: float) -> void:
    var norm := (local_vel / maxf(max_speed, 0.001)).limit_length(1.0)
    anim_tree.set(LOCOMOTION_BLEND, norm)

func trigger_attack_visual() -> void:
    anim_tree.set(ATTACK_ONESHOT, AnimationNodeOneShot.ONE_SHOT_REQUEST_FIRE)
```

---

## 5. Three.js / WebGL (`AnimationMixer`, Morph Targets, `SkeletonUtils.clone`)

- **Always clone rigged glTF characters via `SkeletonUtils.clone(gltf.scene)`** (`three/addons/utils/SkeletonUtils.js`) — `Object3D.clone()` shares the source `Skeleton` and breaks independent animation.
- **One-shot clips MUST set `clampWhenFinished = true` and repeat count `1`** (`setLoop(THREE.LoopOnce, 1)`), never `Infinity`.
- **Additive layers:** Convert recoil/aim/breathing clips via `THREE.AnimationUtils.makeClipAdditive(clip, referenceFrame, baseClip)` and set `action.blendMode = THREE.AdditiveAnimationBlendMode`.
- **Clean teardown:** On entity despawn, call `mixer.stopAllAction(); mixer.uncacheRoot(root);` to prevent memory leaks.

---

## 6. Roblox (`Humanoid.Animator`, Priorities, Markers, `IKControl`)

- Always load animations through **`Humanoid.Animator:LoadAnimation(anim)`** (calling `Humanoid:LoadAnimation()` directly is deprecated).
- Assign explicit **`Enum.AnimationPriority`** tiers (`Core` → `Idle` → `Movement` → `Action` → `Action2..Action4`) so attacks override locomotion cleanly without conflicting weights.
- Listen to authored timeline markers via `track:GetMarkerReachedSignal("HitSpark"):Connect(...)` for cosmetic client VFX/SFX only, and disconnect connections on cleanup.
- Use native **`IKControl`** (`Type = Enum.IKControlType.Transform` / `LookAt`) for procedural foot placement, hand grips, and head look-at.
