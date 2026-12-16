#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const HEX_COLOR_RE = /^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/;

export function parseHexRgb(hex) {
  const clean = String(hex ?? "").trim().replace(/^#/, "");
  if (clean.length === 3 && /^[0-9a-fA-F]{3}$/.test(clean)) {
    return {
      r: parseInt(clean[0] + clean[0], 16),
      g: parseInt(clean[1] + clean[1], 16),
      b: parseInt(clean[2] + clean[2], 16),
    };
  }
  if (clean.length === 6 && /^[0-9a-fA-F]{6}$/.test(clean)) {
    return {
      r: parseInt(clean.slice(0, 2), 16),
      g: parseInt(clean.slice(2, 4), 16),
      b: parseInt(clean.slice(4, 6), 16),
    };
  }
  throw new Error(`Invalid hex color: ${hex}`);
}

function srgbToLinear(c255) {
  const c = Math.max(0, Math.min(1, c255 / 255));
  return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

export function wcagContrastRatio(fgHex, bgHex) {
  const lum = (hex) => {
    const { r, g, b } = parseHexRgb(hex);
    return 0.2126 * srgbToLinear(r) + 0.7152 * srgbToLinear(g) + 0.0722 * srgbToLinear(b);
  };
  const l1 = lum(fgHex);
  const l2 = lum(bgHex);
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

export function rgbToHsv(hex) {
  const { r, g, b } = parseHexRgb(hex);
  const rn = r / 255;
  const gn = g / 255;
  const bn = b / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const d = max - min;
  let h = 0;
  if (d > 1e-9) {
    if (max === rn) h = ((gn - bn) / d) % 6;
    else if (max === gn) h = (bn - rn) / d + 2;
    else h = (rn - gn) / d + 4;
    h *= 60;
    if (h < 0) h += 360;
  }
  return { h, s: max <= 1e-9 ? 0 : (d / max) * 100, v: max * 100 };
}

export function deltaE76(hexA, hexB) {
  const toLab = (hex) => {
    const { r, g, b } = parseHexRgb(hex);
    const rl = srgbToLinear(r);
    const gl = srgbToLinear(g);
    const bl = srgbToLinear(b);
    const x = (rl * 0.4124564 + gl * 0.3575761 + bl * 0.1804375) / 0.95047;
    const y = rl * 0.2126729 + gl * 0.7151522 + bl * 0.072175;
    const z = (rl * 0.0193339 + gl * 0.119192 + bl * 0.9503041) / 1.08883;
    const f = (t) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
    const fx = f(x);
    const fy = f(y);
    const fz = f(z);
    return { l: 116 * fy - 16, a: 500 * (fx - fy), b: 200 * (fy - fz) };
  };
  const a = toLab(hexA);
  const b = toLab(hexB);
  return Math.hypot(a.l - b.l, a.a - b.a, a.b - b.b);
}

/**
 * Strip JS/TS single-line and block comments while preserving string/template literals
 * so commented-out identifiers can never satisfy static code checks.
 */
export function stripJsComments(source) {
  let out = "";
  let i = 0;
  const n = source.length;
  while (i < n) {
    const ch = source[i];
    const next = source[i + 1];
    if (ch === "'" || ch === '"' || ch === "`") {
      const quote = ch;
      out += ch;
      i += 1;
      while (i < n) {
        const c = source[i];
        out += c;
        if (c === "\\" && i + 1 < n) {
          out += source[i + 1];
          i += 2;
          continue;
        }
        i += 1;
        if (c === quote) break;
      }
      continue;
    }
    if (ch === "/" && next === "/") {
      i += 2;
      while (i < n && source[i] !== "\n") i += 1;
      continue;
    }
    if (ch === "/" && next === "*") {
      i += 2;
      while (i < n && !(source[i] === "*" && source[i + 1] === "/")) i += 1;
      i = Math.min(n, i + 2);
      continue;
    }
    out += ch;
    i += 1;
  }
  return out;
}

function stripHtmlComments(html) {
  return html.replace(/<!--[\s\S]*?-->/g, "");
}

function walkSourceFiles(dir, out = []) {
  if (!fs.existsSync(dir)) return out;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === "node_modules" || entry.name === ".git" || entry.name === "dist") continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walkSourceFiles(full, out);
    else if (/\.(mjs|js|ts|tsx|css|html|json)$/i.test(entry.name)) out.push(full);
  }
  return out;
}

function extractCssPalette(cssText) {
  const cleanCss = cssText.replace(/\/\*[\s\S]*?\*\//g, "");
  const vars = {};
  const re = /--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\s*;/gi;
  let m;
  while ((m = re.exec(cleanCss)) !== null) {
    vars[m[1].toLowerCase()] = m[2];
  }
  const boardBackground = vars["board-bg"] ?? vars["board-background"] ?? null;
  const pieces = Object.entries(vars)
    .filter(([k]) => k.startsWith("piece-"))
    .map(([k, v]) => ({ id: k, color: v }));
  return { boardBackground, pieces, allColors: Object.values(vars) };
}

function readJsonSafe(filePath) {
  try {
    return { ok: true, data: JSON.parse(fs.readFileSync(filePath, "utf8")) };
  } catch (err) {
    return { ok: false, error: `Invalid JSON in telemetry file ${filePath}: ${err.message}` };
  }
}

function loadFtueTelemetry(root, options) {
  if (options.ftueTelemetry && typeof options.ftueTelemetry === "object") {
    return { source: "options.ftueTelemetry", data: options.ftueTelemetry };
  }
  if (options.telemetryFile) {
    const p = path.resolve(options.telemetryFile);
    if (!fs.existsSync(p)) {
      return { source: p, error: `Telemetry file not found: ${p}`, data: null };
    }
    const res = readJsonSafe(p);
    if (!res.ok) return { source: p, error: res.error, data: null };
    return { source: p, data: res.data?.ftueTelemetry ?? res.data };
  }
  const defaultPath = path.join(root, ".forgewright", "ftue-telemetry.json");
  if (fs.existsSync(defaultPath)) {
    const res = readJsonSafe(defaultPath);
    if (!res.ok) return { source: defaultPath, error: res.error, data: null };
    return { source: defaultPath, data: res.data?.ftueTelemetry ?? res.data };
  }
  if (options.execGate === true) {
    const gateScript = path.join(root, "scripts", "run-gate.mjs");
    if (fs.existsSync(gateScript)) {
      const res = spawnSync(process.execPath, [gateScript], { cwd: root, encoding: "utf8" });
      if (res.status === 0 && res.stdout.trim()) {
        try {
          const parsed = JSON.parse(res.stdout);
          if (parsed && parsed.ftueTelemetry) {
            return { source: "scripts/run-gate.mjs", data: parsed.ftueTelemetry };
          }
          return { source: gateScript, error: "Project run-gate.mjs output missing ftueTelemetry", data: null };
        } catch (err) {
          return { source: gateScript, error: `Project run-gate.mjs returned invalid JSON: ${err.message}`, data: null };
        }
      }
      return { source: gateScript, error: `Project run-gate.mjs failed (exit ${res.status})`, data: null };
    }
  }
  return { source: "none", data: null };
}

function buildGateReport(root, checks, violations, enforce) {
  const mode = enforce === true ? "enforce" : "warning-only";
  const passed = violations.length === 0;
  const blockingFailure = !passed && mode === "enforce";
  return {
    schema: "forgewright-commercial-hit-craft-gate/v2",
    projectDir: root,
    mode,
    status: passed ? "PASS" : mode === "enforce" ? "FAIL" : "WARN",
    passed,
    blockingFailure,
    exitCode: blockingFailure ? 1 : 0,
    calibrationNote:
      mode === "warning-only"
        ? "Warning-only default until D1 calibration kappa >= 0.6; pass --enforce for blocking exit 1."
        : "Enforce mode active: any gate violation exits 1.",
    checks,
    violations,
  };
}

/**
 * Deterministic Forgewright CI Gate verifying Hit-Craft commercial standards:
 * 1) 8s-FTUE Gate (FAILS CLOSED if runtime FTUE telemetry is absent or violates <=2s/<=8s/0-modal bounds)
 * 2) Placed-on-Board Contrast Static Palette Lint (WCAG >= 4.5:1, Delta-E >= 35, Anti-AI-Beige <= 40%)
 * 3) Comment-stripped 0ms ConcurrentInputBuffer + <=10ms TactileJuiceCoordinator import & instantiation check
 * 4) Comment-stripped Visible D7 Hook markers & Rule 11 Zero-Stretch CSS lint
 *
 * Defaults to `warning-only` mode (exitCode 0, status "WARN") until D1 calibration reaches kappa >= 0.6.
 * Pass `{ enforce: true }` or CLI `--enforce` for blocking CI exit 1.
 */
export function runCommercialHitCraftGate(projectDir, options = {}) {
  const root = path.resolve(projectDir);
  const enforce = options.enforce === true;
  if (!fs.existsSync(root)) {
    return buildGateReport(root, [], [`Project directory does not exist: ${root}`], enforce);
  }

  const files = walkSourceFiles(root);
  const srcFiles = files.filter((f) => /\.(mjs|js|ts|tsx)$/i.test(f));
  const cssFiles = files.filter((f) => /\.css$/i.test(f));
  const htmlFiles = files.filter((f) => /\.html$/i.test(f));

  const strippedSrc = srcFiles.map((f) => stripJsComments(fs.readFileSync(f, "utf8"))).join("\n");
  const cleanCss = cssFiles.map((f) => fs.readFileSync(f, "utf8").replace(/\/\*[\s\S]*?\*\//g, "")).join("\n");
  const cleanHtml = htmlFiles.map((f) => stripHtmlComments(fs.readFileSync(f, "utf8"))).join("\n");

  const checks = [];

  // 1. 8s-FTUE Gate (strict fail-closed: requires structured telemetry + code instrumentation)
  const ftueViolations = [];
  const hasFtueImportAndUse =
    /import\s+[\s\S]*?\b(?:FtueTelemetryTracker|evaluateFtueGate)\b[\s\S]*?from\s+["'][^"']+["']/.test(strippedSrc) &&
    /\b(?:new\s+FtueTelemetryTracker\s*\(|evaluateFtueGate\s*\()/.test(strippedSrc);
  const hasZeroTextFtueMarker = /data-zero-text-ftue="true"/i.test(cleanHtml);
  if (!hasFtueImportAndUse) {
    ftueViolations.push("Missing real FtueTelemetryTracker/evaluateFtueGate import and call in src");
  }
  if (!hasZeroTextFtueMarker) {
    ftueViolations.push("Missing data-zero-text-ftue=\"true\" marker in HTML");
  }

  const telemetry = loadFtueTelemetry(root, options);
  if (telemetry.error) {
    ftueViolations.push(telemetry.error);
  } else if (!telemetry.data || typeof telemetry.data !== "object") {
    ftueViolations.push(
      "Missing required FTUE runtime telemetry (fail-closed: provide --telemetry <json>, .forgewright/ftue-telemetry.json, --exec-gate, or options.ftueTelemetry)",
    );
  } else {
    const t = telemetry.data;
    if (typeof t.firstInputMs !== "number" || !Number.isFinite(t.firstInputMs) || t.firstInputMs < 0) {
      ftueViolations.push(`Invalid or missing FTUE firstInputMs (${t.firstInputMs})`);
    } else if (t.firstInputMs > 2000) {
      ftueViolations.push(`FTUE firstInputMs (${t.firstInputMs}) exceeds 2000ms limit`);
    }
    if (typeof t.firstDopamineMs !== "number" || !Number.isFinite(t.firstDopamineMs) || t.firstDopamineMs < 0) {
      ftueViolations.push(`Invalid or missing FTUE firstDopamineMs (${t.firstDopamineMs})`);
    } else if (t.firstDopamineMs > 8000) {
      ftueViolations.push(`FTUE firstDopamineMs (${t.firstDopamineMs}) exceeds 8000ms limit`);
    }
    if (
      typeof t.blockingTextModalCountL1 !== "number" ||
      !Number.isFinite(t.blockingTextModalCountL1) ||
      t.blockingTextModalCountL1 < 0
    ) {
      ftueViolations.push(`Invalid or missing FTUE blockingTextModalCountL1 (${t.blockingTextModalCountL1})`);
    } else if (t.blockingTextModalCountL1 > 0) {
      ftueViolations.push(
        `FTUE detected ${t.blockingTextModalCountL1} blocking text modal(s) on Level 1 (max 0)`,
      );
    }
  }
  checks.push({
    id: "ftue_8s_gate",
    kind: "runtime_telemetry_gate",
    passed: ftueViolations.length === 0,
    details: {
      hasFtueImportAndUse,
      hasZeroTextFtueMarker,
      telemetrySource: telemetry.source,
      telemetryPresent: Boolean(telemetry.data),
    },
    violations: ftueViolations,
  });

  // 2. Placed-on-Board Contrast + Anti-AI-Beige Static Palette Lint
  const contrastViolations = [];
  const palette = options.paletteOverride ?? extractCssPalette(cleanCss);
  let minContrast = null;
  let minDeltaE = null;
  let beigeRatio = null;

  if (!palette.boardBackground || !HEX_COLOR_RE.test(palette.boardBackground)) {
    contrastViolations.push("Missing board background color token (--board-bg) for contrast audit");
  } else if (!palette.pieces || palette.pieces.length === 0) {
    contrastViolations.push("Missing placed piece color tokens (--piece-*) for contrast audit");
  } else {
    for (const piece of palette.pieces) {
      if (!piece || !HEX_COLOR_RE.test(piece.color)) {
        contrastViolations.push(`Invalid hex color for piece "${piece?.id ?? "unknown"}": ${piece?.color}`);
        continue;
      }
      const cr = wcagContrastRatio(piece.color, palette.boardBackground);
      const de = deltaE76(piece.color, palette.boardBackground);
      if (minContrast === null || cr < minContrast) minContrast = cr;
      if (minDeltaE === null || de < minDeltaE) minDeltaE = de;
      if (cr < 4.5 - 1e-9) {
        contrastViolations.push(`Piece "${piece.id}" contrast ${cr.toFixed(2)}:1 < 4.50:1 against board`);
      }
      if (de < 35 - 1e-9) {
        contrastViolations.push(`Piece "${piece.id}" silhouette Delta-E ${de.toFixed(2)} < 35.00`);
      }
    }

    const swatchPixels = palette.pixels ?? [palette.boardBackground, ...palette.pieces.map((p) => p?.color)];
    let beigeCount = 0;
    let validSwatchCount = 0;
    for (const hex of swatchPixels) {
      if (!HEX_COLOR_RE.test(String(hex ?? ""))) continue;
      validSwatchCount += 1;
      const hsv = rgbToHsv(hex);
      if (hsv.s < 25 && hsv.v > 70) beigeCount += 1;
    }
    beigeRatio = validSwatchCount > 0 ? beigeCount / validSwatchCount : 0;
    if (beigeRatio > 0.4 + 1e-9) {
      contrastViolations.push(
        `AI-beige wash ratio ${(beigeRatio * 100).toFixed(1)}% exceeds 40.0% cap (S<25% V>70%)`,
      );
    }
  }
  checks.push({
    id: "placed_on_board_contrast",
    kind: "static_palette_lint",
    passed: contrastViolations.length === 0,
    details: { minContrast, minDeltaE, beigeRatio },
    violations: contrastViolations,
  });

  // 3. Zero-Wait Concurrent Input Buffer (0ms) + <=10ms Haptic-Audio Sync (comment-stripped import + instantiation)
  const inputViolations = [];
  const hasInputBufferImportAndNew =
    /import\s+[\s\S]*?\bConcurrentInputBuffer\b[\s\S]*?from\s+["'][^"']+["']/.test(strippedSrc) &&
    /\bnew\s+ConcurrentInputBuffer\s*\(/.test(strippedSrc);
  const hasTactileImportAndNew =
    /import\s+[\s\S]*?\bTactileJuiceCoordinator\b[\s\S]*?from\s+["'][^"']+["']/.test(strippedSrc) &&
    /\bnew\s+TactileJuiceCoordinator\s*\(/.test(strippedSrc);
  if (!hasInputBufferImportAndNew) {
    inputViolations.push("Missing real ConcurrentInputBuffer import and instantiation in src");
  }
  if (!hasTactileImportAndNew) {
    inputViolations.push("Missing real TactileJuiceCoordinator (<=10ms sync) import and instantiation in src");
  }
  checks.push({
    id: "zero_wait_input_buffer",
    kind: "static_import_and_usage_check",
    passed: inputViolations.length === 0,
    details: { hasInputBufferImportAndNew, hasTactileImportAndNew },
    violations: inputViolations,
  });

  // 4. Visible D7 Hook Markers & Rule 11 Zero-Stretch CSS Lint (comment-stripped)
  const d7UiViolations = [];
  const hasHtmlD7Hook = /data-d7-hook="[^"]+"/i.test(cleanHtml);
  const hasConfigD7Hook =
    /d7Hook\s*:\s*\{[\s\S]*?visibleOnFirstScreen\s*:\s*true[\s\S]*?targetDay\s*:\s*(?:[7-9]|[1-9]\d+)/m.test(
      strippedSrc,
    );
  if (!hasHtmlD7Hook) {
    d7UiViolations.push("Missing visible D7 hook marker (data-d7-hook) in HTML");
  }
  if (!hasConfigD7Hook) {
    d7UiViolations.push("Missing d7Hook.visibleOnFirstScreen=true and targetDay>=7 declaration in src");
  }
  if (/background-size\s*:\s*100%\s+100%/i.test(cleanCss)) {
    d7UiViolations.push("Rule 11 violation: forbidden background-size: 100% 100% in CSS");
  }
  if (/object-fit\s*:\s*fill/i.test(cleanCss)) {
    d7UiViolations.push("Rule 11 violation: forbidden object-fit: fill in CSS");
  }
  checks.push({
    id: "visible_d7_hook_and_zero_stretch_ui",
    kind: "static_marker_and_css_lint",
    passed: d7UiViolations.length === 0,
    details: { hasHtmlD7Hook, hasConfigD7Hook },
    violations: d7UiViolations,
  });

  const violations = checks.flatMap((c) => c.violations);
  return buildGateReport(root, checks, violations, enforce);
}

export function parseCliArgs(argv) {
  let projectDir = process.cwd();
  let telemetryFile = null;
  let execGate = false;
  let enforce = false;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--project" && argv[i + 1]) projectDir = argv[++i];
    else if (argv[i] === "--telemetry" && argv[i + 1]) telemetryFile = argv[++i];
    else if (argv[i] === "--exec-gate") execGate = true;
    else if (argv[i] === "--enforce") enforce = true;
    else if (argv[i] === "--warn-only") enforce = false;
    else if (!argv[i].startsWith("--")) projectDir = argv[i];
  }
  return { projectDir, telemetryFile, execGate, enforce };
}

if (process.argv[1] && fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url))) {
  const cli = parseCliArgs(process.argv.slice(2));
  const report = runCommercialHitCraftGate(cli.projectDir, {
    telemetryFile: cli.telemetryFile,
    execGate: cli.execGate,
    enforce: cli.enforce,
  });
  console.log(JSON.stringify(report, null, 2));
  if (!report.passed && report.mode === "warning-only") {
    console.error(
      `[WARN] commercial-hit-craft-gate: ${report.violations.length} violation(s) recorded in warning-only mode (pass --enforce for blocking exit 1).`,
    );
  }
  process.exit(report.exitCode);
}
