import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import { auditGameRepo } from "../../scripts/ci/game-craft-audit.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../..");
const AUDIT_CLI = path.join(REPO_ROOT, "scripts/ci/game-craft-audit.mjs");

function makeTmpRepo(files = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fw-game-audit-"));
  for (const [rel, content] of Object.entries(files)) {
    const abs = path.join(dir, rel);
    fs.mkdirSync(path.dirname(abs), { recursive: true });
    if (Buffer.isBuffer(content)) fs.writeFileSync(abs, content);
    else fs.writeFileSync(abs, content, "utf8");
  }
  return dir;
}

function rulesSet(report) {
  return new Set(report.findings.map((f) => f.rule));
}

test("clean studio game repo passes all checks with zero warnings", () => {
  const dir = makeTmpRepo({
    "package.json": JSON.stringify({
      name: "clean-game",
      dependencies: { three: "^0.187.0", "@capacitor-community/admob": "^8.5.1" },
    }),
    ".env.production": "VITE_ADMOB_BANNER_ID=ca-app-pub-1111222233334444/5555666677\n",
    "public/app-ads.txt": "google.com, pub-1111222233334444, DIRECT, f08c47fec0942fa0\n",
    "src/scene.ts": [
      "import * as THREE from 'three';",
      "export function setupScene(scene: THREE.Scene) {",
      "  const hemi = new THREE.HemisphereLight(0xdff4ff, 0x3b4860, 1.05);",
      "  scene.add(hemi);",
      "  const geo = new THREE.BoxGeometry(1, 1, 1);",
      "  return () => geo.dispose();",
      "}",
      "export function update(dt: number) {",
      "  return dt * 0.5;",
      "}",
    ].join("\n"),
    "fastlane/Fastfile": [
      "upload_params = {",
      "  track: 'internal',",
      "  release_status: 'completed'",
      "}",
      "upload_to_play_store(upload_params)",
    ].join("\n"),
    "fastlane/Deliverfile": "screenshots_path('./fastlane/screenshots')\n",
    "AGENTS.md": `Kernel${String.fromCharCode(0x2014)}exempt\n`,
    "tests/ads.test.ts": "export const TEST_BANNER = 'ca-app-pub-3940256099942544/6300978111';\n",
  });

  try {
    const report = auditGameRepo(dir, { portal: "poki", strict: true });
    assert.equal(report.passed, true, JSON.stringify(report.findings, null, 2));
    assert.equal(report.failCount, 0);
    assert.equal(report.warnCount, 0);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("detects HemisphereLight flood, missing dispose, and hot-loop clone/console.log", () => {
  const dir = makeTmpRepo({
    "src/bad-scene.ts": [
      "const hemi = new THREE.HemisphereLight(0xffffff, 0x222222, 1.8);",
      "const leakyTarget = new THREE.WebGLRenderTarget(512, 512);",
      "function update(dt) {",
      "  console.log('frame', dt);",
      "  mesh.material.clone();",
      "}",
    ].join("\n"),
  });

  try {
    const report = auditGameRepo(dir);
    const rules = rulesSet(report);
    assert.equal(report.passed, false);
    assert.ok(rules.has("hemisphere-light-flood"));
    assert.ok(rules.has("gpu-dispose-missing"));
    assert.ok(rules.has("frame-loop-console-log"));
    assert.ok(rules.has("hot-loop-material-clone"));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("detects demo/empty AdMob IDs and missing app-ads.txt / mediation parity", () => {
  const dirNoFile = makeTmpRepo({
    "package.json": JSON.stringify({ dependencies: { "@capacitor-community/admob": "^8.5.1" } }),
    ".env.production": "VITE_ADMOB_REWARDED_ID=\n",
    "src/ads.ts": "export const BANNER = 'ca-app-pub-3940256099942544/6300978111';\n",
  });
  const dirNoParity = makeTmpRepo({
    "package.json": JSON.stringify({
      dependencies: {
        "@capacitor-community/admob": "^8.5.1",
        "capacitor-applovin-mediation": "^1.0.0",
      },
    }),
    "public/app-ads.txt": "google.com, pub-1111222233334444, DIRECT, f08c47fec0942fa0\n",
  });

  try {
    const r1 = auditGameRepo(dirNoFile);
    const rules1 = rulesSet(r1);
    assert.ok(rules1.has("admob-test-id-in-source"));
    assert.ok(rules1.has("admob-empty-id"));
    assert.ok(rules1.has("app-ads-txt-missing"));

    const r2 = auditGameRepo(dirNoParity);
    const rules2 = rulesSet(r2);
    assert.ok(rules2.has("app-ads-txt-mediation-parity"));
  } finally {
    fs.rmSync(dirNoFile, { recursive: true, force: true });
    fs.rmSync(dirNoParity, { recursive: true, force: true });
  }
});

test("detects bundle cap breaches for Poki and mobile thresholds", () => {
  const nineMb = Buffer.alloc(9 * 1024 * 1024, 65);
  const dir = makeTmpRepo({
    "dist/bundle.bin": nineMb,
  });

  try {
    const pokiReport = auditGameRepo(dir, { portal: "poki" });
    assert.equal(pokiReport.passed, false);
    assert.ok(rulesSet(pokiReport).has("bundle-size-exceeded"));

    const autoReport = auditGameRepo(dir, { portal: "auto" });
    assert.equal(autoReport.passed, true);
    assert.ok(rulesSet(autoReport).has("bundle-size-warning"));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("detects Fastlane supply hazards, Deliverfile screenshots_path, and em/en dash leaks", () => {
  const dir = makeTmpRepo({
    "android/fastlane/Fastfile": [
      "lane :deploy do",
      "  upload_to_play_store(",
      "    track: 'production',",
      "    aab: 'app.aab'",
      "  )",
      "end",
    ].join("\n"),
    "ios/fastlane/Deliverfile": "submit_for_review(false)\n",
    "docs/store-copy.md": `Play the newest puzzle${String.fromCharCode(0x2014)}fast and smooth.\n`,
  });

  try {
    const report = auditGameRepo(dir);
    const rules = rulesSet(report);
    assert.equal(report.passed, false);
    assert.ok(rules.has("fastlane-supply-missing-release-status"));
    assert.ok(rules.has("fastlane-deliverfile-screenshots-path"));
    assert.ok(rules.has("em-en-dash-leak"));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("CLI outputs machine-readable JSON and exits 1 on failing audit", () => {
  const dir = makeTmpRepo({
    "src/leak.js": `const msg = "bad ${String.fromCharCode(0x2013)} dash";\n`,
  });
  try {
    const res = spawnSync(process.execPath, [AUDIT_CLI, "--root", dir, "--json"], {
      encoding: "utf8",
    });
    assert.equal(res.status, 1);
    const parsed = JSON.parse(res.stdout);
    assert.equal(parsed.passed, false);
    assert.ok(parsed.findings.some((f) => f.rule === "em-en-dash-leak"));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("detects canonical HemisphereLight identifiers (hemiLight, hemi, this.hemiLight, hemisphere)", () => {
  const dir = makeTmpRepo({
    "src/lights.ts": [
      "hemiLight.intensity = 3;",
      "hemi.intensity = 2.1;",
      "this.hemiLight.intensity = 1.9;",
      "hemisphere.intensity = 1.6;",
      "hemi.intensity = 1.0;",
    ].join("\n"),
  });
  try {
    const report = auditGameRepo(dir);
    const hits = report.findings.filter((f) => f.rule === "hemisphere-light-flood");
    assert.equal(hits.length, 4, JSON.stringify(hits, null, 2));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("CLI runs through a symlinked entrypoint and supports --key=value flags", () => {
  const dir = makeTmpRepo({
    "src/leak.js": `const msg = "bad ${String.fromCharCode(0x2014)} dash";\n`,
    "custom-dist/bundle.bin": Buffer.alloc(1024, 65),
  });
  const linkDir = fs.mkdtempSync(path.join(os.tmpdir(), "fw-audit-link-"));
  const symlinkCli = path.join(linkDir, "game-craft-audit-link.mjs");
  fs.symlinkSync(AUDIT_CLI, symlinkCli);
  try {
    const res = spawnSync(
      process.execPath,
      [symlinkCli, `--root=${dir}`, "--portal=poki", "--dist=custom-dist", "--json"],
      { encoding: "utf8" }
    );
    assert.equal(res.status, 1, `stderr=${res.stderr}\nstdout=${res.stdout}`);
    const parsed = JSON.parse(res.stdout);
    assert.equal(parsed.portal, "poki");
    assert.equal(parsed.bundle?.dir, "custom-dist");
    assert.ok(parsed.findings.some((f) => f.rule === "em-en-dash-leak"));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
    fs.rmSync(linkDir, { recursive: true, force: true });
  }
});

test("CLI exits 2 on invalid --root, unknown flags, unknown --portal, malformed --k=v, or missing --dist", () => {
  const dir = makeTmpRepo({ "src/ok.js": "export const ok = 1;\n" });
  const fileAsRoot = path.join(dir, "src/ok.js");
  const missingDir = path.join(dir, "does-not-exist");
  try {
    const badCases = [
      ["--root", missingDir],
      ["--root", fileAsRoot],
      ["--root", dir, "--stric"],
      ["--root", dir, "--portal", "pokii"],
      ["--root", dir, "--portal=pokii"],
      ["--root", dir, "--portal="],
      ["--root", dir, "--dist", "no-such-dist"],
      ["--root", dir, "--json=true"],
      ["--root"],
      ["unexpected-positional"],
    ];
    for (const args of badCases) {
      const res = spawnSync(process.execPath, [AUDIT_CLI, ...args], { encoding: "utf8" });
      assert.equal(res.status, 2, `Expected exit 2 for ${JSON.stringify(args)}, got ${res.status}`);
      assert.match(res.stderr, /\[game-craft-audit\] ERROR:/);
    }
    const jsonErr = spawnSync(
      process.execPath,
      [AUDIT_CLI, "--root", dir, "--portal=unknown", "--json"],
      { encoding: "utf8" }
    );
    assert.equal(jsonErr.status, 2);
    const parsed = JSON.parse(jsonErr.stdout);
    assert.equal(parsed.passed, false);
    assert.equal(parsed.exitCode, 2);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("ignores metadata-only Fastlane supply and helper-wrapped release_status hashes", () => {
  const dir = makeTmpRepo({
    "fastlane/Fastfile": [
      "lane :listing do",
      "  upload_to_play_store(",
      "    skip_upload_apk: true,",
      "    skip_upload_aab: true,",
      "    skip_upload_changelogs: true",
      "  )",
      "end",
      "lane :deploy_prod do |options|",
      "  params = build_rollout_params({",
      "    track: 'production',",
      "    release_status: options[:release_status] || 'completed',",
      "    skip_upload_apk: true",
      "  }, options)",
      "  upload_to_play_store(params)",
      "end",
    ].join("\n"),
    "fastlane/Deliverfile": "screenshots_path('./fastlane/screenshots')\n",
  });
  try {
    const report = auditGameRepo(dir, { strict: true });
    assert.equal(report.passed, true, JSON.stringify(report.findings, null, 2));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("recognizes BiomeResourceRegistry and pure ShaderMaterial factory modules", () => {
  const dir = makeTmpRepo({
    "src/biome.ts": [
      "import * as THREE from 'three';",
      "export function buildBiome() {",
      "  const registry = new BiomeResourceRegistry();",
      "  const q = new THREE.PlaneGeometry(1, 1);",
      "  return mergeBiomeGeometries([q], true);",
      "}",
    ].join("\n"),
    "src/shaderFactory.ts": [
      "import * as THREE from 'three';",
      "export function createHaloMaterial() {",
      "  return new THREE.ShaderMaterial({ transparent: true });",
      "}",
    ].join("\n"),
  });
  try {
    const report = auditGameRepo(dir, { strict: true });
    assert.equal(report.passed, true, JSON.stringify(report.findings, null, 2));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("skips docs/artifacts AdMob fixtures while catching demo IDs in Xcode Release and Gradle release blocks", () => {
  const dir = makeTmpRepo({
    "docs/evidence/v4-checks.json": JSON.stringify({ rejected: "ca-app-pub-3940256099942544/5224354917" }),
    "artifacts/snapshot.json": JSON.stringify({ internal: "ca-app-pub-3940256099942544/1033173712" }),
    "ios/App/App.xcodeproj/project.pbxproj": [
      "504EC3171FED79650016851F /* Debug */ = {",
      "  isa = XCBuildConfiguration;",
      "  buildSettings = { ADMOB_IOS_APP_ID = \"ca-app-pub-3940256099942544~1458002511\"; };",
      "  name = Debug;",
      "};",
      "504EC3181FED79650016851F /* Release */ = {",
      "  isa = XCBuildConfiguration;",
      "  buildSettings = { ADMOB_IOS_APP_ID = \"ca-app-pub-3940256099942544~1458002511\"; };",
      "  name = Release;",
      "};",
    ].join("\n"),
    "android/app/build.gradle": [
      "android {",
      "  buildTypes {",
      "    internal { manifestPlaceholders = [admobAppId: 'ca-app-pub-3940256099942544~3347511713'] }",
      "    release {",
      "      minifyEnabled true",
      "      manifestPlaceholders = [admobAppId: productionAds ? realAppId : 'ca-app-pub-3940256099942544~3347511713']",
      "    }",
      "  }",
      "}",
    ].join("\n"),
  });
  try {
    const report = auditGameRepo(dir);
    const admobHits = report.findings.filter((f) => f.rule === "admob-test-id-in-source");
    assert.equal(admobHits.length, 2, JSON.stringify(admobHits, null, 2));
    assert.deepEqual(
      admobHits.map((f) => f.file).sort(),
      ["android/app/build.gradle", "ios/App/App.xcodeproj/project.pbxproj"]
    );
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("warns on >= 20 nested level files without non-test solver and difficulty evaluator (strict fails, default passes)", () => {
  const files = {
    "tests/solver.test.ts": "export function deterministicSolver() { return true; }\n",
    "tests/difficulty-evaluator.test.ts": "export function evaluateDifficulty() { return 1; }\n",
  };
  for (let i = 1; i <= 10; i += 1) {
    const num = String(i).padStart(2, "0");
    files[`levels/world-1/${num}.json`] = JSON.stringify({ id: i, grid: [1, 2] });
    files[`levels/world-2/${num}.json`] = JSON.stringify({ id: i + 10, grid: [3, 4] });
  }
  const dir = makeTmpRepo(files);

  try {
    const defaultReport = auditGameRepo(dir);
    assert.equal(defaultReport.passed, true);
    assert.equal(defaultReport.failCount, 0);
    assert.equal(defaultReport.warnCount, 1);
    const finding = defaultReport.findings.find((f) => f.rule === "level-factory-trio-missing");
    assert.ok(finding, JSON.stringify(defaultReport.findings, null, 2));
    assert.equal(finding.severity, "warn");
    assert.equal(finding.file, "levels");

    const strictReport = auditGameRepo(dir, { strict: true });
    assert.equal(strictReport.passed, false);

    const cliStrict = spawnSync(
      process.execPath,
      [AUDIT_CLI, "--root", dir, "--strict", "--json"],
      { encoding: "utf8" }
    );
    assert.equal(cliStrict.status, 1);
    const parsed = JSON.parse(cliStrict.stdout);
    assert.equal(parsed.passed, false);
    assert.ok(parsed.findings.some((f) => f.rule === "level-factory-trio-missing" && f.severity === "warn"));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("suppresses level-factory-trio-missing when < 20 real levels (excluding helper files) or when verb-first/colon scripts exist", () => {
  const helperExcludedFiles = {
    "levels/index.ts": "export const all = [];\n",
    "levels/schema.json": JSON.stringify({ type: "object" }),
    "levels/types.ts": "export interface LevelData { id: number; }\n",
    "levels/config.json": JSON.stringify({ version: 1 }),
    "levels/manifest.json": JSON.stringify({ count: 19 }),
    "levels/package.json": JSON.stringify({ name: "levels-pack" }),
    "levels/tsconfig.json": JSON.stringify({ compilerOptions: {} }),
    "levels/readme.json": JSON.stringify({ note: "docs" }),
    "levels/package-lock.json": JSON.stringify({ lockfileVersion: 3 }),
    "levels/generator.ts": "export function generate() {}\n",
  };
  for (let i = 1; i <= 19; i += 1) {
    helperExcludedFiles[`levels/world-1/${String(i).padStart(2, "0")}.json`] = JSON.stringify({ id: i });
  }
  const dirUnderThreshold = makeTmpRepo(helperExcludedFiles);

  const verbFirstFiles = {
    "scripts/solve-levels.mjs": "export function run() { return true; }\n",
    "scripts/evaluate-difficulty.py": "def score(): return 0.5\n",
  };
  for (let i = 1; i <= 20; i += 1) {
    verbFirstFiles[`levels/world-1/${String(i).padStart(2, "0")}.json`] = JSON.stringify({ id: i });
  }
  const dirVerbFirst = makeTmpRepo(verbFirstFiles);

  const colonScriptFiles = {
    "package.json": JSON.stringify({
      name: "puzzle-game",
      scripts: {
        "solve:levels": "node tools/bot.mjs",
        "eval:difficulty": "node tools/curve.mjs",
      },
    }),
  };
  for (let i = 1; i <= 20; i += 1) {
    colonScriptFiles[`stages/stage-${i}.json`] = JSON.stringify({ id: i });
  }
  const dirColonScripts = makeTmpRepo(colonScriptFiles);

  const partialOnlyFiles = {
    "scripts/eval-difficulty.ts": "export function score() { return 1; }\n",
  };
  for (let i = 1; i <= 20; i += 1) {
    partialOnlyFiles[`levels/${String(i).padStart(2, "0")}.json`] = JSON.stringify({ id: i });
  }
  const dirPartial = makeTmpRepo(partialOnlyFiles);

  try {
    const rUnder = auditGameRepo(dirUnderThreshold, { strict: true });
    assert.equal(rUnder.passed, true, JSON.stringify(rUnder.findings, null, 2));
    assert.equal(rUnder.warnCount, 0);

    const rVerb = auditGameRepo(dirVerbFirst, { strict: true });
    assert.equal(rVerb.passed, true, JSON.stringify(rVerb.findings, null, 2));
    assert.equal(rVerb.warnCount, 0);

    const rColon = auditGameRepo(dirColonScripts, { strict: true });
    assert.equal(rColon.passed, true, JSON.stringify(rColon.findings, null, 2));
    assert.equal(rColon.warnCount, 0);

    const rPartial = auditGameRepo(dirPartial);
    assert.equal(rPartial.passed, true);
    assert.ok(rulesSet(rPartial).has("level-factory-trio-missing"));
  } finally {
    fs.rmSync(dirUnderThreshold, { recursive: true, force: true });
    fs.rmSync(dirVerbFirst, { recursive: true, force: true });
    fs.rmSync(dirColonScripts, { recursive: true, force: true });
    fs.rmSync(dirPartial, { recursive: true, force: true });
  }
});

test("warns on SVG store/app icon assets and multi-line manifest/expo configs while ignoring ordinary UI SVGs", () => {
  const badDir = makeTmpRepo({
    "assets/store/app-icon.svg": "<svg></svg>\n",
    "assets/store/feature-graphic.svg": "<svg></svg>\n",
    "capacitor.config.ts": "export default { appId: 'com.test.game', appIcon: './assets/icon.svg' };\n",
    "public/manifest.webmanifest": JSON.stringify(
      {
        name: "Orbital Drop",
        icons: [
          { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "/icons/icon-512.svg", sizes: "512x512", type: "image/svg+xml" },
        ],
      },
      null,
      2
    ),
    "app.json": JSON.stringify(
      {
        expo: {
          name: "Orbital Drop",
          icon: "./assets/expo-icon.svg",
          android: { icon: "./assets/android-icon.svg" },
          ios: { icon: "./assets/ios-icon.svg" },
          web: { favicon: "./favicon.svg" },
        },
      },
      null,
      2
    ),
  });

  const cleanDir = makeTmpRepo({
    "assets/ui/pause.svg": "<svg></svg>\n",
    "public/favicon.svg": "<svg></svg>\n",
    "tests/fixtures/app-icon.svg": "<svg></svg>\n",
    "public/manifest.json": JSON.stringify(
      {
        name: "Orbital Drop",
        icons: [{ src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" }],
      },
      null,
      2
    ),
    "app.json": JSON.stringify(
      {
        expo: {
          name: "Orbital Drop",
          icon: "./assets/icon.png",
          android: { icon: "./assets/android-icon.png" },
          ios: { icon: "./assets/ios-icon.png" },
          web: { favicon: "./favicon.svg" },
        },
      },
      null,
      2
    ),
  });

  try {
    const defaultBad = auditGameRepo(badDir);
    assert.equal(defaultBad.passed, true);
    assert.equal(defaultBad.failCount, 0);
    const svgFindings = defaultBad.findings.filter((f) => f.rule === "svg-store-art-disallowed");
    assert.equal(svgFindings.length, 7, JSON.stringify(svgFindings, null, 2));
    assert.ok(svgFindings.every((f) => f.severity === "warn"));

    const strictBad = auditGameRepo(badDir, { strict: true });
    assert.equal(strictBad.passed, false);

    const cleanReport = auditGameRepo(cleanDir, { strict: true });
    assert.equal(cleanReport.passed, true, JSON.stringify(cleanReport.findings, null, 2));
    assert.equal(cleanReport.warnCount, 0);
  } finally {
    fs.rmSync(badDir, { recursive: true, force: true });
    fs.rmSync(cleanDir, { recursive: true, force: true });
  }
});

test("warns on iOS Info.plist missing UIApplicationSceneManifest and passes when present or in test targets", () => {
  const missingDir = makeTmpRepo({
    "ios/App/App/Info.plist": [
      '<?xml version="1.0" encoding="UTF-8"?>',
      "<plist version=\"1.0\"><dict>",
      "  <key>CFBundleIdentifier</key><string>com.studio.game</string>",
      "</dict></plist>",
    ].join("\n"),
  });

  const validDir = makeTmpRepo({
    "ios/App/App/Info.plist": [
      '<?xml version="1.0" encoding="UTF-8"?>',
      "<plist version=\"1.0\"><dict>",
      "  <key>CFBundleIdentifier</key><string>com.studio.game</string>",
      "  <key>UIApplicationSceneManifest</key><dict><key>UIApplicationSupportsMultipleScenes</key><false/></dict>",
      "</dict></plist>",
    ].join("\n"),
    "ios/App/AppTests/Info.plist": "<plist><dict><key>CFBundleIdentifier</key><string>com.studio.tests</string></dict></plist>\n",
    "ios/App/AppUITests/Info.plist": "<plist><dict><key>CFBundleIdentifier</key><string>com.studio.uitests</string></dict></plist>\n",
  });

  try {
    const defaultReport = auditGameRepo(missingDir);
    assert.equal(defaultReport.passed, true);
    assert.equal(defaultReport.failCount, 0);
    assert.equal(defaultReport.warnCount, 1);
    const finding = defaultReport.findings.find((f) => f.rule === "ios-uiscene-manifest-missing");
    assert.ok(finding);
    assert.equal(finding.severity, "warn");
    assert.equal(finding.file, "ios/App/App/Info.plist");

    const strictReport = auditGameRepo(missingDir, { strict: true });
    assert.equal(strictReport.passed, false);

    const validReport = auditGameRepo(validDir, { strict: true });
    assert.equal(validReport.passed, true, JSON.stringify(validReport.findings, null, 2));
    assert.equal(validReport.warnCount, 0);
  } finally {
    fs.rmSync(missingDir, { recursive: true, force: true });
    fs.rmSync(validDir, { recursive: true, force: true });
  }
});
