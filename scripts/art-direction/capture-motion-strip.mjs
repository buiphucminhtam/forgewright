#!/usr/bin/env node
/**
 * Capture temporal frame sequences (--mode vfx|animation) or named in-context
 * still shots (--mode still --shots gameplay,lineup) from a running local web
 * game (Phaser, PixiJS, Three.js, Canvas).
 *
 * Extending this canonical capture CLI keeps argument/URL validation,
 * loopback-only enforcement, Playwright/Chromium UNVERIFIED handling, and
 * guaranteed browser cleanup in one place.
 *
 * Usage:
 *   node scripts/art-direction/capture-motion-strip.mjs \
 *     --url http://127.0.0.1:4173 \
 *     --out-dir .forgewright/art-reviews/frames \
 *     --frames 6 --interval-ms 80 \
 *     --strip-out .forgewright/art-reviews/strip.png \
 *     [--selector canvas] [--press Space] [--mode vfx|animation]
 *
 *   node scripts/art-direction/capture-motion-strip.mjs \
 *     --url http://127.0.0.1:4173 \
 *     --out-dir .forgewright/art-reviews/stills \
 *     --mode still --shots gameplay,lineup \
 *     [--shot-fallback query|hash] [--read-check] [--regions regions.json] \
 *     [--selector canvas] [--width 960] [--height 600]
 */

import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '::1', '[::1]']);
const SHOT_FILENAMES = Object.freeze({
  gameplay: 'gameplay-camera.png',
  lineup: 'lineup.png',
});
const SHOT_EVIDENCE_KINDS = Object.freeze({
  gameplay: 'gameplay-camera-capture',
  lineup: 'lineup-capture',
});
const VALID_SHOT_FALLBACKS = new Set(['query', 'hash']);

class CliError extends Error {
  constructor(message, exitCode = 2, prefix = 'ERROR') {
    super(message);
    this.name = 'CliError';
    this.exitCode = exitCode;
    this.prefix = prefix;
  }
}

function requireValue(argv, idx, flag) {
  if (idx + 1 >= argv.length || argv[idx + 1].startsWith('--')) {
    throw new CliError(`${flag} requires a value`, 2);
  }
  return argv[idx + 1];
}

function validateUrl(rawUrl, allowRemote) {
  let parsed;
  try {
    parsed = new URL(rawUrl);
  } catch {
    throw new CliError(`Invalid --url: ${rawUrl}`, 2);
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new CliError(`--url must use http:// or https:// (got ${parsed.protocol})`, 2);
  }
  if (!allowRemote && !LOOPBACK_HOSTS.has(parsed.hostname.toLowerCase())) {
    throw new CliError(
      `--url host '${parsed.hostname}' is not loopback; pass --allow-remote only for explicitly approved hosts`,
      2,
    );
  }
  return parsed.toString();
}

function parseShots(rawShots) {
  if (!rawShots || !rawShots.trim()) {
    throw new CliError(
      `--shots must be a non-empty comma-separated list of supported shots (${Object.keys(SHOT_FILENAMES).join(', ')})`,
      2,
    );
  }
  const seen = new Set();
  const shots = [];
  for (const part of rawShots.split(',')) {
    const name = part.trim();
    if (!name) {
      throw new CliError('--shots must not contain empty shot names', 2);
    }
    if (!Object.prototype.hasOwnProperty.call(SHOT_FILENAMES, name)) {
      throw new CliError(
        `Unknown shot '${name}' in --shots; supported shots: ${Object.keys(SHOT_FILENAMES).join(', ')}`,
        2,
      );
    }
    if (seen.has(name)) {
      throw new CliError(`Duplicate shot '${name}' in --shots`, 2);
    }
    seen.add(name);
    shots.push(name);
  }
  return shots;
}

function buildFallbackShotUrl(baseUrl, fallbackMode, shotName) {
  const parsed = new URL(baseUrl);
  if (fallbackMode === 'query') {
    parsed.searchParams.set('shot', shotName);
  } else if (fallbackMode === 'hash') {
    parsed.hash = `shot=${encodeURIComponent(shotName)}`;
  }
  return parsed.toString();
}

function parseArgs(argv) {
  const opts = {
    url: '',
    outDir: '',
    stripOut: '',
    frames: 6,
    intervalMs: 80,
    selector: 'canvas',
    press: '',
    width: 960,
    height: 600,
    mode: 'vfx',
    allowRemote: false,
    shots: [],
    shotFallback: '',
    readCheck: false,
    regions: '',
  };
  let hasShots = false;
  let shotsRaw = '';
  let hasShotFallback = false;
  let hasRegions = false;

  for (let i = 0; i < argv.length; i += 1) {
    const flag = argv[i];
    if (flag === '--help' || flag === '-h') {
      console.log(
        'Usage: capture-motion-strip.mjs --url <http://127.0.0.1:PORT> --out-dir <dir> [--mode vfx|animation|still] [--strip-out <png>] [--frames 6] [--interval-ms 80] [--selector canvas] [--press Space] [--width 960] [--height 600] [--shots gameplay,lineup] [--shot-fallback query|hash] [--read-check] [--regions <json>] [--allow-remote]',
      );
      process.exit(0);
    } else if (flag === '--allow-remote') {
      opts.allowRemote = true;
    } else if (flag === '--read-check') {
      opts.readCheck = true;
    } else if (flag === '--url') {
      opts.url = requireValue(argv, i, flag); i += 1;
    } else if (flag === '--out-dir') {
      opts.outDir = requireValue(argv, i, flag); i += 1;
    } else if (flag === '--strip-out') {
      opts.stripOut = requireValue(argv, i, flag); i += 1;
    } else if (flag === '--frames') {
      opts.frames = Number(requireValue(argv, i, flag)); i += 1;
    } else if (flag === '--interval-ms') {
      opts.intervalMs = Number(requireValue(argv, i, flag)); i += 1;
    } else if (flag === '--selector') {
      opts.selector = requireValue(argv, i, flag); i += 1;
    } else if (flag === '--press') {
      opts.press = requireValue(argv, i, flag); i += 1;
    } else if (flag === '--width') {
      opts.width = Number(requireValue(argv, i, flag)); i += 1;
    } else if (flag === '--height') {
      opts.height = Number(requireValue(argv, i, flag)); i += 1;
    } else if (flag === '--mode') {
      opts.mode = requireValue(argv, i, flag); i += 1;
    } else if (flag === '--shots') {
      shotsRaw = requireValue(argv, i, flag); hasShots = true; i += 1;
    } else if (flag === '--shot-fallback') {
      opts.shotFallback = requireValue(argv, i, flag); hasShotFallback = true; i += 1;
    } else if (flag === '--regions') {
      opts.regions = requireValue(argv, i, flag); hasRegions = true; i += 1;
    } else {
      throw new CliError(`Unknown flag: ${flag}`, 2);
    }
  }
  if (!opts.url || !opts.outDir) {
    throw new CliError('--url and --out-dir are required', 2);
  }
  opts.url = validateUrl(opts.url, opts.allowRemote);
  if (!Number.isInteger(opts.frames) || opts.frames < 2 || opts.frames > 60) {
    throw new CliError('--frames must be an integer between 2 and 60', 2);
  }
  if (!Number.isFinite(opts.intervalMs) || opts.intervalMs < 0 || opts.intervalMs > 10000) {
    throw new CliError('--interval-ms must be between 0 and 10000', 2);
  }
  if (!Number.isInteger(opts.width) || opts.width < 64 || opts.width > 4096) {
    throw new CliError('--width must be an integer between 64 and 4096', 2);
  }
  if (!Number.isInteger(opts.height) || opts.height < 64 || opts.height > 4096) {
    throw new CliError('--height must be an integer between 64 and 4096', 2);
  }
  if (opts.mode !== 'vfx' && opts.mode !== 'animation' && opts.mode !== 'still') {
    throw new CliError('--mode must be vfx, animation, or still', 2);
  }

  if (opts.mode === 'still') {
    if (!hasShots) {
      throw new CliError(
        `--shots is required when --mode still is used (supported: ${Object.keys(SHOT_FILENAMES).join(', ')})`,
        2,
      );
    }
    opts.shots = parseShots(shotsRaw);
    if (hasShotFallback && !VALID_SHOT_FALLBACKS.has(opts.shotFallback)) {
      throw new CliError("--shot-fallback must be 'query' or 'hash'", 2);
    }
    if (hasRegions) {
      if (!opts.readCheck) {
        throw new CliError('--regions requires --read-check', 2);
      }
      if (!opts.regions.trim()) {
        throw new CliError('--regions requires a non-empty file path', 2);
      }
      if (!existsSync(opts.regions)) {
        throw new CliError(`--regions file not found: ${opts.regions}`, 2);
      }
    }
    if (opts.stripOut) {
      throw new CliError('--strip-out is only supported with --mode vfx or --mode animation', 2);
    }
  } else if (hasShots || hasShotFallback || opts.readCheck || hasRegions) {
    throw new CliError(
      '--shots, --shot-fallback, --read-check, and --regions are only supported with --mode still',
      2,
    );
  }

  return opts;
}

async function launchChromium(chromium) {
  const explicitExe = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;
  if (explicitExe) {
    try {
      return await chromium.launch({ headless: true, executablePath: explicitExe });
    } catch (err) {
      throw new CliError(
        `Chromium binary at PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH could not be launched: ${err.message}`,
        2,
        'UNVERIFIED',
      );
    }
  }
  try {
    return await chromium.launch({ headless: true });
  } catch (primaryErr) {
    const chrome = [
      process.env.CHROME_PATH,
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/usr/bin/google-chrome',
      '/usr/bin/chromium',
      '/usr/bin/chromium-browser',
    ].find((p) => p && existsSync(p));
    if (chrome) {
      try {
        return await chromium.launch({ headless: true, executablePath: chrome });
      } catch {
        // Fall through to channel attempt below.
      }
    }
    try {
      return await chromium.launch({ headless: true, channel: 'chrome' });
    } catch {
      throw new CliError(
        `Chromium browser binary is not installed or could not be launched: ${primaryErr.message}`,
        2,
        'UNVERIFIED',
      );
    }
  }
}

async function captureTarget(page, selector, destPath) {
  const target = selector ? page.locator(selector).first() : null;
  if (target && (await target.count()) > 0) {
    await target.screenshot({ path: destPath });
  } else {
    await page.screenshot({ path: destPath });
  }
}

async function waitForRenderSettle(page) {
  await page.evaluate(
    () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  );
}

async function captureMotionFrames(page, opts) {
  await page.goto(opts.url, { waitUntil: 'networkidle', timeout: 20000 });
  if (opts.press) {
    await page.keyboard.press(opts.press);
  }
  const captured = [];
  for (let idx = 0; idx < opts.frames; idx += 1) {
    const framePath = path.join(opts.outDir, `frame-${String(idx).padStart(3, '0')}.png`);
    await captureTarget(page, opts.selector, framePath);
    captured.push(framePath);
    if (idx + 1 < opts.frames && opts.intervalMs > 0) {
      await page.waitForTimeout(opts.intervalMs);
    }
  }
  return captured;
}

async function captureStillShots(page, opts) {
  await page.goto(opts.url, { waitUntil: 'networkidle', timeout: 20000 });
  const hasHook = await page.evaluate(
    () =>
      Boolean(
        window.__forgewrightCapture &&
          typeof window.__forgewrightCapture.setShot === 'function',
      ),
  );

  const shots = {};
  let shotSwitchMethod;

  if (hasHook) {
    shotSwitchMethod = 'hook';
    for (const shot of opts.shots) {
      await page.evaluate(async (shotName) => {
        await window.__forgewrightCapture.setShot(shotName);
      }, shot);
      await waitForRenderSettle(page);
      const shotPath = path.join(opts.outDir, SHOT_FILENAMES[shot]);
      await captureTarget(page, opts.selector, shotPath);
      shots[shot] = {
        path: shotPath,
        evidenceKind: SHOT_EVIDENCE_KINDS[shot],
      };
    }
  } else if (opts.shotFallback) {
    shotSwitchMethod = opts.shotFallback;
    for (const shot of opts.shots) {
      const shotUrl = buildFallbackShotUrl(opts.url, opts.shotFallback, shot);
      await page.goto(shotUrl, { waitUntil: 'networkidle', timeout: 20000 });
      await waitForRenderSettle(page);
      const shotPath = path.join(opts.outDir, SHOT_FILENAMES[shot]);
      await captureTarget(page, opts.selector, shotPath);
      shots[shot] = {
        path: shotPath,
        evidenceKind: SHOT_EVIDENCE_KINDS[shot],
      };
    }
  } else {
    throw new CliError(
      'page does not expose window.__forgewrightCapture.setShot(name); expose window.__forgewrightCapture.setShot or pass --shot-fallback query|hash if the game switches shots via URL',
      2,
      'UNVERIFIED',
    );
  }

  return { shotSwitchMethod, shots };
}

function runReadCheckForShots(opts, shots) {
  const readCheckScript = path.join(path.dirname(fileURLToPath(import.meta.url)), 'read-check.py');
  if (!existsSync(readCheckScript)) {
    throw new CliError(`read-check.py not found at ${readCheckScript}`, 2, 'UNVERIFIED');
  }
  for (const shot of opts.shots) {
    const entry = shots[shot];
    const stem = path.basename(entry.path, path.extname(entry.path));
    const grayscaleOut = path.join(opts.outDir, `${stem}-grayscale.png`);
    const squintOut = path.join(opts.outDir, `${stem}-squint.png`);
    const rcArgs = [
      readCheckScript,
      entry.path,
      '--grayscale-out',
      grayscaleOut,
      '--squint-out',
      squintOut,
    ];
    if (opts.regions) {
      rcArgs.push('--regions', opts.regions);
    }
    const proc = spawnSync('python3', rcArgs, { encoding: 'utf-8', timeout: 60000 });
    // Exit 0 (PASS) and 1 (findings FAIL) both write outputs & JSON; exit >=2 is a hard/usage error.
    if (
      proc.error ||
      (proc.status !== 0 && proc.status !== 1) ||
      !existsSync(grayscaleOut) ||
      !existsSync(squintOut)
    ) {
      const detail = (proc.stderr || proc.stdout || (proc.error ? proc.error.message : '')).trim();
      const exitCode = proc.status === 2 ? 2 : 1;
      throw new CliError(
        `read-check.py failed for shot '${shot}' (exit=${proc.status}): ${detail}`,
        exitCode,
      );
    }
    let report;
    try {
      report = JSON.parse(proc.stdout);
    } catch {
      throw new CliError(`read-check.py emitted invalid JSON for shot '${shot}'`, 1);
    }
    entry.grayscalePath = grayscaleOut;
    entry.squintPath = squintOut;
    entry.readCheck = report;
    entry.readCheckExitCode = proc.status;
  }
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  let playwright;
  try {
    playwright = await import('playwright');
  } catch {
    throw new CliError(
      'playwright package is not installed in this environment.',
      2,
      'UNVERIFIED',
    );
  }

  mkdirSync(opts.outDir, { recursive: true });
  if (opts.mode === 'still') {
    for (const shot of opts.shots) {
      const shotFile = SHOT_FILENAMES[shot];
      const stem = path.basename(shotFile, path.extname(shotFile));
      rmSync(path.join(opts.outDir, shotFile), { force: true });
      if (opts.readCheck) {
        rmSync(path.join(opts.outDir, `${stem}-grayscale.png`), { force: true });
        rmSync(path.join(opts.outDir, `${stem}-squint.png`), { force: true });
      }
    }
  } else {
    // Remove stale frame-*.png from prior runs so sprite-anim-qc reads only this capture
    for (const name of readdirSync(opts.outDir)) {
      if (/^frame-\d+\.png$/i.test(name)) {
        rmSync(path.join(opts.outDir, name), { force: true });
      }
    }
  }

  const browser = await launchChromium(playwright.chromium);
  let page = null;
  let captured = [];
  let stillResult = null;
  try {
    page = await browser.newPage({ viewport: { width: opts.width, height: opts.height } });
    if (opts.mode === 'still') {
      stillResult = await captureStillShots(page, opts);
    } else {
      captured = await captureMotionFrames(page, opts);
    }
  } finally {
    if (page) {
      await page.close().catch((e) => console.error(`[capture-motion-strip] close page: ${e.message}`));
    }
    if (browser) {
      await browser.close().catch((e) => console.error(`[capture-motion-strip] close browser: ${e.message}`));
    }
  }

  if (opts.mode === 'still') {
    if (opts.readCheck) {
      runReadCheckForShots(opts, stillResult.shots);
    }
    const summary = {
      mode: 'still',
      outDir: opts.outDir,
      shotSwitchMethod: stillResult.shotSwitchMethod,
      shots: stillResult.shots,
    };
    console.log(JSON.stringify(summary, null, 2));
    return;
  }

  const summary = { frames: captured, outDir: opts.outDir };
  if (opts.stripOut) {
    const qcScript = path.join(path.dirname(fileURLToPath(import.meta.url)), 'sprite-anim-qc.py');
    const proc = spawnSync(
      'python3',
      [
        qcScript,
        opts.outDir,
        '--mode',
        opts.mode,
        '--allow-border-touch',
        '--temporal-strip',
        opts.stripOut,
      ],
      { encoding: 'utf-8', timeout: 60000 },
    );
    // Exit 0 (PASS/WARN) and 1 (QC findings FAIL) both write the temporal strip; exit >=2 is a hard error.
    if (proc.error || (proc.status !== 0 && proc.status !== 1) || !existsSync(opts.stripOut)) {
      throw new Error(
        `sprite-anim-qc.py failed (exit=${proc.status}): ${(proc.stderr || proc.stdout || '').trim()}`,
      );
    }
    summary.temporalStrip = opts.stripOut;
    try {
      summary.qc = JSON.parse(proc.stdout);
    } catch {
      summary.qcStatus = proc.status === 0 ? 'PASS_OR_WARN' : 'FAIL';
    }
  }
  console.log(JSON.stringify(summary, null, 2));
}

run().catch((err) => {
  if (err instanceof CliError) {
    console.error(`[capture-motion-strip] ${err.prefix}: ${err.message}`);
    process.exit(err.exitCode);
  }
  console.error(`[capture-motion-strip] ERROR: ${err.message}`);
  process.exit(1);
});
