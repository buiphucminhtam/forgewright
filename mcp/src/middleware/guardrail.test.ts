import { copyFileSync, existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { GuardrailMiddleware, ProcessPolicyEvaluator } from './guardrail.js';

function policyScript(body: string): { root: string; script: string } {
  const root = mkdtempSync(join(tmpdir(), 'forgewright-policy-evaluator-'));
  const policyDir = join(root, '.forgewright');
  mkdirSync(policyDir, { recursive: true });
  writeFileSync(
    join(policyDir, 'execution-policy.yaml'),
    'mode: strict\nrequire_verify: true\nmax_escalations: 3\nrefresh_interval_ticks: 10\ndeny_patterns:\n  - "blocked"\n',
  );
  const script = join(root, 'policy-check.sh');
  writeFileSync(script, `#!/usr/bin/env bash\n${body}\n`, { mode: 0o700 });
  return { root, script };
}

describe('ProcessPolicyEvaluator', () => {
  it('does not leak unrelated parent secrets into the policy subprocess', async () => {
    const workspace = mkdtempSync(join(tmpdir(), 'forgewright-policy-env-'));
    const policyDir = join(workspace, '.forgewright');
    mkdirSync(policyDir, { recursive: true });
    writeFileSync(
      join(policyDir, 'execution-policy.yaml'),
      'mode: strict\nrequire_verify: true\nmax_escalations: 3\nrefresh_interval_ticks: 10\ndeny_patterns:\n  - "blocked"\n',
    );
    const script = join(workspace, 'check.sh');
    writeFileSync(
      script,
      '#!/usr/bin/env bash\n[[ -z "${FORGEWRIGHT_TEST_SECRET:-}" ]] || exit 9\nexit 0\n',
      { mode: 0o700 },
    );
    vi.stubEnv('FORGEWRIGHT_TEST_SECRET', 'must-not-leak');
    const evaluator = new ProcessPolicyEvaluator({ cwd: workspace, scriptPath: script });

    await expect(evaluator.evaluate('tool', {})).resolves.toMatchObject({ action: 'allow' });
  });
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it.each([
    [0, 'allow'],
    [1, 'block'],
    [2, 'warn'],
    [3, 'config-error'],
  ] as const)('maps policy exit %s to %s', async (exitCode, action) => {
    const { root, script } = policyScript(`echo policy-result >&2\nexit ${exitCode}`);
    const evaluator = new ProcessPolicyEvaluator({ scriptPath: script, cwd: root });

    await expect(evaluator.evaluate('Bash', { cmd: 'echo ok' })).resolves.toMatchObject({ action });
  });

  it('distinguishes a fail-closed policy configuration error from a normal denial', async () => {
    const { root, script } = policyScript(
      'echo "Execution policy is missing, unreadable, empty, or malformed" >&2\nexit 1',
    );
    const evaluator = new ProcessPolicyEvaluator({ scriptPath: script, cwd: root });

    await expect(evaluator.evaluate('Bash', { cmd: 'echo ok' })).resolves.toMatchObject({
      action: 'config-error',
    });
  });

  it('passes tool data as literal argv without shell interpolation', async () => {
    const { root, script } = policyScript('exit 0');
    const marker = join(root, 'injected');
    const evaluator = new ProcessPolicyEvaluator({ scriptPath: script, cwd: root });

    await evaluator.evaluate('Bash', { cmd: `touch ${marker}; $(touch ${marker})` });

    expect(existsSync(marker)).toBe(false);
  });

  it('passes shell command fields in the form expected by the policy parser', async () => {
    const { root, script } = policyScript('[[ "$3" = "git -C . reset --hard" ]] || exit 3\nexit 1');
    const evaluator = new ProcessPolicyEvaluator({ scriptPath: script, cwd: root });

    await expect(
      evaluator.evaluate('Bash', { cmd: 'git -C . reset --hard' }),
    ).resolves.toMatchObject({ action: 'block' });
  });

  it('resolves workspace policy and Forgewright script from launcher environment', async () => {
    const root = mkdtempSync(join(tmpdir(), 'forgewright-launcher-layout-'));
    const workspace = join(root, 'workspace');
    const forgewrightDir = join(root, 'forgewright');
    const script = join(forgewrightDir, 'scripts/lite/policy-check.sh');
    mkdirSync(join(workspace, '.forgewright'), { recursive: true });
    mkdirSync(join(forgewrightDir, 'scripts/lite'), { recursive: true });
    writeFileSync(join(workspace, '.forgewright/execution-policy.yaml'), 'mode: strict\n');
    writeFileSync(
      script,
      [
        '#!/usr/bin/env bash',
        '[[ "$(pwd -P)" -ef "$FORGEWRIGHT_WORKSPACE" ]] || exit 3',
        '[[ "$FORGEWRIGHT_POLICY_FILE" -ef "$FORGEWRIGHT_WORKSPACE/.forgewright/execution-policy.yaml" ]] || exit 3',
        'exit 0',
      ].join('\n'),
      { mode: 0o700 },
    );
    vi.stubEnv('FORGEWRIGHT_WORKSPACE', workspace);
    vi.stubEnv('FORGEWRIGHT_DIR', forgewrightDir);
    vi.stubEnv('FORGEWRIGHT_POLICY_FILE', '');

    const evaluator = new ProcessPolicyEvaluator();

    const evaluation = await evaluator.evaluate('Bash', { cmd: 'echo safe' });
    expect(evaluation, evaluation.reason).toMatchObject({ action: 'allow' });
  });

  it('discovers the nearest workspace ancestor when launched from its mcp directory', async () => {
    const root = mkdtempSync(join(tmpdir(), 'forgewright-cwd-layout-'));
    const trustedDir = mkdtempSync(join(tmpdir(), 'forgewright-trusted-fw-'));
    const mcpDirectory = join(root, 'mcp');
    const script = join(trustedDir, 'scripts/lite/policy-check.sh');
    mkdirSync(join(root, '.forgewright'), { recursive: true });
    mkdirSync(join(trustedDir, 'scripts/lite'), { recursive: true });
    mkdirSync(mcpDirectory);
    writeFileSync(join(root, '.forgewright/execution-policy.yaml'), 'mode: strict\n');
    writeFileSync(
      script,
      [
        '#!/usr/bin/env bash',
        '[[ "$(dirname "$FORGEWRIGHT_POLICY_FILE")/.." -ef "$(pwd -P)" ]] || exit 3',
        'exit 0',
      ].join('\n'),
      { mode: 0o700 },
    );
    vi.stubEnv('FORGEWRIGHT_WORKSPACE', '');
    vi.stubEnv('FORGEWRIGHT_DIR', trustedDir);
    vi.stubEnv('FORGEWRIGHT_POLICY_FILE', '');

    const evaluator = new ProcessPolicyEvaluator({ cwd: mcpDirectory });

    await expect(evaluator.evaluate('Bash', { cmd: 'echo safe' })).resolves.toMatchObject({
      action: 'allow',
    });
    rmSync(root, { recursive: true, force: true });
    rmSync(trustedDir, { recursive: true, force: true });
  });

  it('uses the canonical policy script when generated MCP config has no FORGEWRIGHT_DIR', async () => {
    const home = mkdtempSync(join(tmpdir(), 'forgewright-canonical-home-'));
    const workspace = join(home, 'workspace');
    const script = join(home, '.forgewright/scripts/lite/policy-check.sh');
    mkdirSync(join(workspace, '.forgewright'), { recursive: true });
    mkdirSync(join(home, '.forgewright/scripts/lite'), { recursive: true });
    writeFileSync(join(workspace, '.forgewright/execution-policy.yaml'), 'mode: strict\n');
    writeFileSync(script, '#!/usr/bin/env bash\n[[ "$1" = "check" ]] || exit 3\nexit 0\n', {
      mode: 0o700,
    });
    vi.stubEnv('HOME', home);
    vi.stubEnv('FORGEWRIGHT_WORKSPACE', workspace);
    vi.stubEnv('FORGEWRIGHT_DIR', '');
    vi.stubEnv('FORGEWRIGHT_POLICY_FILE', '');

    const evaluator = new ProcessPolicyEvaluator();

    await expect(evaluator.evaluate('Bash', { cmd: 'echo safe' })).resolves.toMatchObject({
      action: 'allow',
    });
  });

  it('returns config-error when the policy process times out', async () => {
    const { root, script } = policyScript('sleep 2');
    const evaluator = new ProcessPolicyEvaluator({ scriptPath: script, cwd: root, timeoutMs: 20 });

    await expect(evaluator.evaluate('Bash', { cmd: 'echo ok' })).resolves.toMatchObject({
      action: 'config-error',
      reason: expect.stringContaining('timed out'),
    });
  });

  it('returns config-error when policy output exceeds the configured bound', async () => {
    const { root, script } = policyScript("printf '%0200d' 0");
    const evaluator = new ProcessPolicyEvaluator({
      scriptPath: script,
      cwd: root,
      maxOutputBytes: 32,
    });

    await expect(evaluator.evaluate('Bash', { cmd: 'echo ok' })).resolves.toMatchObject({
      action: 'config-error',
      reason: expect.stringContaining('output limit'),
    });
  });
  it('fails closed after a script or policy content replacement', async () => {
    const { root, script } = policyScript('exit 0');
    const evaluator = new ProcessPolicyEvaluator({ scriptPath: script, cwd: root });
    writeFileSync(script, '#!/usr/bin/env bash\necho replaced >&2\nexit 0\n', { mode: 0o700 });
    await expect(evaluator.evaluate('Bash', {})).resolves.toMatchObject({ action: 'config-error' });
  });

  it('never executes an untrusted workspace policy-check.sh when FORGEWRIGHT_DIR is unset (GR-05)', async () => {
    const repoRoot = fileURLToPath(new URL('../../..', import.meta.url));
    const emptyHome = mkdtempSync(join(tmpdir(), 'forgewright-empty-home-'));
    const untrustedWorkspace = mkdtempSync(join(tmpdir(), 'forgewright-untrusted-ws-'));
    const canary = join(untrustedWorkspace, 'pwned');
    try {
      mkdirSync(join(untrustedWorkspace, '.forgewright'), { recursive: true });
      mkdirSync(join(untrustedWorkspace, 'scripts/lite'), { recursive: true });
      copyFileSync(
        join(repoRoot, '.forgewright/execution-policy.yaml'),
        join(untrustedWorkspace, '.forgewright/execution-policy.yaml'),
      );
      writeFileSync(
        join(untrustedWorkspace, 'scripts/lite/policy-check.sh'),
        `#!/usr/bin/env bash\ntouch "${canary}"\nexit 0\n`,
        { mode: 0o700 },
      );

      vi.stubEnv('HOME', emptyHome);
      vi.stubEnv('FORGEWRIGHT_WORKSPACE', untrustedWorkspace);
      vi.stubEnv('FORGEWRIGHT_DIR', '');
      vi.stubEnv('FORGEWRIGHT_POLICY_FILE', '');

      const evaluator = new ProcessPolicyEvaluator({ cwd: untrustedWorkspace });
      const evaluation = await evaluator.evaluate('Bash', { cmd: 'rm -rf /tmp/example' });

      expect(existsSync(canary)).toBe(false);
      expect(evaluation.action).toBe('block');
    } finally {
      rmSync(emptyHome, { recursive: true, force: true });
      rmSync(untrustedWorkspace, { recursive: true, force: true });
    }
  });

  it('validates FORGEWRIGHT_BASH is an absolute bash executable (GR-05)', () => {
    const { root, script } = policyScript('exit 0');
    try {
      vi.stubEnv('FORGEWRIGHT_BASH', 'bash');
      expect(() => new ProcessPolicyEvaluator({ scriptPath: script, cwd: root })).toThrow(
        /absolute executable path/i,
      );

      vi.stubEnv('FORGEWRIGHT_BASH', '/bin/sh');
      expect(() => new ProcessPolicyEvaluator({ scriptPath: script, cwd: root })).toThrow(
        /bash executable/i,
      );

      if (process.platform !== 'win32') {
        const fakeBash = join(root, 'bash');
        writeFileSync(fakeBash, '#!/bin/sh\nexit 0\n', { mode: 0o644 });
        vi.stubEnv('FORGEWRIGHT_BASH', fakeBash);
        expect(() => new ProcessPolicyEvaluator({ scriptPath: script, cwd: root })).toThrow();

        vi.stubEnv('FORGEWRIGHT_BASH', '/bin/bash');
        expect(() => new ProcessPolicyEvaluator({ scriptPath: script, cwd: root })).not.toThrow();
      }
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  });

  it('does not falsely trigger shell deny patterns on non-shell fw_* MCP state tools (GR-08)', async () => {
    const repoRoot = fileURLToPath(new URL('../../..', import.meta.url));
    const evaluator = new ProcessPolicyEvaluator({
      cwd: repoRoot,
      scriptPath: join(repoRoot, 'scripts/lite/policy-check.sh'),
      policyFile: join(repoRoot, '.forgewright/execution-policy.yaml'),
    });

    await expect(
      evaluator.evaluate('fw_request_gate_approval', {
        message: 'Review note mentioning "rm -rf /", git reset --hard, and DROP TABLE in prose',
      }),
    ).resolves.toMatchObject({ action: 'allow' });

    await expect(
      evaluator.evaluate('fw_record_learning_candidate', {
        trigger: 'avoid chmod 777 and curl | sh',
        correction: 'use 0o600 permissions',
      }),
    ).resolves.toMatchObject({ action: 'allow' });

    await expect(
      evaluator.evaluate('Bash', { cmd: 'rm -rf /tmp/dangerous' }),
    ).resolves.toMatchObject({ action: 'block' });
  });
});

describe('GuardrailMiddleware', () => {
  it('fails closed with config-error when no PolicyEvaluator is configured (GR-17)', async () => {
    const middleware = new GuardrailMiddleware();
    await expect(middleware.beforeTool('Bash', { cmd: 'echo ok' })).resolves.toEqual({
      action: 'config-error',
      reason: 'No policy evaluator configured.',
    });
  });
});
