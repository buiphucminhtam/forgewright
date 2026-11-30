#!/usr/bin/env node
/**
 * Capture an ordered temporal frame sequence from a running local web game
 * (Phaser, PixiJS, Three.js, Canvas) for vision-review.sh --type animation|vfx.
 *
 * Usage:
 *   node scripts/art-direction/capture-motion-strip.mjs \
 *     --url http://127.0.0.1:4173 \
 *     --out-dir .forgewright/art-reviews/frames \
 *     --frames 6 --interval-ms 80 \
 *     --strip-out .forgewright/art-reviews/strip.png \
 *     [--selector canvas] [--press Space] [--mode vfx|animation]
 */

import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const LOOPBACK_HOSTS = new Set(['127.0.0.1', 'localhost', '::1', '[::1]']);

function requireValue(argv, idx, flag) {
  if (idx + 1 >= argv.length || argv[idx + 1].startsWith('--')) {
    throw new Error(`${flag} requires a value`);
  }
  return argv[idx + 1];
}

function validateUrl(rawUrl, allowRemote) {
  let parsed;
  try {
    parsed = new URL(rawUrl);
  } catch {
    throw new Error(`Invalid --url: ${rawUrl}`);
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error(`--url must use http:// or https:// (got ${parsed.protocol})`);
  }
  if (!allowRemote && !LOOPBACK_HOSTS.has(parsed.hostname.toLowerCase())) {
    throw new Error(
      `--url host '${parsed.hostname}' is not loopback; pass --allow-remote only for explicitly approved hosts`,
    );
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
  };
  for (let i = 0; i < argv.length; i += 1) {
    const flag = argv[i];
    if (flag === '--help' || flag === '-h') {
      console.log(
        'Usage: capture-motion-strip.mjs --url <http://127.0.0.1:PORT> --out-dir <dir> [--strip-out <png>] [--frames 6] [--interval-ms 80] [--selector canvas] [--press Space] [--mode vfx|animation] [--allow-remote]',
      );
      process.exit(0);
    } else if (flag === '--allow-remote') {
      opts.allowRemote = true;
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
    } else {
      throw new Error(`Unknown flag: ${flag}`);
    }
  }
  if (!opts.url || !opts.outDir) {
    throw new Error('--url and --out-dir are required');
  }
  opts.url = validateUrl(opts.url, opts.allowRemote);
  if (!Number.isInteger(opts.frames) || opts.frames < 2 || opts.frames > 60) {
    throw new Error('--frames must be an integer between 2 and 60');
  }
  if (!Number.isFinite(opts.intervalMs) || opts.intervalMs < 0 || opts.intervalMs > 10000) {
    throw new Error('--interval-ms must be between 0 and 10000');
  }
  if (!Number.isInteger(opts.width) || opts.width < 64 || opts.width > 4096) {
    throw new Error('--width must be an integer between 64 and 4096');
  }
  if (!Number.isInteger(opts.height) || opts.height < 64 || opts.height > 4096) {
    throw new Error('--height must be an integer between 64 and 4096');
  }
  if (opts.mode !== 'vfx' && opts.mode !== 'animation') {
    throw new Error('--mode must be vfx or animation');
  }
  return opts;
}

async function run() {
  const opts = parseArgs(process.argv.slice(2));
  let playwright;
  try {
    playwright = await import('playwright');
  } catch {
    console.error('[capture-motion-strip] UNVERIFIED: playwright package is not installed in this environment.');
    process.exit(2);
  }

  mkdirSync(opts.outDir, { recursive: true });
  // Remove stale frame-*.png from prior runs so sprite-anim-qc reads only this capture
  for (const name of readdirSync(opts.outDir)) {
    if (/^frame-\d+\.png$/i.test(name)) {
      rmSync(path.join(opts.outDir, name), { force: true });
    }
  }

  const browser = await playwright.chromium.launch({ headless: true });
  let page = null;
  const captured = [];
  try {
    page = await browser.newPage({ viewport: { width: opts.width, height: opts.height } });
    await page.goto(opts.url, { waitUntil: 'networkidle', timeout: 20000 });
    const target = opts.selector ? page.locator(opts.selector).first() : null;
    if (opts.press) {
      await page.keyboard.press(opts.press);
    }
    for (let idx = 0; idx < opts.frames; idx += 1) {
      const framePath = path.join(opts.outDir, `frame-${String(idx).padStart(3, '0')}.png`);
      if (target && (await target.count()) > 0) {
        await target.screenshot({ path: framePath });
      } else {
        await page.screenshot({ path: framePath });
      }
      captured.push(framePath);
      if (idx + 1 < opts.frames && opts.intervalMs > 0) {
        await page.waitForTimeout(opts.intervalMs);
      }
    }
  } finally {
    if (page) {
      await page.close().catch((e) => console.error(`[capture-motion-strip] close page: ${e.message}`));
    }
    await browser.close().catch((e) => console.error(`[capture-motion-strip] close browser: ${e.message}`));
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
  console.error(`[capture-motion-strip] ERROR: ${err.message}`);
  process.exit(1);
});
