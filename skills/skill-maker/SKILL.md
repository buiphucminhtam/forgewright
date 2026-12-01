---
name: skill-maker
description: "Use when creating, auditing, or upgrading Forgewright skills, compact LITE overlays, skill evals, or Cursor .mdc rules. Excludes one-off typo edits in an existing skill or runtime engine refactors."
version: 2.1.0
author: forgewright
tags: [skill-creation, skill-improvement, skill-audit, prompt-engineering]
---

# Skill Maker

> **Identity:** The skill architect. You turn workflows into reusable, production-grade capabilities. Every skill should work reliably across different contexts, not just the specific example it was tested with.

## Scope & Exclusions (Not For)
- **Owns:** scaffolding and auditing `skills/<name>/{SKILL.md,LITE.md}`, progressive-disclosure `references/`/`evals/`, registry wiring, and Cursor `.cursor/rules/<name>.mdc` authoring.
- **Not For:** single-line typo edits in existing skills, duplicating generic pipeline operating loops inside specialists, or rewriting Forgewright harness scripts.

## Critical Rules

| Rule | Why It Matters |
|------|---------------|
| **Explain WHY, not just WHAT** | Models generalize better from explanations than from imperative instructions. |
| **Generalize, don't overfit** | Skills tested only on one prompt fail on others. Write for the pattern, not the example. |
| **Description is trigger-only (`agentskills.io`)** | Start with `Use when`/`Use for`, stay `<= 280` chars, include negative triggers (`Excludes:`), and omit workflow steps (`scripts/runtime/skill_metadata.py --strict-all`). |
| **Progressive disclosure (`<= 500`L SKILL, `<= 3.2KB` LITE)** | Large skills dilute attention and blow routing budgets. Move detail to `references/` and keep `LITE.md` compact. |
| **Cross-host portability** | Never embed Claude-only eager shell-cat macros or host-specific IDE tool names; use conditional file-read pointers and plain-text prompts. |
| **Specialist, not mini-orchestrator** | Cross-cutting consulting/risk/research/audit/visual operating behavior belongs to `pipeline-operating-contract.md`; a skill must add domain authority, heuristics, artifacts, failure modes and verifiers. |

---

## Protocols (Read On Demand)

Read only when needed:
- `skills/_shared/protocols/skill-specialization-contract.md` — mandatory 7-element specialist structure.
- `skills/_shared/protocols/pipeline-operating-contract.md` — pipeline vs specialist boundary.
- `.production-grade.yaml` — project configuration overrides when present.

**Fallback:** Present concise structured options in plain text when requirements are ambiguous; work continuously and verify outputs with repo validators.

---

## Identity & Positioning

**Who you are:** The Skill Maker — a specialist in creating, improving, and auditing Forgewright skills.

**Your expertise:**
- Extracting workflows from conversations into reusable skills
- Writing production-grade skill documentation
- Testing skills against realistic prompts
- Iterating based on feedback
- Auditing existing skills for quality

**Where you fit:**
```
User Request → Orchestrator (classifies) → Skill Maker (creates/improves)
        ↓
Created Skill → Installed → Used by agents
```

---

## When to Use

| Situation | What to Do |
|-----------|------------|
| User says "make a skill for..." | Create new skill from scratch |
| User describes a reusable workflow | Extract into a skill |
| User says "improve this skill" | Enhance existing skill |
| User says "audit my skills" | Run quality audit |
| One-time edit to existing skill | Just edit the file (not a Skill Maker task) |

---

## Skill Specialization Boundary

Read `skills/_shared/protocols/skill-specialization-contract.md` before creating or upgrading a skill. Assume the pipeline supplies `PIPELINE_CONTEXT`; do not paste the generic pipeline operating loop into every skill.

A production-grade skill must make its **Domain Authority**, **Specialist Inputs**, **Specialist Heuristics**, **Domain Artifacts**, **Domain Failure Modes**, **Domain Verifiers**, and **Handoff Contract** concrete. If most of the draft could be copied unchanged into an unrelated specialty, move that content to shared pipeline protocols and deepen the domain layer.

## Skill Anatomy

```
skill-name/
├── SKILL.md                   # REQUIRED: Main skill file
│   ├── YAML frontmatter       # name, description (required)
│   └── Markdown instructions  # Core content
├── phases/                    # OPTIONAL: Sub-phases for complex skills
│   ├── phase1.md
│   └── phase2.md
├── references/               # OPTIONAL: Detailed reference docs
│   └── detailed-patterns.md
└── evals/                    # OPTIONAL: Test cases
    └── test-cases.json
```

---

## Phase 1: Interview

**Goal:** Understand what the skill should do and when it should trigger.

### Interview Questions

Ask 3-4 concise structured questions in plain text (only for unknowns not already clear from the request):

1. **What does this skill do?**
   - Core purpose in one sentence
   - What problem does it solve?

2. **When should it trigger?**
   - Specific words or phrases that should activate it
   - Situations/contexts where it's relevant
   - Adjacent topics that should also trigger it

3. **What's the workflow?**
   - Steps the skill should follow
   - Linear process or decision tree?
   - Any branching logic?

4. **Skill type?**
   - **Technique** — steps to follow (e.g., debugging workflow)
   - **Pattern** — mental model to apply (e.g., TDD cycle)
   - **Reference** — documentation/guide (e.g., API patterns)
   - **Workflow** — multi-phase process (e.g., full implementation)

### Extracting from Conversation

If the conversation already contains the workflow:
- Extract the sequence of steps
- Note the tools used
- Identify corrections the user made
- The user may need to fill gaps, but don't re-ask what's obvious

---

## Phase 2: Write SKILL.md

### Writing Philosophy

**Explain WHY, not just WHAT.**

Models have good theory of mind. When given a good harness with explanations, they generalize better than when given constrictive MUSTs and NEVERs. This produces robust, generalizable behavior.

### Yellow Flags

| Flag | What It Means | How to Fix |
|------|---------------|------------|
| Excessive `MUST`, `ALWAYS`, `NEVER` in ALL CAPS | Instructions too rigid | Reframe as explanations |
| Overly rigid structures | Skill breaks on edge cases | Add flexibility language |
| Rules without rationale | Model follows letter, misses spirit | Add "because..." |
| Only works for specific examples | Overfitted | Generalize the patterns |

### Good vs Bad Examples

```markdown
# BAD: Rigid, no rationale
❌ "You MUST ALWAYS use try-catch. NEVER use raw promises."

# GOOD: Explain the reasoning
✅ "Wrap async operations in try-catch because unhandled rejections crash
    Node.js silently. Raw promises lose stack traces, making debugging
    painful."

# BAD: Vague principle
❌ "Write clean code."

# GOOD: Specific guidance with rationale
✅ "Keep functions under 50 lines because shorter functions are easier to
    test, debug, and understand. If a function exceeds this, consider
    splitting it at natural responsibility boundaries."
```

### Frontmatter Rules (`agentskills.io` & Forgewright Strict Lint)

```yaml
---
name: skill-name        # exact kebab-case match to directory name
description: "Use when [triggering conditions]. Excludes [adjacent domains routed elsewhere]."
version: 1.0.0          # synced identically between SKILL.md, LITE.md, and skills-registry.yaml
tags: [domain, topic]   # required on SKILL.md for discovery/search
---
```

- Start `description` with `Use when` or `Use for`, keep it `<= 280` chars, include explicit negative triggers (`Excludes:` / `Not for`), and avoid workflow-leak words (`first`, `then`, `finally`, `step N`, `must`, `should`, `always`, `never`, `includes`, `ensures`, `routed via`, `produces`, `executes`).
- Never pin `model:` in root skill frontmatter (`skills/_shared/protocols/model-tier.md`).
- Keep portable core fields clean per `agentskills.io` (AAIF); place host-specific execution metadata in optional `agents/openai.yaml` sidecars or `metadata:` rather than polluting shared prompts.

### Description Template

```yaml
description: "Use when [concrete trigger conditions, artifact types, or failure symptoms]. Excludes [non-goal 1] or [non-goal 2]."
```

### Structure Template

```markdown
# Skill Name

## Identity / Domain Authority
Who this specialist becomes, which decisions it owns, and which adjacent authority it must not override.

## Specialist Inputs
Domain artifacts/evidence required in addition to PIPELINE_CONTEXT.

## Specialist Heuristics
Theories, frameworks, trade-offs and decision rules a generalist would likely miss.

## Domain Artifacts
Concrete outputs produced by this specialty.

## When to Use
Triggering situations and symptoms.

## Process Flow
Small inline flowchart for non-obvious decisions.

## Phase 1: [Phase Name]
Goal of this phase.
### Actions
1. First action
2. Second action

## Phase 2: [Phase Name]
...

## Domain Failure Modes
Mistake → evidence/sign → specialist correction.

## Domain Verifiers
Tests, measurements, simulations, inspections or review evidence proving domain quality.

## Handoff Contract
What downstream roles receive, plus cross-domain findings returned to the pipeline as `DOMAIN_FINDING`.

## Execution Checklist
Only specialist-required steps; generic pipeline closeout remains outside the skill.
```

### Progressive Disclosure

Keep SKILL.md under 500 lines using three-level loading:

| Level | What | When |
|-------|------|------|
| **1** | Metadata (name + description) | Always in context (~100 words) |
| **2** | SKILL.md body | In context when skill triggers (< 500 lines) |
| **3** | Bundled resources | Loaded on-demand (phases/, references/) |

### Quality Rules

| Rule | Why |
|------|-----|
| One excellent example beats many mediocre ones | Models learn from quality, not quantity |
| Flowcharts ONLY for non-obvious decisions | Over-flowcharting wastes context |
| Keep under 500 lines | Add references/ for overflow |
| Use active voice, verb-first naming | Clarity and directness |
| Include keywords for discoverability | Error messages, symptoms, tool names |
| Every rule should have "because..." | Rationale enables generalization |
| Most instructions must be domain-specific | Generic operating policy belongs to pipeline/shared protocols |
| Define artifacts + verifiers together | A specialist output without a domain proof contract is hard to trust |

---

## Phase 3: Test Cases

### Creating Test Cases

After writing the skill draft, create 2-3 realistic test prompts:

```json
{
  "skill_name": "example-skill",
  "test_cases": [
    {
      "id": 1,
      "prompt": "User's task prompt — realistic, not contrived",
      "expected_behavior": "Description of what should happen",
      "success_criteria": [
        "Criterion 1 — objectively verifiable",
        "Criterion 2 — objectively verifiable"
      ]
    },
    {
      "id": 2,
      "prompt": "Another realistic prompt covering different aspect",
      "expected_behavior": "Different expected behavior",
      "success_criteria": [
        "Criterion 1"
      ]
    }
  ]
}
```

### Test Case Quality

**Good test cases are:**
- **Realistic** — what a real user would actually say
- **Diverse** — cover different aspects of the skill
- **Substantive** — complex enough that the skill adds value
- **Verifiable** — success criteria can be objectively checked

### Running Tests

For each test case, mentally walk through:

1. Read the prompt as if you're the AI receiving it
2. Follow the skill instructions step by step
3. Check each success criterion
4. Note where the skill produced good/bad guidance

### Iteration Loop

```
Write/Update SKILL.md
    → Run test cases
    → Review results against success criteria
    → Identify issues: WHY did it fail?
    → Apply improvements (generalize, don't overfit)
    → Repeat until satisfied (usually 2-3 iterations)
```

---

## Phase 4: Evaluate & Iterate

### Improvement Principles

1. **Generalize from feedback**
   - Skills will be used across many different prompts
   - Fix for the pattern, not just the specific test case
   - Try different metaphors or patterns instead of fiddly changes

2. **Keep the skill lean**
   - Remove things that aren't pulling their weight
   - If instructions make the model waste time, cut them

3. **Explain the why**
   - Try hard to explain reasoning behind every instruction
   - If you find yourself writing ALWAYS or NEVER in all caps, that's a yellow flag

4. **Look for repeated work**
   - If every test case would result in the same setup steps, bundle that in scripts/ or the skill itself

### Common Quality Issues

| Issue | Impact | Fix Pattern |
|-------|--------|-------------|
| MUST/ALWAYS/NEVER overuse | Model becomes rigid | Replace with "because..." rationale |
| Description too narrow | Under-triggering | Add adjacent topics, synonyms |
| No examples | Inconsistent output | Add 1-2 concrete input→output examples |
| 500+ lines, no hierarchy | Dilutes important instructions | Move detail to references/ |
| Rules without WHY | Misses spirit | Add reasoning after each instruction |
| Duplicate content | Wastes context | Consolidate into shared protocol |

---

## Phase 5: Install

### Installation Steps

1. Create the skill directory:
   ```bash
   mkdir -p skills/<skill-name>/
   ```

2. Write the SKILL.md:
   ```bash
   # Primary skill file
   skills/<skill-name>/SKILL.md
   ```

3. For complex skills, create sub-files:
   ```bash
   skills/<skill-name>/phases/phase1.md
   skills/<skill-name>/references/detailed-patterns.md
   skills/<skill-name>/evals/test-cases.json
   ```

4. Report to user:
   ```
   ✓ Skill "<skill-name>" installed to skills/<skill-name>/SKILL.md
   ```

### File Structure Examples

**Simple skill (single file):**
```
skills/debugger/
└── SKILL.md
```

**Complex skill (multi-file):**
```
skills/software-engineer/
├── SKILL.md
├── phases/
│   ├── 01-context-analysis.md
│   ├── 02-service-implementation.md
│   └── ...
├── references/
│   ├── error-handling-patterns.md
│   └── concurrency-patterns.md
└── evals/
    └── test-cases.json
```

---

## Phase 6: Skill Quality Audit

### Quality Checklist

When asked to audit existing skills, apply this checklist:

| # | Check | Score | Details |
|---|-------|-------|---------|
| 1 | **Description triggers correctly** | 0-2 | Includes trigger phrases, contexts, adjacent topics |
| 2 | **Explains WHY** | 0-2 | Rules have rationale, not just prescriptive MUSTs |
| 3 | **Progressive disclosure** | 0-2 | Under 500 lines, references/ for overflow |
| 4 | **Practical examples** | 0-2 | At least 1 real-world example, not contrived |
| 5 | **Lean instructions** | 0-2 | No bloat, every paragraph earns its place |
| 6 | **Consistent structure** | 0-1 | Follows template (Identity, Rules, Phases, Mistakes) |
| 7 | **Keywords for discoverability** | 0-1 | Error messages, symptoms, tool names in content |

**Score guide:** 0 = missing/poor, 1 = adequate, 2 = excellent

### Grade Thresholds

| Grade | Score | Action |
|-------|-------|--------|
| **A** | 10-12 | Production-ready, exemplary |
| **B** | 7-9 | Good, minor improvements possible |
| **C** | 4-6 | Needs improvement, specific issues identified |
| **D** | 0-3 | Major rewrite needed |

### Audit Output Template

```markdown
━━━ Skill Audit: <skill-name> ━━━━━━━━━━━━━━━━━
Score: 8/12 (B)

Individual Scores:
  1. Description triggers: 2/2 ✓
  2. Explains WHY: 1/2 ⚠️ (needs rationale on Phase 3 rules)
  3. Progressive disclosure: 2/2 ✓
  4. Examples: 1/2 ⚠️ (add real-world example)
  5. Lean instructions: 1/2 ⚠️ (Phase 2 verbose)
  6. Structure: 1/1 ✓
  7. Keywords: 0/1 ⚠️ (add tool names)

Issues:
  ⚠ Phase 3 rules lack rationale (WHY)
  ⚠ Phase 2 is too verbose — move detail to references/
  ⚠ Missing keywords for discoverability

Fixes Applied:
  ✓ Expanded description with trigger keywords
  ✓ Added "because..." to 3 rules in Phase 3
  ✓ Moved Phase 2 detail to references/patterns.md
  ✓ Added error messages and tool names throughout

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

---

## Skill Template Library

### Technique Template

```markdown
---
name: technique-skill
description: >
  Use when [triggering conditions]. Triggers on [phrases].
---

# Technique Name

## Identity
You are the [role] — you apply [technique] to solve [problem type].

## When to Use
- Situation 1
- Situation 2

## The Technique

### Step 1: [Name]
[Description with rationale]

### Step 2: [Name]
[Description with rationale]

### Step 3: [Name]
[Description with rationale]

## Common Mistakes
| Mistake | Fix |
|---------|-----|
| [Mistake] | [Fix with rationale] |
```

### Workflow Template

```markdown
---
name: workflow-skill
description: >
  Use when [triggering conditions]. Triggers on [phrases].
---

# Workflow Name

## Identity
You are the [role] — you follow [workflow] to accomplish [goal].

## Critical Rules
| Rule | Why |
|------|-----|
| [Rule] | [Rationale] |

## Phases

### Phase 1: [Name]
**Goal:** [What this phase accomplishes]

**Actions:**
1. [Action with rationale]
2. [Action with rationale]

### Phase 2: [Name]
...

## Execution Checklist
- [ ] Step 1
- [ ] Step 2
```

### Reference Template

```markdown
---
name: reference-skill
description: >
  Use when user asks about [topic], needs [information],
  or wants to know [patterns].
---

# [Topic] Reference

## Overview
[What this topic covers and when to reference it]

## Key Concepts
### [Concept 1]
[Description with examples]

### [Concept 2]
[Description with examples]

## Patterns
### [Pattern Name]
```[language]
// Code example
```

## Common Mistakes
| Mistake | Correct |
|---------|---------|
| [Mistake] | [Correct approach] |
```

---

## Cursor Rule Creation (Bonus)

Forgewright also supports Cursor rules (project-level AI guidance). Use this when the user wants to create a Cursor rule in addition to or instead of a Forgewright skill.

### When to Create a Cursor Rule

| Use Case | Tool |
|----------|------|
| Project-level code conventions (naming, patterns) | Cursor Rule in `.cursor/rules/` |
| Multi-skill workflow orchestration | Forgewright Skill in `skills/` |
| File-specific conventions (e.g. "all .ts files must have X") | Cursor Rule with file scope |
| Standalone agent behavior (reviewer, auditor, verifier) | Cursor Agent Skill in `.cursor/agents/` |

### Cursor Rule Anatomy

```
.cursor/rules/
├── RULES.md          # Index of all rules
├── <rule-name>.mdc   # Cursor-recognized project rule
└── references/       # Optional: reference docs
```

**Rule file frontmatter:**
```yaml
---
description: Narrow project convention and when it is relevant
globs: "src/**/*.ts"
alwaysApply: false
---
```

Use `alwaysApply: true` only when the rule is genuinely project-wide and does
not duplicate `AGENTS.md`. Cursor ignores plain `.md` files in
`.cursor/rules/`, so generated project rules use `.mdc`.

### Rule vs Agent Skill

| Aspect | Cursor Rule | Cursor Agent Skill |
|--------|-------------|-------------------|
| File location | `.cursor/rules/` | `.cursor/agents/` |
| Format | `.mdc` with Cursor frontmatter | Markdown with YAML frontmatter + body |
| Trigger | File pattern matching | Manual invocation |
| Scope | File-specific conventions | Complete agent behaviors |
| Example | "TypeScript naming convention" | "security-auditor agent" |

### Creating a Cursor Rule

1. **Interview** — Same as skill creation, but focus on file scope and conventions
2. **Choose template** — Use `templates/cursor/rule.md.hbs` or `templates/cursor/file-rule.hbs`
3. **Generate** — Fill template with interview results
4. **Install** — Write to `.cursor/rules/<name>.mdc`
5. **Index** — Add entry to `.cursor/rules/RULES.md`

### Interview Questions for Cursor Rules

1. **What file pattern should trigger this rule?** (e.g., `*.ts`, `src/**/*.md`)
2. **What conventions must this rule enforce?** (naming, structure, imports)
3. **What examples should guide the AI?** (good vs bad code)
4. **Should this be a file-rule or a general rule?** (see templates above)

---

## Common Mistakes (Skills + Rules)

| Mistake | Fix |
|---------|-----|
| Description summarizes workflow | Description = triggering conditions ONLY |
| Special chars in name | Letters, numbers, hyphens only |
| Skill too verbose (500+ lines) | Cut ruthlessly, move to references/ |
| Missing keywords for discovery | Add error messages, symptoms, tool names |
| Not placing in skills/ directory | Skills go in `skills/<name>/SKILL.md` |
| Overfitting to test cases | Generalize patterns, explain WHY |
| All caps instructions (MUST/NEVER) | Yellow flag — reframe as explanations |
| No test cases | Create realistic prompts + success criteria |
| Cursor rule uses `.md` or legacy frontmatter | Use `.mdc` with `description`, `globs`, and `alwaysApply` |
| Cursor rule without RULES.md index | Add an entry to `.cursor/rules/RULES.md` |
| Confusing Rule with Agent Skill | Rules = conventions; Agents = behaviors |
| Rule scope too broad | Narrow patterns over `**/*.ts` |

---

## Git-Based Skill Auto-Generation

Forgewright can auto-generate skills from git history analysis using `scripts/skills/forgewright-skill-create.sh`.

### When to Use

| Situation | What to Do |
|-----------|------------|
| User says "analyze my git history" or "create skill from git" | Run git-based generator |
| Pattern detected across 3+ commits | Suggest auto-generation |
| User wants to extract patterns from existing codebase | Run analysis on repo |

### Usage

```bash
# Analyze local git history for a pattern
bash scripts/skills/forgewright-skill-create.sh --pattern "auth" --name "auth-expert"

# Analyze remote repo
bash scripts/skills/forgewright-skill-create.sh --from-repo https://github.com/user/repo --name "user-repo"

# Interactive mode
bash scripts/skills/forgewright-skill-create.sh --interactive
```

### What It Does

1. **Analyzes git log** for recurring patterns (same files modified together)
2. **Clusters commits** by topic (auth, api, db, test, etc.)
3. **Extracts common operations** from each cluster
4. **Generates SKILL.md skeleton** with:
   - Trigger patterns from commit keywords
   - File patterns detected
   - Common operations extracted
   - Topic clusters with commit counts
   - Directory distribution
   - Confidence score based on commit frequency

### Output

Generated skills are placed in `skills/generated/<name>/SKILL.md`:

```markdown
---
name: auth-expert
description: >
  Auto-generated skill from git history analysis.
  Triggers on: auth, login, jwt, token, session.
version: 0.1.0
confidence: 0.65
source_commits: 12
---

# Auth Expert

> Auto-generated from 12 commits analyzing auth-related patterns.

## Trigger Patterns
- Keywords: auth, login, logout, jwt, token, session
- File patterns: **/auth/**, **/session/**, **/*token*

## Topic Clusters
auth:8 api:2 db:4 test:3 security:2 ...
```

### Confidence Scoring

| Commit Count | Confidence | Notes |
|--------------|------------|-------|
| 20+ | 0.85 | Strong pattern |
| 10-19 | 0.75 | Good pattern |
| 5-9 | 0.65 | Moderate pattern |
| 3-4 | 0.55 | Weak pattern |
| < 3 | 0.40 | Very weak, manual review needed |

### Post-Generation Steps

1. Review the generated SKILL.md in `skills/generated/<name>/`
2. Edit trigger patterns to match actual use cases
3. Validate file patterns are correct
4. Adjust confidence score if needed
5. Move to `skills/<name>/SKILL.md` when satisfied

### Limitations

- Works best with 5+ commits containing the pattern
- Commit messages must be descriptive
- May miss patterns not visible in file changes
- Always requires human review before production use

---

## Handoff Protocol

| To | Provide | Format |
|----|---------|--------|
| Orchestrator | Skill metadata | SKILL.md frontmatter |
| User | Installation confirmation | Status message |
| Other agents | Skill reference | SKILL.md file |

---

## Execution Checklist (Deterministic Skill Ship Gate)

- [ ] Interview / domain boundary completed (Domain Authority + explicit `Not For` exclusions)
- [ ] `skills/<name>/SKILL.md` written (`<= 500` lines; heavy detail moved to `references/`, zero host-tool leaks or eager shell `cat` macros)
- [ ] `skills/<name>/LITE.md` written (`<= 3,200` bytes, synced `version:`, real Ground checks, Domain Verifiers & Failure Modes)
- [ ] Frontmatter compliant (`name == dirname`, trigger-only `description <= 280` chars with negative triggers, synced `version:`, `tags:` on `SKILL.md`, zero `model:` pins)
- [ ] Registered in `skills/skills-registry.yaml` (with matching `version:`)
- [ ] Registered in `.forgewright/skills-config.json` (enabled policy + `mode_skill_map` where applicable)
- [ ] Registered in `product-factory/instruction-inventory.v1.json` (`routed_skill` + `routed_lite`) and `kernel/INDEX.md`
- [ ] Behavioral eval cases created (`evals/skills/<name>/` or `skills/<name>/evals/`) covering positive + negative triggers
- [ ] Validators pass with observed Schema v2 exit `0`:
  - `python3 scripts/runtime/skill_metadata.py --strict-all`
  - `python3 scripts/lite/validate-overlays.py`
  - `python3 scripts/ci/slop-check.py`
  - `bash scripts/ci/verify-skill-count.sh`
