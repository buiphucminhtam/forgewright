# Studio Game-Craft & Forgewright Rollout Guide

> **Safe `dry-run` default workflow to propagate the upgraded Forgewright game-craft, compliance, performance, and hook improvements across studio projects without touching dirty worktrees or destroying submodule setups.**

---

## 1. What This Upgrade Adds

1. **Game Juice & Game Feel Playbook:** [game-juice-recipes.md](../../skills/game-designer/references/game-juice-recipes.md) (hitstop, directional `trauma^2` screenshake with reduced-motion toggle, Symplectic Euler springs, squash-and-stretch, pooled particles, Web Audio SFX synth + iOS `interrupted` recovery + `DynamicsCompressorNode`, `@capacitor/haptics`, 5-year-old onboarding, and anti-slop UI hierarchy).
2. **2D & 3D/Voxel Performance Kits:**
   - [phaser4-perf-kit.md](../../skills/phaser4-engineer/references/phaser4-perf-kit.md) (`RenderNode`, `SpriteGPULayer`, `TilemapGPULayer`, PixiJS v8 `ParticleContainer`, DPR `<= 2.0`, GC-zero loops, `SHUTDOWN` teardown, bundle caps).
   - [voxel-and-mobile-perf-kit.md](../../skills/threejs-engineer/references/voxel-and-mobile-perf-kit.md) (`InstancedMesh` vs `BatchedMesh`, greedy meshing + 4-corner smooth AO + Web Worker Transferables, `compileAsync` warmup, `ScopedResourceDisposer` + `<= 8` VAOs leak audit, KTX2/Basis, DPR/DRS).
3. **Integrations & 2026-2027 Store Compliance:** [game-store-compliance-2027.md](../../skills/_shared/protocols/game-store-compliance-2027.md) (Capacitor `8.6.x` AdMob/UMP/ATT/SSV/`app-ads.txt` parity, Play Billing `8/9` + StoreKit 2 JWS, GA4 `value` + `currency` pair + 14-month retention + Crashlytics, `$0` web-portal shims, Fastlane `supply`/`Deliverfile` guards + Store Assets Auto-Refresh checklist, Q Blocks track split, VN Decree 147, Android 16 KB ELF, EU DSA).
4. **Deterministic Game-Craft Audit CLI:** `scripts/ci/game-craft-audit.mjs` (zero-dep checker for `HemisphereLight > 1.35`, missing GPU `.dispose()`, `console.log`/`material.clone()` in frame loops, demo/empty AdMob IDs, missing `app-ads.txt` & mediation `DIRECT` parity, bundle caps, Fastlane hazards, and U+2014/U+2013 dash leaks; tested in `tests/unit_tests/test_game_craft_audit.test.mjs`).
5. **Reduced Hook False-Blocks:** `scripts/lite/stop_gate.py`, `scripts/lite/evidence_common.py`, and `scripts/lite/rule-context-hook.py` cleanly allow non-Forgewright repositories (`non_forgewright_workspace`), ignore prose `.md`/`.txt` files in `hard_signal()`, capture `BeforeAgent` turn scope for Gemini/Antigravity, and avoid bare markdown heading false triggers without weakening any code or payment `HARD` gates.
6. **Research Baseline:** [game-craft-research-digest.md](../game-craft-research-digest.md).

---

## 2. Safe Global Refresh (`--dry-run` Default)

For repos wired to the global `~/.forgewright` install (such as `wood-block-puzzle-jewel`, `goc-quan-nho-3d`, `worldweaver`, `worldweaver-voxel`, `zero2hero-run`):

```bash
# 1. DRY RUN FIRST: inspect what global install/hooks/skills would change
bash scripts/bootstrap/forgewright-install.sh --profile full --dry-run

# 2. Check hook alignment without modifying any repo
bash scripts/hooks/forgewright-hook-doctor.sh

# 3. APPLY ONLY AFTER merging feat/game-craft-perf-upgrade to main and confirming dry-run output:
# bash scripts/bootstrap/forgewright-install.sh --profile full --yes
```

> **Safety Warning on `forgewright-sync-projects.js`:** Do **not** run `node scripts/utilities/forgewright-sync-projects.js` blindly across studio repos. That legacy helper has no `--dry-run` flag and executes `git submodule deinit -f forgewright` / `git rm -f forgewright` on repositories that embed Forgewright as a Git submodule.

---

## 3. Safe Submodule Dry-Run Inspection (Submodule-Based Studio Repos)

For repos embedding `[submodule "forgewright"]` (such as `prism-exit`, `arrow`, `mochifactory`, `tutienthebai`, `huong-hoa`, `BPMT2`), inspect dirty state and submodule SHAs read-only first:

```bash
# Read-only dry-run across submodule-based studio repos (makes ZERO edits)
for repo in prism-exit arrow mochifactory tutienthebai huong-hoa BPMT2; do
  if [ -d ~/GitHub/"$repo" ]; then
    echo "=== DRY-RUN: $repo ==="
    git -C ~/GitHub/"$repo" status --short
    git -C ~/GitHub/"$repo" submodule status
  fi
done

# Manual opt-in per repo ONLY after confirming clean git status and merged main:
# git -C ~/GitHub/<repo> submodule update --remote --merge forgewright
```

---

## 4. Read-Only Pre-Release Audit Across Studio Games

Run the zero-mutation `game-craft-audit.mjs` script from your Forgewright checkout against any game repo before store or web-portal submission:

```bash
# Read-only audit examples (replace <portal> with poki, crazygames, mobile, or auto)
node scripts/ci/game-craft-audit.mjs --root ~/GitHub/wood-block-puzzle-jewel --portal mobile --json
node scripts/ci/game-craft-audit.mjs --root ~/GitHub/worldweaver --portal crazygames --json
node scripts/ci/game-craft-audit.mjs --root ~/GitHub/prism-exit --portal auto
```
