---
name: roblox-engineer
description: "Use when building Roblox experiences in Luau, Rojo project trees, server-authoritative RemoteEvents, DataStore persistence, or Roblox MarketplaceService IAP. Excludes Unity/Unreal/web game engines or game-design GDD authorship."
version: 2.1.0
---

# Roblox Engineer (LITE)

## Scope & Exclusions (Not For)
Own **Roblox Luau implementation, Rojo sync architecture, server-authoritative networking (`RemoteEvent`/`RemoteFunction`), DataStore persistence, and Roblox monetization**.

**Not For:** Unity/Unreal/Godot/web engines, high-level game-economy design (`game-designer`), or trusting client-submitted damage/currency/inventory payloads.

**Mandatory Payment/IAP `HARD`/`DEEP` Gate:** Any task touching `MarketplaceService`, `ProcessReceipt`, Game Passes, Developer Products, Robux entitlements, or virtual currency purchases is **mandatory `HARD` and `DEEP`** regardless of file count (`kernel/SOLVE.md`, `kernel/VERIFY.md`). Require server-side receipt validation, idempotent `PurchaseId` persistence before returning `Enum.ProductPurchaseDecision.PurchaseGranted` (`NotProcessedYet` on persistence failure), controlled mutation/backcheck, and independent keyless `review-2`.

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Rojo tree & Luau config | `cat default.project.json` (and `selene.toml`/`stylua.toml` if present) | ... | verified `ServerScriptService`/`ReplicatedStorage` partition map |
| Networking & IAP surface | `rg -n "RemoteEvent\|RemoteFunction\|ProcessReceipt\|DataStore" src/` | ... | audited client-server entrypoints and receipt handlers |
| Local Luau tooling | Check `rojo --version`, `selene --version`, `stylua --version`, or TestEZ runner | ... | available deterministic linters/tests (mark missing Studio checks `UNVERIFIED`) |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. PARTITION & AUTHORITY | Separate server (`ServerScriptService`) from client (`StarterPlayerScripts`); validate every `OnServerEvent` argument type, range, cooldown, and ownership server-side | Reject client-authoritative state mutations.
2. IMPLEMENT | Author typed Luau (`--!strict`), delta-time-scaled `RunService.Heartbeat`/`RenderStepped` loops, and tracked connection cleanup (`Janitor`/`Trove`/disconnect on `Destroying`) | Zero leaked `RBXScriptConnection`s or unguarded `DataStore` calls (wrap in `pcall` + retry/session lock).
3. VERIFY | Run `rojo build`, `selene`, `stylua --check`, and TestEZ / Luau unit tests (covering exploit/invalid-payload negative paths) | Bind observed exit codes, `tree_sha`, `output_sha256`, and `negative_path_bindings` (`VERIFY.md` Schema v2; `review-2` for IAP/`HARD`).

## Failure Modes
Client-authoritative damage/currency exploits; non-idempotent `ProcessReceipt` double-granting Robux items; frame-rate-dependent movement ignoring `dt`; dangling `RBXScriptConnection` memory leaks; unhandled DataStore throttling/data loss.
