# Tool Routing Reference

<!-- source: skills/production-grade/references/tool-routing.md -->

## Tool-Specific Routing (from prompt-master)

When generating prompts for specific AI tools, use the appropriate template and technique based on the target tool. Reference files:

| File | Read When |
|------|-----------|
| `skills/_shared/protocols/prompt-templates.md` | Need template structure for any tool category |
| `skills/_shared/protocols/credit-killing-patterns.md` | Fixing bad prompts or diagnosing failures |
| `skills/_shared/protocols/prompt-techniques.md` | Selecting safe techniques per model |

### Code AI Tools

| Tool | Template | Key Fixes |
|------|----------|-----------|
| **Claude Code** | ReAct + Stop Conditions (H) | Stop conditions MANDATORY, file scope, human review triggers |
| **Cursor / Windsurf** | File-Scope (G) | Path + function + do-not-touch list + done_when |
| **GitHub Copilot** | RTF (A) | Exact function signature as docstring |
| **Cline (Claude Dev)** | ReAct + Stop Conditions (H) | File scope + approval gates + stop conditions |

### Model Capability Classes (Provider-Neutral per `model-tier.md`)

Resolve exact model IDs and supported parameters from the active runtime per `skills/_shared/protocols/model-tier.md`. Select prompt templates by **capability class** rather than pinning retired model snapshots:

| Capability Class | Template | Key Fixes |
|------------------|----------|-----------|
| **General instruction-following (frontier / balanced)** | RTF/CO-STAR (A/B) | Explicit output contract, XML/structured sections, verbosity control, grounding anchors, CoT optional for multi-step logic |
| **Dedicated internal-reasoning / thinking models** | Short clean only | **REMOVE explicit CoT scaffolding** — they reason internally; keep goal, constraints, and output schema concise (<200 words) |
| **Fast / lightweight tier models** | RTF (A) | Short flat prompts, explicit role + strict JSON/format lock, minimal few-shot examples |

### Local Open-Weight Runtimes

| Runtime | Template | Key Fixes |
|---------|----------|-----------|
| **Local serving (Ollama / vLLM / llama.cpp)** | RTF (A) / File-Scope (G) | Verify exact loaded model & context limit first; keep prompts short, flat, and schema-locked |

### Image/Video AI

| Tool | Template | Key Fixes |
|------|----------|-----------|
| **Midjourney** | Visual Descriptor (I) | Comma-separated, negative prompt, parameters |
| **DALL-E 3** | Visual Descriptor (I) | Prose works, text exclusion, foreground/background |
| **Stable Diffusion** | Visual Descriptor (I) | `(word:weight)` syntax, CFG 7-12, negative mandatory |
| **ComfyUI** | ComfyUI (K) | Separate positive/negative, checkpoint-specific |
| **Reference editing** | Reference Image (J) | Delta only, attach reference first |
| **Sora / Runway** | Visual Descriptor (I) | Camera movement, duration, cinematic language |

### Full-Stack Generators

| Tool | Template | Key Fixes |
|------|----------|-----------|
| **Bolt / v0 / Lovable** | RISEN (C) | Stack + version + what NOT to scaffold |
| **Figma Make** | RISEN (C) | Component names from Figma, scope boundaries |
| **Google Stitch** | RISEN (C) | Interface goal over implementation, Material Design 3 |

### Autonomous Agents

| Tool | Template | Key Fixes |
|------|----------|-----------|
| **Devin / SWE-agent** | ReAct + Stop Conditions (H) | Starting state + target state + forbidden actions |
| **Manus / Perplexity Computer** | RISEN (C) | End deliverable focus, permission scope |

### Quick Reference

- **Claude Code, Devin, AutoGPT** → Template H (ReAct + Stop Conditions)
- **Cursor, Windsurf, Copilot** → Template G (File-Scope)
- **Internal-reasoning / thinking models** → **REMOVE CoT**, keep under 200 words
- **General instruction-following models** → CoT allowed when helpful, use Template E if logic-heavy
- **Midjourney, SD, DALL-E** → Template I (Visual Descriptor), negative prompts
- **Complex multi-step** → Template C (RISEN)
