# Server fetch and files

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Server-side request forgery (SSRF)

- **Where it lives:** any server code that builds an outbound request from caller input: URL previews, webhook registration and delivery, import-from-URL, avatar or feed fetchers, PDF and HTML renderers (headless browsers, wkhtmltopdf) triggering derived subresource fetches, image proxies such as `/_next/image`, outbound HTTP clients attaching credentials/cookies/client certs across redirects and keepalive pools, and RPC arguments that carry a host or URL. XML parsers that load external entities are covered under [XML external entities](injection.md#xml-external-entities).
- **Proof:** trace the caller-controlled URL, host or path fragment to the HTTP client, socket or renderer call, and show what validation sits between them: string-only allowlists failing to classify parsed binary IP addresses (missing IPv4-mapped/translated IPv6, zone IDs, or non-decimal IPv4 forms), DNS checks separate from the connected IP, derived subresource fetches inside headless renderers bypassing top-level URL checks, or redirects/pooled connections retaining `Authorization`, cookies, or client certificates across scheme/host/port changes. Name the internal target or leaked credential.
- **False-positive traps:**
  - The URL is only parsed, logged or echoed in an error, and no network call follows on that path.
  - The fetch runs in the browser (`fetch` in client code), so it never leaves the server's network.
  - The client is pinned to a fixed host and strips credentials on cross-origin redirects and distinct pooled connections.
  - Egress is denied (including renderer subresources) by request interception, an egress proxy allowlist, or a network policy you cite.
- **Fix:** in one outbound-fetch helper, classify parsed binary addresses (covering IPv4-mapped/translated IPv6, zone IDs, and non-decimal forms), reject private/loopback/link-local/metadata ranges, pin the socket connection to the checked IP, intercept or isolate renderer subresources, and strip credentials on redirects or host/scheme/port changes.

## File upload

- **Where it lives:** multipart handlers (multer, `IFormFile`, Django `FileField`, Active Storage), presigned-upload issuers, image and document processors (ImageMagick, libvips, office converters), archive extraction, and whatever serves stored files back.
- **Proof:** show the stored file reaching a consumer that treats it as more than bytes: an interpreter mapped to the upload directory, a parser with a known dangerous mode, an inline render on the app origin, or a path built from the original filename. Cite the type, size, name and storage decisions at `path:line`.
- **False-positive traps:**
  - Files land in object storage or a static host with no interpreter.
  - Downloads are served with `Content-Disposition: attachment` and `nosniff`, or from a separate sandbox domain.
  - The framework replaces the filename with a generated key before writing; the original name lives only in metadata.
  - A polyglot or oversized file is stored but no component ever parses it.
- **Fix:** at the upload service, use generated names, check content against an allowlist, set size limits before buffering, keep storage outside any executable root, and serve from an isolated origin with a fixed content type.

## Path traversal and local file inclusion

- **Where it lives:** download and export endpoints, template or language selectors (`include`, `render(name)`), static-file handlers, log viewers, archive extraction (zip slip), and `path.join`, `Path.Combine` or `os.path.join` fed by request data.
- **Proof:** show a request value reaching a filesystem read, write or include without being resolved and compared to a base directory. Check rooted/platform forms separately: `Path.Combine` and `os.path.join` drop the base on rooted input, stripping `~/` can leave a rooted suffix (`~//etc/...`, `~/C:\...`), and Win32 drive-relative, UNC share (`\\host\share`), device (`CON`, `NUL`, `\\.\`), extended-length (`\\?\`), or alternate-data-stream names bypass naive checks. On writes or extractions where the target does not yet exist, show leaf-only checks missing a symlinked parent directory. For inclusion, show the included file is executed, not just read.
- **False-positive traps:**
  - A filter that blocks `../` text with a fixed error proves nothing in either direction; read what happens after it.
  - The value is checked against a fixed map of allowed names before use.
  - The path is canonicalized and prefix-checked against the base after resolution, including every existing parent directory and symlink.
  - A sandboxed or chrooted reader confines the access you claim.
- **Fix:** take an identifier, not a path; otherwise validate every path component with non-following metadata (`symlink_metadata`/`lstat`) rather than leaf-only checks when targets may not exist, canonicalize the target (or the deepest existing ancestor directory when targets do not yet exist, since `canonicalize`/`realpath` fails with `ENOENT`), and require the resolved path to stay inside the base directory. Use stepwise per-component `openat` with `O_NOFOLLOW` (and `O_DIRECTORY` for intermediate directories) — or Linux `openat2` with `RESOLVE_BENEATH`/`RESOLVE_NO_SYMLINKS` — where writable parents allow TOCTOU races, and check every archive entry the same way before writing it.

## Source and secret leaks

- **Where it lives:** build and deploy output (`.map` files shipped to production, `.git` or `.env` inside the web root), web server configs that serve dotfiles or backups, sensitive file/temp/backup creation (`umask`, `chmod` after `open`, `mkstemp`), framework debug consoles and actuator endpoints, OpenAPI documents describing internal routes, and client bundles that inline environment variables.
- **Proof:** show the configuration or build step that places the file or value on a public path, or a secret/backup/export file created with permissive `umask` or `chmod`-after-write races under a shared or served directory, and what it contains: a live credential, a signing key, internal routes that lack authorization. A secret in a bundle needs the variable's prefix rule or inlining step cited, such as `NEXT_PUBLIC_` or a `define` block.
- **False-positive traps:**
  - Publishable keys (maps, analytics, payment publishable keys) restricted by origin or scope are meant to be public; the finding is a missing restriction, not the key itself.
  - Source maps for open-source code reveal nothing new.
  - Sensitive files are created atomically with `0600` permissions at open time inside a private directory (`0700`) with inherited ACLs cleared.
  - The debug endpoint is bound to localhost or a management port with its own authentication.
  - Scanner hits on example, test or revoked values.
- **Fix:** exclude maps, dotfiles and backups at the build or server config, create sensitive files exclusively with restrictive mode and owner at open time on randomized temp paths before atomic rename, gate debug endpoints by profile and network, and move secrets to server-only configuration. Rotate any key that shipped.

## Source

Adapted from Claude-BugHunter by elementalsouls (https://github.com/elementalsouls/Claude-BugHunter at 9ba66b1b3a7d84c501202a527cdc22b2051c5711; code MIT, content CC BY 4.0), rewritten for read-only source review (licence: [claude-bughunter-LICENSE.txt](claude-bughunter-LICENSE.txt)), with redirect credential stripping, headless subresources, binary IP/DNS pinning, Win32/UNC paths, and atomic file creation permissions reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
