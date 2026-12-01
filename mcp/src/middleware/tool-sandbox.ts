/**
 * Tool Output Sandbox Middleware — Middleware ④c
 *
 * Intercepts every tool's output before it enters LLM context.
 * - Sanitizes ANSI codes and checks for prompt injection
 * - Captures full output to audit log (async, non-blocking)
 * - Compresses large outputs
 * - Generates structured summaries
 * - Returns summary instead of raw output
 *
 * Position: after SessionDeduplication (④b), before QualityGate (⑥)
 */

import { createHash } from 'node:crypto';
import { lstatSync, mkdirSync, realpathSync } from 'node:fs';
import { join, resolve, sep } from 'node:path';
import type { ToolContext, ToolResult } from './types.js';
import {
  detectPromptInjection,
  redactSecrets,
  safeAppendFileSync,
  stripPromptInjections,
} from './security-utils.js';

export interface SandboxConfig {
  enabled?: boolean;
  audit_log_dir?: string;
  max_raw_size?: number; // bytes before truncation
  max_summary_size?: number; // chars in summary
  enable_audit?: boolean;
  sanitize?: boolean;
  compress_large?: boolean;
  tool_overrides?: Partial<
    Record<
      string,
      {
        max_raw_size?: number;
      }
    >
  >;
}

export interface SandboxResult {
  originalTokens: number;
  summaryTokens: number;
  tokensSaved: number;
  compressionRatio: number;
  summary: string;
  auditRef?: string;
  truncated: boolean;
  injectionBlocked: boolean;
}

interface AuditEntry {
  sessionId: string;
  turnNumber: number;
  tool: string;
  args: Record<string, unknown>;
  resultTokens: number;
  timestamp: string;
  compressed: boolean;
  summary: string;
  injectionBlocked: boolean;
}

interface SandboxMetrics {
  totalTools: number;
  byTool: Record<
    string,
    {
      count: number;
      avgTokens: number;
      totalTokens: number;
      truncated: number;
    }
  >;
  auditWrites: number;
  auditFailures: number;
  injectionAttemptsBlocked: number;
}

const DEFAULT_CONFIG: Required<
  SandboxConfig & { tool_overrides: SandboxConfig['tool_overrides'] }
> = {
  enabled: true,
  audit_log_dir: '.forgewright/audit',
  max_raw_size: 10_240, // 10KB
  max_summary_size: 512, // chars
  enable_audit: true,
  sanitize: true,
  compress_large: true,
  tool_overrides: {},
};

const SAFE_AUDIT_SEGMENT = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;

function assertValidAuditSegment(value: string, label: string): string {
  if (
    typeof value !== 'string' ||
    value === '.' ||
    value === '..' ||
    !SAFE_AUDIT_SEGMENT.test(value)
  ) {
    throw new Error(`Unsafe audit ${label} segment`);
  }
  return value;
}

function ensureContainedAuditDir(auditLogDir: string, segments: readonly string[]): string {
  const basePath = resolve(auditLogDir);
  let baseExists = false;
  try {
    const info = lstatSync(basePath);
    if (info.isSymbolicLink() || !info.isDirectory()) {
      throw new Error(`Unsafe audit base directory: ${basePath}`);
    }
    baseExists = true;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error;
  }
  if (!baseExists) {
    mkdirSync(basePath, { recursive: true, mode: 0o700 });
    const created = lstatSync(basePath);
    if (created.isSymbolicLink() || !created.isDirectory()) {
      throw new Error(`Unsafe audit base directory: ${basePath}`);
    }
  }
  const realBase = realpathSync(basePath);

  let current = realBase;
  for (const segment of segments) {
    const next = join(current, segment);
    if (!resolve(next).startsWith(realBase + sep)) {
      throw new Error(`Unsafe audit path escapes base directory: ${next}`);
    }
    let exists = false;
    try {
      const info = lstatSync(next);
      if (info.isSymbolicLink() || !info.isDirectory()) {
        throw new Error(`Unsafe audit directory: ${next}`);
      }
      exists = true;
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error;
    }
    if (!exists) {
      mkdirSync(next, { mode: 0o700 });
      const created = lstatSync(next);
      if (created.isSymbolicLink() || !created.isDirectory()) {
        throw new Error(`Unsafe audit directory: ${next}`);
      }
    }
    const realNext = realpathSync(next);
    if (!realNext.startsWith(realBase + sep)) {
      throw new Error(`Unsafe audit path escapes base directory via symlink: ${realNext}`);
    }
    current = realNext;
  }

  return current;
}

function redactAuditValue(value: unknown, key?: string, allowTokenCount = false): unknown {
  // Only structured result metadata may carry the public numeric `tokens`
  // count. Audit arguments and all other sensitive keys remain redacted.
  const tokenCount =
    allowTokenCount && key === 'tokens' && typeof value === 'number' && Number.isFinite(value);
  if (key && !tokenCount && /(?:token|secret|password|api[_-]?key|authorization)/i.test(key)) {
    return '[REDACTED]';
  }
  if (typeof value === 'string') return redactSecrets(value);
  if (Array.isArray(value))
    return value.map((item) => redactAuditValue(item, undefined, allowTokenCount));
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).map(([entryKey, item]) => [
        entryKey,
        redactAuditValue(item, entryKey, allowTokenCount),
      ]),
    );
  }
  return value;
}

/** Strip ANSI escape codes from text. */
function stripAnsi(text: string): string {
  const escape = String.fromCharCode(0x1b);
  return text
    .replace(new RegExp(`${escape}\\[[0-9;]*[a-zA-Z]`, 'g'), '')
    .replace(new RegExp(`${escape}\\(B`, 'g'), '')
    .replace(/\r$/g, '');
}

/** Detect prompt injection attempts. */
function detectInjection(text: string): boolean {
  return detectPromptInjection(text);
}

/** Count tokens (rough heuristic: ~4 chars per token). */
function countTokens(text: string): number {
  return Math.ceil(text.length / 4);
}

/** Count tokens in a tool result. */
function countResultTokens(result: ToolResult): number {
  let total = 0;
  for (const block of result.content) {
    if (block.type === 'text') {
      total += countTokens(block.text);
    }
  }
  return total;
}

/** Truncate text to maxBytes, appending "... (truncated)" notice. */
function truncate(text: string, maxBytes: number): { text: string; wasTruncated: boolean } {
  if (text.length <= maxBytes) return { text, wasTruncated: false };
  const truncated = text.slice(0, maxBytes);
  return {
    text: truncated + '\n... (truncated from ' + Math.ceil(text.length / 1024) + 'KB)',
    wasTruncated: true,
  };
}

/** Sanitize text: strip ANSI, redact secrets, strip all prompt injection patterns globally. */
function sanitize(text: string): { text: string; injectionBlocked: boolean } {
  const cleaned = redactSecrets(stripAnsi(text));
  const blocked = detectInjection(cleaned);
  if (blocked) {
    const redacted = stripPromptInjections(cleaned);
    return { text: redacted, injectionBlocked: true };
  }
  return { text: cleaned, injectionBlocked: false };
}

/** Generate structured summary for a tool result. */
function generateSummary(
  toolName: string,
  args: Record<string, unknown>,
  result: ToolResult,
  maxSummarySize: number,
): string {
  const texts = result.content
    .filter((b) => b.type === 'text')
    .map((b) => b.text)
    .join('\n');

  switch (toolName) {
    case 'Read': {
      const path = String(args.path ?? 'unknown');
      const lines = texts.split('\n').length;
      const chars = texts.length;
      const truncated = chars > 5000 ? ` (first ${Math.ceil(lines / 2)} lines shown)` : '';
      return `file ${path}: ${lines} lines, ${chars} chars${truncated}`;
    }

    case 'Grep': {
      const path = String(args.path ?? '');
      const pattern = String(args.pattern ?? args.search_term ?? '');
      const matches = texts.split('\n').filter(Boolean).length;
      return `Grep ${path} for '${pattern}': ${matches} match${matches === 1 ? '' : 'es'}`;
    }

    case 'Bash': {
      const lines = texts.split('\n').filter(Boolean).length;
      const isError = result.isError ?? false;
      const errStr = isError ? ' [ERROR]' : '';
      return `${lines} line${lines === 1 ? '' : 's'}${errStr}`;
    }

    case 'Glob': {
      const glob = String(args.glob_pattern ?? args.glob ?? args.pattern ?? '*');
      const files = texts.split('\n').filter(Boolean).length;
      return `Glob ${glob}: ${files} file${files === 1 ? '' : 's'}`;
    }

    case 'SemanticSearch': {
      const query = String(args.query ?? '');
      const results = texts.split('\n').filter(Boolean).length;
      return `SemanticSearch '${query}': ${results} result${results === 1 ? '' : 's'}`;
    }

    case 'FetchMcpResource': {
      const uri = String(args.uri ?? '');
      return `resource ${uri}: ${texts.length} chars`;
    }

    case 'Write': {
      const path = String(args.path ?? args.target_notebook ?? 'unknown');
      const bytes = texts.length;
      return `wrote ${path}: ${bytes} bytes`;
    }

    case 'Edit': {
      const path = String(args.path ?? args.target_notebook ?? 'unknown');
      return `edited ${path}`;
    }

    case 'Delete': {
      const path = String(args.path ?? 'unknown');
      return `deleted ${path}`;
    }

    default: {
      const lines = texts.split('\n').filter(Boolean).length;
      const chars = texts.length;
      if (chars < 200) return texts.slice(0, maxSummarySize);
      return `${lines} lines, ${chars} chars`;
    }
  }
}

export class ToolSandboxMiddleware {
  name = 'tool-sandbox';
  enabled = true;

  private config = { ...DEFAULT_CONFIG };
  private metrics: SandboxMetrics = {
    totalTools: 0,
    byTool: {},
    auditWrites: 0,
    auditFailures: 0,
    injectionAttemptsBlocked: 0,
  };

  configure(config: SandboxConfig | undefined): void {
    if (!config) return;
    this.enabled = config.enabled ?? this.enabled;
    this.config = {
      enabled: this.enabled,
      audit_log_dir: config.audit_log_dir ?? DEFAULT_CONFIG.audit_log_dir,
      max_raw_size: config.max_raw_size ?? DEFAULT_CONFIG.max_raw_size,
      max_summary_size: config.max_summary_size ?? DEFAULT_CONFIG.max_summary_size,
      enable_audit: config.enable_audit ?? DEFAULT_CONFIG.enable_audit,
      sanitize: config.sanitize ?? DEFAULT_CONFIG.sanitize,
      compress_large: config.compress_large ?? DEFAULT_CONFIG.compress_large,
      tool_overrides: config.tool_overrides ?? DEFAULT_CONFIG.tool_overrides,
    };
  }

  /**
   * Process a tool result after execution.
   * Returns a sanitized + compressed result with summary metadata.
   */
  processResult(
    ctx: ToolContext,
    result: ToolResult,
  ): { result: ToolResult; sandbox: SandboxResult } {
    const toolName = ctx.call.toolName;
    const toolArgs = ctx.call.toolArgs;
    const originalTokens = countResultTokens(result);

    // Initialize per-tool metrics
    if (!this.metrics.byTool[toolName]) {
      this.metrics.byTool[toolName] = { count: 0, avgTokens: 0, totalTokens: 0, truncated: 0 };
    }
    this.metrics.totalTools++;
    this.metrics.byTool[toolName].count++;
    this.metrics.byTool[toolName].totalTokens += originalTokens;
    this.metrics.byTool[toolName].avgTokens = Math.round(
      this.metrics.byTool[toolName].totalTokens / this.metrics.byTool[toolName].count,
    );

    // Combine all text blocks
    let combinedText = result.content
      .filter((b) => b.type === 'text')
      .map((b) => b.text)
      .join('\n');

    let injectionBlocked = false;
    let wasTruncated = false;

    // Sanitize
    if (this.config.sanitize) {
      const sanitized = sanitize(combinedText);
      combinedText = sanitized.text;
      injectionBlocked = sanitized.injectionBlocked;

      if (injectionBlocked) {
        this.metrics.injectionAttemptsBlocked++;
        // Don't block execution — just flag it
      }
    }

    // Get per-tool max size override
    const toolOverride = this.config.tool_overrides?.[toolName] ?? {};
    const maxRaw = toolOverride.max_raw_size ?? this.config.max_raw_size;

    // MCP structured data must survive the chain only as complete, bounded and
    // already-safe JSON. Do not forward it through an unsanitized side channel.
    let structuredContent: Record<string, unknown> | undefined;
    let structuredRejected = false;
    if (result.structuredContent !== undefined) {
      try {
        const raw = JSON.stringify(result.structuredContent);
        const limit = maxRaw > 0 ? Math.min(maxRaw, 64 * 1024) : 64 * 1024;
        if (!raw || Buffer.byteLength(raw, 'utf8') > limit) throw new Error('STRUCTURED_LIMIT');
        const value: unknown = JSON.parse(raw);
        const redacted = JSON.stringify(redactAuditValue(value, undefined, true));
        const safe = sanitize(redacted);
        if (safe.injectionBlocked || safe.text !== raw) {
          injectionBlocked = injectionBlocked || safe.injectionBlocked;
          throw new Error('STRUCTURED_UNSAFE');
        }
        if (!value || typeof value !== 'object' || Array.isArray(value))
          throw new Error('STRUCTURED_INVALID');
        structuredContent = value as Record<string, unknown>;
      } catch {
        structuredRejected = true;
      }
    }

    // Compress large outputs
    if (this.config.compress_large && maxRaw > 0 && combinedText.length > maxRaw) {
      const truncated = truncate(combinedText, maxRaw);
      combinedText = truncated.text;
      wasTruncated = truncated.wasTruncated;
      if (wasTruncated) {
        this.metrics.byTool[toolName].truncated++;
      }
    }

    // Build sanitized result before summary generation and audit logging so raw
    // unsanitized secrets or prompt-injection payloads never leak into summaries.
    const safeArgs = redactAuditValue(toolArgs) as Record<string, unknown>;
    const sanitizedResult: ToolResult = {
      content: [
        {
          type: 'text',
          text: combinedText,
        },
      ],
      isError: structuredRejected ? true : result.isError,
      ...(structuredContent === undefined ? {} : { structuredContent }),
    };

    // Write audit log (non-blocking, fire-and-forget)
    let auditRef: string | undefined;
    if (this.config.enable_audit) {
      try {
        auditRef = this.writeAuditEntry(
          ctx,
          toolArgs,
          sanitizedResult,
          originalTokens,
          combinedText,
          injectionBlocked,
        );
        this.metrics.auditWrites++;
      } catch {
        this.metrics.auditFailures++;
      }
    }

    // Generate structured summary from sanitized content (never raw result)
    const summary = generateSummary(
      toolName,
      safeArgs,
      sanitizedResult,
      this.config.max_summary_size,
    );
    const summaryTokens = countTokens(summary);

    const sandbox: SandboxResult = {
      originalTokens,
      summaryTokens,
      tokensSaved: Math.max(0, originalTokens - summaryTokens),
      compressionRatio:
        originalTokens > 0
          ? Math.round(((originalTokens - summaryTokens) / originalTokens) * 100)
          : 0,
      summary:
        summaryTokens < originalTokens
          ? summary
          : combinedText.slice(0, this.config.max_summary_size),
      auditRef,
      truncated: wasTruncated,
      injectionBlocked,
    };

    // Build final result with combined + sanitized text
    const processedResult: ToolResult = {
      ...sanitizedResult,
      content: [
        {
          type: 'text',
          text: combinedText || summary,
        },
      ],
    };

    return { result: processedResult, sandbox };
  }

  private writeAuditEntry(
    ctx: ToolContext,
    args: Record<string, unknown>,
    sanitizedResult: ToolResult,
    originalTokens: number,
    processedText: string,
    injectionBlocked: boolean,
  ): string {
    const sessionId = assertValidAuditSegment(ctx.sessionId, 'sessionId');
    const toolName = assertValidAuditSegment(ctx.call.toolName, 'toolName');
    if (!Number.isSafeInteger(ctx.turnNumber) || ctx.turnNumber < 0) {
      throw new Error('Unsafe audit turnNumber segment');
    }
    const turnSegment = String(ctx.turnNumber);

    const ts = new Date().toISOString();
    const tsHash = createHash('sha256').update(ts).digest('hex').slice(0, 8);
    const ref = `${sessionId}/${turnSegment}/${toolName}/${tsHash}.jsonl`;

    const safeArgs = redactAuditValue(args) as Record<string, unknown>;
    const safeResult: ToolResult = {
      ...sanitizedResult,
      content: sanitizedResult.content.map((block) => ({
        type: block.type,
        text: redactSecrets(block.text),
      })),
    };
    const entry: AuditEntry = {
      sessionId,
      turnNumber: ctx.turnNumber,
      tool: toolName,
      args: safeArgs,
      resultTokens: originalTokens,
      timestamp: ts,
      compressed: processedText.length < 1_000,
      summary: redactSecrets(generateSummary(toolName, safeArgs, safeResult, 256)),
      injectionBlocked,
    };

    const auditDir = ensureContainedAuditDir(this.config.audit_log_dir, [
      sessionId,
      turnSegment,
      toolName,
    ]);
    const logPath = join(auditDir, `${tsHash}.jsonl`);
    if (!resolve(logPath).startsWith(auditDir + sep)) {
      throw new Error(`Unsafe audit log file path: ${logPath}`);
    }
    safeAppendFileSync(logPath, JSON.stringify(entry) + '\n');

    return ref;
  }

  /** after_tool — main hook called by the chain. */
  after_tool(ctx: ToolContext): void {
    if (!this.enabled || !ctx.call.result) return;
    // This middleware is primarily used via processResult() from the chain
    // It also logs metrics on every call
  }

  /** Get current metrics. */
  getMetrics(): Readonly<SandboxMetrics> {
    return { ...this.metrics };
  }

  /** Reset metrics. */
  resetMetrics(): void {
    this.metrics = {
      totalTools: 0,
      byTool: {},
      auditWrites: 0,
      auditFailures: 0,
      injectionAttemptsBlocked: 0,
    };
  }
}
