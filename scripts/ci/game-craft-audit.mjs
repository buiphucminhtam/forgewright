#!/usr/bin/env node
/**
 * Zero-dependency deterministic audit for studio 2D/3D/mobile game repositories.
 * Checks performance, WebGL/Phaser resource hygiene, monetization/compliance parity,
 * bundle caps, Fastlane release hazards, and literal em/en dash leaks.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const CODE_EXTENSIONS = new Set([".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"]);
const TEXT_EXTENSIONS = new Set([
  ".js",
  ".jsx",
  ".ts",
  ".tsx",
  ".mjs",
  ".cjs",
  ".json",
  ".md",
  ".txt",
  ".html",
  ".xml",
  ".plist",
  ".yaml",
  ".yml",
]);
const IGNORED_DIRS = new Set([
  ".git",
  "node_modules",
  "dist",
  "www",
  "build",
  ".next",
  ".turbo",
  "coverage",
  "Pods",
  ".gradle",
  "DerivedData",
  ".forgewright",
  ".gitnexus",
  ".venv",
  "__pycache__",
  "forgewright",
  ".agents",
  ".claude",
  ".gemini",
]);
const IGNORED_REL_PREFIXES = [
  "android/app/src/main/assets/public/",
  "phaser4/android/app/src/main/assets/public/",
  "ios/App/App/public/",
  "phaser4/ios/App/App/public/",
];
const DASH_EXEMPT_FILES = new Set(["AGENTS.md", "CLAUDE.md", "GEMINI.md"]);

const PORTAL_LIMITS_BYTES = {
  auto: { warnBytes: 8 * 1024 * 1024, failBytes: 20 * 1024 * 1024, label: "auto (8 MB Poki warn / 20 MB mobile fail)" },
  poki: { warnBytes: 5 * 1024 * 1024, failBytes: 8 * 1024 * 1024, label: "poki (5 MB warn / 8 MB fail)" },
  crazygames: { warnBytes: 20 * 1024 * 1024, failBytes: 50 * 1024 * 1024, label: "crazygames (20 MB warn / 50 MB hard)" },
  mobile: { warnBytes: 12 * 1024 * 1024, failBytes: 20 * 1024 * 1024, label: "mobile (12 MB warn / 20 MB fail)" },
};

const MEDIATION_DOMAINS = [
  { pkgPattern: /applovin/i, domain: "applovin.com" },
  { pkgPattern: /unity[-_]?ads|com\.unity3d\.ads/i, domain: "unity3d.com" },
  { pkgPattern: /vungle|liftoff/i, domain: "vungle.com" },
  { pkgPattern: /mintegral/i, domain: "mintegral.com" },
  { pkgPattern: /ironsource/i, domain: "ironsource.com" },
  { pkgPattern: /pangle/i, domain: "pangleglobal.com" },
  { pkgPattern: /facebook|meta[-_]?audience|audience[-_]?network/i, domain: "facebook.com" },
];

const TEST_PATH_RE = /(?:^|\/)(?:tests?|__tests__|fixtures?|mocks?|e2e)(?:\/|$)|\.(?:test|spec)\.[a-z]+$/i;

function isTestFile(relPath) {
  return TEST_PATH_RE.test(relPath);
}

class UsageError extends Error {
  constructor(message) {
    super(message);
    this.name = "UsageError";
    this.exitCode = 2;
  }
}

const VALID_PORTALS = Object.keys(PORTAL_LIMITS_BYTES);

function validatePortal(portal) {
  const value = portal === undefined || portal === null ? "auto" : String(portal);
  if (!Object.prototype.hasOwnProperty.call(PORTAL_LIMITS_BYTES, value)) {
    throw new UsageError(`Unknown --portal '${value}'. Valid values: ${VALID_PORTALS.join(", ")}.`);
  }
  return value;
}

function assertReadableDir(dirPath, label) {
  let stat;
  try {
    stat = fs.statSync(dirPath);
  } catch (err) {
    throw new UsageError(`${label} does not exist or cannot be accessed: ${dirPath} (${err.code || err.message}).`);
  }
  if (!stat.isDirectory()) {
    throw new UsageError(`${label} is not a directory: ${dirPath}.`);
  }
  try {
    fs.readdirSync(dirPath);
  } catch (err) {
    throw new UsageError(`${label} is not readable: ${dirPath} (${err.code || err.message}).`);
  }
}

function readTextSafe(filePath) {
  try {
    return fs.readFileSync(filePath, "utf8");
  } catch (err) {
    return null;
  }
}

function walkRepo(rootDir, opts = {}) {
  const results = [];
  const skipDirs = opts.skipDirs || IGNORED_DIRS;
  function visit(currentDir) {
    let entries;
    try {
      entries = fs.readdirSync(currentDir, { withFileTypes: true });
    } catch (err) {
      return;
    }
    entries.sort((a, b) => a.name.localeCompare(b.name));
    for (const entry of entries) {
      if (entry.isDirectory()) {
        if (!skipDirs.has(entry.name) && !entry.name.startsWith("dist-")) {
          visit(path.join(currentDir, entry.name));
        }
        continue;
      }
      if (!entry.isFile()) continue;
      const fullPath = path.join(currentDir, entry.name);
      const relPath = path.relative(rootDir, fullPath).split(path.sep).join("/");
      if (IGNORED_REL_PREFIXES.some((prefix) => relPath.startsWith(prefix))) continue;
      results.push({ fullPath, relPath, ext: path.extname(entry.name).toLowerCase() });
    }
  }
  visit(rootDir);
  return results;
}

function lineNumberAt(text, index) {
  let line = 1;
  for (let i = 0; i < index; i += 1) {
    if (text.charCodeAt(i) === 10) line += 1;
  }
  return line;
}

function extractBraceBlock(text, openBraceIndex, maxChars = 6000) {
  let depth = 0;
  const endLimit = Math.min(text.length, openBraceIndex + maxChars);
  for (let i = openBraceIndex; i < endLimit; i += 1) {
    const ch = text[i];
    if (ch === "{") depth += 1;
    else if (ch === "}") {
      depth -= 1;
      if (depth === 0) return text.slice(openBraceIndex, i + 1);
    }
  }
  return text.slice(openBraceIndex, endLimit);
}

function addFinding(findings, rule, severity, file, line, message) {
  findings.push({ rule, severity, file, line: line || 1, message });
}

function checkHemisphereLight(files, findings) {
  const ctorRe = /new\s+(?:THREE\.)?HemisphereLight\s*\(([^)]*)\)/g;
  const propRe = /(?<![\w$])((?:[\w$]*)hemi[\w$]*)\s*\.intensity\s*=\s*([0-9]+(?:\.[0-9]+)?)/gi;
  for (const item of files) {
    if (!CODE_EXTENSIONS.has(item.ext) || isTestFile(item.relPath)) continue;
    const text = readTextSafe(item.fullPath);
    if (!text) continue;
    for (const match of text.matchAll(ctorRe)) {
      const args = match[1].split(",").map((part) => part.trim());
      if (args.length >= 3) {
        const val = Number.parseFloat(args[2]);
        if (Number.isFinite(val) && val > 1.35) {
          addFinding(
            findings,
            "hemisphere-light-flood",
            "fail",
            item.relPath,
            lineNumberAt(text, match.index || 0),
            `HemisphereLight intensity ${val} exceeds 1.35 cap (causes BT.709 washout).`
          );
        }
      }
    }
    for (const match of text.matchAll(propRe)) {
      const val = Number.parseFloat(match[2]);
      if (Number.isFinite(val) && val > 1.35) {
        addFinding(
          findings,
          "hemisphere-light-flood",
          "fail",
          item.relPath,
          lineNumberAt(text, match.index || 0),
          `${match[1]}.intensity = ${val} exceeds 1.35 cap.`
        );
      }
    }
  }
}

function checkGpuDisposeAndHotLoops(files, findings) {
  const gpuAllocRe = /new\s+(?:THREE\.)?(?:BufferGeometry|BoxGeometry|SphereGeometry|PlaneGeometry|CylinderGeometry|WebGLRenderTarget|CanvasTexture|DataTexture|ShaderMaterial)\s*\(/g;
  const disposerHintRe = /\.dispose\s*\(|ScopedResourceDisposer|VoxelDisposer|BiomeResourceRegistry|mergeBiomeGeometries|\.disposeAll\s*\(|cleanupOwnedResources|Phaser\.Scenes\.Events\.SHUTDOWN/;
  const loopHeadRe = /(?:(?:^|[\s;])(?:function\s+)?(?:update|tick|animate|renderFrame|onFrame)\s*\([^)]*\)\s*(?::\s*[\w.<>\[\]| ]+)?\s*\{|requestAnimationFrame\s*\(\s*(?:\([^)]*\)|[a-zA-Z_$][\w$]*)\s*=>\s*\{)/gm;

  for (const item of files) {
    if (!CODE_EXTENSIONS.has(item.ext) || isTestFile(item.relPath)) continue;
    const text = readTextSafe(item.fullPath);
    if (!text) continue;

    gpuAllocRe.lastIndex = 0;
    const allocMatches = [...text.matchAll(gpuAllocRe)];
    if (allocMatches.length > 0 && !disposerHintRe.test(text)) {
      const firstUnreturned = allocMatches.find((m) => {
        const prefix = text.slice(Math.max(0, (m.index || 0) - 24), m.index || 0);
        return !/\breturn\s+$/.test(prefix);
      });
      if (firstUnreturned) {
        addFinding(
          findings,
          "gpu-dispose-missing",
          "fail",
          item.relPath,
          lineNumberAt(text, firstUnreturned.index || 0),
          "Allocates Three.js geometry/texture/renderTarget without .dispose() or lifecycle disposer."
        );
      }
    }

    for (const match of text.matchAll(loopHeadRe)) {
      const braceIdx = match[0].lastIndexOf("{") + (match.index || 0);
      const body = extractBraceBlock(text, braceIdx);
      const bodyStart = braceIdx;
      const logMatch = /\bconsole\.(?:log|debug|info)\s*\(/.exec(body);
      if (logMatch) {
        addFinding(
          findings,
          "frame-loop-console-log",
          "fail",
          item.relPath,
          lineNumberAt(text, bodyStart + logMatch.index),
          "Raw console.log/debug/info inside render or update loop triggers GC and DevTools stall."
        );
      }
      const cloneMatch = /\.material\.clone\s*\(/.exec(body);
      if (cloneMatch) {
        addFinding(
          findings,
          "hot-loop-material-clone",
          "fail",
          item.relPath,
          lineNumberAt(text, bodyStart + cloneMatch.index),
          "material.clone() inside render/update loop causes shader recompilation and GPU memory leak."
        );
      }
    }
  }
}

function checkNativeReleaseBuildAdMobIds(item, text, testAdMobRe, findings) {
  const base = path.basename(item.relPath);
  if (item.ext === ".pbxproj") {
    const configBlockRe = /\b[0-9A-F]{24}\s*\/\*\s*[^*]+\s*\*\/\s*=\s*\{/g;
    for (const match of text.matchAll(configBlockRe)) {
      const start = (match.index || 0) + match[0].length - 1;
      const block = extractBraceBlock(text, start, 12000);
      if (!/name\s*=\s*"?Release"?\s*;/.test(block)) continue;
      for (const idMatch of block.matchAll(testAdMobRe)) {
        addFinding(
          findings,
          "admob-test-id-in-source",
          "fail",
          item.relPath,
          lineNumberAt(text, start + (idMatch.index || 0)),
          `Google demo AdMob ID (${idMatch[0]}) configured in Xcode Release build settings.`
        );
      }
    }
    return;
  }
  if (/^build\.gradle(?:\.kts)?$/i.test(base)) {
    const releaseHeadRe = /(?:^|\s)release\s*\{/gm;
    for (const match of text.matchAll(releaseHeadRe)) {
      const braceIdx = (match.index || 0) + match[0].lastIndexOf("{");
      const block = extractBraceBlock(text, braceIdx, 12000);
      if (!/manifestPlaceholders|buildConfigField|resValue|minifyEnabled/.test(block)) continue;
      for (const idMatch of block.matchAll(testAdMobRe)) {
        const absIdx = braceIdx + (idMatch.index || 0);
        const lineEndRaw = text.indexOf("\n", absIdx);
        const lineEnd = lineEndRaw === -1 ? text.length : lineEndRaw;
        const lineContent = text.slice(text.lastIndexOf("\n", absIdx) + 1, lineEnd);
        if (/\.(?:contains|startsWith)\s*\(|===?|!==?|throw\s+new\s+GradleException/i.test(lineContent)) continue;
        addFinding(
          findings,
          "admob-test-id-in-source",
          "fail",
          item.relPath,
          lineNumberAt(text, absIdx),
          `Google demo AdMob ID (${idMatch[0]}) referenced in Android release buildType.`
        );
      }
    }
  }
}

const NON_RUNTIME_AD_PATH_RE = /(?:^|\/)(?:docs|artifacts|release-evidence)(?:\/|$)|(?:^|\/)Assets\/GoogleMobileAds\/Editor\//i;

function checkAdMobIds(files, findings) {
  const testAdMobRe = /ca-app-pub-3940256099942544(?:~|\/)\d+/g;
  const emptyAdEnvRe = /^(?:VITE_|EXPO_PUBLIC_|CAPACITOR_|ADMOB_)[A-Z0-9_]*(?:ADMOB|AD_UNIT|BANNER|INTERSTITIAL|REWARDED)[A-Z0-9_]*=(?:['"]\s*['"])?\s*$/gm;
  const emptyAdConstRe = /\bexport\s+const\s+[A-Z0-9_]*(?:ADMOB|AD_UNIT)[A-Z0-9_]*\s*=\s*['"]\s*['"]/g;
  const emptyPlistAdRe = /<key>GADApplicationIdentifier<\/key>\s*<string>\s*<\/string>/g;
  const emptyManifestAdRe = /android:name="com\.google\.android\.gms\.ads\.APPLICATION_ID"[^>]*android:value="\s*"/g;

  for (const item of files) {
    const isNativeBuildFile = item.ext === ".pbxproj" || /^build\.gradle(?:\.kts)?$/i.test(path.basename(item.relPath));
    if (!TEXT_EXTENSIONS.has(item.ext) && !item.relPath.includes(".env.") && !isNativeBuildFile) {
      continue;
    }
    if (isTestFile(item.relPath)) continue;
    const text = readTextSafe(item.fullPath);
    if (!text) continue;

    if (isNativeBuildFile) {
      if (!NON_RUNTIME_AD_PATH_RE.test(item.relPath)) {
        checkNativeReleaseBuildAdMobIds(item, text, testAdMobRe, findings);
      }
      continue;
    }

    const isProdEnv = /\.env\.production(?:\.|$)/i.test(item.relPath);
    const isNativeManifest = /(?:AndroidManifest\.xml|Info\.plist|capacitor\.config\.[jt]s|capacitor\.config\.json)$/i.test(item.relPath);
    const isAdConfigCode = (CODE_EXTENSIONS.has(item.ext) || item.ext === ".json") && !NON_RUNTIME_AD_PATH_RE.test(item.relPath);

    if (isProdEnv || isNativeManifest || isAdConfigCode) {
      for (const m of text.matchAll(testAdMobRe)) {
        const lineEndRaw = text.indexOf("\n", m.index || 0);
        const lineEnd = lineEndRaw === -1 ? text.length : lineEndRaw;
        const lineContent = text.slice(text.lastIndexOf("\n", m.index || 0) + 1, lineEnd);
        const looksUnsafe = isProdEnv || isNativeManifest || !/dev|sandbox|debug|testMode/i.test(lineContent);
        if (looksUnsafe) {
          addFinding(
            findings,
            "admob-test-id-in-source",
            "fail",
            item.relPath,
            lineNumberAt(text, m.index || 0),
            `Google demo AdMob ID (${m[0]}) found outside test fixtures.`
          );
        }
      }
    }

    if (isProdEnv) {
      for (const m of text.matchAll(emptyAdEnvRe)) {
        addFinding(
          findings,
          "admob-empty-id",
          "fail",
          item.relPath,
          lineNumberAt(text, m.index || 0),
          "Empty AdMob ID assignment in production env file."
        );
      }
    }
    if (CODE_EXTENSIONS.has(item.ext)) {
      for (const m of text.matchAll(emptyAdConstRe)) {
        addFinding(
          findings,
          "admob-empty-id",
          "fail",
          item.relPath,
          lineNumberAt(text, m.index || 0),
          "Empty exported AdMob constant in source file."
        );
      }
    }
    for (const m of text.matchAll(emptyPlistAdRe)) {
      addFinding(findings, "admob-empty-id", "fail", item.relPath, lineNumberAt(text, m.index || 0), "Empty GADApplicationIdentifier in Info.plist.");
    }
    for (const m of text.matchAll(emptyManifestAdRe)) {
      addFinding(findings, "admob-empty-id", "fail", item.relPath, lineNumberAt(text, m.index || 0), "Empty AdMob APPLICATION_ID in AndroidManifest.xml.");
    }
  }
}

function checkAppAdsTxt(repoRoot, files, findings) {
  const adsSignalRe = /@capacitor-community\/admob|ca-app-pub-|GADApplicationIdentifier|com\.google\.android\.gms\.ads\.APPLICATION_ID/;
  let usesAds = false;
  const dependencyTexts = [];

  for (const item of files) {
    if (/(?:package\.json|Podfile|build\.gradle(?:\.kts)?)$/i.test(item.relPath)) {
      const txt = readTextSafe(item.fullPath);
      if (txt) dependencyTexts.push(txt);
    }
    if (usesAds || (!TEXT_EXTENSIONS.has(item.ext) && !item.relPath.endsWith(".gradle"))) continue;
    const text = readTextSafe(item.fullPath);
    if (text && adsSignalRe.test(text)) usesAds = true;
  }

  const appAdsFiles = files.filter((f) => path.basename(f.relPath) === "app-ads.txt");
  if (!usesAds && appAdsFiles.length === 0) return;

  if (usesAds && appAdsFiles.length === 0) {
    addFinding(
      findings,
      "app-ads-txt-missing",
      "fail",
      "app-ads.txt",
      1,
      "AdMob integration detected but no app-ads.txt file exists in repo."
    );
    return;
  }

  const mergedDeps = dependencyTexts.join("\n");
  for (const file of appAdsFiles) {
    const content = readTextSafe(file.fullPath) || "";
    const directLines = content
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith("#"));
    const hasDirect = directLines.some((l) => /,\s*DIRECT(?:\s*,|$)/i.test(l));
    if (!hasDirect) {
      addFinding(
        findings,
        "app-ads-txt-no-direct",
        "fail",
        file.relPath,
        1,
        "app-ads.txt has no valid DIRECT publisher records."
      );
      continue;
    }
    for (const adapter of MEDIATION_DOMAINS) {
      if (adapter.pkgPattern.test(mergedDeps)) {
        const domainRegex = new RegExp(`^${adapter.domain.replaceAll(".", "\\.")}\\s*,.*\\bDIRECT\\b`, "im");
        if (!domainRegex.test(content)) {
          addFinding(
            findings,
            "app-ads-txt-mediation-parity",
            "fail",
            file.relPath,
            1,
            `Detected mediation SDK matching '${adapter.domain}' without a DIRECT line in app-ads.txt.`
          );
        }
      }
    }
  }
}

function measureDirBytes(dirPath) {
  let total = 0;
  function walk(curr) {
    let entries;
    try {
      entries = fs.readdirSync(curr, { withFileTypes: true });
    } catch (err) {
      return;
    }
    for (const entry of entries) {
      const target = path.join(curr, entry.name);
      if (entry.isDirectory()) walk(target);
      else if (entry.isFile()) {
        try {
          total += fs.statSync(target).size;
        } catch (err) {
          total += 0;
        }
      }
    }
  }
  walk(dirPath);
  return total;
}

function checkBundleBudget(repoRoot, options, findings) {
  const portal = validatePortal(options.portal);
  const limits = PORTAL_LIMITS_BYTES[portal];
  const hasExplicitDist = options.distDir !== null && options.distDir !== undefined;
  const candidates = hasExplicitDist ? [options.distDir] : ["dist", "www", "build"];
  let targetRel = null;
  for (const rel of candidates) {
    const abs = path.resolve(repoRoot, rel);
    if (hasExplicitDist) {
      assertReadableDir(abs, "Bundle --dist directory");
    }
    if (fs.existsSync(abs) && fs.statSync(abs).isDirectory()) {
      targetRel = path.relative(repoRoot, abs).split(path.sep).join("/") || ".";
      const totalBytes = measureDirBytes(abs);
      const totalMb = (totalBytes / (1024 * 1024)).toFixed(2);
      if (totalBytes > limits.failBytes) {
        addFinding(
          findings,
          "bundle-size-exceeded",
          "fail",
          targetRel,
          1,
          `Bundle directory size ${totalMb} MB exceeds ${limits.label} fail cap.`
        );
      } else if (totalBytes > limits.warnBytes) {
        addFinding(
          findings,
          "bundle-size-warning",
          "warn",
          targetRel,
          1,
          `Bundle directory size ${totalMb} MB exceeds ${limits.label} recommended target.`
        );
      }
      return { dir: targetRel, bytes: totalBytes };
    }
  }
  return null;
}

function extractBalancedParens(text, openIdx, maxChars = 4000) {
  let depth = 0;
  const endLimit = Math.min(text.length, openIdx + maxChars);
  for (let i = openIdx; i < endLimit; i += 1) {
    const ch = text[i];
    if (ch === "(") depth += 1;
    else if (ch === ")") {
      depth -= 1;
      if (depth === 0) return text.slice(openIdx, i + 1);
    }
  }
  return text.slice(openIdx, endLimit);
}

function extractVarHashBlock(text, callBlock, callStart) {
  const singleVarMatch = /^\(\s*([a-zA-Z_][\w]*)\s*\)$/.exec(callBlock.trim());
  if (!singleVarMatch) return callBlock;
  const varName = singleVarMatch[1];
  const prefix = text.slice(Math.max(0, callStart - 2500), callStart);
  const assignRe = new RegExp(`\\b${varName}\\s*=\\s*(?:[a-zA-Z_][\\w.]*\\s*\\(\\s*)?\\{`, "g");
  let lastMatch = null;
  for (const m of prefix.matchAll(assignRe)) lastMatch = m;
  if (!lastMatch) return callBlock;
  const absBrace = Math.max(0, callStart - 2500) + (lastMatch.index || 0) + lastMatch[0].length - 1;
  return extractBraceBlock(text, absBrace);
}

function checkFastlaneHazards(files, findings) {
  const callRe = /\b(?:upload_to_play_store|supply)\b(?:\s*\(|(?=\s+[a-zA-Z_]+\s*:))/g;
  for (const item of files) {
    const base = path.basename(item.relPath);
    if (base === "Fastfile") {
      const text = readTextSafe(item.fullPath);
      if (!text) continue;
      for (const m of text.matchAll(callRe)) {
        const start = m.index || 0;
        const line = lineNumberAt(text, start);
        const rawBlock = m[0].includes("(")
          ? extractBalancedParens(text, start + m[0].indexOf("("))
          : text.slice(start, text.indexOf("\n\n", start) === -1 ? Math.min(text.length, start + 1200) : text.indexOf("\n\n", start));
        const effectiveBlock = extractVarHashBlock(text, rawBlock, start);
        const isMetadataOnly =
          /skip_upload_aab\s*:\s*true/.test(effectiveBlock) &&
          /skip_upload_apk\s*:\s*true/.test(effectiveBlock) &&
          !/track_promote_to\s*:/.test(effectiveBlock);
        if (isMetadataOnly) continue;
        if (!/release_status\s*:/.test(effectiveBlock)) {
          addFinding(
            findings,
            "fastlane-supply-missing-release-status",
            "fail",
            item.relPath,
            line,
            "upload_to_play_store/supply omits release_status (Fastlane defaults to 'completed' and risks overriding staged rollouts or failing draft apps)."
          );
        }
        if (/release_status\s*:\s*['"]completed['"]/.test(effectiveBlock) && /track\s*:\s*['"]production['"]/.test(effectiveBlock) && !/inProgress/.test(text)) {
          addFinding(
            findings,
            "fastlane-supply-unconditional-completed",
            "warn",
            item.relPath,
            line,
            "upload_to_play_store sets release_status: 'completed' on production track without active-rollout inProgress check."
          );
        }
      }
    }
    if (base === "Deliverfile") {
      const text = readTextSafe(item.fullPath);
      if (!text) continue;
      if (!/screenshots_path\b/.test(text)) {
        addFinding(
          findings,
          "fastlane-deliverfile-screenshots-path",
          "fail",
          item.relPath,
          1,
          "Deliverfile omits explicit screenshots_path(...), risking stale App Store Connect screenshots."
        );
      }
    }
  }
}

function checkLevelFactoryTrio(files, findings) {
  const levelDirFileRe =
    /(?:^|\/)(?:levels?|stages?|maps?|puzzles?)\/(?:[^/]+\/)*[^/]+\.(?:json|ya?ml|tmx|tmj|ts|js|mjs|cjs)$/i;
  const numberedLevelFileRe =
    /(?:^|\/)(?:level|stage|map|puzzle)[-_]?\d+\.(?:json|ya?ml|tmx|tmj|ts|js|mjs|cjs)$/i;
  const helperExcludeRe = /^(?:index|schema|types|config|manifest|package|tsconfig|readme)\./i;
  const lockfileExcludeRe = /^(?:package-lock\.json|pnpm-lock\.yaml|yarn\.lock|bun\.lockb?)$|\.lock$/i;
  const toolExcludeRe =
    /(?:solver|solve[-_]?levels?|generator|generate[-_]?levels?|evaluator|eval(?:uate)?[-_]?difficulty|difficulty[-_]?eval)/i;

  const solverSignalRe =
    /(?:level[-_:]?solver|deterministic[-_:]?solver|solve[-_:]?levels?|solver\.(?:m?[jt]s|py|sh))/i;
  const difficultyEvalSignalRe =
    /(?:difficulty[-_:]?eval(?:uator)?|eval(?:uate)?[-_:]?difficulty|level[-_:]?eval(?:uator)?|pacing[-_:]?eval(?:uator)?)/i;

  const levelFiles = [];
  for (const item of files) {
    if (isTestFile(item.relPath)) continue;
    const base = path.posix.basename(item.relPath);
    if (helperExcludeRe.test(base) || lockfileExcludeRe.test(base) || toolExcludeRe.test(base)) {
      continue;
    }
    if (levelDirFileRe.test(item.relPath) || numberedLevelFileRe.test(item.relPath)) {
      levelFiles.push(item);
    }
  }

  if (levelFiles.length < 20) return;

  let hasSolver = false;
  let hasDifficultyEval = false;

  for (const item of files) {
    if (isTestFile(item.relPath)) continue;
    if (solverSignalRe.test(item.relPath)) hasSolver = true;
    if (difficultyEvalSignalRe.test(item.relPath)) hasDifficultyEval = true;

    const base = path.posix.basename(item.relPath);
    if (base === "package.json") {
      const raw = readTextSafe(item.fullPath);
      if (raw) {
        try {
          const pkg = JSON.parse(raw);
          if (pkg && pkg.scripts && typeof pkg.scripts === "object") {
            for (const [scriptName, scriptCmd] of Object.entries(pkg.scripts)) {
              const combined = `${scriptName} ${typeof scriptCmd === "string" ? scriptCmd : ""}`;
              if (solverSignalRe.test(combined)) hasSolver = true;
              if (difficultyEvalSignalRe.test(combined)) hasDifficultyEval = true;
            }
          }
        } catch {
          // Ignore invalid package.json
        }
      }
    } else if (CODE_EXTENSIONS.has(item.ext) || item.ext === ".py" || item.ext === ".sh") {
      if (!hasSolver || !hasDifficultyEval) {
        const text = readTextSafe(item.fullPath);
        if (text) {
          if (solverSignalRe.test(text)) hasSolver = true;
          if (difficultyEvalSignalRe.test(text)) hasDifficultyEval = true;
        }
      }
    }

    if (hasSolver && hasDifficultyEval) return;
  }

  const dirs = levelFiles.map((item) => path.posix.dirname(item.relPath));
  let targetFile = levelFiles[0].relPath;
  if (!dirs.some((d) => d === ".")) {
    const splitDirs = dirs.map((d) => d.split("/"));
    const minLen = Math.min(...splitDirs.map((parts) => parts.length));
    const common = [];
    for (let i = 0; i < minLen; i += 1) {
      const seg = splitDirs[0][i];
      if (splitDirs.every((parts) => parts[i] === seg)) common.push(seg);
      else break;
    }
    if (common.length > 0) targetFile = common.join("/");
  }

  const missing = [];
  if (!hasSolver) missing.push("deterministic solver");
  if (!hasDifficultyEval) missing.push("automated difficulty evaluator");

  addFinding(
    findings,
    "level-factory-trio-missing",
    "warn",
    targetFile,
    1,
    `Found ${levelFiles.length} level files without Stage 6 Content Factory ${missing.join(" and ")} (required before >= 10 levels).`
  );
}

function findJsonValueLine(text, value, startIdx = 0) {
  if (!value) return { line: 1, nextIndex: startIdx };
  const idx = text.indexOf(value, startIdx);
  if (idx !== -1) {
    return { line: lineNumberAt(text, idx), nextIndex: idx + value.length };
  }
  const fallback = text.indexOf(value);
  if (fallback !== -1) {
    return { line: lineNumberAt(text, fallback), nextIndex: fallback + value.length };
  }
  return { line: 1, nextIndex: startIdx };
}

function checkSvgStoreArt(files, findings) {
  const svgStoreAssetRe =
    /(?:app[-_]?icon|store[-_]?icon|feature[-_]?graphic|key[-_]?art|store[-_]?banner|launcher[-_]?icon|ic_launcher)/i;
  const storeConfigRe =
    /(?:^|\/)(?:capacitor\.config\.[^/]+|app\.json|manifest\.json|manifest\.webmanifest|Info\.plist|AndroidManifest\.xml|fastlane\/.+)$/i;
  const singleLineSvgAssignRe =
    /\b(?:app[-_]?icon|appIcon|store[-_]?icon|storeIcon|feature[-_]?graphic|featureGraphic|key[-_]?art|keyArt|icon)\b[^\n]*\.svg\b/i;
  const svgPathValueRe = /\.svg(?:[?#][^\s"']*)?$/i;

  for (const item of files) {
    if (isTestFile(item.relPath)) continue;

    if (item.ext === ".svg") {
      if (svgStoreAssetRe.test(item.relPath)) {
        addFinding(
          findings,
          "svg-store-art-disallowed",
          "warn",
          item.relPath,
          1,
          "SVG asset appears to be used for App Icon or Store Key Art; ship high-craft raster PNG/rendered store art instead."
        );
      }
      continue;
    }

    if (!storeConfigRe.test(item.relPath)) continue;
    const text = readTextSafe(item.fullPath);
    if (!text) continue;

    const reportedLines = new Set();
    const baseLower = path.posix.basename(item.relPath).toLowerCase();

    if (baseLower === "manifest.json" || baseLower === "manifest.webmanifest" || baseLower === "app.json") {
      try {
        const parsed = JSON.parse(text);
        if (parsed && typeof parsed === "object") {
          let cursor = 0;
          const recordJsonSvg = (svgPath, label) => {
            const loc = findJsonValueLine(text, svgPath, cursor);
            cursor = loc.nextIndex;
            if (!reportedLines.has(loc.line)) {
              reportedLines.add(loc.line);
              addFinding(
                findings,
                "svg-store-art-disallowed",
                "warn",
                item.relPath,
                loc.line,
                `${label} references SVG '${svgPath}'; store/app icons must use raster PNG/rendered art.`
              );
            }
          };

          if (Array.isArray(parsed.icons)) {
            for (const entry of parsed.icons) {
              if (typeof entry === "string" && svgPathValueRe.test(entry)) {
                recordJsonSvg(entry, "Manifest icons[]");
              } else if (entry && typeof entry === "object" && typeof entry.src === "string" && svgPathValueRe.test(entry.src)) {
                recordJsonSvg(entry.src, "Manifest icons[].src");
              }
            }
          }

          if (baseLower === "app.json") {
            if (typeof parsed.icon === "string" && svgPathValueRe.test(parsed.icon)) {
              recordJsonSvg(parsed.icon, "app.json icon");
            }
            if (parsed.expo && typeof parsed.expo === "object") {
              if (typeof parsed.expo.icon === "string" && svgPathValueRe.test(parsed.expo.icon)) {
                recordJsonSvg(parsed.expo.icon, "expo.icon");
              }
              if (typeof parsed.expo.android?.icon === "string" && svgPathValueRe.test(parsed.expo.android.icon)) {
                recordJsonSvg(parsed.expo.android.icon, "expo.android.icon");
              }
              if (typeof parsed.expo.ios?.icon === "string" && svgPathValueRe.test(parsed.expo.ios.icon)) {
                recordJsonSvg(parsed.expo.ios.icon, "expo.ios.icon");
              }
            }
          }
        }
      } catch {
        // Fall through to line scan for malformed JSON
      }
    }

    const lines = text.split(/\r?\n/);
    for (let i = 0; i < lines.length; i += 1) {
      const lineNum = i + 1;
      if (reportedLines.has(lineNum)) continue;
      if (singleLineSvgAssignRe.test(lines[i])) {
        reportedLines.add(lineNum);
        addFinding(
          findings,
          "svg-store-art-disallowed",
          "warn",
          item.relPath,
          lineNum,
          "Store/app icon configuration references an .svg asset; ship raster PNG/rendered store art instead."
        );
      }
    }

    if (baseLower === "info.plist") {
      const plistIconRe =
        /<key>CFBundleIcon(?:File|Name|Files)<\/key>\s*(?:<array>[\s\S]*?)?<string>([^<]*\.svg)<\/string>/gi;
      for (const m of text.matchAll(plistIconRe)) {
        const lineNum = lineNumberAt(text, m.index || 0);
        if (!reportedLines.has(lineNum)) {
          reportedLines.add(lineNum);
          addFinding(
            findings,
            "svg-store-art-disallowed",
            "warn",
            item.relPath,
            lineNum,
            `Info.plist icon entry references SVG '${m[1]}'; iOS App Icons must be raster PNGs.`
          );
        }
      }
    }
  }
}

function checkIosUisceneManifest(files, findings) {
  const iosPlistRe = /(?:^|\/)ios\/.*\/Info\.plist$/i;
  const iosExcludedPlistRe = /(?:^|\/)(?:[^/]*Tests?|UITests?|Pods|DerivedData)(?:\/|$)/i;

  for (const item of files) {
    if (isTestFile(item.relPath)) continue;
    if (iosExcludedPlistRe.test(item.relPath)) continue;
    const isIosPlist = iosPlistRe.test(item.relPath) || item.relPath === "Info.plist";
    if (!isIosPlist) continue;

    const text = readTextSafe(item.fullPath);
    if (!text) continue;

    const isAppPlist =
      /CFBundleIdentifier|CFBundleExecutable/.test(text) ||
      /(?:^|\/)ios\/App\/App\/Info\.plist$/i.test(item.relPath);
    if (!isAppPlist) continue;

    if (!/UIApplicationSceneManifest/.test(text)) {
      addFinding(
        findings,
        "ios-uiscene-manifest-missing",
        "warn",
        item.relPath,
        1,
        "iOS Info.plist omits UIApplicationSceneManifest (required for UIScene lifecycle and iOS 26/27 readiness)."
      );
    }
  }
}

function checkDashLeaks(files, findings) {
  const dashRe = /[\u2014\u2013]/g;
  for (const item of files) {
    if (!TEXT_EXTENSIONS.has(item.ext)) continue;
    if (DASH_EXEMPT_FILES.has(path.basename(item.relPath))) continue;
    if (item.relPath.endsWith("package-lock.json") || item.relPath.endsWith("pnpm-lock.yaml")) continue;
    const text = readTextSafe(item.fullPath);
    if (!text) continue;
    const match = dashRe.exec(text);
    dashRe.lastIndex = 0;
    if (match) {
      addFinding(
        findings,
        "em-en-dash-leak",
        "fail",
        item.relPath,
        lineNumberAt(text, match.index),
        `Contains literal U+${match[0].charCodeAt(0).toString(16).toUpperCase()} dash; replace with ASCII hyphen.`
      );
    }
  }
}

export function auditGameRepo(repoRoot, options = {}) {
  if (typeof repoRoot !== "string" || !repoRoot.trim()) {
    throw new UsageError("--root must be a non-empty directory path.");
  }
  const portal = validatePortal(options.portal);
  const absRoot = path.resolve(repoRoot);
  assertReadableDir(absRoot, "Repository --root directory");
  if (options.distDir !== null && options.distDir !== undefined) {
    if (typeof options.distDir !== "string" || !options.distDir.trim()) {
      throw new UsageError("--dist must be a non-empty directory path.");
    }
    assertReadableDir(path.resolve(absRoot, options.distDir), "Bundle --dist directory");
  }
  const files = walkRepo(absRoot);
  const findings = [];

  checkHemisphereLight(files, findings);
  checkGpuDisposeAndHotLoops(files, findings);
  checkAdMobIds(files, findings);
  checkAppAdsTxt(absRoot, files, findings);
  const bundleStats = checkBundleBudget(absRoot, { ...options, portal }, findings);
  checkFastlaneHazards(files, findings);
  checkLevelFactoryTrio(files, findings);
  checkSvgStoreArt(files, findings);
  checkIosUisceneManifest(files, findings);
  checkDashLeaks(files, findings);

  const failCount = findings.filter((f) => f.severity === "fail").length;
  const warnCount = findings.filter((f) => f.severity === "warn").length;
  const strict = Boolean(options.strict);
  const passed = failCount === 0 && (!strict || warnCount === 0);

  return {
    root: absRoot,
    portal,
    scannedFiles: files.length,
    bundle: bundleStats,
    failCount,
    warnCount,
    passed,
    findings,
  };
}

function parseArgs(argv) {
  const opts = { root: ".", portal: "auto", distDir: null, json: false, strict: false };
  const readValue = (flag, inlineVal, idx) => {
    if (inlineVal !== null) {
      if (!inlineVal.trim()) {
        throw new UsageError(`Option ${flag} requires a non-empty value.`);
      }
      return { value: inlineVal, nextIdx: idx };
    }
    if (idx + 1 >= argv.length) {
      throw new UsageError(`Option ${flag} requires a value.`);
    }
    const next = argv[idx + 1];
    if (!next.trim() || next.startsWith("-")) {
      throw new UsageError(`Option ${flag} requires a value (got '${next}').`);
    }
    return { value: next, nextIdx: idx + 1 };
  };

  for (let i = 0; i < argv.length; i += 1) {
    const raw = argv[i];
    if (!raw.startsWith("--")) {
      throw new UsageError(`Unexpected argument '${raw}'.`);
    }
    const eqIdx = raw.indexOf("=");
    const flag = eqIdx === -1 ? raw : raw.slice(0, eqIdx);
    const inlineVal = eqIdx === -1 ? null : raw.slice(eqIdx + 1);

    if (flag === "--root") {
      const parsed = readValue(flag, inlineVal, i);
      opts.root = parsed.value;
      i = parsed.nextIdx;
    } else if (flag === "--portal") {
      const parsed = readValue(flag, inlineVal, i);
      opts.portal = parsed.value;
      i = parsed.nextIdx;
    } else if (flag === "--dist") {
      const parsed = readValue(flag, inlineVal, i);
      opts.distDir = parsed.value;
      i = parsed.nextIdx;
    } else if (flag === "--json") {
      if (inlineVal !== null) throw new UsageError("Option --json does not accept a value.");
      opts.json = true;
    } else if (flag === "--strict") {
      if (inlineVal !== null) throw new UsageError("Option --strict does not accept a value.");
      opts.strict = true;
    } else {
      throw new UsageError(`Unknown option '${flag}'.`);
    }
  }
  opts.portal = validatePortal(opts.portal);
  return opts;
}

function runCli() {
  const argv = process.argv.slice(2);
  const wantsJson = argv.includes("--json");
  try {
    const opts = parseArgs(argv);
    const report = auditGameRepo(opts.root, opts);
    if (opts.json) {
      process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
    } else {
      process.stdout.write(
        `[game-craft-audit] root=${report.root} scanned=${report.scannedFiles} fail=${report.failCount} warn=${report.warnCount} status=${report.passed ? "PASS" : "FAIL"}\n`
      );
      for (const f of report.findings) {
        process.stdout.write(`  [${f.severity.toUpperCase()}] ${f.rule} ${f.file}:${f.line} - ${f.message}\n`);
      }
    }
    process.exitCode = report.passed ? 0 : 1;
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    if (wantsJson) {
      process.stdout.write(`${JSON.stringify({ passed: false, error: message, exitCode: 2 }, null, 2)}\n`);
    }
    process.stderr.write(`[game-craft-audit] ERROR: ${message}\n`);
    process.exitCode = 2;
  }
}

function isMainModule() {
  if (!process.argv[1]) return false;
  const selfPath = fileURLToPath(import.meta.url);
  try {
    return fs.realpathSync(process.argv[1]) === fs.realpathSync(selfPath);
  } catch {
    return path.resolve(process.argv[1]) === selfPath;
  }
}

if (isMainModule()) {
  runCli();
}
