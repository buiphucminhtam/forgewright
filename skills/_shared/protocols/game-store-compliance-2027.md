---
id: game-store-compliance-2027
title: Game Integrations and 2026-2027 Store Compliance Standard
summary: Canonical Capacitor 8.6.x AdMob/UMP/ATT/SSV, Play Billing 8/9, StoreKit 2, Firebase Analytics/Crashlytics, $0 web-portal shim matrix, Fastlane rollout/Deliverfile guards, Q Blocks track split, Vietnam Decree 147, 16 KB ELF, and EU DSA checklist.
status: active
version: 1.0.0
owners:
  - mobile-engineer
  - build-release-engineer
  - auto-publish
triggers:
  - capacitor
  - admob
  - storekit
  - play billing
  - fastlane
  - app-ads.txt
  - poki
  - crazygames
  - decree 147
  - 16 kb
used_by:
  - mobile-engineer
  - build-release-engineer
  - auto-publish
  - game-engineer
  - phaser4-engineer
  - threejs-engineer
related:
  - mobile-monetization
  - guardrail
  - game-studio-pipeline
  - commercial-game-factory
supersedes: []
superseded_by: null
---

# Game Integrations & 2026-2027 Store Compliance Standard

Complements [mobile-monetization.md](mobile-monetization.md). Any change touching IAP, billing, subscriptions, receipt validation, entitlements, or checkout remains mandatory **`HARD` and `DEEP`** per `kernel/SOLVE.md` and `kernel/VERIFY.md`.

---

## 1. Capacitor 8.6.x Wrapper, AdMob, UMP/ATT, SSV & `app-ads.txt` Parity

- **Wrapper Pin (`@capacitor/core@8.6.3`):** Keep `@capacitor/core`, `@capacitor/android`, `@capacitor/ios` aligned on `8.6.x` while `@capacitor-community/admob@8.5.1` and `@capacitor-firebase/*@8.6.0` target Capacitor 8. Do not upgrade to Capacitor 9 until monetization and telemetry plugins ship GA v9 support.
- **Fail-Closed Test/Empty Ad Unit Guard:** Release builds MUST reject empty ad unit IDs or Google demo IDs (`ca-app-pub-3940256099942544*`). Separate `.env.production` / build-time config from dev/test fixtures cleanly.
- **UMP + ATT Ordering & UX Guard:**
  1. Run Google UMP consent first (fail-open outside EEA/UK/CH; never pause D0 gameplay without required consent).
  2. Sequence iOS ATT prompt strictly **after** UMP and initial player value.
  3. Keep interactive HUD docks `>= 16px` clear of bottom banner overlays and reset collapsible banner state cleanly on replay.
- **AdMob SSV Callback Contract:** Verify ECDSA P-256 signatures against fetched AdMob public keys first. When AdMob Console sends its signed `"Verify URL"` GET probe (both `user_id` and `custom_data` absent), return `{ ok: true, verified: true, probe: true }` with **zero DB writes or reward grants**; reject partial probes (only one present) fail-closed with HTTP `403`.
- **`app-ads.txt` `DIRECT` Mediation Parity:** Host `/app-ads.txt` at the root developer domain linked in Play Console and App Store Connect returning HTTP `200` (no redirect loop). Every bundled ad SDK/bidder (`google.com`, `facebook.com`, `vungle.com`, `mintegral.com`, etc.) MUST have its matching `DIRECT` line; verify mediation bidder mappings are not left `Incomplete`.

---

## 2. Billing & Server Verification (`Play Billing v8+/v9`, `StoreKit 2`)

| Platform | Required Client API | Server-Side Verification & Entitlements |
|---|---|---|
| **Android (Google Play)** | **Play Billing Library `>= 8.0`** (`querySkuDetailsAsync` removed; use `queryProductDetailsAsync`, handle pending states; plan PBL 9 parity toward 2027) | Verify via Google Play Developer API + **RTDN (Cloud Pub/Sub)**; commit durable ledger grant **before** `acknowledge()` / `consume()`; revoke revoked/refunded purchases (`<= 120d` window). |
| **iOS (App Store)** | **StoreKit 2** (`Product`, `Transaction.currentEntitlements`, visible **Restore Purchases** button, in-app account deletion if accounts exist) | Verify **App Store Server Notifications v2** and transactions via cryptographic **JWS** validation (`SignedDataVerifier`); keep sandbox disabled (`APPLE_ALLOW_SANDBOX="false"`) in production workers. |
| **iOS Privacy Manifest** | `PrivacyInfo.xcprivacy` (Apple TN3181 bidirectional check) | If `NSPrivacyTracking` is `true`, `NSPrivacyTrackingDomains` MUST be non-empty; declare all Required Reason APIs used by native SDKs. |

---

## 3. Firebase Analytics (`value` + `currency` Pair) & Crashlytics

- **GA4 Pair & Reserved-Name Guard:**
  - Any `purchase` or monetization event carrying numeric `value` MUST also carry a 3-letter ISO-4217 `currency` code (`USD`, `EUR`, etc.). If parameter sanitization or truncation drops either `value` or `currency`, drop **both** so GA4 revenue reports never corrupt.
  - Avoid colliding with Firebase's auto-collected `ad_impression` and `in_app_purchase` names (log manual ILRD as `ad_revenue_ilrd` and validated client events as `iap_purchase`), and lint against `ga_*`, `firebase_*`, `google_*`, `session_number`, and PII (`email`, `adid`, `phone`, `receipt`).
- **14-Month Retention & Remote Config Disclosure:** Flip GA4 event data retention from the 2-month default to **14 months** at `$0`. If using Firebase Remote Config, disclose **Firebase Installation ID** collection in privacy policies and Play Data Safety, and CI-lint RC JSON payloads so boolean strings (`"true"`/`"false"`) never break typed integer parsers.
- **Crashlytics Symbol Upload:** Upload iOS `dSYM` archives and Android R8 `mapping.txt` for every release; monitor Android Vitals floors (Crash `< 0.3%` target / `<= 1.09%` Play ceil; ANR `< 0.15%` target / `<= 0.47%` Play ceil).

---

## 4. `$0` Web-Portal SDK Shim Matrix

Keep one engine-agnostic TypeScript bundle running across portals using defensive global checks (`globalThis.PokiSDK`, `globalThis.CrazyGames`, `globalThis.Telegram?.WebApp`):

| Portal / Store | SDK & Lifecycle Hooks | Bundle Cap & Policy Caveat |
|---|---|---|
| **Poki** | `PokiSDK.init()`, `gameLoadingFinished()`, `gameplayStart()`, `gameplayStop()`, `commercialBreak()`, `rewardedBreak()` | **`<= 5 MB` init advised (`<= 8 MB` target cap)**. **Open-web exclusivity warning:** standard Poki deals restrict open-web / embedded web portals (exempts native iOS/Android & Steam). |
| **CrazyGames (SDK v3)** | `SDK.game.loadingStart/Stop()`, `gameplayStart/Stop()`, `happytime()`, `SDK.ad.requestAd(...)` | **`<= 20 MB` recommended (`<= 50 MB` hard init cap)**, `<= 250 MB` / `<= 1,500` files total via progressive loading. |
| **itch.io** | Pure HTML5 / zero-SDK fallback (`index.html` at archive root) | Upload via CLI **`butler push <dir> user/game:html5`** for delta streaming past browser zip caps. |
| **Microsoft Store** | PWA (PWABuilder) or Electron Win32/MSIX | **`$0` individual developer registration**; verify offline assets and controller/window scaling. |
| **Telegram Mini Apps** | `@telegram-apps/sdk` (`ready()`, `expand()`, `HapticFeedback`, Stars/TON boundaries) | Keep initial WebView payload lean (`<= 8-20 MB` progressive); guard non-Telegram browsers safely. |

```typescript
export interface WebPortalBridge {
  loadingDone(): void;
  gameplayStart(): void;
  gameplayStop(): void;
  happytime(): void;
}

export function createWebPortalBridge(): WebPortalBridge {
  const cg = (globalThis as { CrazyGames?: { SDK?: { game?: Record<string, () => void> } } }).CrazyGames?.SDK?.game;
  const poki = (globalThis as { PokiSDK?: Record<string, () => unknown> }).PokiSDK;
  return {
    loadingDone: () => {
      cg?.loadingStop?.();
      void poki?.gameLoadingFinished?.();
    },
    gameplayStart: () => {
      cg?.gameplayStart?.();
      poki?.gameplayStart?.();
    },
    gameplayStop: () => {
      cg?.gameplayStop?.();
      poki?.gameplayStop?.();
    },
    happytime: () => {
      cg?.happytime?.();
    },
  };
}
```

---

## 5. Fastlane Hazards, Store Assets Auto-Refresh & Split-Track Template

### 5.1 Fastlane `supply` Auto-Complete Rollout & `Deliverfile` `screenshots_path` Guards

- **`supply` Auto-Complete Rollout Hazard:** Calling `upload_to_play_store` with default `release_status: "completed"` on a track that already has an active staged rollout can auto-complete rollout to `100%`, and calling it on a brand-new draft Play app fails unless `release_status: "draft"`.
  - Query `androidpublisher/v3` track state before uploading binaries.
  - For staged production rollouts, explicitly compute `in_progress = rollout < 1.0`, pass `release_status: in_progress ? "inProgress" : "completed"`, and pass `rollout` only when `in_progress`.
  - For metadata/screenshot-only refreshes, explicitly pass `skip_upload_aab: true`, `skip_upload_apk: true`, `skip_upload_changelogs: true`, and isolate from production promotion.
- **`Deliverfile` `screenshots_path` Hazard:** Verify `fastlane/Deliverfile` explicitly sets `screenshots_path("./fastlane/screenshots")` (matching the real generated screenshot directory) and check `overwrite_screenshots` + locale folder parity so old screenshots do not linger on App Store Connect.

### 5.2 Store Assets & ASO Metadata Auto-Refresh Checklist (On Major Visual Refactors)

Triggered before production release after any major art overhaul, engine migration, UI redesign, or core-loop revamp:
- [ ] `512x512` 32-bit PNG Google Play icon + adaptive icon (`foreground`, `background`, `monochrome` safe zone).
- [ ] `1024x1024` opaque PNG iOS AppIcon (no alpha channel).
- [ ] `1024x500` Google Play feature graphic matching current in-game visuals.
- [ ] Real in-game screenshots across Android phone, 7-inch/10-inch tablet, iPhone (6.7/6.9-inch), and iPad (13-inch).
- [ ] `15-30s` 60fps gameplay preview video (`xcrun simctl io booted recordVideo` on iOS Simulator or headless Android capture).
- [ ] Localized ASO metadata (zero literal em/en dashes, iOS keywords `<= 100` UTF-8 bytes checking multi-byte diacritics).

### 5.3 Q Blocks (`wood-block-puzzle-jewel`) Platform-Split Template

```yaml
# Canonical platform-split policy template for primary revenue titles
release_policy:
  android:
    max_allowed_track: "internal"   # Non-overridable fail-closed lock; manual owner promotion only
    allow_production_auto_ship: false
  ios:
    eligible_track: "production"    # Authorized via Xcode Cloud release/ios-* tag after compliance pass
    phased_release: true
  unknown_or_unspecified_platform: "internal"  # Fail closed
```

### 5.4 Mandatory Android Emulator Release-Artifact Verification Gate

Before ANY Google Play `production` upload or promotion:
1. Extract and install the **exact signed release `.aab`** built for upload onto an Android Emulator (`bundletool build-apks --connected-device` + `install-apks`, headless flags `-no-window -no-audio -no-boot-anim -no-snapshot-save`).
2. Cold-launch the app, enter active gameplay, capture `adb logcat -d`, and confirm **0 `FATAL EXCEPTION`, 0 native crashes, 0 uncaught WebView/JS errors, and 0 missing-asset 404 errors**.
3. Capture and visually inspect `adb exec-out screencap -p` screenshots of both Home and active gameplay, then shut down the emulator cleanly (`adb emu kill`).
4. Missing emulator verification on the exact release artifact is a hard `FAIL` blocker for production upload.

---

## 6. Regional & 2026-2027 Mandatory Compliance Checks

1. **Permanent Google Play Vietnam (`VN`) Production Exclusion & Vietnam Decree 147/2024/ND-CP:** Effective `2026-12-09`, as a permanent standing studio directive across all live and future titles and releases, EVERY app published or live on Google Play `production` MUST exclude **Vietnam (`VN`)** in `Production -> Countries/regions`. Before any Google Play `production` launch, promotion, or geo expansion, verify `VN` is excluded in `Production -> Countries/regions` and submit any pending country removal change in Play Console `Publishing overview` (`Send changes for review`). Additionally, per Vietnam Decree 147/2024/ND-CP, any game distributed in Vietnam without a Vietnamese corporate entity and G1-G4 license (plus local phone verification and minor playtime caps) MUST geo-exclude Vietnam (`VN`) on both Google Play and App Store Production availability.
2. **Android 16 KB ELF Page Alignment (Mandated API 35+ through Feb 2027+):** Recompile all native `.so` binaries with NDK `r27+` (`--page-size=16384`) and AGP `>= 8.5.1`, and verify every 64-bit `.so` in the `.aab` passes `PT_LOAD p_align >= 0x4000` (`readelf -l`). Ensure `targetSdkVersion >= 36`.
3. **EU Digital Services Act (DSA) Trader Status:** Apple App Store EU trader enforcement has been active since Feb 2025; Google Play Console EU DSA trader declaration enforcement runs through **Feb 2027**. Ensure verified legal address/contact trader status is declared before EU availability checks fail.

---

## 7. Store Featuring Readiness & Original IP Guard (Apple & Google Editorial)

- **Original IP & Visual Craft Gate:** Run an explicit Apple Guideline `4.1(a)` and trademark clearance check on game title, subtitle, keywords, character silhouettes, and store art. Never ship flat SVG files or low-craft geometric vector placeholders as App Icon, Feature Graphic, or Store Key Art; verify rendered icons and screenshots match live gameplay and approved Style DNA.
- **Apple App Store Editorial Boosters:** Adopt `UIScene` lifecycle (`UIApplicationSceneManifest`, iOS 26/27 ready), opaque `1024x1024` + Dark/Tinted icon support, Game Center, Core Haptics, iPad/120Hz responsiveness, Sign in with Apple (if accounts exist), In-App Events, and submit the App Store Featuring Nomination 6-8 weeks pre-launch.
- **Google Play Editorial & Excellence Boosters:** Enforce 16 KB ELF alignment, Android Vitals Crash `< 0.5%` and ANR `< 0.47%`, Adaptive Icon, tablet/foldable resizeability, Play Games Services, Promotional Content cards, and Google Play Indie Games Showcase eligibility.
- **Global Store Reach:** Localize store listing and core HUD into `>= 5` target markets (zero em/en dashes, UTF-8 byte-checked iOS keywords `<= 100` bytes) and ship a crisp 15-30s 60fps gameplay preview video.
