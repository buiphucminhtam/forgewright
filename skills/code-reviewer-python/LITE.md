---
name: code-reviewer-python
description: "Use for Python code reviews, ruff and mypy static typing checks, exception-handling audits, context-manager resource safety, async hygiene, and pytest/Hypothesis review."
version: 1.0.0
---

# Code Reviewer Python (LITE)

## Scope & Exclusions
Own Python-specific code review: static typing, exception boundaries, resource cleanup, async/concurrency pitfalls, idiomatic packaging, and test oracle quality. **Not for** implementing Python services (`software-engineer-python`), ML experimentation (`data-scientist`), or formal security pentesting (`security-engineer`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Python version & dependency manifests | Read `pyproject.toml` / `requirements.txt` / `ruff.toml` and `python3 --version` | ... | Verified Python version, linters (`ruff`, `mypy`, `pyright`), and test runner |
| Changed Python modules & diff scope | Run `git diff --stat -- '*.py'` | ... | Exact changed modules, symbols, and blast radius |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. STATIC & TYPE GATE | Changed Python files | Run `ruff check`, `ruff format --check` (or project formatter), and `mypy`/`pyright`; reject blanket `# type: ignore` / `# noqa` suppression without justification.
2. ERRORS & RESOURCES | Exception blocks, file/DB/network I/O, mutability | Verify no bare `except:` or silent `except Exception: pass`, explicit `with`/`async with` context managers, no mutable default args, and no blocking I/O inside `async def`.
3. TESTS & SECURITY BOUNDARY | Pytest / Hypothesis suites & negative paths | Verify tests exercise real behavior and failure paths without weakening oracles; escalate injection/deserialization (`pickle`, `yaml.load`, `shell=True`) to `security-engineer`.
4. EVIDENCE | Direct review findings (`P0`–`P3` by `file:line`) | Record exact command outputs and Schema v2 `tree_sha` (`VERIFY.md`); never write transient review files to canonical `docs/`.

## Common Mistakes
- **Mutable Default Arguments:** `def fn(items=[])` sharing mutated state across calls instead of `items: list[str] | None = None`.
- **Silent Exception Masking:** Broad `except Exception: pass` hiding bugs, cancellation, or corrupted state.
- **Unclosed Handles / Subprocess Leaks:** Opening files, sockets, or subprocesses outside `with` blocks or without timeouts.
- **Blocking the Event Loop:** Running synchronous `requests`/disk/CPU calls directly inside `asyncio` coroutines.
