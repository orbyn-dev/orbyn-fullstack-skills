# Rust: contracts to preserve

## Resolve the target

Inspect Cargo.toml edition/rust-version, rust-toolchain, Cargo.lock, enabled features and target. Preserve the minimum supported Rust version and public API contracts. The edition changes drop order: from 2024, `if let` temporaries drop before `else`, so a lock held in the condition no longer deadlocks the `else`. A `cargo fix --edition` rewrite to `match` keeps the old timing; review each one.

## Apply at the affected boundary

- Express owned versus borrowed data deliberately. Trace lifetime and concurrency ownership before adding clone, Arc or a mutex to silence the borrow checker. `Arc` shares ownership, not synchronization of mutable contents.
- Use Result and meaningful error propagation for expected failures. Keep unwrap/expect at documented invariants, not on untrusted input or routine I/O. Use `.get()` where an index comes from input.
- An async future can be dropped at any suspension point. Cancellation does not roll back a committed effect; design retry identity and cleanup at the effect owner, and check cancel safety for each `select!` branch.
- Do not hold a blocking mutex guard across await, and move blocking work (such as blocking OS probes or filesystem walks) to the runtime's blocking pool.
- CPU-heavy work on an async runtime starves other tasks. Move it to `spawn_blocking` or a rayon pool, and keep small batches inline behind a size threshold. In hot paths, borrow instead of clone, and prove the gain with a counting allocator and a release build.
- Keep unsafe/FFI small with explicit allocation, aliasing, alignment and lifetime invariants. Safe wrappers must uphold them for every caller.

## Module structure

- **One module per capability**, with sub-modules per topic. A file of hundreds of
  types or thousands of lines becomes a folder: `mod.rs` (or `name.rs` beside
  `name/`; pick one layout per crate) declares the sub-modules and re-exports the
  public items by name with `pub use` at the old path's visibility, so existing `use`
  paths keep working.
- **Enforce, don't just group.** A folder of modules is not a boundary: make items
  `pub(crate)` or `pub(super)` unless another module must use them, and give each
  module a small public surface. When boundaries must hold across teams or builds,
  a workspace crate enforces them; split only when that need is real.
- **Thin transport.** Tauri commands, HTTP handlers and IPC adapters parse, call the
  owning module and map errors. Business rules live in the owner, where they can be
  tested without the transport.
- **One wrapper per effect.** Spawning git or another process, reading the home
  directory or formatting durations goes through one helper, not several hand-rolled
  copies. A whole-app move follows the
  [folder refactor playbook](../../architect/references/folder-refactor.md).
- **Group integration tests by domain.** In Cargo, each top-level `tests/*.rs` file
  compiles and links as its own binary, recompiling shared test-support modules each
  time; group integration tests into cohesive domain entrypoints
  (`tests/<domain>/main.rs` with submodules beside it and one shared helper module)
  rather than one `tests/*.rs` file per endpoint or bug.
- **Front doors & facade encapsulation.** Keep internal submodules `mod` (not
  `pub mod`) with explicit `pub use` re-exports, and avoid exposing raw
  persistence/store fields on a core facade where transport handlers can query them
  directly.
- **Extract inline `mod tests` before splitting.** When a module approaches the
  file-size cap because of inline `#[cfg(test)] mod tests`, move tests to a sibling
  `*_tests.rs` (`#[path = ...] mod tests;`) or `tests/` file in its own commit before
  splitting production code.

## Worked failure and correction

Return a borrow tied to its real input instead of allocating only to satisfy a signature:

```rust
fn first_tag(tags: &[String]) -> Option<&str> {
    tags.first().map(String::as_str)
}
```

An owned String is appropriate when the value must outlive tags, including when the
function builds it locally. The decision is lifetime ownership, not a blanket rule
against allocation.

## Traps to check

- Arithmetic overflow panics in debug and wraps in the default release profile. Use `checked_add` and friends on sizes and values from input.
- `as` truncates integers silently: `1234u16 as u8` is 210. Use `u8::try_from(value)`. Casting `char as u8` also truncates upper scalar bits silently (e.g., `'\u{0141}' as u8 == b'A'`), bypassing ASCII allowlists; `u8::try_from(ch)` still accepts Latin-1 (`U+0080..=U+00FF`) rather than serving as an ASCII predicate, so check `char::is_ascii()` for ASCII allowlists and use `u8::try_from(ch)` when converting to `u8` without truncation.
- `let _ = mutex.lock()` releases the guard immediately. Bind `let _guard` to hold it.
- `Vec` capacity is not initialized length. Prefer push/extend/resize; unsafe `set_len(n)` requires n within capacity and every newly exposed element initialized.
- Keep public types and dependency exposure intentional, and avoid generic layers without real callers. Debug output must not reveal secrets.
- `Command::new(p).arg(v)` passes no shell, but a `v` starting with `-` is still an
  option to `p`. Check each argument's shape, first character included, and add
  `"--"` where the program supports it.
- Drain piped child `stdout`/`stderr` concurrently on bounded readers before
  `wait()` or `try_wait()`, discarding any excess bytes past the cap to EOF (or
  closing the read end / terminating the child) so output exceeding the OS pipe
  buffer cannot deadlock at the cap, and do not cache transient or empty probe
  failures into `OnceLock`.
- `#[serde(default)]` on request or wrapper DTOs without
  `#[serde(deny_unknown_fields)]` silently drops flat or mismatched client fields
  into `Default::default()`; assert exact wire JSON shapes in tests.
- Create secret and credential files exclusively with restrictive permissions at
  open time on a unique sibling temp filename before atomic rename (on Unix,
  `OpenOptions::create_new(true)` with `mode(0o600)`; never write to a predictable
  `.tmp` path and `chmod` later, which leaves a readable race window and
  symlink-overwrite vector; apply equivalent ACL restrictions on Windows).
- **RAII temp directories.** Never build test or scratch paths directly under
  `std::env::temp_dir().join(...)` (leaks on panic/early return and collides across
  parallel tests); own every temp directory with an RAII guard (such as
  `tempfile::TempDir`) and join background tasks before drop.
- **Deterministic test waits.** Replace fixed barrier `std::thread::sleep` calls in
  tests with condition waits (`Notify`, channels, `Condvar`, or paused async time)
  and bounded polling predicates.

## Porting into Rust

When code moves into Rust from another language, prove each unit against the
original's recorded behaviour ([rewrite parity](../../figure-it-out/references/rewrite-parity.md)),
and check these first:

- **Profile before porting for speed.** Crossing FFI has a fixed cost per call, often
  larger than a small function's whole body, and V8, the JVM and Go already make small
  functions cheap. Port the loop together with its callers, or hand Rust the whole
  item list in one call. Python already compiled by numba or Cython has little left
  to gain.
- **String offsets.** JavaScript, Java and C# count UTF-16 code units, Python counts
  code points, Rust counts UTF-8 bytes. Convert wherever an offset or length crosses
  the boundary; slicing a `&str` inside a character panics.
- **Regex classes.** The `regex` crate makes `\w`, `\d` and `\b` Unicode-aware by
  default. In JavaScript they stay ASCII with or without the `u` flag, and Java's are
  ASCII unless `UNICODE_CHARACTER_CLASS` is set. Write `[A-Za-z0-9_]` or disable
  Unicode in the pattern where the original was ASCII. Case-insensitive JavaScript
  without `u` also skips folds such as the Kelvin sign to `k`. Record non-ASCII inputs
  (Turkish dotless i, Kelvin sign, non-ASCII digits). Lookaround and backreferences
  need `fancy-regex`.
- **Integers.** A Python or Ruby int that passes through comes back an int, not a
  float. Unbounded integers need `i128` or `num-bigint`; checked arithmetic only
  reports the overflow. JavaScript numbers are f64, exact only up to 2^53. Python's
  `//` and `%` floor while Rust's truncate, and `rem_euclid` still differs from Python
  when the divisor is negative.
- **Floats.** Expect last-bit differences once code is ported: evaluation order, fused
  multiply-add and each platform's math library all move them. Agree a tolerance with
  the user rather than chasing identical bits.
- **Map order.** Use `indexmap` wherever insertion order reaches output.
  `serde_json::Map` sorts its keys unless the `preserve_order` feature is on.
- **Errors.** Where the original throws or returns an error, return `Err` that maps
  back to the same error type; `unwrap` or `panic!` there replaces a catchable error
  with a crash.
- **No silent defaults or derived equality.** Avoid `unwrap_or_default()`, default trait
  bodies, or `#[derive(PartialEq)]` that fabricate plausible values where the original
  converts, coerces, or fails. Port conversions, truthiness, equality, ordering, and
  iteration explicitly to match the source semantics.

## Evidence to report

Use configured cargo check/test, formatting and Clippy within authorized scope. Compilation proves neither unsafe-code soundness nor transactional cancellation safety. Test in release mode when overflow behavior matters.

## Primary references

Reviewed 24 October 2026: [Rust ownership](https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html), [Cargo rust-version](https://doc.rust-lang.org/cargo/reference/rust-version.html), [Rust unsafe](https://doc.rust-lang.org/book/ch20-01-unsafe-rust.html).

Focused semantics reviewed 30 October 2026: [Vec set_len safety](https://doc.rust-lang.org/std/vec/struct.Vec.html#method.set_len), [Arc thread safety](https://doc.rust-lang.org/std/sync/struct.Arc.html#thread-safety).

Reviewed 1 November 2026: [overflow and `as` casts](https://doc.rust-lang.org/reference/expressions/operator-expr.html), [Rust 2024 `if let` scope](https://doc.rust-lang.org/edition-guide/rust-2024/temporary-if-let-scope.html).
