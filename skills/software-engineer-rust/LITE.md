---
name: software-engineer-rust
description: "Use when implementing, refactoring, or debugging Rust crates, services, async Tokio workers, traits, or Cargo tests. Excludes non-Rust stacks, UI design, or cloud infrastructure provisioning."
version: 1.1.0
---

# Software Engineer Rust (LITE)

## Scope & Exclusions (Not For)
Extends `software-engineer` for **Rust (`*.rs`, `Cargo.toml`)** crates, backend services, CLI tools, and safe concurrency.

**Not For:** non-Rust runtimes, UI visual design (`ui-designer`), cloud infra (`devops`), or formal security sign-off (`security-engineer`). Payment/billing/entitlement code is mandatory `HARD`/`DEEP` (mutation backcheck + independent `review-2`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Crate manifest & edition | `cat Cargo.toml` | ... | crate name, Rust edition, pinned dependencies |
| Toolchain & clippy config | `rustc --version && cargo --version` | ... | active compiler and Cargo versions |
| Upstream symbol impact | Inspect callers via GitNexus MCP (`impact`) or `rg -n "<symbol>" src/` | ... | direct callers and shared trait/struct blast radius |
| Baseline build & tests | `cargo check && cargo test` | ... | observed baseline exit codes and compiler diagnostics |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. IMPACT & TYPES | Inspect trait bounds, error enums (`thiserror`/`anyhow`), and upstream callers | Keep lifetimes minimal (prefer elision); warn before breaking public crate APIs.
2. IMPLEMENT | Author ownership-safe Rust with explicit `?` error propagation and bounded async tasks (`tokio::task::spawn_blocking` for blocking/CPU work) | Zero `.unwrap()`/`.expect()` on fallible runtime paths; avoid `unsafe` without safety invariant comments.
3. VERIFY | Run `cargo fmt --check`, `cargo clippy --all-targets`, and `cargo test` | Bind observed `RED -> GREEN` (for fixes), `tree_sha`, `output_sha256`, and negative-path error tests (`VERIFY.md` Schema v2; `review-2` for `HARD`).

## Rust Failure Modes
- Strong `Arc`/`Rc` reference cycles leaking heap memory (missing `Weak<T>`).
- Blocking syscalls or heavy CPU loops executed directly on Tokio async worker threads.
- Panicking in production code via `.unwrap()` on external/untrusted input or lock poisoning.
- Discarding `Result<T, E>` or suppressing clippy warnings without documented justification.
