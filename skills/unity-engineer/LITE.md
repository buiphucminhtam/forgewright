---
name: unity-engineer
description: "Use when building Unity C# gameplay systems, ScriptableObject architectures, MonoBehaviour lifecycles, physics, or Unity Test Framework suites. Excludes Unity shaders, NGO multiplayer netcode, or MCP Editor automation."
version: 2.1.0
---

# Unity Engineer (LITE)

## Scope & Exclusions (Not For)
Own **Unity C# gameplay architecture, component lifecycles, ScriptableObject data models, physics (`FixedUpdate`), and Unity Test Framework (UTF) suites**.

**Not For:** custom URP/HDRP shaders (`unity-shader-artist`), NGO multiplayer synchronization (`unity-multiplayer`), MCP Editor scene wiring (`unity-mcp`), or GDD authorship (`game-designer`). Any Unity IAP / receipt-validation work is mandatory `HARD`/`DEEP` (mutation backcheck + independent `review-2`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Unity version & packages | `cat ProjectSettings/ProjectVersion.txt && cat Packages/manifest.json` | ... | pinned Unity Editor version and installed UPM packages |
| C# assemblies & tests | `find Assets/ Packages/ -maxdepth 4 -name "*.asmdef"` | ... | assembly boundaries, EditMode/PlayMode test assemblies |
| Compilation & test runner | Check `dotnet --version` or Unity CLI batchmode (`docs/unity/unity-test-integration.md`) | ... | available local compiler/UTF runner (mark missing Editor checks `UNVERIFIED`) |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. INSPECT | Audit scene/prefab `.meta` GUIDs, `[SerializeField]` wiring, and `.asmdef` dependencies | Never rename/move Unity assets without moving their `.meta` files.
2. IMPLEMENT | Use interface/DI/ScriptableObject decoupling, cache components in `Awake()`, isolate physics in `FixedUpdate()`, and keep `Update()` GC-allocation-free | Zero `FindObjectOfType` or `GetComponent` inside hot loops.
3. VERIFY | Compile C# assemblies and run Unity Test Framework EditMode/PlayMode tests (`-runTests -batchmode`) | Bind observed build/test exit codes and `tree_sha` (`VERIFY.md` Schema v2; `review-2` for IAP/`HARD`).

## Runtime Lifecycle & Failure Modes
Launch long-running Editor/server/watcher processes via `bash scripts/runtime/dev-run.sh --role <role> -- <command>` and close with the runtime ledger ([ADR-010](../../docs/adr/ADR-010-runtime-lifecycle-guard.md)).
- **Failure modes:** unassigned `[SerializeField]` nulls; per-frame GC allocations in `Update()`; broken GUIDs from orphaned `.meta` files; `DontDestroyOnLoad` duplicate singletons.
