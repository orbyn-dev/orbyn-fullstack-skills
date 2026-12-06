#!/usr/bin/env node
/**
 * Safety wrapper around the pinned upstream extract-taste measurement script.
 *
 * Reads:
 * - `../references/upstream/extract-taste/snapshot.json` (pinned SHA-256 manifest)
 * - `../references/upstream/extract-taste/measure.mjs` (verified against snapshot.json)
 * - `<index.html>` on `check` (inspects `<template id>` attributes)
 *
 * Checks before spawning `measure.mjs`:
 * - SHA-256 integrity of `measure.mjs` matches `snapshot.json`
 * - Subcommand is in the allowlist: `site`, `image`, `grid`, `crop`, `pick`, `check`, `shot`
 * - `site` and URL-targeted `shot` enforce `http:`/`https:` and block loopback, private,
 *   link-local, unspecified, and cloud metadata addresses unless `--allow-local` is passed
 * - `check` verifies `<index.html>` is a regular file, rejects unsafe `<template id>` values
 *   to prevent screenshot path traversal, and creates a unique temp dir when `<dir>` is omitted
 * - `crop` validates `x,y,w,h` (`w > 0`, `h > 0`) and optional `--zoom` (`0 < zoom <= 32`)
 *
 * Spawns:
 * - `process.execPath` (`node`) executing `measure.mjs` with `shell: false`, `stdio: 'inherit'`,
 *   and POSIX detached process-group signal forwarding (`SIGINT`/`SIGTERM`).
 *
 * Returns / exits:
 * - Exits `0` on `--help`/`-h` (or no arguments)
 * - Exits `2` on wrapper validation or integrity failure
 * - Propagates the upstream child's exit code or signal otherwise
 *
 * Platform caveat:
 * - Upstream `measure.mjs` connects to Chromium via `--remote-debugging-pipe` (stdio fds 3/4),
 *   which relies on POSIX fd inheritance and may fail on Windows; process-group signal cleanup
 *   (`detached: true` + `process.kill(-pid, sig)`) is also POSIX-only.
 */
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdtempSync, readFileSync, statSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const UPSTREAM_DIR = resolve(dirname(fileURLToPath(import.meta.url)), '../references/upstream/extract-taste');
const SNAPSHOT_PATH = join(UPSTREAM_DIR, 'snapshot.json');
const MEASURE_PATH = join(UPSTREAM_DIR, 'measure.mjs');
const ALLOWED_COMMANDS = new Set(['site', 'image', 'grid', 'crop', 'pick', 'check', 'shot']);
const SAFE_TEMPLATE_ID = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;

function usage() {
  return [
    'Usage: node taste_measure.mjs <subcommand> [args...]',
    '',
    'Subcommands:',
    '  site  <url> <dir> [--allow-local]                 Capture desktop/phone slices, hovers, and digest',
    '  image <file> <dir>                                Extract palette and labelled pixel grid',
    '  grid  <file> <out.png>                            Overlay labelled pixel grid',
    '  crop  <file> x,y,w,h <out.png> [--zoom N]         Crop and enlarge region (0 < N <= 32)',
    '  pick  <file> x,y [x,y ...]                        Sample colour at coordinates',
    '  check <index.html> [<dir>]                        Validate taste canvas and shoot pieces',
    '  shot  <url|file[?query]> <out.png> [opts]         Screenshot URL or file (--w, --h, --full, --allow-local)',
    '',
    'Flags:',
    '  --allow-local   Allow loopback/private/link-local targets for site and shot',
    '  -h, --help      Show this help text and exit 0',
  ].join('\n');
}

function fail(message) {
  process.stderr.write(`orbyn-taste: ${message}\n`);
  process.exit(2);
}

function verifyUpstreamIntegrity() {
  let snapshot;
  try {
    snapshot = JSON.parse(readFileSync(SNAPSHOT_PATH, 'utf8'));
  } catch (err) {
    fail(`cannot read upstream snapshot manifest (${SNAPSHOT_PATH}): ${err.message}`);
  }
  const expectedSha = snapshot?.files?.['measure.mjs']?.sha256;
  if (typeof expectedSha !== 'string' || !/^[0-9a-f]{64}$/i.test(expectedSha)) {
    fail(`invalid or missing measure.mjs sha256 in ${SNAPSHOT_PATH}`);
  }
  let measureBytes;
  try {
    measureBytes = readFileSync(MEASURE_PATH);
  } catch (err) {
    fail(`cannot read upstream measure.mjs (${MEASURE_PATH}): ${err.message}`);
  }
  const actualSha = createHash('sha256').update(measureBytes).digest('hex');
  if (actualSha.toLowerCase() !== expectedSha.toLowerCase()) {
    fail(`SHA-256 mismatch for measure.mjs: expected ${expectedSha}, got ${actualSha}`);
  }
}

function parseIpv4(host) {
  const match = /^(\d+)\.(\d+)\.(\d+)\.(\d+)$/.exec(host);
  if (!match) return null;
  const octets = match.slice(1).map((part) => Number(part));
  if (octets.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return null;
  return octets;
}

function isRestrictedIpv4([a, b]) {
  if (a === 0) return true; // 0.0.0.0/8 unspecified
  if (a === 10) return true; // 10.0.0.0/8 private
  if (a === 100 && b >= 64 && b <= 127) return true; // 100.64.0.0/10 CGNAT
  if (a === 127) return true; // 127.0.0.0/8 loopback
  if (a === 169 && b === 254) return true; // 169.254.0.0/16 link-local / metadata
  if (a === 172 && b >= 16 && b <= 31) return true; // 172.16.0.0/12 private
  if (a === 192 && b === 168) return true; // 192.168.0.0/16 private
  return false;
}

function parseIpv6(host) {
  const clean = host.split('%')[0];
  const parts = clean.split('::');
  if (parts.length > 2) return null;
  const parseSide = (side) => {
    if (!side) return [];
    const tokens = side.split(':');
    const out = [];
    for (let i = 0; i < tokens.length; i++) {
      const tok = tokens[i];
      if (tok.includes('.')) {
        if (i !== tokens.length - 1) return null;
        const v4 = parseIpv4(tok);
        if (!v4) return null;
        out.push((v4[0] << 8) | v4[1], (v4[2] << 8) | v4[3]);
      } else {
        if (!/^[0-9a-f]{1,4}$/i.test(tok)) return null;
        out.push(Number.parseInt(tok, 16));
      }
    }
    return out;
  };
  const left = parseSide(parts[0]);
  if (!left) return null;
  if (parts.length === 1) {
    return left.length === 8 ? left : null;
  }
  const right = parseSide(parts[1]);
  if (!right) return null;
  const missing = 8 - (left.length + right.length);
  if (missing < 1) return null;
  return [...left, ...new Array(missing).fill(0), ...right];
}

function isRestrictedIpv6(groups) {
  const allZeroPrefix = groups.slice(0, 7).every((g) => g === 0);
  if (allZeroPrefix && (groups[7] === 0 || groups[7] === 1)) return true; // :: and ::1
  if ((groups[0] & 0xffc0) === 0xfe80) return true; // fe80::/10 link-local
  if ((groups[0] & 0xfe00) === 0xfc00) return true; // fc00::/7 unique local (fc*, fd*)
  if (groups.slice(0, 5).every((g) => g === 0) && groups[5] === 0xffff) {
    const mappedV4 = [
      (groups[6] >> 8) & 0xff,
      groups[6] & 0xff,
      (groups[7] >> 8) & 0xff,
      groups[7] & 0xff,
    ];
    return isRestrictedIpv4(mappedV4);
  }
  return false;
}

function validateRemoteUrl(rawUrl, allowLocal) {
  let parsed;
  try {
    parsed = new URL(rawUrl);
  } catch {
    fail(`invalid URL: ${rawUrl}`);
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    fail(`unsupported URL protocol "${parsed.protocol}" (only http: and https: are allowed)`);
  }
  let host = parsed.hostname.toLowerCase();
  if (host.startsWith('[') && host.endsWith(']')) {
    host = host.slice(1, -1);
  }
  host = host.replace(/\.+$/, '');
  if (!host) {
    fail(`URL is missing a hostname: ${rawUrl}`);
  }
  if (allowLocal) return;

  if (
    host === 'localhost' ||
    host.endsWith('.localhost') ||
    host === 'metadata' ||
    host === 'metadata.google.internal'
  ) {
    fail(`blocked local/metadata host "${host}" (pass --allow-local to permit local targets)`);
  }

  const ipv4 = parseIpv4(host);
  if (ipv4) {
    if (isRestrictedIpv4(ipv4)) {
      fail(`blocked non-public IPv4 address "${host}" (pass --allow-local to permit local targets)`);
    }
    return;
  }

  if (host.includes(':')) {
    const ipv6 = parseIpv6(host);
    if (!ipv6) {
      fail(`invalid IPv6 host "${host}"`);
    }
    if (isRestrictedIpv6(ipv6)) {
      fail(`blocked non-public IPv6 address "${host}" (pass --allow-local to permit local targets)`);
    }
  }
}

function validateTemplateIds(html) {
  const tagRe = /<template(?=[\s/>])/gi;
  let match;
  while ((match = tagRe.exec(html)) !== null) {
    let i = match.index + match[0].length;
    while (i < html.length) {
      while (i < html.length && /\s/.test(html[i])) i++;
      if (i >= html.length || html[i] === '>') break;
      if (html[i] === '/' && html[i + 1] === '>') {
        i += 2;
        break;
      }
      const nameStart = i;
      while (i < html.length && !/[\s=/>]/.test(html[i])) i++;
      const attrName = html.slice(nameStart, i).toLowerCase();
      while (i < html.length && /\s/.test(html[i])) i++;
      let hasValue = false;
      let attrValue = '';
      if (html[i] === '=') {
        hasValue = true;
        i++;
        while (i < html.length && /\s/.test(html[i])) i++;
        const quote = html[i];
        if (quote === '"' || quote === "'") {
          i++;
          const valStart = i;
          while (i < html.length && html[i] !== quote) i++;
          attrValue = html.slice(valStart, i);
          if (html[i] === quote) i++;
        } else {
          const valStart = i;
          while (i < html.length && !/[\s>]/.test(html[i])) i++;
          attrValue = html.slice(valStart, i);
        }
      }
      if (attrName === 'id') {
        if (!hasValue || attrValue.includes('..') || !SAFE_TEMPLATE_ID.test(attrValue)) {
          fail(
            `unsafe <template id> "${attrValue}": must match /^[A-Za-z0-9][A-Za-z0-9._-]*$/ and not contain ".."`,
          );
        }
      }
    }
  }
}

function parseFiniteNumber(raw, label) {
  if (typeof raw !== 'string' || raw.trim() === '') {
    fail(`missing or empty numeric value for ${label}`);
  }
  const value = Number(raw);
  if (!Number.isFinite(value)) {
    fail(`invalid number "${raw}" for ${label}`);
  }
  return value;
}

function validateAndBuildArgs(rawArgs) {
  let allowLocal = false;
  const cleaned = [];
  for (const arg of rawArgs) {
    if (arg === '--allow-local') {
      allowLocal = true;
    } else {
      cleaned.push(arg);
    }
  }

  const [cmd, ...rest] = cleaned;
  if (!cmd || !ALLOWED_COMMANDS.has(cmd)) {
    fail(`unknown or missing subcommand "${cmd ?? ''}". Run with --help for usage.`);
  }
  if (allowLocal && cmd !== 'site' && cmd !== 'shot') {
    fail(`--allow-local is only supported for "site" and "shot", not "${cmd}"`);
  }

  if (cmd === 'site') {
    if (rest.length !== 2 || !rest[0] || !rest[1] || rest[1].startsWith('--')) {
      fail('usage: site <url> <dir> [--allow-local]');
    }
    validateRemoteUrl(rest[0], allowLocal);
    return ['site', rest[0], rest[1]];
  }

  if (cmd === 'shot') {
    if (rest.length < 2 || !rest[0] || !rest[1] || rest[1].startsWith('--')) {
      fail('usage: shot <url|file[?query]> <out.png> [--w N] [--h N] [--full] [--allow-local]');
    }
    const target = rest[0];
    if (target.includes('://') || /^(data|javascript|file|chrome|about|blob|view-source):/i.test(target)) {
      validateRemoteUrl(target, allowLocal);
    } else {
      const [filePart] = target.split('?');
      const resolvedFile = resolve(filePart);
      if (!existsSync(resolvedFile) || !statSync(resolvedFile).isFile()) {
        fail(`shot target file not found: ${filePart}`);
      }
    }
    const extra = rest.slice(2);
    for (let i = 0; i < extra.length; i++) {
      if (extra[i] === '--w' || extra[i] === '--h') {
        const val = parseFiniteNumber(extra[i + 1], extra[i]);
        if (val <= 0) fail(`${extra[i]} must be > 0`);
        i++;
      } else if (extra[i] !== '--full') {
        fail(`unsupported option for shot: ${extra[i]}`);
      }
    }
    return ['shot', ...rest];
  }

  if (cmd === 'check') {
    if (rest.length < 1 || rest.length > 2 || !rest[0] || rest[0].startsWith('--')) {
      fail('usage: check <index.html> [<dir>]');
    }
    if (rest[1] !== undefined && (!rest[1] || rest[1].startsWith('--'))) {
      fail('usage: check <index.html> [<dir>]');
    }
    const indexPath = resolve(rest[0]);
    if (!existsSync(indexPath) || !statSync(indexPath).isFile()) {
      fail(`check target is not an existing regular file: ${rest[0]}`);
    }
    const html = readFileSync(indexPath, 'utf8');
    validateTemplateIds(html);
    if (rest[1] !== undefined) {
      return ['check', rest[0], rest[1]];
    }
    const outDir = mkdtempSync(join(tmpdir(), 'orbyn-taste-check-'));
    process.stderr.write(`orbyn-taste: check output dir: ${outDir}\n`);
    return ['check', rest[0], outDir];
  }

  if (cmd === 'crop') {
    if (rest.length < 3 || !rest[0] || !rest[1] || !rest[2] || rest[2].startsWith('--')) {
      fail('usage: crop <file> x,y,w,h <out.png> [--zoom N]');
    }
    const boxParts = rest[1].split(',');
    if (boxParts.length !== 4) {
      fail(`crop box must be x,y,w,h (got "${rest[1]}")`);
    }
    const [, , w, h] = boxParts.map((part, idx) => parseFiniteNumber(part, `box[${idx}]`));
    if (w <= 0 || h <= 0) {
      fail(`crop width and height must be > 0 (got w=${w}, h=${h})`);
    }
    const extra = rest.slice(3);
    for (let i = 0; i < extra.length; i++) {
      if (extra[i] === '--zoom') {
        const zoom = parseFiniteNumber(extra[i + 1], '--zoom');
        if (zoom <= 0 || zoom > 32) {
          fail(`--zoom must be > 0 and <= 32 (got ${zoom})`);
        }
        i++;
      } else {
        fail(`unsupported option for crop: ${extra[i]}`);
      }
    }
    return ['crop', ...rest];
  }

  if (cmd === 'image') {
    if (rest.length !== 2 || !rest[0] || !rest[1]) {
      fail('usage: image <file> <dir>');
    }
    return ['image', ...rest];
  }

  if (cmd === 'grid') {
    if (rest.length !== 2 || !rest[0] || !rest[1]) {
      fail('usage: grid <file> <out.png>');
    }
    return ['grid', ...rest];
  }

  if (cmd === 'pick') {
    if (rest.length < 2 || !rest[0]) {
      fail('usage: pick <file> x,y [x,y ...]');
    }
    for (const point of rest.slice(1)) {
      const parts = point.split(',');
      if (parts.length !== 2) {
        fail(`pick coordinate must be x,y (got "${point}")`);
      }
      parseFiniteNumber(parts[0], 'x');
      parseFiniteNumber(parts[1], 'y');
    }
    return ['pick', ...rest];
  }

  fail(`unhandled subcommand: ${cmd}`);
}

function main() {
  const args = process.argv.slice(2);
  if (args.length === 0 || args.includes('--help') || args.includes('-h')) {
    process.stdout.write(`${usage()}\n`);
    process.exit(0);
  }

  verifyUpstreamIntegrity();
  const forwardedArgs = validateAndBuildArgs(args);

  const child = spawn(process.execPath, [MEASURE_PATH, ...forwardedArgs], {
    stdio: 'inherit',
    shell: false,
    detached: process.platform !== 'win32',
  });

  let forwardedSignal = null;
  const forwardSignal = (sig) => {
    forwardedSignal = sig;
    if (child.pid !== undefined) {
      try {
        if (process.platform !== 'win32') {
          process.kill(-child.pid, sig);
        } else {
          child.kill(sig);
        }
      } catch {
        // Child process group may have already exited.
      }
    }
  };

  const onSigInt = () => forwardSignal('SIGINT');
  const onSigTerm = () => forwardSignal('SIGTERM');
  process.on('SIGINT', onSigInt);
  process.on('SIGTERM', onSigTerm);

  child.on('error', (err) => {
    process.off('SIGINT', onSigInt);
    process.off('SIGTERM', onSigTerm);
    fail(`failed to launch measure.mjs: ${err.message}`);
  });

  child.on('exit', (code, signal) => {
    process.off('SIGINT', onSigInt);
    process.off('SIGTERM', onSigTerm);
    const sig = signal ?? (code === null ? forwardedSignal : null);
    if (sig) {
      process.kill(process.pid, sig);
      return;
    }
    process.exit(code ?? 1);
  });
}

main();
