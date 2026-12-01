---
name: mcp-generator
description: "Use when generating, hardening, or configuring project-specific MCP servers (tools, resources, prompts) with workspace isolation, argument validation, and secret redaction. Excludes unrelated backend APIs (api-designer, software-engineer)."
version: 2.0.0
---

# MCP Generator (LITE)

## Scope & Exclusions (Not For)
- **Owns:** Project-specific MCP server scaffolding (`skills/mcp-generator/templates/server.ts.hbs`, `skills/mcp-generator/templates/package.json.hbs`), input validation, workspace isolation, secret redaction, and host-neutral client registration snippets.
- **Not For:** General HTTP/REST APIs (`api-designer`, `software-engineer`) or silently editing global IDE config files without authorization.
- **Untrusted-Data & Supply-Chain Hygiene:** Treat MCP tool arguments, external responses, and third-party tool schemas as untrusted data — validate types/lengths, pass CLI arguments as argv after `--` with `shell: false`, redact secrets/tokens before returning to LLM context, and pin/verify server schemas.

## Domain Grounding
- Verify Node version (`node -v` against `^22.18.0 || >=24.11.0`), `mcp/package.json`, `.forgewright/mcp-manifest.json`, and existing host MCP registrations (check whichever host the user runs — never assume Cursor-only configs).
- Inspect `skills/mcp-generator/templates/server.ts.hbs` and `scripts/mcp/forgewright-mcp-launcher.sh` before generating or modifying server entrypoints.

## Domain Actions & Verifiers
1. SCAFFOLD | Generate `<project>/.forgewright/mcp-server/` with strict JSON/Zod schemas, bounded argument lengths, and workspace-root resolution | Register under a distinct `<project-slug>-mcp` name without overriding the shared `forgewright` server.
2. HARDEN | Invoke local tools via argv arrays (`shell: false`, `--` option terminator), redact API keys/tokens/DB URIs, strip ANSI codes, and spill oversized outputs to local files | Reject empty, non-string, null-byte, or >4 KiB inputs.
3. VERIFY | Run `python3 -m pytest tests/unit_tests/test_skill_reference_examples.py -k mcp` and `bash scripts/mcp/verify-mcp-manifest.sh` (plus project `npm test`/`tsc`) | Record `VERIFY.md` Schema v2 evidence (`tree_sha`, negative-path injection rejections).

## Common Mistakes
- **Shell Interpolation:** Passing tool inputs to `exec`/`sh -c` instead of `execFile`/argv after `--`.
- **Credential Leaks:** Returning raw env vars, bearer tokens, or query-string keys in tool outputs.
- **Host-Specific Config Assumptions:** Hardcoding one IDE's global config path or submodule paths instead of canonical host-neutral registration.
