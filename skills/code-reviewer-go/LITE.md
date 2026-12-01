---
name: code-reviewer-go
description: "Use for Go (Golang) code reviews, staticcheck and go vet audits, error-handling checks, context cancellation, goroutine leak detection, and race-condition analysis."
version: 1.0.0
---

# Code Reviewer Go (LITE)

## Scope & Exclusions
Own Go-specific code review: idiomatic error wrapping, `context.Context` propagation, goroutine/channel lifecycle, race safety, and Go static analysis. **Not for** writing Go features from scratch (`software-engineer-go`), cross-service architecture (`solution-architect`), or formal OWASP audits (`security-engineer`).

## SOLVE Step 2: GROUND
| Assumption | Check command / file read | Result | Script-produced evidence |
|---|---|---|---|
| Go module & toolchain version | Read `go.mod` and run `go version` | ... | Verified Go version, module path, and direct dependencies |
| Active Go static/test tooling | Check availability of `go vet`, `staticcheck`, `golangci-lint` | ... | Recorded available local commands and config files |
| Changed Go packages & diff scope | Run `git diff --stat -- '*.go'` | ... | Exact changed packages and symbols under review |

## SOLVE Step 3: DECOMPOSE
Format: `n. ACTION | TARGET | CHECK`

1. STATIC GATE | Changed Go packages | Run `gofmt -l .`, `go vet ./...`, and `staticcheck ./...` (or `golangci-lint run`); flag zero-tolerance errors and ignored lint directives.
2. ERRORS & RESOURCES | Error paths, `defer`, HTTP/DB handles | Verify every returned `error` is checked/wrapped (`%w`), `defer` is not trapped inside unbounded loops, and `resp.Body`/`rows` close reliably.
3. CONCURRENCY & RACES | Goroutines, channels, mutexes, contexts | Confirm every goroutine has a bounded exit path (`ctx.Done()`), no unguarded shared writes, and run `go test -race ./...`.
4. EVIDENCE | Review report (`P0`–`P3` by `file:line`) | Record exact command outputs and Schema v2 `tree_sha` (`VERIFY.md`) for code-gate reviews; never write transient review dumps into canonical `docs/`.

## Common Mistakes
- **Swallowed Errors:** Ignoring returned `error` values (`_ = ...`, unchecked `Close()` on writable streams, or missing `rows.Err()`).
- **Goroutine & Channel Leaks:** Spawning goroutines without cancellation/timeout or writing to unbuffered channels with abandoned receivers.
- **Defer Inside Loops:** Calling `defer rows.Close()` or `defer file.Close()` inside long loops, exhausting FDs/connections until function exit.
- **Skipping `-race`:** Approving concurrent Go changes without observed `go test -race` evidence.
