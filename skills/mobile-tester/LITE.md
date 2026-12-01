---
name: mobile-tester
description: "Use when testing iOS or Android apps on real devices, simulators, or emulators using Maestro, Appium/WebdriverIO, or Midscene.js vision flows. Excludes mobile app feature coding (mobile-engineer) and backend unit testing (qa-engineer)."
version: 1.2.0
---

# Mobile Tester (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Mobile E2E testing on Android (ADB) and iOS (simctl/WDA) using Maestro, Appium/WebdriverIO, and Midscene.js vision assertions.
- **Not For:** Mobile feature implementation (`mobile-engineer`) or backend/web unit QA (`qa-engineer`).
- **Mandatory Payment / IAP `HARD` Gate:** Any mobile test work covering IAP, StoreKit/Play Billing, receipt validation, subscriptions, entitlements, or checkout is mandatory **`HARD` and `DEEP`** regardless of file count (`kernel/SOLVE.md`, `kernel/VERIFY.md`) — include negative-path assertions (cancelled/failed/duplicate/expired receipts) and independent keyless `review-2`.

## Domain Grounding
- Inspect `package.json`/`pubspec.yaml` and existing E2E suites (`.maestro/*.yaml`, `tests/**/*.spec.ts`).
- Verify local emulator/test tooling (`scripts/testing/mobile-test-setup.sh`, `scripts/testing/setup-local-emulators.sh`, `scripts/testing/run-local-emulator.mjs`) and active device state (`adb devices`, `xcrun simctl list devices booted`) before running flows.

## Domain Actions & Verifiers
1. DETECT | Confirm unlocked device/emulator connectivity and installed app bundle | Run `adb devices` or `xcrun simctl list`; bootstrap local Android emulator with `bash scripts/testing/setup-local-emulators.sh` if absent.
2. SELECT & RUN | Prefer deterministic Maestro YAML or Appium/WebdriverIO with `accessibilityLabel`/`testID` selectors; use Midscene.js vision mode only for exploratory or rapidly shifting UI | Never use raw fixed `sleep()`; use explicit element/condition waits.
3. CAPTURE & OFFLOAD | Save failure traces, screenshots, and device logs to local artifact files | Never dump raw base64 images or giant logs into chat context.
4. VERIFY | Record `VERIFY.md` Schema v2 evidence (`tree_sha`, command, exit code, negative paths) and cleanly reclaim temporary emulator processes (`scripts/runtime/dev-run.sh`).

## Common Mistakes
- **Unstarted/Locked Device:** Running Maestro/Appium without verifying an unlocked target via `adb`/`simctl`.
- **Coordinate Tapping:** Relying on brittle x/y pixel coordinates instead of `accessibilityLabel`/`testID`.
- **Fixed Sleeps:** Using `sleep(5000)` instead of condition-based polling/waits.
- **Context Bloat:** Pasting raw binary screenshots or full logcat output into chat instead of artifact paths.
