import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  deltaE76,
  parseCliArgs,
  parseHexRgb,
  rgbToHsv,
  runCommercialHitCraftGate,
  stripJsComments,
  wcagContrastRatio,
} from "./commercial-hit-craft-gate.mjs";

const GATE_CLI = fileURLToPath(new URL("./commercial-hit-craft-gate.mjs", import.meta.url));

function writeValidGameFixture(rootDir) {
  fs.mkdirSync(path.join(rootDir, "src", "config"), { recursive: true });
  fs.mkdirSync(path.join(rootDir, "src", "runtime"), { recursive: true });
  fs.writeFileSync(
    path.join(rootDir, "index.html"),
    `<!doctype html><html><head><meta name="viewport" content="width=device-width, viewport-fit=cover"/></head><body><div data-d7-hook="collection-streak"></div><section data-zero-text-ftue="true"></section></body></html>`,
    "utf8",
  );
  fs.writeFileSync(
    path.join(rootDir, "src", "styles.css"),
    `:root { --board-bg: #0b1224; --piece-gold: #ffcf56; --piece-mint: #56f2a6; --piece-coral: #ff595e; } html, body { height: 100dvh; }`,
    "utf8",
  );
  fs.writeFileSync(
    path.join(rootDir, "src", "config", "gameConfig.mjs"),
    `export const GAME_CONFIG = { d7Hook: { id: "collection-streak", visibleOnFirstScreen: true, targetDay: 7 } };`,
    "utf8",
  );
  fs.writeFileSync(
    path.join(rootDir, "src", "runtime", "feelAndInput.mjs"),
    `import { ConcurrentInputBuffer, FtueTelemetryTracker, TactileJuiceCoordinator } from "@megado/studio-feel-kit";
export function initRig(bus) {
  const inputBuffer = new ConcurrentInputBuffer({ capacity: 16 });
  const tactile = new TactileJuiceCoordinator({ feelBus: bus, maxSkewMs: 10 });
  const ftue = new FtueTelemetryTracker();
  return { inputBuffer, tactile, ftue };
}`,
    "utf8",
  );
}

test("1. PASSES with real instrumentation + valid FTUE telemetry JSON in both default warning-only and --enforce modes", () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-pass-"));
  try {
    writeValidGameFixture(tmpRoot);
    const telemetryPath = path.join(tmpRoot, "ftue.json");
    fs.writeFileSync(
      telemetryPath,
      JSON.stringify({ firstInputMs: 950, firstDopamineMs: 4200, blockingTextModalCountL1: 0 }),
      "utf8",
    );

    const warnCli = spawnSync(process.execPath, [GATE_CLI, "--project", tmpRoot, "--telemetry", telemetryPath], {
      encoding: "utf8",
    });
    assert.equal(warnCli.status, 0, `CLI failed:\n${warnCli.stdout}\n${warnCli.stderr}`);
    const warnReport = JSON.parse(warnCli.stdout);
    assert.equal(warnReport.mode, "warning-only");
    assert.equal(warnReport.status, "PASS");
    assert.equal(warnReport.passed, true);
    assert.equal(warnReport.blockingFailure, false);
    assert.equal(warnReport.exitCode, 0);
    assert.equal(warnReport.checks.length, 4);
    assert.equal(warnReport.violations.length, 0);

    const enforceCli = spawnSync(
      process.execPath,
      [GATE_CLI, "--project", tmpRoot, "--telemetry", telemetryPath, "--enforce"],
      { encoding: "utf8" },
    );
    assert.equal(enforceCli.status, 0);
    const enforceReport = JSON.parse(enforceCli.stdout);
    assert.equal(enforceReport.mode, "enforce");
    assert.equal(enforceReport.status, "PASS");
    assert.equal(enforceReport.passed, true);
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("2. Default warning-only mode exits 0 with WARN on violations; --enforce exits 1 with FAIL", () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-mode-"));
  try {
    writeValidGameFixture(tmpRoot);
    // Deliberately omit FTUE telemetry to trigger a violation

    // Default warning-only mode: records passed=false, status=WARN, exits 0, logs stderr warning
    const warnRes = spawnSync(process.execPath, [GATE_CLI, "--project", tmpRoot], { encoding: "utf8" });
    assert.equal(warnRes.status, 0, "default warning-only mode must exit 0 until D1 kappa >= 0.6");
    assert.match(warnRes.stderr, /\[WARN\] commercial-hit-craft-gate:/);
    const warnReport = JSON.parse(warnRes.stdout);
    assert.equal(warnReport.mode, "warning-only");
    assert.equal(warnReport.status, "WARN");
    assert.equal(warnReport.passed, false);
    assert.equal(warnReport.blockingFailure, false);
    assert.equal(warnReport.exitCode, 0);
    assert.ok(warnReport.violations.length > 0);

    // Explicit --enforce mode: records status=FAIL, blockingFailure=true, exits 1
    const enforceRes = spawnSync(process.execPath, [GATE_CLI, "--project", tmpRoot, "--enforce"], {
      encoding: "utf8",
    });
    assert.equal(enforceRes.status, 1, "--enforce mode must exit 1 on violations");
    const enforceReport = JSON.parse(enforceRes.stdout);
    assert.equal(enforceReport.mode, "enforce");
    assert.equal(enforceReport.status, "FAIL");
    assert.equal(enforceReport.passed, false);
    assert.equal(enforceReport.blockingFailure, true);
    assert.equal(enforceReport.exitCode, 1);

    assert.equal(parseCliArgs(["--project", "/tmp/a"]).enforce, false);
    assert.equal(parseCliArgs(["--project", "/tmp/a", "--enforce"]).enforce, true);
    assert.equal(parseCliArgs(["--project", "/tmp/a", "--enforce", "--warn-only"]).enforce, false);
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("3. FAILS CLOSED when FTUE telemetry is missing or symbols appear only in comments", () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-comments-"));
  try {
    fs.mkdirSync(path.join(tmpRoot, "src"), { recursive: true });
    fs.writeFileSync(
      path.join(tmpRoot, "index.html"),
      `<!-- data-d7-hook="fake" data-zero-text-ftue="true" --><html><body></body></html>`,
      "utf8",
    );
    fs.writeFileSync(
      path.join(tmpRoot, "src", "styles.css"),
      `:root { --board-bg: #0b1224; --piece-gold: #ffcf56; }`,
      "utf8",
    );
    fs.writeFileSync(
      path.join(tmpRoot, "src", "main.mjs"),
      `// import { ConcurrentInputBuffer, TactileJuiceCoordinator, FtueTelemetryTracker } from "@megado/studio-feel-kit";
/* new ConcurrentInputBuffer(); new TactileJuiceCoordinator(); new FtueTelemetryTracker(); d7Hook: { visibleOnFirstScreen: true, targetDay: 7 } */
export const noop = () => {};`,
      "utf8",
    );

    assert.equal(stripJsComments(`// ConcurrentInputBuffer\nconst x = 1;`).includes("ConcurrentInputBuffer"), false);
    // Preserve URL slashes inside string literals
    const preserved = stripJsComments(`const url = "https://example.com//keep"; // strip me\n`);
    assert.equal(preserved.includes("https://example.com//keep"), true);
    assert.equal(preserved.includes("strip me"), false);

    const cliRes = spawnSync(process.execPath, [GATE_CLI, "--project", tmpRoot, "--enforce"], { encoding: "utf8" });
    assert.equal(cliRes.status, 1);
    const report = JSON.parse(cliRes.stdout);
    assert.equal(report.passed, false);
    assert.ok(report.violations.some((v) => v.includes("Missing required FTUE runtime telemetry")));
    assert.ok(report.violations.some((v) => v.includes("ConcurrentInputBuffer")));
    assert.ok(report.violations.some((v) => v.includes("TactileJuiceCoordinator")));
    assert.ok(report.violations.some((v) => v.includes("data-d7-hook")));
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("4. FAILS CLOSED on AI-beige wash, slow FTUE, L1 modals, and both Rule 11 stretched CSS patterns", () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-fail-"));
  try {
    fs.mkdirSync(path.join(tmpRoot, "src"), { recursive: true });
    fs.writeFileSync(path.join(tmpRoot, "index.html"), "<html><body><canvas></canvas></body></html>", "utf8");
    fs.writeFileSync(
      path.join(tmpRoot, "src", "styles.css"),
      ":root { --board-bg: #ebe5d8; --piece-a: #d8d1c4; --piece-b: #e2dcd0; } img { object-fit: fill; } .bg { background-size: 100% 100%; }",
      "utf8",
    );
    fs.writeFileSync(path.join(tmpRoot, "src", "main.mjs"), "export const boot = () => {};", "utf8");

    const report = runCommercialHitCraftGate(tmpRoot, {
      enforce: true,
      ftueTelemetry: {
        firstInputMs: 3200,
        firstDopamineMs: 11200,
        blockingTextModalCountL1: 2,
      },
    });
    assert.equal(report.passed, false);
    assert.equal(report.status, "FAIL");
    assert.equal(report.checks.every((c) => c.passed === false), true);
    assert.ok(report.violations.some((v) => v.includes("firstInputMs")));
    assert.ok(report.violations.some((v) => v.includes("firstDopamineMs")));
    assert.ok(report.violations.some((v) => v.includes("blocking text modal")));
    assert.ok(report.violations.some((v) => v.includes("AI-beige")));
    assert.ok(report.violations.some((v) => v.includes("object-fit: fill")));
    assert.ok(report.violations.some((v) => v.includes("background-size: 100% 100%")));
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("5. FTUE exact boundary thresholds (2000ms, 8000ms, 0 modals) and NaN/negative fail-closed checks", () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-bounds-"));
  try {
    writeValidGameFixture(tmpRoot);

    const exactPass = runCommercialHitCraftGate(tmpRoot, {
      ftueTelemetry: { firstInputMs: 2000, firstDopamineMs: 8000, blockingTextModalCountL1: 0 },
    });
    assert.equal(exactPass.passed, true);

    const overInput = runCommercialHitCraftGate(tmpRoot, {
      ftueTelemetry: { firstInputMs: 2001, firstDopamineMs: 8000, blockingTextModalCountL1: 0 },
    });
    assert.equal(overInput.passed, false);
    assert.ok(overInput.violations.some((v) => v.includes("firstInputMs")));

    const overDopamine = runCommercialHitCraftGate(tmpRoot, {
      ftueTelemetry: { firstInputMs: 2000, firstDopamineMs: 8001, blockingTextModalCountL1: 0 },
    });
    assert.equal(overDopamine.passed, false);
    assert.ok(overDopamine.violations.some((v) => v.includes("firstDopamineMs")));

    const badNumbers = runCommercialHitCraftGate(tmpRoot, {
      ftueTelemetry: { firstInputMs: Number.NaN, firstDopamineMs: -1, blockingTextModalCountL1: -2 },
    });
    assert.equal(badNumbers.passed, false);
    assert.equal(badNumbers.violations.length, 3);
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("6. Color utilities (3/6-hex, WCAG, HSV, Delta-E76) and missing/invalid palette fail-closed handling", () => {
  assert.deepEqual(parseHexRgb("#fff"), { r: 255, g: 255, b: 255 });
  assert.deepEqual(parseHexRgb("#0b1224"), { r: 11, g: 18, b: 36 });
  assert.throws(() => parseHexRgb("#zzzzzz"), /Invalid hex color/);
  assert.ok(Math.abs(wcagContrastRatio("#ffffff", "#000000") - 21) < 1e-6);
  assert.ok(deltaE76("#000000", "#ffffff") > 95);
  const hsvBeige = rgbToHsv("#ebe5d8");
  assert.ok(hsvBeige.s < 25 && hsvBeige.v > 70);

  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-palette-"));
  try {
    writeValidGameFixture(tmpRoot);
    const ftueOk = { firstInputMs: 800, firstDopamineMs: 3500, blockingTextModalCountL1: 0 };

    const noBg = runCommercialHitCraftGate(tmpRoot, {
      ftueTelemetry: ftueOk,
      paletteOverride: { boardBackground: null, pieces: [{ id: "piece-a", color: "#ffcf56" }] },
    });
    assert.equal(noBg.passed, false);
    assert.ok(noBg.violations.some((v) => v.includes("--board-bg")));

    const noPieces = runCommercialHitCraftGate(tmpRoot, {
      ftueTelemetry: ftueOk,
      paletteOverride: { boardBackground: "#0b1224", pieces: [] },
    });
    assert.equal(noPieces.passed, false);
    assert.ok(noPieces.violations.some((v) => v.includes("--piece-*")));

    const badPieceHex = runCommercialHitCraftGate(tmpRoot, {
      ftueTelemetry: ftueOk,
      paletteOverride: { boardBackground: "#0b1224", pieces: [{ id: "piece-bad", color: "not-a-hex" }] },
    });
    assert.equal(badPieceHex.passed, false);
    assert.ok(badPieceHex.violations.some((v) => v.includes("Invalid hex color")));
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("7. Auto-discovers .forgewright/ftue-telemetry.json and handles missing or corrupted telemetry JSON safely", () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-auto-"));
  try {
    writeValidGameFixture(tmpRoot);
    const fwDir = path.join(tmpRoot, ".forgewright");
    fs.mkdirSync(fwDir, { recursive: true });
    const autoPath = path.join(fwDir, "ftue-telemetry.json");
    fs.writeFileSync(
      autoPath,
      JSON.stringify({ ftueTelemetry: { firstInputMs: 1100, firstDopamineMs: 5000, blockingTextModalCountL1: 0 } }),
      "utf8",
    );

    const autoPass = runCommercialHitCraftGate(tmpRoot);
    assert.equal(autoPass.passed, true);
    assert.equal(autoPass.checks[0].details.telemetrySource, autoPath);

    // Corrupted JSON fails closed cleanly without uncaught exception
    fs.writeFileSync(autoPath, "{not valid json", "utf8");
    const corrupt = runCommercialHitCraftGate(tmpRoot);
    assert.equal(corrupt.passed, false);
    assert.ok(corrupt.violations.some((v) => v.includes("Invalid JSON in telemetry file")));

    // Missing explicit --telemetry path fails closed cleanly
    const missingFile = runCommercialHitCraftGate(tmpRoot, {
      telemetryFile: path.join(tmpRoot, "does-not-exist.json"),
    });
    assert.equal(missingFile.passed, false);
    assert.ok(missingFile.violations.some((v) => v.includes("Telemetry file not found")));
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("8. --exec-gate runs project scripts/run-gate.mjs and fails closed on non-zero exit", () => {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-exec-"));
  try {
    writeValidGameFixture(tmpRoot);
    fs.mkdirSync(path.join(tmpRoot, "scripts"), { recursive: true });
    const scriptPath = path.join(tmpRoot, "scripts", "run-gate.mjs");
    fs.writeFileSync(
      scriptPath,
      `console.log(JSON.stringify({ ftueTelemetry: { firstInputMs: 700, firstDopamineMs: 3100, blockingTextModalCountL1: 0 } }));`,
      "utf8",
    );

    const passRes = runCommercialHitCraftGate(tmpRoot, { execGate: true });
    assert.equal(passRes.passed, true);
    assert.equal(passRes.checks[0].details.telemetrySource, "scripts/run-gate.mjs");

    fs.writeFileSync(scriptPath, `process.exit(2);`, "utf8");
    const failRes = runCommercialHitCraftGate(tmpRoot, { execGate: true, enforce: true });
    assert.equal(failRes.passed, false);
    assert.equal(failRes.exitCode, 1);
    assert.ok(failRes.violations.some((v) => v.includes("run-gate.mjs failed (exit 2)")));
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});

test("9. Rejects D7 hook targetDay < 7, ignores commented-out CSS violations, and handles missing projectDir", () => {
  const missing = runCommercialHitCraftGate(path.join(os.tmpdir(), "fw-does-not-exist-999999"), { enforce: true });
  assert.equal(missing.passed, false);
  assert.equal(missing.status, "FAIL");
  assert.equal(missing.exitCode, 1);
  assert.ok(missing.violations[0].includes("Project directory does not exist"));

  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "fw-hit-craft-d7-"));
  try {
    writeValidGameFixture(tmpRoot);
    // Replace targetDay with 3 (< 7) and put forbidden CSS only inside a comment
    fs.writeFileSync(
      path.join(tmpRoot, "src", "config", "gameConfig.mjs"),
      `export const GAME_CONFIG = { d7Hook: { id: "short-hook", visibleOnFirstScreen: true, targetDay: 3 } };`,
      "utf8",
    );
    fs.writeFileSync(
      path.join(tmpRoot, "src", "styles.css"),
      `/* object-fit: fill; background-size: 100% 100%; */ :root { --board-bg: #0b1224; --piece-gold: #ffcf56; }`,
      "utf8",
    );

    const report = runCommercialHitCraftGate(tmpRoot, {
      ftueTelemetry: { firstInputMs: 900, firstDopamineMs: 4000, blockingTextModalCountL1: 0 },
    });
    assert.equal(report.passed, false);
    assert.ok(report.violations.some((v) => v.includes("targetDay>=7")));
    assert.equal(
      report.violations.some((v) => v.includes("Rule 11")),
      false,
      "commented-out CSS must not trigger Rule 11 false positives",
    );
  } finally {
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
});
