---
name: code-reviewer-rust
description: "Use for Rust code reviews, cargo clippy and rustfmt checks, unsafe soundness audits, ownership and lifetime correctness, Send/Sync thread safety, and async Tokio review."
version: 1.0.0
---

# Code Reviewer Rust (LITE)

## Scope & Exclusions
Own Rust-specific code review: borrow-checker/lifetime ergonomics, `unsafe` soundness invariants, `Result`/error handling, `Send`/`Sync` concurrency, async executor hygiene, and Clippy compliance. **Not for** greenfield Rust implementation (`software-engineer-rust`), cross-system architecture (`solution-architect`), or formal security pentesting (`security-engineer`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Crate manifest, edition & workspace | Read `Cargo.toml` and run `rustc --version` | ... | Verified Rust edition, workspace members, and feature flags |
| Changed Rust crates & diff scope | Run `git diff --stat -- '*.rs' 'Cargo.toml'` | ... | Exact changed modules, symbols, and blast radius |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. STATIC GATE | Changed crates | Run `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, and `cargo test`; reject blanket `#[allow(...)]` without rationale.
2. UNSAFE & MEMORY | `unsafe` blocks, FFI, `Arc`/`Rc` graphs | Verify every `unsafe` block carries an exact `// SAFETY:` invariant proof, zero unchecked aliasing/UB, and `Weak<T>` breaks reference cycles.
3. ERROR & ASYNC HYGIENE | `.unwrap()`/`.expect()`, Tokio/async tasks | Reject panicking `.unwrap()` on untrusted/production paths and blocking I/O/CPU inside async executors without `spawn_blocking`.
4. EVIDENCE | Direct review findings (`P0`–`P3` by `file:line`) | Record exact cargo command outputs and Schema v2 `tree_sha` (`VERIFY.md`); never write transient review files into canonical `docs/`.

## Common Mistakes
- **Unjustified `unsafe`:** Performing pointer arithmetic or FFI without a concrete `// SAFETY:` contract proving preconditions hold across callers.
- **Holding Locks Across `.await`:** Keeping `std::sync::MutexGuard` live across an `.await` point, risking deadlocks or non-`Send` futures.
- **Blocking Async Workers:** Calling `std::fs` or heavy synchronous work on a Tokio runtime thread instead of `tokio::task::spawn_blocking`.
- **Silent Panics in Production:** Using `.unwrap()` on parsed input, lock acquisition, or I/O instead of propagating typed `Result` errors.
