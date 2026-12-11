# Firmware and hardware

Use during an explicitly requested local source audit of embedded, IoT, or hardware-control targets ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Debug interfaces and lock fuses

- **Where it lives:** MCU startup/linker configs, board-support initialization (`JTAG`/`SWD` pin muxing), UART/CLI debug shells, manufacturing test handlers, and flash readout-protection (RDP) or OTP/eFuse provisioning scripts.
- **Proof:** at `path:line`, production build flags or boot initialization leave JTAG/SWD pins enabled or a root UART/CLI console reachable without authentication, or a maintenance command/boot-mode strap can downgrade flash readout protection and lock-fuse state after provisioning.
- **False-positive traps:**
  - Debug ports and engineering commands are excluded by compile-time release defines, and hardware RDP/secure-boot eFuses are irreversibly blown in the production image config.
  - Field diagnostics require per-device cryptographic challenge-response authentication bound to a locked lifecycle state.
  - The UART interface emits strictly non-sensitive boot status bytes and accepts zero interactive input.
- **Fix:** strip unauthenticated debug shells from release builds, gate manufacturing hooks on irreversible lifecycle fuses, and require device-bound challenge-response auth before enabling any diagnostic access.

## Fault-injection and glitch resistance

- **Where it lives:** secure-boot image verifiers, PIN/password lockout counters, fuse-read checks, and security-state branch guards in C/C++/Rust firmware.
- **Proof:** at `path:line`, a critical security decision relies on a single `if (verified == 1)` or zero/one boolean branch, increments a lockout counter or decrements a retry counter only after verification fails (leaving it intact if interrupted), or uses variable-time secret comparisons (`memcmp`) vulnerable to timing or voltage/clock glitching.
- **False-positive traps:**
  - Security verdicts use high-Hamming-distance multi-bit constants, initialize to failure, and re-verify the result redundantly across separate instructions or execution stages.
  - Lockout counters increment or burn monotonically in non-volatile storage *before* checking the candidate PIN/secret.
  - Constant-time comparison primitives eliminate timing leaks on secret comparisons, and hardware glitch/fault detectors back up redundant software checks on critical branches.
- **Fix:** default security state to fail-closed, persist retry counters before evaluating secrets, use redundant non-trivial state encodings on critical branches, and compare secrets in constant time.

## Hardware safety interlocks and physical-actuation bounds

- **Where it lives:** motor/valve/heater actuator drivers, safety-interlock polling loops, watchdog initialization, and physical-limit clamp checks in control firmware.
- **Proof:** at `path:line`, an actuator command path omits range/rate bounds on sensor or remote inputs, trusts a software-writable flag instead of a hardware interlock pin, or lacks a watchdog/heartbeat timeout so a stalled or crashed task leaves physical outputs energized.
- **False-positive traps:**
  - Hardware-enforced limit switches, current-limiting circuitry, or independent safety relays cut power regardless of MCU output state.
  - The control loop clamps setpoints to calibrated physical bounds and feeds a hardware watchdog that drives outputs to a defined safe state on timeout.
  - Stale or disconnected sensor readings immediately trip the fail-safe interlock rather than holding the last setpoint.
- **Fix:** enforce physical range and rate bounds at the actuator boundary, source interlocks from non-software-writable hardware signals, and tie a hardware watchdog to fail-safe output defaults.

## OTA firmware update verification order

- **Where it lives:** OTA downloaders, bootloader image parsers, A/B slot swap logic, rollback-counter checks, and flash-writer state machines.
- **Proof:** at `path:line`, firmware overwrites the active slot, extracts, or boots an image before verifying a cryptographic signature over the full header and payload, accepts an unauthenticated or plaintext transport without end-to-end payload signing, omits an anti-rollback monotonic version floor check, or commits an unverified slot non-atomically.
- **False-positive traps:**
  - The bootloader validates the signature and monotonic security-version floor in RAM or staging flash before marking the slot bootable or incrementing the eFuse counter.
  - A/B partition swaps remain atomic with automatic fallback to the prior verified slot if self-test or health confirmation fails.
  - Transport TLS supplements (rather than replaces) detached manifest and image signatures pinned to hardware root keys.
- **Fix:** verify detached cryptographic signatures and anti-rollback version floors over exact staged bytes before execution, and perform atomic A/B slot commits after self-check.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
