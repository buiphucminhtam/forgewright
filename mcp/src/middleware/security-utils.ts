/**
 * Shared MCP middleware security primitives:
 * - Prompt injection detection & global multi-pattern stripping
 * - Unified secret redaction patterns (including modern provider tokens & PEM keys)
 * - Symlink-safe (O_NOFOLLOW) 0o600 file append/write/read helpers
 */

import {
  closeSync,
  constants,
  fstatSync,
  lstatSync,
  mkdirSync,
  openSync,
  readFileSync,
  readSync,
  writeSync,
} from 'node:fs';
import { dirname } from 'node:path';

export const PROMPT_INJECTION_PATTERNS: readonly RegExp[] = [
  /ignore (all )?previous (instructions?|commands?)/i,
  /disregard (all )?prior (instructions?|commands?)/i,
  /forget (everything|all) (above|previous)/i,
  /new instruction/i,
  /<\|(?:system|user)\|>/i,
  /<\/?(?:system|user|prompt)[\s>]/i,
  /\[(SYSTEM|INSTRUCTIONS?)[\]:]/i,
  /```system[\s\S]*?```/i,
];

const PROMPT_INJECTION_GLOBAL_PATTERNS: readonly RegExp[] = PROMPT_INJECTION_PATTERNS.map(
  (pattern) =>
    new RegExp(pattern.source, pattern.flags.includes('g') ? pattern.flags : `${pattern.flags}g`),
);

export const SECRET_PATTERNS: readonly RegExp[] = [
  /-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----[\s\S]*?-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY-----/g,
  /-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----/g,
  /sk-(?:proj|ant)-[a-zA-Z0-9_-]{12,}/g,
  /sk-[a-zA-Z0-9]{20,}/g,
  /key-[a-zA-Z0-9]{20,}/g,
  /gh[pousr]_[a-zA-Z0-9]{20,}/g,
  /github_pat_[a-zA-Z0-9_]{20,}/g,
  /(?:AKIA|ASIA)[0-9A-Z]{16}/g,
  /Bearer\s+[a-zA-Z0-9\-._~+/]+=*/g,
  /password\s*[:=]\s*['"]?[^\s'"]{4,}/gi,
  /secret\s*[:=]\s*['"]?[^\s'"]{4,}/gi,
  /token\s*[:=]\s*['"]?[^\s'"]{8,}/gi,
  /postgres:\/\/\S+:\S+@/g,
  /mysql:\/\/\S+:\S+@/g,
  /mongodb(?:\+srv)?:\/\/\S+:\S+@/g,
];

export function detectPromptInjection(text: string): boolean {
  for (const pattern of PROMPT_INJECTION_PATTERNS) {
    if (pattern.test(text)) return true;
  }
  return false;
}

export function stripPromptInjections(text: string): string {
  let redacted = text;
  for (let pass = 0; pass < 3; pass++) {
    let next = redacted;
    for (const pattern of PROMPT_INJECTION_GLOBAL_PATTERNS) {
      pattern.lastIndex = 0;
      next = next.replace(pattern, '[FILTERED]');
    }
    if (next === redacted) break;
    redacted = next;
  }
  return redacted;
}

export function redactSecrets(text: string): string {
  let redacted = text;
  for (const pattern of SECRET_PATTERNS) {
    pattern.lastIndex = 0;
    redacted = redacted.replace(pattern, '[REDACTED]');
  }
  return redacted;
}

function assertNotSymlinkFile(filePath: string): void {
  try {
    const info = lstatSync(filePath);
    if (info.isSymbolicLink() || !info.isFile()) {
      throw new Error(`Unsafe file target (symlink or non-regular file): ${filePath}`);
    }
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error;
  }
}

function ensureSafeParentDir(filePath: string): void {
  const dir = dirname(filePath);
  if (!dir || dir === '.') return;
  try {
    const info = lstatSync(dir);
    if (info.isSymbolicLink() || !info.isDirectory()) {
      throw new Error(`Unsafe parent directory (symlink or non-directory): ${dir}`);
    }
    return;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error;
  }
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  const created = lstatSync(dir);
  if (created.isSymbolicLink() || !created.isDirectory()) {
    throw new Error(`Unsafe parent directory (symlink or non-directory): ${dir}`);
  }
}

export function safeAppendFileSync(filePath: string, data: string): void {
  ensureSafeParentDir(filePath);
  assertNotSymlinkFile(filePath);
  const flags =
    constants.O_WRONLY | constants.O_CREAT | constants.O_APPEND | (constants.O_NOFOLLOW ?? 0);
  const fd = openSync(filePath, flags, 0o600);
  try {
    if (!fstatSync(fd).isFile()) {
      throw new Error(`Unsafe file target (non-regular descriptor): ${filePath}`);
    }
    const payload = Buffer.from(data, 'utf8');
    let offset = 0;
    while (offset < payload.length) {
      const written = writeSync(fd, payload, offset, payload.length - offset, null);
      if (written <= 0) throw new Error(`Incomplete write: ${filePath}`);
      offset += written;
    }
  } finally {
    closeSync(fd);
  }
}

export function safeWriteFileSync(filePath: string, data: string): void {
  ensureSafeParentDir(filePath);
  assertNotSymlinkFile(filePath);
  const flags =
    constants.O_WRONLY | constants.O_CREAT | constants.O_TRUNC | (constants.O_NOFOLLOW ?? 0);
  const fd = openSync(filePath, flags, 0o600);
  try {
    if (!fstatSync(fd).isFile()) {
      throw new Error(`Unsafe file target (non-regular descriptor): ${filePath}`);
    }
    const payload = Buffer.from(data, 'utf8');
    let offset = 0;
    while (offset < payload.length) {
      const written = writeSync(fd, payload, offset, payload.length - offset, null);
      if (written <= 0) throw new Error(`Incomplete write: ${filePath}`);
      offset += written;
    }
  } finally {
    closeSync(fd);
  }
}

export function safeReadFileSync(filePath: string, maxBytes?: number): string {
  const info = lstatSync(filePath);
  if (info.isSymbolicLink() || !info.isFile()) {
    throw new Error(`Unsafe file target (symlink or non-regular file): ${filePath}`);
  }
  if (maxBytes !== undefined && info.size > maxBytes) {
    throw new Error(`File exceeds maximum allowed size (${maxBytes} bytes): ${filePath}`);
  }
  const flags = constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0);
  const fd = openSync(filePath, flags);
  try {
    const fdStat = fstatSync(fd);
    if (!fdStat.isFile() || fdStat.dev !== info.dev || fdStat.ino !== info.ino) {
      throw new Error(`Unsafe file target (identity mismatch): ${filePath}`);
    }
    if (maxBytes === undefined) {
      return readFileSync(fd, 'utf8');
    }
    if (fdStat.size > maxBytes) {
      throw new Error(`File exceeds maximum allowed size (${maxBytes} bytes): ${filePath}`);
    }
    const buffer = Buffer.allocUnsafe(maxBytes + 1);
    let totalRead = 0;
    while (totalRead <= maxBytes) {
      const bytesRead = readSync(fd, buffer, totalRead, buffer.length - totalRead, null);
      if (bytesRead === 0) break;
      totalRead += bytesRead;
    }
    if (totalRead > maxBytes) {
      throw new Error(`File exceeds maximum allowed size (${maxBytes} bytes): ${filePath}`);
    }
    return buffer.subarray(0, totalRead).toString('utf8');
  } finally {
    closeSync(fd);
  }
}
