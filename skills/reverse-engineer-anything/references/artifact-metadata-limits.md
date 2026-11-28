# What artifact metadata establishes

Read this when a question rests on a header, table or declaration inside a shipped
file. Use any installed reader (a format library, `readelf`, `otool`, `objdump`, a
package tool, or a REA operation when connected). Each row says what the observation
supports and what it leaves unknown. Record the artifact digest and the byte range
or member the fact came from.

Three rules apply to every row:

- A missing table, section or header is absence from this file only. The same fact
  may sit in another container, a separate debug file or an overlay.
- Presence of a signature, certificate, checksum or declared dependency is not a
  validity, trust or runtime verdict.
- Where a reader cannot decode a container (an unsupported compression, for
  example), decompress it with an external tool into a separate owned file, record
  that step, then inspect the result.

| Artifact class | Supports | Does not establish |
| --- | --- | --- |
| PE certificate table | Table location, certificate types, signer and X.509 identity fields | Signature validity, chain, timestamp or what the digest covers; a missing table does not mean unsigned (catalog signatures exist) |
| PE import and delay-load tables | Imported DLL, function and ordinal names, delay-load descriptors | That no other API is reached by another table or the overlay; loaded IAT contents or forwarded exports |
| PE TLS callbacks and load config | Declared callbacks that can run before the entry point; security-cookie, SafeSEH, CFG declarations | That a callback ran or the image loaded (needs runtime evidence); that a declared mitigation is enforced; guard flags are inferred |
| PE x64 unwind records | Function starts and ends without a PDB; chained entries are fragments of their primary | Leaf functions (they have no entry), so a missing entry is not absence |
| PE overlay | Where the image ends on disk and what sits after it, with offsets and sizes | Which packer or format it is, unless a recognizer names one; signature validity |
| Mach-O function starts, data in code | Linker-recorded function starts and jump-table or literal data inside code | Disassembly; a stripped image can still carry these tables |
| ELF notes | Owner and producer declarations (package, `dlopen`) | That the image never carried notes elsewhere; the declarations are not verified |
| ELF dynamic dependencies | Needed libraries in order, SONAME, rpath and runpath, symbol versions | Resolved paths (`$ORIGIN`, `$LIB` stay unexpanded) or that the loader finds them |
| ELF and Mach-O initializers | Declared functions that can run before `main` or at exit, with how each slot was resolved | That any ran (needs runtime evidence); an unresolved slot is unknown, not empty; an import-backed one names an external symbol |
| ELF unwind ranges | Function starts and lengths that survive `strip`, which have an LSDA | That an image without `.eh_frame` has no functions; CFA programs are counted, not evaluated |
| DWARF compile units | Source file, compilation directory, producer, language | Types, line tables or locations; a missing `.debug_info` does not rule out a separate debug file |
| ELF debug links | Debug-link name, CRC32, build-id, and whether one chosen file matches | A file you did not choose; the compressed `.gnu_debugdata` payload |
| Binary hardening (PIE, NX, RELRO, stack protector) | Declared and inferred protections per image | That a missing import means the protection was left out (unknown); signature rows report presence only |
| Kernel module, kernel build config | `.modinfo` strings, symbol CRCs, signature trailer range; version banner and `CONFIG_*` options | Signer or digest validity; a config absent from the searched bytes (the kernel may carry it as a module, or not at all) |
| Apple crash report (`.ips`) | Exception, termination, threads, images, registers; image match by UUID and architecture to one chosen binary | Symbol names from a joined address; other report types carry no crash body |
| CPython `.pyc` | Header magic, source hash or timestamp, nested code names, bytecode hash | Decompiled source, or that a matching `.py` exists |
| Debian, NuGet, VSIX, OCI image layout | Control identity, relationships, member inventory, script presence, layer and blob digests | Package signatures; script text is not run; missing blobs and digest mismatches are findings, not repaired |
| Erlang BEAM | Chunks, atoms, exports, imports | Execution behavior; keep every arity of a same-name export |
| Maven POM, Gradle module metadata | Declared coordinates, scopes, exclusions, constraints, unresolved references | Resolved versions: no interpolation or inheritance happened, and a missing version is not a BOM choice |
| Windows shortcut (`.lnk`) | Recorded target, arguments, working directory, icon, volume and share names | That the target resolves or exists; unknown blocks stay raw |
| YARA matches (caller's rules) | Which supplied rules matched, with string offsets, for one file | Why a rule did not match, or intent; cite the file and rule digests, and write or fetch no rules unless asked. A match list cut at a limit is partial |
| APK, ZIP or AAB signing blocks | Schemes present, signer certificate facts, declared rotation lineage, whether a declared digest matches the current bytes | Authenticity: anyone who changes the bytes can recompute a digest, and no signature or lineage is verified; a v1-only file cannot be told from one whose v2 or v3 block was removed |
| ESP app, bootloader and flash images | Header, chip, segments and their load classification, partition table and boot-selection basis | Signature validity (signature blocks are unverified); the running partition (always unknown); that an `erased` slot holds no older image; `encrypted` is a flag, not proof of ciphertext |
| Bun and Deno standalone executables | The embedded module graph or virtual filesystem is the application layer; stored modules can be extracted and read | Layout labels describe record shapes, not a compiler version; bytecode and an npm snapshot are reported by length only, not decoded; an unlistable virtual filesystem leaves coverage unknown; the executable is never run |
| Release exposure review | Fixed checks over a shipped bundle, each with a status and remediation | That the application is secure; unassessed checks stay in the report, and credential-like hits report rule and location only |

A dependency, import or declaration list answers "what does it declare". It does not
answer "what does it do when run": that needs the runtime path in
[investigation modes](investigation-modes.md).
