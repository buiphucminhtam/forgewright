---
name: auto-publish
description: "Use for automated iOS and Android app-store builds, signing checks, TestFlight distribution, Google Play internal/production tracks, and EAS or Fastlane release automation."
version: 2.0.0
---

# Auto Publish (LITE)

## Scope & Exclusions
Own mobile store packaging, signing verification, and automated store submission via EAS or Fastlane (TestFlight, App Store Connect, Google Play Console). **Not for** local CI pipeline architecture (`devops`), game multi-platform engine builds (`build-release-engineer`), or in-app purchase server verification (`mobile-monetization.md`).

## Release & Credential Gate
- Publishing/submission is an external release action (`guardrail.md` Rule 4 — `ESCALATE`): require explicit user approval and verified local preflight before uploading binaries to live or production tracks.
- Never hardcode keystores, signing certs, or store API keys in `Fastfile`, `eas.json`, or source files; inject secrets only via environment/vault bindings.
- Load [game-store-compliance-2027.md](../_shared/protocols/game-store-compliance-2027.md) for Fastlane `supply`/`Deliverfile` guards, Q Blocks `internal` Android vs `production` iOS split, ASO Auto-Refresh, VN Decree 147, 16 KB ELF, and EU DSA checks.

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Mobile framework & build tooling | Read `package.json`, `eas.json`, `ios/Fastfile`, `android/Fastfile` | ... | Verified Expo/RN/native stack and configured lanes/profiles |
| CLI & local toolchain readiness | Run `eas --version` / `fastlane --version` as applicable | ... | Observed CLI versions or `UNVERIFIED` blocker |
| Version/build numbers & signing config | Inspect `app.json`/`Info.plist`/`build.gradle` and env var names | ... | Confirmed incremented build numbers and non-secret env bindings |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. PREFLIGHT | Local build, lint, tests, and version bump (`CFBundleVersion` / `versionCode`) | Confirm green local compile/tests and unique monotonically incremented build number before touching remote build queues.
2. SIGN & CONFIG | Provisioning profiles, keystores, and store API key env refs | Validate lane/profile config (`eas build:configure` or Fastlane dry-run/validation) with zero plaintext credentials.
3. BUILD & SUBMIT | Target track (internal/TestFlight first; production only with explicit approval) | Execute build/upload command, verify store receipt/build ID, and report `available_to_testers` separately from device install verification.

## Common Mistakes
- Uploading without bumping `versionCode` / `CFBundleVersion` (guaranteed store rejection).
- Pushing directly to production tracks without verifying internal/TestFlight artifacts first.
- Triggering remote EAS/Fastlane builds on code that fails local typecheck/compile.
- Committing `.p12`, `.jks`, or App Store Connect `.p8` keys into the repository.
