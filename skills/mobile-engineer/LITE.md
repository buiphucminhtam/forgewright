---
name: mobile-engineer
description: "Use when building cross-platform mobile apps with React Native, Expo, or Flutter: navigation, native modules, offline sync, iOS/Android builds, and store release prep. Excludes mobile E2E test execution (mobile-tester) and backend APIs."
version: 2.0.0
---

# Mobile Engineer (LITE)

## Scope & Exclusions (Not For)
- **Owns:** React Native, Expo, and Flutter mobile apps — screens, navigation, native modules, offline-first sync, safe-area/touch ergonomics (`>= 48px` targets), and EAS/Fastlane store builds.
- **Not For:** Mobile E2E test execution (`mobile-tester`), backend services (`software-engineer`), or web-only frontends (`frontend-engineer`).
- **Mandatory Payment / IAP `HARD` Gate:** Any code touching StoreKit, Google Play Billing, IAP, receipt validation, subscriptions, entitlements, or checkout is mandatory **`HARD` and `DEEP`** regardless of file count (`kernel/SOLVE.md`, `kernel/VERIFY.md`) — no `QUICK` escape; requires negative-path verification, mutation backcheck, and independent keyless `review-2`.
- **Load On Demand:** [game-store-compliance-2027.md](../_shared/protocols/game-store-compliance-2027.md) (Cap 8.6.x AdMob/UMP/ATT/SSV, `app-ads.txt` `DIRECT` parity, Play Billing 8/9, StoreKit 2, 16 KB ELF, EU DSA, VN Decree 147).

## Domain Grounding
- Inspect `package.json`/`app.json`/`pubspec.yaml`, native manifests (`ios/Podfile`, `android/build.gradle`), and `.forgewright/project-profile.json` to confirm framework versions and pinned native dependencies.
- Check local emulator readiness (`scripts/testing/setup-local-emulators.sh`, `adb devices`, `xcrun simctl list`) before running device builds.

## Domain Actions & Verifiers
1. AUDIT | Verify native module pins, SafeAreaView/notch handling, platform divisions, and environment-configured API endpoints (`10.0.2.2` for Android emulator loopback, never hardcoded `localhost`) | Confirm clean native config and zero credential leaks.
2. IMPLEMENT | Build mobile-native UI, offline-first state/sync, and accessible testIDs/`accessibilityLabel` hooks | Verify optimistic updates, retry queues, and keyboard/scroll ergonomics.
3. BUILD & RELEASE | Configure EAS/Fastlane signing, bundle targets, and secret segmentation | Verify local compile/lint/unit checks (`tsc`/`jest` or `flutter analyze`/`flutter test`) and local emulator runs (`bash scripts/testing/setup-local-emulators.sh`).
4. VERIFY | Record `VERIFY.md` Schema v2 evidence (`tree_sha`, exact command, exit code); manage Metro/emulators via `bash scripts/runtime/dev-run.sh --role <role> -- <cmd>` ([ADR-010](../../docs/adr/ADR-010-runtime-lifecycle-guard.md)).

## Common Mistakes
- **Hardcoded `localhost`:** Failing on Android emulators instead of using env-configured endpoints (`10.0.2.2`).
- **Unpinned Native Dependencies:** Floating Gradle/CocoaPods ranges breaking native builds.
- **Web CSS Assumptions:** Ignoring safe areas, keyboard avoidance, offline retries, or `48px` touch floors.
