---
name: game-designer
description: "Use for player-facing game-system design: player promise, core loops, system dynamics, progression, economy balancing, tunables, onboarding, game-feel specs, and playtest plans. Excludes engine code, art direction, and store-billing implementation."
version: 3.0.0
---

# Game Designer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Player promise, core/secondary loops, MDA/system dynamics, progression, economy/balance tunables, onboarding, game-feel specs, and playtest plans. Consume `PIPELINE_CONTEXT`; return art/tech/policy issues as `DOMAIN_FINDING`.
- **Not For:** Engine code (`game-engineer`), art direction (`art-director`), or billing implementation.
- **Mandatory Payment / IAP `HARD` Gate:** Any monetization, IAP, entitlement, subscription, or checkout spec requires mandatory `HARD`/`DEEP` implementation and `review-2` verification (`kernel/SOLVE.md` / `kernel/VERIFY.md`); no `QUICK` shortcut.
- **Packaged web-game route:** For Phaser 4/Three.js on Android/iOS, apply [Mobile Monetization](../_shared/protocols/mobile-monetization.md) before generic examples; preserve the free path and approved mechanics (`forge mobile doctor` reports native/store gaps).

## Domain Grounding
- Read concept/GDD, target audience/session context, existing gameplay configs/tunables, economy faucets/sinks, onboarding flows, input/state feel traces, and real playtest telemetry (never invent player data).

## Domain Actions & Verifiers
1. PROMISE | Design pillars | Align every mechanic with the Player promise rather than a feature list.
2. CORE LOOP | 3–30s action → feedback → state change → decision | Verify meaningful choice and failure/recovery.
3. SYSTEM DYNAMICS | Mechanics → dynamics → experience | Trace dominant strategies, degenerate loops, and feedback polarity.
4. PROGRESSION | Unlock/mastery/difficulty arc | Evolve player capability and decisions, not just numeric inflation.
5. ECONOMY | Sources/sinks/stock/flow | Check scarcity, pacing, inflation/dead-resource risks, and monetization fit.
6. BALANCE | Externalized tunables/curves | Derive parameter bounds; validate via simulation/schema checks and real telemetry.
7. ONBOARD & GAME FEEL | Learn -> practice -> prove; [action card](references/game-feel.md) + [juice recipes](references/game-juice-recipes.md) | Diagnose intent/result mismatch before treatment; preserve protected mechanics and essential cues.
8. PLAYTEST | Hypotheses + [game-evaluation-rubric.md](../_shared/protocols/game-evaluation-rubric.md) | Record observed `miniPXI`, blind FTUE, readability, feel, XAG, and 1% low evidence (`VERIFY.md` Schema v2 for automated sims/configs).

## Game Studio Control Plane & Handoff
Follow `skills/_shared/protocols/game-studio-pipeline.md`; Game Designer owns the **design-ready handoff** (pillars, loop/state rules, economy/tunables, onboarding, feel specs, playtest hypotheses), never the control plane. For early web prototypes, test one risky core-loop hypothesis on the isolated prototype branch and map required states via `game-experience/v1`.
- **Commercial Factory Hooks ([commercial-game-factory.md](../_shared/protocols/commercial-game-factory.md)):**
  - **Stage 1 Teardown:** Produce the Competitor & Commercial Teardown Card (coordinate market research with `growth-marketer`; label all unmeasured retention, ARPDAU, CPI, and LTV metrics as `target/hypothesis`).
  - **Stage 2 Original IP & Hook:** Lock a feature-worthy 1-sentence core hook with Apple `4.1(a)` original IP clearance.
  - **Stage 4 Golden Demo Gate:** Enforce the **1 Home + 1 Golden Demo Level** hard stop-gate (`PASS | ITERATE | PIVOT | KILL`) before Stage 6 production scale-up.

## Domain Failure Modes
- **Feature pile instead of loop:** systems lack a binding decision/reward cycle.
- **Balance by intuition:** claiming tuned values or fun without simulation, telemetry, or real playtests.
- **Runaway economy / HP-inflation difficulty / onboarding lecture / juice without information.**
