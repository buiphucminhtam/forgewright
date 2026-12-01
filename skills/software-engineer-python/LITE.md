---
name: software-engineer-python
description: "Use when implementing, refactoring, or debugging Python services, FastAPI/Django/Flask APIs, CLI tools, async workers, or Python packages. Excludes non-Python stacks, ML model training research, or UI design."
version: 1.1.0
---

# Software Engineer Python (LITE)

## Scope & Exclusions (Not For)
Extends `software-engineer` for **Python (`*.py`, `pyproject.toml`, `requirements*.txt`)** backend services, APIs, CLI/automation tooling, and typed packages.

**Not For:** non-Python stacks, exploratory ML/experiment modeling (`data-scientist`), UI design (`ui-designer`), or infra setup (`devops`). Payment/billing/entitlement code is mandatory `HARD`/`DEEP` (mutation backcheck + independent `review-2`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Python env & dependencies | `python3 --version && cat pyproject.toml 2>/dev/null \|\| cat requirements.txt` | ... | Python runtime version and declared packages |
| Upstream symbol impact | Check callers via GitNexus MCP (`impact`) or `rg -n "<symbol>"` | ... | direct callers and blast-radius risk level |
| Baseline tests & lint | Run `python3 -m pytest -q <target>` and `ruff check <target>` (when present) | ... | observed baseline exit codes and failure output |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. IMPACT & CONTRACT | Check upstream callers and public signatures | Warn before breaking shared interfaces; validate external inputs at boundaries (Pydantic/typed schemas).
2. IMPLEMENT | Author typed Python modules, context managers (`with`/`async with`), and explicit exception handling | Avoid mutable default args, bare `except:`, and silent fallback defaults.
3. VERIFY | Run `python3 -m pytest -q`, `ruff check`, and `mypy`/`pyright` (plus Hypothesis/mutation checks where logic warrants) | Bind observed `RED -> GREEN` (for fixes), `tree_sha`, `output_sha256`, and negative-path assertions (`VERIFY.md` Schema v2; `review-2` for `HARD`).

## Python Failure Modes
- Mutable default arguments (`def fn(items=[])`) leaking state across calls.
- Unmanaged file/socket/DB handles missing `with` / `async with` cleanup.
- Broad `except Exception: pass` or bare `except:` masking real failures.
- Blocking sync I/O inside `async def` event loops.
- Untrusted input passed into `eval`/`exec`/`pickle`/`yaml.load` or shell strings (`shell=True`).
