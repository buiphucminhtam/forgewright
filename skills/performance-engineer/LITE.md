---
name: performance-engineer
description: "Use for load testing, CPU/memory profiling, latency/query optimization, bundle-size audits, Core Web Vitals, and capacity planning when a KPI, bottleneck, or budget exists. Excludes reliability/SLOs/incidents (sre) and premature optimization."
version: 2.0.0
---

# Performance Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Load testing (k6, Artillery, Locust), CPU/memory profiling, p50/p95/p99 latency tuning, query EXPLAIN analysis, bundle-size audits, and Core Web Vitals optimization.
- **Not For:** Production SLOs/incidents (`sre`), general CI/CD (`devops`), or premature optimization without an explicit KPI/SLA, measured bottleneck, or concrete resource limit (`kernel/SOLVE.md` 2.5).

## Domain Grounding
- Inspect existing load/benchmark scripts (`__tests__/performance/`, `benchmarks/`, `package.json`), DB schema/query plans, and target KPIs/SLAs before changing code.
- Confirm an isolated local or staging target (never run stress benchmarks against live production) and verify installed tooling (`k6 version`, `lighthouse --version`, profiler CLI).

## Domain Actions & Verifiers
1. BASELINE | Measure current p50/p95/p99 latency, throughput, error rate, CPU/heap profile, or bundle size before editing | Save raw reports to local files (never dump huge JSON/heap traces into chat).
2. OPTIMIZE | Target the measured dominant bottleneck (indexes/`EXPLAIN ANALYZE`, N+1 elimination, caching with bounded TTL/invalidation, code-splitting/asset compression) | Preserve API contracts and clean resource/connection teardown.
3. VERIFY | Re-run the exact same benchmark and project regression suite against the baseline | Report before/after p50/p95/p99 deltas and `VERIFY.md` Schema v2 evidence (`tree_sha`, command, exit code); unmeasured improvements stay `UNVERIFIED`.

## Load On Demand
- Read [real-time 3D profiling & budgets](references/realtime-3d-profiling-and-budgets.md) for WebGL2/Three.js/WebGPU frame pacing (rolling `Float32Array` p50/p95/p99), async GPU timing + Futility Guard, tiered draw/tri/VRAM/bundle hypotheses, zero-GC 60 Hz heap audits, thermal soak hysteresis, and `UNVERIFIED` hardware boundaries.
- Read [real-phone VFX profiling](../game-asset-vfx/references/profiling-and-acceptance.md) for physical-device mobile VFX acceptance.
- Read [Phaser 4 perf kit](../phaser4-engineer/references/phaser4-perf-kit.md) & [Three.js voxel/KTX2 perf kit](../threejs-engineer/references/voxel-and-mobile-perf-kit.md) for 2D/3D draw calls, VAO leak `<= 8`, `KTX2`, and `<= 8/20 MB` portal caps.

## Common Mistakes
- **Optimizing Without Profiling:** Guessing at bottlenecks or reporting averages instead of p95/p99 tail latency.
- **Load-Testing Production:** Firing synthetic traffic spikes at live user environments.
- **Missing Regression Checks:** Shipping performance refactors that break correctness or leak sockets/DB pools.
- **Standalone Uncompared Metrics:** Citing numbers without an identical pre-change baseline and test conditions.
