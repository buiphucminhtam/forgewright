---
name: unreal-engineer
description: "Use when building Unreal Engine C++ and Blueprint gameplay systems, GAS abilities, Enhanced Input, Actor/Component lifecycles, or UBT builds. Excludes Unreal multiplayer replication, Niagara/HLSL shaders, or Unity/Godot engines."
version: 2.1.0
---

# Unreal Engineer (LITE)

## Scope & Exclusions (Not For)
Own **Unreal Engine C++/Blueprint gameplay architecture**: Actor/Component lifecycles, Gameplay Ability System (GAS), Enhanced Input, DataTables, GC-safe UObject ownership, and Unreal Build Tool (UBT) modules.

**Not For:** dedicated-server replication/RPCs (`unreal-multiplayer`), Niagara/Material Editor/HLSL shaders (`unreal-technical-artist`), or non-Unreal engines.

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Unreal project & modules | `find . -maxdepth 3 \( -name "*.uproject" -o -name "*.Build.cs" \)` | ... | verified UE engine version, modules, and plugin dependencies |
| C++ source & reflection | `find Source/ -maxdepth 4 \( -name "*.h" -o -name "*.cpp" \) 2>/dev/null \|\| true` | ... | discovered UCLASS/USTRUCT headers and `.generated.h` layout |
| Local UBT / test tooling | Check `UnrealBuildTool` / `UnrealEditor-Cmd` availability in workspace/env | ... | available compiler/automation runner (mark absent UE toolchain `UNVERIFIED`) |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. C++/BP BOUNDARY | Keep per-frame `Tick`, math, and state machines in C++; expose designer config via `UPROPERTY`/`UFUNCTION`/`UDataAsset` | Keep `#include "<Class>.generated.h"` strictly as the final header include.
2. MEMORY & TICK SAFETY | Track every `UObject*` reference with `UPROPERTY()` (`TObjectPtr<T>`) or `TWeakObjectPtr<T>`; scale all `Tick(float DeltaTime)` kinematics by `DeltaTime` and disable `bCanEverTick` when unused | Zero raw unguarded `UObject*` pointers.
3. VERIFY | Compile via Unreal Build Tool (`Build.sh`/UBT) and run Unreal Automation Tests (`UnrealEditor-Cmd ... -ExecCmds="Automation RunTests ..."`) | Bind observed build/test exit codes and `tree_sha` (`VERIFY.md` Schema v2; mark Editor-only checks `UNVERIFIED` if UE binaries are unavailable locally).

## Failure Modes
Raw `UObject*` pointers missing `UPROPERTY()` causing GC dangling-pointer crashes; `#include` directives placed after `.generated.h` breaking UHT; FPS-dependent `Tick()` ignoring `DeltaTime`; heavy per-frame logic trapped in Blueprint Tick.
