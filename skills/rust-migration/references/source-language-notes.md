# Source-language porting notes

Read the section for the source language before slicing. Each line is a place where
recorded cases differ from a plain Rust translation. The general traps (UTF-16
offsets, regex classes, integer and float handling, map order, errors versus panics)
are in the [Rust porting guide](../../language-best-practices/references/rust.md#porting-into-rust);
C, C++, Java, Kotlin, C# and Go are covered by their own language guides. These notes
are adapted from an upstream port guide (MIT;
[licence](rust-anything-LICENSE.txt)) and are leads: confirm each with a recorded case
before relying on it.

## Python

- `round` takes halves to even (`round(2.5)` is 2); Rust's `round` goes away from zero.
- `max(nan, 1)` is `nan` because the first value wins unless a later one compares
  greater. Port the comparison, not `f64::max`.
- `str.isalpha` is letters only; `char::is_alphanumeric` also takes digits. Match the
  original's rule by Unicode category.
- Set order comes from hashing. Keep the order the recorded original emits; sorting
  is a separate decision the person approves. Tuples, sets, bytes and dicts
  with non-string keys need an explicit mapping where they cross a boundary.
- Code already compiled by numba, Cython or jax gains little from a port.
- Python `int` has arbitrary precision. When recording parity inputs for an `int`-typed
  parameter, include values outside signed 64-bit bounds so `OverflowError` rejections
  and wide integer returns surface during diffing instead of in production. Use
  arbitrary-precision or tagged numeric types (`num-bigint` or a unified numeric wrapper)
  unless the user explicitly approves narrowing that function to `i64` and records that
  boundary exception.
- Pin wall-clock lookups (`time.time`, `datetime.now`, `date.today`), module-level
  `random` draws, and `uuid.uuid4()` streams—including aliased imports, threaded calls,
  and UUIDs generated at module import time—to deterministic replay stubs during recording
  and verification, while wiring a real generator (such as the `uuid` crate) for
  production builds. Pass unpinned sources such as `time.monotonic()` explicitly as
  arguments. When regenerating stale pinning stubs or re-recording after an upstream
  change, replay every previously recorded flag, manual input, and fuzzer-kept case so
  earlier regressions remain in the corpus.

## TypeScript and JavaScript

- `number` is `f64`, but bitwise operators truncate to 32 bits (`>>>` to unsigned).
  Convert explicitly.
- Printing: `${n}` gives `1e+21`, `1e-7` and `0` for `-0`. Write the rules out; Rust's
  `{}` differs.
- `Math.round(-2.5)` is -2 and `(2.5).toFixed(0)` is `"3"`; Rust's `round` and `{:.0}`
  disagree on opposite halves.
- `parseInt("12px")` is 12 (it reads a prefix). `sort` with no comparator compares as
  strings, so `[10, 9, 1]` becomes `[1, 10, 9]`.
- Array-index keys (`"2"`, `"10"`) come first in ascending order, then other string
  keys (`"01"` included) in insertion order. `delete` on an ordered map needs `shift_remove`, not `remove`.
- A JS string can hold a lone surrogate; a Rust `String` cannot. Report it as a known
  difference instead of altering the value.
- `Intl`, `localeCompare` and `Date.parse` depend on the engine's locale data and
  accepted formats. Port only the formats the data uses and record CJK, Thai and
  accented inputs.
- TS that Node cannot run directly (path aliases, extensionless imports) is recorded
  from its built output.

## Swift

- A trap stops the program: `Int` overflow, force-unwrapping `nil`, an index out of
  range, a `Double` out of range converted to `Int`, division by zero. Record each as
  a trap and make the port fail the same way, with overflow checks on in release.
  `&+`, `&-` and `&*` wrap; plain `+` does not.
- `Float` computes in single precision. Compute in `f32` and widen only at the edge.
  `1 << 70` is 0 in Swift and a panic in Rust.
- `String.count`, indices and `prefix` work on grapheme clusters, and `==` compares
  canonical equivalence. Use grapheme segmentation and normalized forms.
- `lowercased()` has no final-sigma rule; Rust's `to_lowercase` does.
- Printing a `Double` gives shortest round-trip digits, `.0` on whole numbers and an
  exponent from 1e16 and below 1e-4.
- `Dictionary` iteration order changes per run; a result that returns it cannot be
  compared exactly.

## PHP

- An `int` that overflows becomes a float. `/` returns an int when the division is
  exact (`6 / 2`) and a float otherwise (`7 / 2`); `intdiv` is integer division.
- Strings are bytes: `strlen("é")` is 2 and `strtoupper` changes ASCII only. The `mb_*`
  functions count code points.
- An array is an ordered map; a list with keys 0 to n-1 and any other array differ when
  encoded, and numeric string keys become ints.
- Floats print 14 significant digits with an exponent below 1e-4 and from 1e14.
- `==` is loose: `"1e3" == "1000"` is true. Write each comparison out.
- A result that is not valid UTF-8 may drop out of a JSON recording, so confirm the
  recorded cases contain the inputs you wrote.

## Ruby

- An index out of range returns `nil`, and the next call on it raises `NoMethodError`.
  Port that raise, not a panic.
- Integer `/` and `%` floor (`-7 / 2` is -4). `Float#to_s` switches to exponent form
  from 1e15. `Array#sum` uses compensated summation, so float sums differ from a plain
  loop.
- `downcase` has no final-sigma rule.
- Reopened core classes, `method_missing`, `define_method` and `class_eval` have no Rust
  form. Keep them in Ruby and port the stable parts.

## PowerShell

- Every unassigned value is output, and arrays unroll on the way out: none is `$null`,
  one is that item, several are an array. Port the value the caller sees.
- Comparison, matching and hashtable keys ignore case unless written `-ceq`, `-cmatch`
  and so on. .NET folds per character, so Rust's `to_lowercase` fails some inputs
  (`İ`, `ı`).
- The right operand converts to the left one's type (`'10' -eq 10` is true), integer
  `/` gives a double, and `[int]` casts round halves to even. Write each conversion out.
- Matching can depend on the machine's globalization settings. Record on the machine
  the code runs on.
- `ConvertFrom-Json` date handling depends on the runtime. PowerShell 7 turns ISO 8601
  timestamps (date, `T`, time) into dates by default; date-only strings such as
  `"2024-01-01"` stay strings, and 7.5 `-DateKind String` keeps timestamps as strings
  too. Windows PowerShell 5.x keeps them all as strings. Record the source's
  PowerShell version and command settings, and replay real inputs through it, before
  choosing the Rust representation.
- Pass the clock and random seed in as parameters.
