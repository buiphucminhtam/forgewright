---
name: software-engineer-go
description: "Use when implementing, refactoring, or debugging Go services, APIs, concurrent workers, or Go packages. Excludes non-Go runtimes, UI visual design, or cloud infra provisioning."
version: 1.1.0
---

# Software Engineer Go (LITE)

## Scope & Exclusions (Not For)
Extends `software-engineer` for **Go (`*.go`, `go.mod`)** backend services, HTTP/gRPC APIs, persistence, and concurrency.

**Not For:** non-Go stacks, UI design (`ui-designer`), cloud infra (`devops`), or security audit sign-off (`security-engineer`). Payment/billing/entitlement code is mandatory `HARD`/`DEEP` (mutation backcheck + independent `review-2`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Go module & dependencies | `cat go.mod` | ... | module path, Go version, pinned dependencies |
| Toolchain & lint config | `go version && ls .golangci.* 2>/dev/null \|\| true` | ... | active Go toolchain and linter configuration |
| Baseline build & tests | `go test -race ./...` (or targeted package) | ... | observed baseline exit code and race-detector status |

## SOLVE Step 3: DECOMPOSE & VERIFY (Schema v2)
1. CONTRACT & CALLERS | Inspect package interfaces, error sentinels, and upstream callers (via GitNexus MCP `impact` or `rg`) | Confirm minimal idiomatic interfaces and `context.Context` first-arg propagation.
2. IMPLEMENT | Author modular Go types, explicit `if err != nil` wrapping (`%w`), and bounded goroutine lifecycles (`ctx.Done()`, `errgroup`) | Zero ignored errors, leaked goroutines, or loop-scoped `defer`.
3. VERIFY | Run `go vet ./...`, `go test -race ./...`, and `golangci-lint run` (if installed) | Bind observed `RED -> GREEN` (for fixes), `tree_sha`, `output_sha256`, and negative-path error checks (`VERIFY.md` Schema v2; `review-2` for `HARD`).

## Go Failure Modes
- Discarding `(T, error)` returns with `_` or losing sentinel identity (`fmt.Errorf` without `%w`).
- Unbounded goroutines or unbuffered channel writes without `ctx.Done()` cancellation.
- `defer rows.Close()` / `defer resp.Body.Close()` inside loops instead of helper functions.
- Shared mutable map/struct access without mutex/atomics (caught by `-race`).
