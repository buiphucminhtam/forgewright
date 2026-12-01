---
name: unity-multiplayer
description: "Use when implementing Unity multiplayer networking with Netcode for GameObjects (NGO), Relay/Lobby, server-authoritative NetworkVariables, RPCs, client prediction, or lag compensation. Excludes single-player Unity logic or shaders."
version: 2.1.0
---

# Unity Multiplayer (LITE)

## Scope & Exclusions (Not For)
Own **Unity multiplayer networking**: Netcode for GameObjects (NGO) / Mirror / Photon state synchronization, server-authoritative `NetworkVariable`s, validated `ServerRpc`/`ClientRpc` flows, client prediction, lag compensation, and Relay/Lobby integration.

**Not For:** single-player Unity gameplay (`unity-engineer`), custom shaders (`unity-shader-artist`), or non-Unity engines. Networking authority/concurrency changes carry `HARD` signals (`kernel/ESCALATE.md`) and require deterministic desync/rejection tests.

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Networking packages pinned | `rg -n "netcode\|transport\|relay\|lobby\|mirror\|photon" Packages/manifest.json` | ... | verified networking library and transport versions |
| NetworkManager & prefabs | `find Assets/ -maxdepth 5 \( -name "*NetworkManager*" -o -name "*NetworkPrefabs*" \)` | ... | discovered NetworkManager config and registered network prefabs |
| Authority & RPC surface | `rg -n "ServerRpc\|ClientRpc\|NetworkVariable" Assets/` | ... | audited RPC entrypoints and write-permission declarations |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. AUTHORITY & TOPOLOGY | Enforce server write permission on gameplay state (health, inventory, currency, position); validate all `ServerRpc` inputs, ownership, cooldowns, and bounds server-side | Reject client-authoritative mutations.
2. SYNC & PREDICTION | Use `NetworkVariable<T>` with delta compression/quantization for continuous state; reserve RPCs for discrete events; implement reconciliation on server correction | Unsubscribe all `OnValueChanged` listeners inside `OnNetworkDespawn()`.
3. VERIFY | Run Unity Test Framework Netcode tests (multi-instance host+client integration + unauthorized-RPC/invalid-payload negative paths) and measure bandwidth under simulated latency/packet loss | Bind observed test outputs, `tree_sha`, and `negative_path_bindings` (`VERIFY.md` Schema v2; mark live multi-client checks `UNVERIFIED` if Editor/PlayMode runner is absent).

## Failure Modes
Client-authoritative damage/position/inventory; per-frame `ServerRpc` spam in `Update()`/`FixedUpdate()`; dangling `OnValueChanged` delegates leaking after despawn; missing network-prefab registration; testing only on 0ms localhost latency.
