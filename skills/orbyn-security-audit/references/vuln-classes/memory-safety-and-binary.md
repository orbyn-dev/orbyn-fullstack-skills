# Memory safety, FFI/ABI, and binary boundaries

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Bounds, integer arithmetic, and representation

- **Where it lives:** C/C++/Objective-C buffer helpers, Rust `unsafe` pointer or slice math, binary decoders, `memcpy`/`memmove`/`strcpy`/`sprintf` calls, integer casts, and stack/heap structs crossing boundaries.
- **Proof:** at `path:line`, attacker-influenced lengths, offsets, or counts wrap, underflow, truncate (e.g., 64-bit to 32-bit), or flip signedness before sizing an allocation or loop; copy/check code mixes bytes, elements, or pointer dereference depths (`sizeof(ptr)` vs. `sizeof(*ptr)`); indexing exceeds remaining capacity after headers, alignment, or NUL terminators; or uninitialized stack buffers, struct padding, or unused vector capacity are serialized, hashed, or returned to a reader.
- **False-positive traps:**
  - Checked or saturating arithmetic (`checked_add`, `checked_mul`, explicit upper bounds) guards inputs before both allocation and every subsequent access.
  - Validation, allocation, and copy consistently enforce the exact same byte or element unit.
  - Scratch buffers and struct fields (including padding) are fully zeroed or initialized before crossing any trust boundary.
  - Short inputs fail header/frame validation before any embedded length field drives reads.
- **Fix:** validate lengths and overflow-safe arithmetic at entry before allocating or indexing, keep one canonical unit across check and copy, and zero-initialize buffers and padding prior to serialization.

## Lifetime, type safety, and concurrency

- **Where it lives:** manual `free`/`dealloc` and error-cleanup labels, callbacks, timers, iterators, or borrowed slices holding raw pointers, `static_cast`/`reinterpret_cast`/Rust `transmute`, union tags, refcounting wrappers, mutexes, and shared caches or parser state.
- **Proof:** at `path:line`, an owner is released or reallocated while a callback, wait queue, timer, iterator, or raw alias remains reachable (or two error/close paths free the same pointer); a union discriminator, vtable, or handle kind is trusted without matching the accessed representation; non-atomic or unlocked retain/release races with concurrent free; shared bounds/policy state mutates between check and use (TOCTOU); or externally reachable paths take locks in conflicting order or hold locks across blocking I/O and callbacks.
- **False-positive traps:**
  - Every error, cancel, retry, and close path enforces single ownership, clears or moves the handle, and drains observers before releasing backing storage.
  - Type tags and discriminators are verified under the same lock or borrow lifetime as the payload read.
  - Reference counts use atomic operations with proper ordering, and a single global lock hierarchy prevents deadlock.
  - Lock contention stays isolated to one caller's private state without blocking shared progress.
- **Fix:** enforce deterministic single ownership with observer draining on every exit path, validate type tags at access, synchronize refcounts and shared state under one lock order, and drop locks before callbacks or blocking I/O.

## FFI and ABI seams

- **Where it lives:** `extern "C"` declarations, CGo, JNI, N-API, Python `ctypes`/cffi wrappers, `bindgen` or handwritten headers, variadic foreign calls, and callback trampolines.
- **Proof:** at `path:line`, the two sides of an FFI boundary hold conflicting assumptions about buffer ownership (which runtime allocates, pins, mutates, or frees), pointer lifetime across async callbacks, byte vs. element counts, or null/empty inputs; `repr`, struct packing, alignment, bitfields, endianness, or enum widths diverge (or generated bindings drift from the linked library); panics or exceptions unwind across a non-unwinding ABI or thread-affine handles execute on the wrong thread; or variadic arguments lack casts to the callee's expected promoted types.
- **False-positive traps:**
  - Compile-time layout assertions and version checks tie generated bindings to the linked library, and allocations free through the originating runtime's matching API.
  - FFI shims catch panics/exceptions (`catch_unwind`, `noexcept`) and translate them into status codes before returning.
  - Thread-affine handles dispatch strictly onto their owning runtime thread.
  - Opaque foreign binaries unavailable in the workspace cannot be checked on both sides from source alone (mark `needs_validation`).
- **Fix:** specify and check ownership, lifetime, and length units on both sides of each wrapper, pin struct layouts and library versions at build time, cast variadic arguments explicitly, and trap unwinds and thread affinity at the boundary.

## Binary loading and runtime

- **Where it lives:** `dlopen`/`LoadLibrary`/dynamic linker `RPATH`/`RUNPATH` settings, plugin loaders, ELF/PE/Mach-O/bytecode parsers, signature-to-map loaders, JIT compilers/bytecode verifiers, and module unload/reset handlers.
- **Proof:** at `path:line`, a privileged or trusted process resolves libraries, plugins, or helpers through a writable path, current working directory, `LD_LIBRARY_PATH`, or attacker-influenced search order; verification checks one file or metadata slice while mapping another (check-then-load TOCTOU); section, symbol, relocation, or bytecode offsets omit range and overlap checks; JIT code generation or optimization violates validator assumptions; or unloading leaves live callbacks, worker threads, or pointers into unmapped memory.
- **False-positive traps:**
  - Libraries load exclusively from privileged, non-writable canonical paths or sealed bundles without mutable `RPATH`/env overrides.
  - Verification and mapping operate on the exact same pinned file descriptor or immutable memory buffer.
  - An unprivileged user loading plugins into their own unprivileged process crosses no trust boundary.
  - Malformed headers and relocations are safely rejected with zero out-of-bounds access or partial registration.
- **Fix:** resolve libraries from locked-down absolute paths bound by open descriptor from verification through map, bounds-check all binary metadata and overlaps, align JIT optimizer invariants with the validator, and quiesce threads and callbacks before unload.

## WebAssembly and WASI host boundaries

- **Where it lives:** WebAssembly runtime embeddings, import linkers, WASI preopened directory/socket configurations, host-function trampolines, and store resource/fuel limiters.
- **Proof:** at `path:line`, the embedder grants overly broad WASI preopens, environment variables, network sockets, or ambient host imports to untrusted modules; a host function reads or writes guest linear memory using guest pointers/lengths without overflow-safe bounds checks against current memory size or reads shared guest memory concurrently without copying first; instance tables or resource handles are not scoped to the calling instance; or execution lacks fuel/epoch interruption and maximum memory/table bounds.
- **False-positive traps:**
  - Imports come from an explicit minimal allowlist, and WASI preopens confine access to a dedicated scratch directory via descriptor-relative APIs.
  - Host functions range-check guest offsets/lengths with checked arithmetic, copy input bytes into host buffers before parsing, and bind handles to the calling store/instance.
  - Store resource limits and fuel or epoch interrupts bound memory growth, table sizes, and CPU execution.
- **Fix:** allowlist host imports and tightly scope WASI preopens, copy and bounds-check guest memory safely per host call, isolate handles per instance, and enforce fuel, memory, and table limits.

## OS kernel and privileged interfaces

- **Where it lives:** kernel modules, device drivers, `ioctl`/netlink/syscall dispatchers, `copy_from_user`/`copy_to_user` sites, `capable`/`ns_capable` checks, DMA/IOMMU descriptor rings, `mknod`/`debugfs`/`sysfs` setup, and `seccomp`/virtio brokers.
- **Proof:** at `path:line`, kernel code validates a user-space or device-shared field and reads it again afterward (`copy_from_user`/DMA double-fetch); `ioctl`/netlink handlers accept non-zero reserved/trailing bytes, diverge between native and compat entrypoints, or leak/double-drop refcounts on error paths; authorization checks `ns_capable` in the wrong namespace, omits target object ownership, or checks only at `open()`; DMA lengths or IOMMU mappings lack default-deny bounded windows; `mknod`/`debugfs`/`sysfs` creates endpoints with permissive modes; or `seccomp`/virtio brokers omit architecture/ABI checks, mask argument bits, or accept unknown broker methods.
- **False-positive traps:**
  - Handlers copy the entire user/device structure once into kernel memory before checking reserved bytes, flags, sizes, and lengths.
  - Native and compat entrypoints convert into one canonical structure checked by a single validator, with balanced reference counting across every path.
  - Privilege checks evaluate against the target object's owning namespace, device/debug nodes restrict modes tightly, and `seccomp` filters default-deny across architectures with full-width argument checks.
- **Fix:** copy user/device inputs once before validating reserved bytes and bounds, share one canonical validator across native and compat paths, authorize against the target's owning namespace, lock down device modes and IOMMU windows, and default-deny seccomp/virtio surfaces across all ABIs.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
