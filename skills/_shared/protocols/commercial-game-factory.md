---
id: commercial-game-factory
title: Commercial AI Game Factory (8-Stage Gated Workflow, Profitability and Store Featuring)
summary: 8-stage commercial production overlay mapped onto the 7-phase game studio lifecycle, enforcing Competitor Teardown, a 1-Home-1-Level Golden Demo hard stop, Generator+Solver+Difficulty-Evaluator mass production, autonomous playtest visual sweep, unit-economics profitability gates, and Store Featuring readiness.
status: active
version: 1.0.0
owners:
  - game-designer
  - level-designer
  - growth-marketer
triggers:
  - commercial game
  - profitable game
  - store featuring
  - level generator
  - level solver
  - difficulty evaluator
  - golden demo level
used_by:
  - game-designer
  - level-designer
  - art-director
  - growth-marketer
  - game-engineer
  - qa-engineer
  - liveops-engineer
  - auto-publish
related:
  - game-studio-pipeline
  - game-art-production-pipeline
  - game-evaluation-rubric
  - game-test-protocol
  - mobile-monetization
  - game-store-compliance-2027
supersedes: []
superseded_by: null
---

# Commercial AI Game Factory (8-Stage Gated Workflow, Profitability and Store Featuring)

This protocol is a commercial production overlay on top of [game-studio-pipeline.md](game-studio-pipeline.md). It does not add an eighth studio phase or replace the existing 7 phase gates (`PASS | CONCERNS | FAIL`). Instead, it binds concrete commercial, craft, tooling, and profitability stop-gates onto Phases 1-7 so AI-assisted game teams prove core fun, solvability, unit economics, and store featuring readiness before scaling content or paid user acquisition.

**Anti-Fabrication Rule for Metrics:** Every unmeasured retention (`D1`/`D7`/`D30`), `ARPDAU`, `CPI`, or `LTV` threshold or illustrative anchor in planning artifacts MUST be explicitly labeled `target/hypothesis` until observed in real cohort telemetry. Synthetic tests, local playtests, and competitor averages are never real cohort telemetry.

---

## Phase-to-Stage Mapping

| Studio Phase (`game-studio-pipeline.md`) | Commercial Factory Stage | Gate Artifact / Hard Stop | Primary Owner Lens |
|---|---|---|---|
| **1. Concept** | **Stage 1: Competitor & Commercial Teardown Card** | 6-column teardown of 3-5 genre competitors + separated observed data vs `target/hypothesis` | `growth-marketer` + `game-designer` |
| **1. Concept -> 2. Systems Design** | **Stage 2: Concept Hook & Original IP Lock** | 1-sentence Core Memorable Hook + Apple `4.1(a)` Original IP Clearance | `game-designer` + `concept-artist` |
| **2. Systems Design -> 3. Technical Setup** | **Stage 3: Art Style Lock & Core Assets First** | Approved Style DNA + Stage-4 core assets only; zero flat SVG store art | `art-director` + `technical-artist` |
| **4. Pre-Production** *(HARD STOP)* | **Stage 4: Golden Demo Level Hard Stop** | Strict **1 Home + 1 Golden Demo Level** scope lock + Exit Gate (`PASS | ITERATE | PIVOT | KILL`) | `game-designer` + `project-manager` |
| **4. Pre-Production -> 5. Production** | **Stage 5: Core Feel & Tactile Polish** | Input responsiveness, hitstop/feedback, layered SFX + haptics, stable 60fps (1% low) on Level 1 | `game-designer` + `animation-engineer` + `game-audio-engineer` |
| **5. Production** | **Stage 6: Mass Production Content Factory Trio** | Runnable Parametric Generator + Deterministic Solver + Automated Difficulty Evaluator before `>= 10` levels | `level-designer` + `game-engineer` |
| **6. Polish** | **Stage 7: Autonomous Agent Playtest & Visual Anomaly Sweep** | End-to-end automated playthrough + multi-state/multi-resolution screenshot & anomaly sweep | `qa-engineer` + `vision-review` |
| **7. Release & Sustain** | **Stage 8: Launch, `$0` Web Funnel, Soft Launch Matrix & Store Featuring Loop** | Lean web validation / Soft Launch telemetry, Profitability Decision Matrix, Apple & Google Editorial readiness | `liveops-engineer` + `growth-marketer` + `auto-publish` |

---

## Stage 1 - Competitor & Commercial Teardown Card (Phase 1: Concept)

Before locking mechanics or spending production tokens on a commercial title, analyze **3-5 live genre competitors** across Apple App Store, Google Play, and `$0` web portals (Poki, CrazyGames, itch.io). Record one 6-column Teardown Card in the project GDD or brief:

| Competitor | 30s Core Hook | Game Feel Benchmark | Difficulty Curve | Retention Loop (`D1`/`D7`/`D30`) | Monetization Mix (Ad cadence / Rewarded placements / IAP anchors) | 3-Second Marketability / CPI Video Hook |
|---|---|---|---|---|---|---|
| `<Title A>` | `<What hooks the player in 30s>` | `<Input cadence, juice, clarity>` | `<Teach / ramp / breather pacing>` | `<Observed loop + target/hypothesis anchors>` | `<Rewarded triggers, interstitial floor, IAP packs>` | `<Visual hook intelligible in <= 3s muted>` |

Rules:
- Separate **observed public data** (store listings, playable builds, video ads, public rankings) from unmeasured estimates (`D1`/`D7`/`D30` retention, `ARPDAU`, `CPI`, `LTV`), which MUST be marked `target/hypothesis`.
- Identify the genre's primary failure modes (early churn cliffs, excessive interstitial friction, low-clarity thumbnails) before drafting Stage 2.

---

## Stage 2 - Concept Hook & Original IP Lock (Phase 1-2: Concept -> Systems Design)

Lock both marketability and store review safety before full systems design:

1. **Core Memorable Hook (1 Sentence):** State what the player does, why it is distinct in under 3 seconds, and why they replay after a win or loss.
2. **Original IP Clearance (Apple Guideline `4.1(a)` Guard):** Audit and lock:
   - **Title & Subtitle:** Distinct from existing franchise or top-charting clone titles; zero trademarked terms.
   - **Character & Actor Silhouettes:** Original shapes, proportions, and animations recognizable in grayscale.
   - **Color Palette & World Motifs:** Distinct Style DNA (locked with explicit `#RRGGBB` Hex-code color management and a master reference sheet via `gemini-nano-banana-3` under `$0` routing) that avoids derivative re-skins.
   - **Signature Mechanic Twist:** At least one tactile or systemic differentiator documented in the GDD/ProductDelta.
3. **Proven Hybrid-Gameplay Fusion & Ergonomic Harmony (Studio Standing Direction):**
   - Favor fusing **2 proven, top-charting mechanics** into one cohesive hybrid gameplay loop that carries the standout hooks of hit genres while remaining logically unified, intuitive, and zero-annoyance to control (e.g., Wood Block 8x8 placement x Pixel Flow! 3D Voxel Monster/Castle destruction with near-top-down 74-deg board aiming, anti-softlock resource conversion, and theme-matched Nano Banana 3 UI kit).
   - Never mash incompatible gestures or camera angles together; validate harmony during Stage 4 Golden Demo playtests before scaling.
   - **Pre-Literate Zero-Text Accessibility:** Separate Store Age Rating (which may be `16+` / General Audience, non-COPPA) from in-game accessibility: a young child who cannot read MUST be able to grasp and play the entire core loop through icon-first UI, ghost/telegraph visual cues, sound/motion feedback, and zero tutorial text walls.
   - Design the core hybrid hook to serve BOTH **Store Editorial Featuring readiness** (distinctive craft, `>= 99.7%` crash-free, `< 0.15%` ANR, 60 FPS, `target/hypothesis` D1 `>= 35%` / D7 `>= 12%`, `>= 4.3` rating, >50% CVR store assets) AND **profitable paid-ads unit economics (`LTV > CPI`)** via a 3-second muted video-ad visual hook, hybrid IAP + mediation bidding monetization, and clear LTV:CPI (`>= 1.5x` micro-test, `>= 3.0x` scale `target/hypothesis`) targets.

---

## Stage 3 - Art Style Lock & Core Assets First (Phase 2-3: Systems Design -> Technical Setup)

Follow [game-art-production-pipeline.md](game-art-production-pipeline.md) to lock Style DNA and asset quality cards, while enforcing strict Stage-4 scope discipline:

1. **Style DNA Lock First:** Approve palette (`#RRGGBB` Hex-code lock), lighting/contrast rules, silhouette proportions, and UI frame language via Concept Packet + Art Director gate before producing bulk sprites or 3D meshes.
2. **Stage-4 Core Assets Only:** Produce only the assets required for **1 Home Screen + 1 Golden Demo Level**:
   - Player and primary interactive actors/pieces;
   - Core playfield/tile set and background frame;
   - Minimal HUD (score/goal, move/timer, pause/retry);
   - Primary touch, contact, and win/lose VFX + SFX cues.
3. **Nano Banana 3 Concept & Asset Pipeline (`gemini-nano-banana-3`, `$0` Routing):**
   - Route raster generation strictly in `$0` order: (1) Antigravity built-in `image-generator` (`gemini-nano-banana-3`), (2) consumer Gemini app, (3) ChatGPT Web via `browser` subagent on `503`/capacity errors. Direct paid Gemini API remains blocked behind `OWNER_GATE`.
   - Use **Master Concept -> Multi-Layer Decomposition** as the default `gemini-nano-banana-3` production workflow: lock 1 cohesive full-screen gameplay/home Master Concept first, then pass it back into `gemini-nano-banana-3` to cleanly split & extract isolated production layers (**clean backdrop/sky**, **empty playfield/board**, **isolated UI kit/buttons/icons**, and **character/prop cutouts**) so the live game matches the approved concept `100%` with zero style drift.
   - Use **Native-Alpha PNG** output for 2D UI/HUD/item icons and character sprites (then run `postprocess-gen-asset.py` for RGB edge-bleed, tight trim, padding, and pivot framing), **Layer Decomposition** (background / foreground graphics / typography split) for `>50%` CVR 3-shot Store Marketing Screenshot Cards (`Hook -> Dopamine Payoff -> Content/Offline Depth`), **Seamless 2K/4K Textures** for PBR/Toy-Voxel surfaces, and **Masked Object Edit** for targeted iteration without full-frame drift.
4. **Store Craft Prohibition:** NEVER use flat SVG files or low-craft geometric vector placeholders for App Icons, Feature Graphics, or Store Key Art. All store-facing raster art must be generated or painted against the approved Style DNA and visually inspected before attaching to a build.

---

## Stage 4 - Golden Demo Level Hard Stop (Phase 4: Pre-Production)

Stage 4 is the primary token-burn and quality firewall. Do NOT build content at scale until Level 1 proves fun, clarity, and marketability.

### Strict Scope Lock
- Build **ONLY 1 Home Screen + 1 Golden Demo Level**.
- **Explicitly Forbidden in Stage 4:** secondary worlds/chapters, level packs (`>= 2` levels), meta-shops, battle passes, daily quests, gacha/collection trees, or live-event calendars.

### Stage 4 Exit Gate (`PASS | ITERATE | PIVOT | KILL`)

Advance to Stage 6 mass production **ONLY** when all 4 criteria pass on the current playable build:

1. **10-Second Zero-Text-Wall Comprehension:** A first-time player understands the goal, controls, and fail condition within `<= 10s` of interactive play without reading tutorial paragraphs.
2. **3-30s Core Loop Replay Intent:** A complete action-feedback-outcome cycle completes within 3-30 seconds and triggers immediate replay or retry intent.
3. **Grayscale Peak-Overlap Readability:** Under grayscale conversion at peak on-screen action, player actors, hazards, targets, and active HUD remain immediately separable (`vision-review` / squint test).
4. **3-5s Gameplay Clip Marketability:** A 3-5 second muted capture of the Golden Demo Level communicates the core hook and tactile satisfaction cleanly.

Verdict rules:
- `PASS`: All 4 criteria verified with build capture/playtest evidence -> proceed to Stage 5/6.
- `ITERATE`: Core hook is promising, but 1+ criteria fail -> refine Stage 4/5 on Level 1 only (no level-count expansion).
- `PIVOT`: Hook fails after focused iteration -> return to Phase 1 (Stage 1-2) with a new hook.
- `KILL`: Core premise fails validation -> archive findings and stop before Production spend.

---

## Stage 5 - Core Feel & Tactile Polish (Phase 4 -> 5)

Polish Level 1's tactile feel before duplicating any level mechanics:

- **Input Responsiveness:** Tune input buffering, coyote time, drag snapping / deadzone tolerances, and cancel windows so player intent registers reliably without sluggishness.
- **Kinetic Weight & Juice:** Tune anticipation, contact freeze/hitstop, directional trauma shake (with reduced-motion alternative), and settle curves per `game-feel` action cards.
- **Audio & Haptics Layering:** Pair primary actions, combos, and fail/win transitions with layered SFX and light platform haptics (while keeping gameplay 100% playable muted).
- **Frame Pacing Baseline:** Verify stable **60fps (1% low frame time `<= 16.67ms`)** on Level 1 under target mobile/web constraints before Stage 6 production.

---

## Stage 6 - Mass Production Content Factory Trio (Phase 5: Production)

Before producing **`>= 10` levels**, implement and verify the **Content Factory Trio** as local runnable commands emitting `VERIFY.md` Schema v2 evidence:

1. **Parametric Generator:**
   - Seeded, schema-driven generator producing level definitions from validated parameters and constraints.
   - Zero manual per-level coordinate hardcoding for bulk packs.
2. **Deterministic Solver / Bot:**
   - Executes against the entire generated level sequence (`1..N`).
   - Enforces **100% solvability** and **0% softlock rate** (every level either solves cleanly or terminates explicitly via valid fail state).
   - Emits per-level structural metrics: `min_moves`, `win_margin`, and `dead_end_rate`.
3. **Automated Difficulty Evaluator:**
   - Computes cognitive load and mechanical difficulty scores across the level sequence from solver outputs and board/entity complexity.
   - Enforces **sawtooth pacing** (`teach -> ramp -> peak -> breather`) across level clusters.
   - Automatically flags and blocks **churn-cliff difficulty spikes** prior to human QA and store submission.

Any level pack of `>= 10` levels without runnable solver and difficulty evaluator verification is `FAIL` at the Production gate.

---

## Stage 7 - Autonomous Agent Playtest & Visual Anomaly Sweep (Phase 6: Polish)

Drive a representative automated playthrough on the current build using managed browser/emulator sessions per [game-test-protocol.md](game-test-protocol.md):

1. **Mandatory State Journey:**
   `Boot -> Home -> FTUE -> Mid -> Hard -> Lose/Retry -> Rewarded Ad Return -> Pause/Resume`
2. **Multi-State & Multi-Resolution Screenshot Capture:**
   Capture phone portrait/landscape, tablet, and desktop/web viewports across active gameplay, modal/rewarded overlays, and pause/resume transitions.
3. **Automated Visual & Runtime Anomaly Sweep:**
   Fail the Polish gate if any of the following occur:
   - Frame hangs, infinite loading spinners, or unresponsive input locks;
   - Black screens, missing textures, or unstyled fallback fonts;
   - Clipped HUD/text, notch/safe-area overlap, or bottom-banner collision (`< 16px` clearance);
   - Unclickable controls or mis-scaled hitboxes across aspect ratios;
   - Low contrast / grayscale readability collapse;
   - FPS drops (`1% low` breach), unbounded memory growth, or uncaught console/runtime errors.
4. **Mandatory Android Emulator Release-Artifact Gate (Before Any Play Production Upload):**
   - NEVER upload an Android `.aab` or `.apk` to Google Play `production` (or promote to production) until the **exact signed release artifact** built for upload has been installed (via `bundletool build-apks --connected-device` + `install-apks` or exact release APK) and cold-booted on an Android Emulator (headless flags `-no-window -no-audio -no-boot-anim -no-snapshot-save`).
   - Observed evidence MUST confirm: (a) clean boot into Home and interactive gameplay, (b) zero `FATAL EXCEPTION`, native crash, uncaught WebView/JS error, or missing-asset 404 in `adb logcat`, (c) visually inspected `adb exec-out screencap -p` captures of Home and gameplay, and (d) clean emulator teardown (`adb emu kill`).
   - Static unit tests, `vite build`, and `game-craft-audit.mjs` are mandatory preconditions, NEVER substitutes for real release-artifact emulator runtime verification.

---

## Stage 8 - Launch, `$0` Web Validation Funnel, Soft Launch Profitability Matrix & Store Featuring Loop (Phase 7: Release & Sustain)

### 8.1 `$0` Web Validation Funnel (Before Paid UA)
Before spending `$1` on paid UA, ship a lean web slice via [game-store-compliance-2027.md](game-store-compliance-2027.md) Section 4 or run a tightly bounded Soft Launch:
- **Poki:** `<= 5-8 MB` initial payload (`PokiSDK` lifecycle hooks).
- **CrazyGames:** `<= 20 MB` recommended initial payload (`SDK v3` hooks).
- **itch.io / MS Store PWA:** zero-UA organic validation (`butler push` / PWA).
- Capture real player cohort telemetry: session completion, per-level drop-off funnel, rewarded opt-in behavior, and crash/error rates.

### 8.2 Profitability Unit-Economics Guard
Track the 5 core commercial health metrics in real cohort telemetry (label all unmeasured initial/benchmark numbers `target/hypothesis` until real cohort telemetry is observed):

| Metric | Measurement Source | Unmeasured Planning Anchor Rule |
|---|---|---|
| `D1 / D7 / D30 Retention` | Cohort analytics (GA4 / Firebase / Portal SDK) | Label all pre-launch thresholds as `target/hypothesis` |
| `Level Drop-off Funnel` | Per-level start/complete/fail/retry events | Identify churn cliffs (`>2x` baseline drop-off) for Stage 6 re-tuning |
| `Rewarded Opt-in Rate` | Ad placement impression/completion events | Label expected opt-in % as `target/hypothesis`; verify zero forced FTUE interstitials |
| `ARPDAU (Ads + IAP)` vs `CPI` | Ad revenue (`ad_revenue_ilrd`) + verified IAP (`iap_purchase`) vs UA cost | Label break-even `ARPDAU`, `CPI`, and `LTV` projections as `target/hypothesis` |
| `eCPM / Mediation Fill Parity` | AdMob/mediation console + `app-ads.txt` `DIRECT` audit | Verify `100%` bidder `DIRECT` lines and non-incomplete mediation setup |

### 8.3 Soft Launch Decision Matrix

| Decision | Observed Cohort Signal (Measured vs `target/hypothesis` Gate) | Required Next Action |
|---|---|---|
| **`SCALE`** | Real cohort `D1`/`D7` retention and `LTV > CPI` unit economics clear `target/hypothesis` thresholds with clean Vitals | Expand geos/creatives, increase UA prudently, prepare Store Featuring push |
| **`ITERATE CORE/LEVELS`** | `D1` retention or early FTUE/level funnel drops below `target/hypothesis` bar | Return to Stage 4-6: fix hook clarity, Level 1 feel, or solver/difficulty curve spikes |
| **`MONETIZE-TUNE`** | Real `D1`/`D7` retention meets `target/hypothesis` bar, but `ARPDAU` lags `CPI` | Tune rewarded placements, IAP value anchors, ad mediation bidding, and `app-ads.txt` parity |
| **`SUNSET`** | Core retention or unit economics fail to reach `target/hypothesis` floor after **2 failed iterate cycles** | Stop UA spend cleanly, document post-mortem learnings, reallocate team to next concept |

### 8.4 Store Featuring Loop
Execute Section 7 (**Store Featuring Readiness & Original IP Guard**) of [game-store-compliance-2027.md](game-store-compliance-2027.md) in parallel with release prep:
- Submit Apple App Store Featuring Nomination **6-8 weeks pre-launch**;
- Satisfy Apple and Google Play editorial native boosters (`UIScene`, Game Center / Play Games Services, Core Haptics, Adaptive/Dark/Tinted icons, In-App Events / Promotional Content);
- Hold Android Vitals strictly below Editorial ceilings (`Crash < 0.5%`, `ANR < 0.47%`) and ship `>= 5` localized target markets;
- **Permanent Google Play `VN` Production Exclusion:** Every Google Play `production` launch, promotion, or geo expansion MUST maintain permanent **Vietnam (`VN`) exclusion** in `Production -> Countries/regions` per [game-store-compliance-2027.md](game-store-compliance-2027.md) Section 6 (effective `2026-12-09`, all live and future titles) and submit any pending country removal change in `Publishing overview`.
- **Internal-First -> Immediate Production Release Sequence (Excluding `wood-block-puzzle-jewel`):** Effective `2026-12-12` for all existing and new non-wood games, ALWAYS upload the emulator-verified signed release artifact to **Internal Testing FIRST** (Google Play `internal` track / iOS TestFlight Internal) so the owner can download and test anytime, and then **immediately promote/submit straight to Production** in the same release flow without waiting for owner testing (checking active Play rollout status first). `wood-block-puzzle-jewel` Android stays strictly `internal`-only.
