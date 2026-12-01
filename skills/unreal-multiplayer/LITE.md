---
name: unreal-multiplayer
description: "Use when implementing Unreal Engine multiplayer replication, dedicated servers, GAS network prediction, validated Server/Client/Multicast RPCs, relevancy, or EOS/Steam sessions. Excludes single-player UE gameplay or shaders."
version: 2.1.0
---

# Unreal Multiplayer (LITE)

## Scope & Exclusions (Not For)
Own **Unreal Engine multiplayer architecture**: server-authoritative property replication (`DOREPLIFETIME` / `DOREPLIFETIME_CONDITION`), validated Server RPCs (`WithValidation`), GAS prediction, relevancy/bandwidth tuning, and dedicated server / session flows.

**Not For:** single-player UE gameplay (`unreal-engineer`), Niagara/Material shaders (`unreal-technical-artist`), or non-Unreal engines. Concurrency, ordering, and authority-boundary changes are `HARD` signals (`kernel/ESCALATE.md`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Unreal project & net modules | `find . -maxdepth 3 \( -name "*.uproject" -o -name "*Server.Target.cs" -o -name "*.Build.cs" \)` | ... | verified UE version, dedicated-server targets, and OnlineSubsystem plugins |
| Replication & RPC surface | `rg -n "ReplicatedUsing\|GetLifetimeReplicatedProps\|UFUNCTION\(Server\|NetMulticast" Source/` | ... | audited replicated properties, `HasAuthority()` checks, and RPC validators |
| Local build/test tooling | Check UBT / `UnrealEditor-Cmd` availability | ... | available compiler/network automation runner (mark absent UE toolchain `UNVERIFIED`) |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. REPLICATION | Mark gameplay state `UPROPERTY(Replicated)` / `ReplicatedUsing=OnRep_*` and register every property in `GetLifetimeReplicatedProps()` with appropriate `DOREPLIFETIME_CONDITION` | Set `bReplicates = true` and spawn gameplay actors authoritatively on the server (`HasAuthority()`).
2. VALIDATED RPCs | Require `UFUNCTION(Server, ..., WithValidation)` on state-mutating Server RPCs with strict bounds/cooldown checks in `_Validate` and authority enforcement in `_Implementation` | Avoid high-frequency `NetMulticast` spam in Tick.
3. VERIFY | Compile server/client targets and run UE Automation / PIE multi-client network tests (including invalid-RPC negative paths and simulated packet loss/latency) | Bind observed outputs, `tree_sha`, and `negative_path_bindings` (`VERIFY.md` Schema v2; `review-2` for `HARD` authority/concurrency changes).

## Failure Modes
Declaring `UPROPERTY(Replicated)` without `GetLifetimeReplicatedProps()`; unvalidated Server RPCs trusting client damage/inventory; spamming `NetMulticast` on Tick; omitting `HasAuthority()` guards; testing only at 0ms localhost latency.
