# Native memory and binary boundary checks

Use for C/C++, Rust `unsafe`, FFI/ABI seams, dynamic loaders, WebAssembly/WASI embedders, and OS kernel or privileged driver interfaces. Do not infer memory safety, ABI layout, sandbox containment, or sanitizer coverage from language or runtime labels alone. Missing build flags, target architectures, or local sanitizers stay recorded as gaps; never invent execution or sanitizer results.

## Trace

1. **Untrusted bytes to allocation and indexing.** Trace input-derived lengths, offsets, counts, and terminators through integer arithmetic, widening/narrowing casts, and byte-vs-element conversions to every buffer access or output copy. Passing unit tests prove nothing about worst-case boundary inputs.
2. **Ownership, lifetime, and concurrent state.** Follow every allocation, raw pointer, borrowed view, and reference count across error, cancellation, callback, and teardown paths. Shared caches, parser streams, and lock acquisition orders must stay invariant under concurrent interleaving.
3. **FFI and ABI seams.** Map both sides of every foreign call: allocation/free owner, buffer lifetime, pointer/length units, struct layout/alignment/padding, variadic promotion, panic/exception unwinding, and thread affinity. One-sided wrapper reading leaves foreign behavior unknown.
4. **Dynamic loading and runtime verification.** Trace shared library, plugin, and binary loading from path resolution and signature verification through memory mapping, relocation, JIT compilation, and unload teardown. Checked identity must bind the exact mapped bytes, and search paths must exclude lower-trust writers.
5. **WebAssembly and WASI hosts.** Trace host-function imports, preopened filesystem/network capabilities, guest linear-memory pointer/length pairs, handle/table scoping, and fuel or memory/table limits. A sandbox label is not proof of host-function bounds or capability isolation.
6. **Kernel and privileged interfaces.** Trace `ioctl`/syscall/netlink inputs from single user-copy through compat normalization, reserved-field checks, namespace-scoped capability checks, device/debugfs creation modes, DMA/IOMMU windows, and seccomp/virtio broker filters.

## Scenario families

- Crafted input causing out-of-bounds read/write, integer wrap/truncation, uninitialized disclosure, or lifetime/type corruption across native or FFI boundaries.
- Lower-trust library/plugin substitution, check-then-load TOCTOU, or post-unload dangling callbacks in dynamic loaders or JITs.
- Guest WASM module or unprivileged user-space caller escaping host-memory bounds, WASI preopens, `copy_from_user`, or capability checks.

## Checks to propose (all `not_run`)

- Boundary-value, malformed-binary, and FFI round-trip harness under local sanitizers (ASan/UBSan/MSan/TSan where supported), keeping non-instrumented assembly, JIT, or opaque foreign code explicitly flagged as unverified.
- Concurrency stress and teardown tests over shared refcounts, lock hierarchies, and module unload/reload paths.
- Host-boundary checks for WASM linear-memory overflow/aliasing, WASI preopen confinement, and privileged `ioctl`/syscall single-fetch and capability enforcement.
