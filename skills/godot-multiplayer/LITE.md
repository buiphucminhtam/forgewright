---
name: godot-multiplayer
description: "Use for Godot 4 multiplayer networking: ENet/WebSocket/WebRTC topologies, MultiplayerSpawner, MultiplayerSynchronizer, server-authoritative RPCs, client prediction, and lobbies. Excludes single-player Godot architecture (godot-engineer)."
version: 2.0.0
---

# Godot Multiplayer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Godot 4 multiplayer networking (ENet/WebSocket/WebRTC), `MultiplayerSpawner`, `MultiplayerSynchronizer`, server-authoritative `@rpc` contracts, client prediction/reconciliation, and lobby lifecycles.
- **Not For:** Single-player Godot gameplay/shaders (`godot-engineer`) or live-ops backend telemetry (`liveops-engineer`).

## Domain Grounding
- Read `project.godot` (Godot 4.x version, autoloaded network managers) and inspect existing `SceneReplicationConfig`, `@rpc` annotations, and `MultiplayerSpawner` scene lists.
- Confirm target topology (dedicated server vs listen-server, ENet vs WebSocket/WebRTC) before editing authority paths.

## Domain Actions & Verifiers
1. AUDIT | `SceneReplicationConfig` and synced properties | Replicate only minimal authoritative state at appropriate intervals; avoid syncing raw cosmetic/derived state every tick.
2. AUTHORIZE | Server-authoritative `@rpc` handlers | Validate `multiplayer.get_remote_sender_id()` against node authority and clamp/validate all client inputs on the server (clients send intents, never direct health/position mutations).
3. REPLICATE | `MultiplayerSpawner` spawn lists and `MultiplayerSynchronizer` paths | Verify dynamic spawn/despawn propagates deterministically to late joiners and disconnects clean up peer-owned nodes and signal subscriptions.
4. VERIFY | Headless multi-peer integration tests + negative-path spoofed-RPC rejection tests | Record `VERIFY.md` Schema v2 evidence (`tree_sha`, negative paths); authority/concurrency changes carry `HARD` escalation and require independent `review-2` when touching security/ordering boundaries.

## Common Mistakes
- **Client-Authoritative RPCs:** Allowing `@rpc("any_peer")` to mutate authoritative state without verifying `get_remote_sender_id()` and bounds.
- **Dangling Peer Callbacks:** Leaving `peer_connected`, `peer_disconnected`, or `server_disconnected` signals connected after scene teardown.
- **Reliable-Channel Flooding:** Sending high-frequency movement/input updates over reliable TCP/ENet channels instead of `unreliable_ordered`.
