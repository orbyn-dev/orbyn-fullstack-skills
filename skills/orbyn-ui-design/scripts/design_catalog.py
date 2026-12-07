#!/usr/bin/env python3
"""Offline catalog CLI for built-in MIT DESIGN.md archetypes and optional local reference snapshots.

Reads only local Markdown files; writes nothing and makes no network calls.
Standard library only; Python 3.9+ compatible.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_BUILTIN = SKILL_DIR / 'references' / 'archetypes'
DEFAULT_LOCAL_ROOT = Path(__file__).resolve().parents[3] / 'orbyn-references' / 'voltagent-awesome-design-md'

SLUG_RE = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9._-]*$')
SHA_DIR_RE = re.compile(r'^[0-9a-fA-F]{40}$')
BLOCK_SCALAR_RE = re.compile(r'^([|>])(?:[+-]?\d*|\d*[+-]?)(?:\s+#.*)?$')
ANSI_ESCAPE_RE = re.compile(r'(?:\x1b\[|\x9b)[0-9;?]*[ -/]*[@-~]')
CONTROL_CHAR_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]')
NON_REDIST_PATTERNS = ('getdesign.md', 'design.md pro')


class PathEscapeError(ValueError):
    """Raised when a symlink or path resolves outside its allowed catalog root."""

LICENSE_NOTES = {
    'mit-builtin': 'MIT (original Orbyn unbranded archetype)',
    'local-non-redistributable': (
        'getdesign.md License — LOCAL/INTERNAL AI USE ONLY; DO NOT copy, commit, or redistribute publicly'
    ),
    'local-mit-brand-study': (
        'MIT root (third-party brand analysis — abstract tokens only; never copy brand names, marks, or proprietary fonts)'
    ),
}

SCALAR_KEYS = ('name', 'version', 'description', 'category', 'polarity', 'analyzedBy', 'license')
FRONTMATTER_READ_LIMIT = 32768


def sanitize_text(value: Any, *, single_line: bool = False) -> str:
    """Strip ANSI escapes and terminal control characters from untrusted file text."""
    text = str(value) if value is not None else ''
    text = ANSI_ESCAPE_RE.sub('', text)
    text = CONTROL_CHAR_RE.sub('', text)
    if single_line:
        text = re.sub(r'[\r\n\t]+', ' ', text).strip()
    return text


def is_valid_slug(slug: str) -> bool:
    """Allow only canonical single-segment slugs without traversal or hidden prefixes."""
    if not slug or '\x00' in slug or '..' in slug or '/' in slug or '\\' in slug:
        return False
    return SLUG_RE.fullmatch(slug) is not None


def _strip_yaml_comment(raw: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for index, ch in enumerate(raw):
        if escaped:
            escaped = False
            continue
        if in_double:
            if ch == '\\':
                escaped = True
            elif ch == '"':
                in_double = False
        elif in_single:
            if ch == "'":
                in_single = False
        else:
            if ch == '"':
                in_double = True
            elif ch == "'":
                in_single = True
            elif ch == '#' and (index == 0 or raw[index - 1].isspace()):
                return raw[:index]
    return raw


def _unescape_double_quoted(text: str) -> str:
    escapes = {'n': '\n', 'r': '\r', 't': '\t', '\\': '\\', '"': '"', '/': '/'}
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == '\\' and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
                continue
        out.append(ch)
        i += 1
    return ''.join(out)


def _unquote_scalar(raw: str) -> str:
    text = _strip_yaml_comment(raw).strip()
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return _unescape_double_quoted(text[1:-1])
    if len(text) >= 2 and text[0] == "'" and text[-1] == "'":
        return text[1:-1].replace("''", "'")
    return text


def _parse_inline_list(raw: str) -> list[str]:
    text = _strip_yaml_comment(raw).strip()
    if not text:
        return []
    if text.startswith('[') and text.endswith(']'):
        inner = text[1:-1].strip()
        if not inner:
            return []
        items: list[str] = []
        current: list[str] = []
        in_single = False
        in_double = False
        escaped = False
        for ch in inner:
            if escaped:
                current.append(ch)
                escaped = False
                continue
            if in_double:
                current.append(ch)
                if ch == '\\':
                    escaped = True
                elif ch == '"':
                    in_double = False
            elif in_single:
                current.append(ch)
                if ch == "'":
                    in_single = False
            else:
                if ch == '"':
                    in_double = True
                    current.append(ch)
                elif ch == "'":
                    in_single = True
                    current.append(ch)
                elif ch == ',':
                    val = _unquote_scalar(''.join(current))
                    if val:
                        items.append(val)
                    current = []
                else:
                    current.append(ch)
        tail = _unquote_scalar(''.join(current))
        if tail:
            items.append(tail)
        return items
    if ',' in text and not (text.startswith(('"', "'")) and text.endswith(('"', "'"))):
        return [val for part in text.split(',') if (val := _unquote_scalar(part))]
    single = _unquote_scalar(text)
    return [single] if single else []


def _line_indent(line: str) -> int:
    expanded = line.replace('\t', '  ')
    return len(expanded) - len(expanded.lstrip(' '))


def _collect_block(lines: list[str], start: int, parent_indent: int) -> tuple[list[str], int]:
    collected: list[str] = []
    idx = start
    while idx < len(lines):
        raw_line = lines[idx]
        if not raw_line.strip():
            collected.append('')
            idx += 1
            continue
        if _line_indent(raw_line) <= parent_indent:
            break
        collected.append(raw_line.replace('\t', '  '))
        idx += 1
    while collected and not collected[-1]:
        collected.pop()
    return collected, idx


def _parse_block_scalar(lines: list[str], start: int, parent_indent: int, style: str) -> tuple[str, int]:
    block_lines, next_idx = _collect_block(lines, start, parent_indent)
    base_indent: int | None = None
    for line in block_lines:
        if line.strip():
            base_indent = len(line) - len(line.lstrip(' '))
            break
    if base_indent is None:
        return '', next_idx
    dedented = [line[base_indent:] if len(line) >= base_indent else '' for line in block_lines]
    if style == '|':
        return '\n'.join(dedented).strip(), next_idx
    paragraphs: list[str] = []
    current: list[str] = []
    for line in dedented:
        if not line.strip():
            if current:
                paragraphs.append(' '.join(current))
                current = []
        else:
            current.append(line.strip())
    if current:
        paragraphs.append(' '.join(current))
    return '\n\n'.join(paragraphs).strip(), next_idx


def _parse_colors_block(block_lines: list[str]) -> dict[str, str]:
    colors: dict[str, str] = {}
    stack: list[tuple[int, str]] = []
    for line in block_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        indent = len(line) - len(line.lstrip(' '))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if stripped.startswith('- '):
            stripped = stripped[2:].lstrip()
        key, sep, rest = stripped.partition(':')
        if not sep:
            continue
        key_name = _unquote_scalar(key.strip())
        if not key_name:
            continue
        val_clean = _unquote_scalar(rest)
        full_key = f'{stack[-1][1]}.{key_name}' if stack else key_name
        if not val_clean:
            stack.append((indent, full_key))
        elif val_clean != '{}':
            colors[full_key] = val_clean
    return colors


def _parse_typography_fonts(block_lines: list[str]) -> list[str]:
    fonts: list[str] = []
    seen: set[str] = set()
    for line in block_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if stripped.startswith('- '):
            stripped = stripped[2:].lstrip()
        key, sep, rest = stripped.partition(':')
        if not sep:
            continue
        if _unquote_scalar(key.strip()) != 'fontFamily':
            continue
        raw_val = _strip_yaml_comment(rest).strip()
        if not raw_val:
            continue
        if raw_val.startswith('[') and raw_val.endswith(']'):
            val = ', '.join(_parse_inline_list(raw_val))
        else:
            val = _unquote_scalar(raw_val)
        if not val or val.lower() in ('null', 'none', '~'):
            continue
        if val not in seen:
            seen.add(val)
            fonts.append(val)
    return fonts


def _parse_tags_block(block_lines: list[str]) -> list[str]:
    tags: list[str] = []
    for line in block_lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue
        if stripped.startswith('- '):
            val = _unquote_scalar(stripped[2:])
            if val:
                tags.append(val)
    return tags


def parse_frontmatter(text: str) -> dict[str, Any]:
    """Parse a safe line-oriented YAML subset from leading `---` ... `---` frontmatter."""
    result: dict[str, Any] = {
        'name': '',
        'version': '',
        'description': '',
        'category': '',
        'polarity': '',
        'tags': [],
        'analyzedBy': '',
        'license': '',
        'colors': {},
        'fonts': [],
        'frontmatter_text': '',
    }
    lines = text.splitlines()
    if not lines:
        return result
    first = lines[0].lstrip('\ufeff').rstrip()
    if first != '---':
        return result
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].rstrip() == '---':
            end_idx = idx
            break
    if end_idx is None:
        return result

    fm_lines = lines[1:end_idx]
    result['frontmatter_text'] = '\n'.join(fm_lines)

    top_indent: int | None = None
    idx = 0
    while idx < len(fm_lines):
        raw_line = fm_lines[idx]
        stripped = raw_line.strip()
        if not stripped or stripped.startswith('#'):
            idx += 1
            continue
        indent = _line_indent(raw_line)
        if top_indent is None:
            top_indent = indent
        if indent > top_indent:
            idx += 1
            continue

        key, sep, rest = stripped.partition(':')
        if not sep:
            idx += 1
            continue
        key_name = _unquote_scalar(key.strip())
        rest_stripped = rest.strip()
        block_match = BLOCK_SCALAR_RE.fullmatch(rest_stripped)

        if key_name in SCALAR_KEYS and block_match:
            val, idx = _parse_block_scalar(fm_lines, idx + 1, indent, block_match.group(1))
            result[key_name] = val
            continue

        if block_match:
            _, idx = _collect_block(fm_lines, idx + 1, indent)
            continue

        if key_name == 'colors':
            if _strip_yaml_comment(rest_stripped).strip() in ('', '{}'):
                block_lines, idx = _collect_block(fm_lines, idx + 1, indent)
                if block_lines:
                    result['colors'] = _parse_colors_block(block_lines)
                continue
            idx += 1
            continue

        if key_name == 'typography':
            if _strip_yaml_comment(rest_stripped).strip() in ('', '{}'):
                block_lines, idx = _collect_block(fm_lines, idx + 1, indent)
                if block_lines:
                    result['fonts'] = _parse_typography_fonts(block_lines)
                continue
            idx += 1
            continue

        if key_name == 'tags':
            inline_clean = _strip_yaml_comment(rest_stripped).strip()
            if inline_clean:
                result['tags'] = _parse_inline_list(rest_stripped)
                idx += 1
            else:
                block_lines, idx = _collect_block(fm_lines, idx + 1, indent)
                result['tags'] = _parse_tags_block(block_lines)
            continue

        if key_name in SCALAR_KEYS:
            val_clean = _strip_yaml_comment(rest_stripped).strip()
            if val_clean:
                result[key_name] = _unquote_scalar(rest_stripped)
            idx += 1
            continue

        # Ignore unknown top-level keys (including non-ASCII keys) and skip any child block.
        if not _strip_yaml_comment(rest_stripped).strip():
            _, idx = _collect_block(fm_lines, idx + 1, indent)
        else:
            idx += 1

    return result


def classify_license(source: str, parsed: dict[str, Any], head_text: str) -> tuple[str, bool, bool, str]:
    """Return (license_tier, redistributable, upstream_root_mit, license_note)."""
    if source == 'builtin':
        tier = 'mit-builtin'
        return tier, True, False, LICENSE_NOTES[tier]

    haystack = '\n'.join([
        parsed.get('license', ''),
        parsed.get('analyzedBy', ''),
        parsed.get('frontmatter_text', ''),
        head_text,
    ]).lower()
    if any(pattern in haystack for pattern in NON_REDIST_PATTERNS):
        tier = 'local-non-redistributable'
        return tier, False, False, LICENSE_NOTES[tier]
    tier = 'local-mit-brand-study'
    return tier, False, True, LICENSE_NOTES[tier]


def _sha_sort_key(root: Path, sha_dir: Path) -> tuple[int, str, float, str]:
    retrieved_on = ''
    has_meta = 0
    meta_path = root / f'{sha_dir.name}.json'
    try:
        if meta_path.is_file():
            data = json.loads(meta_path.read_text(encoding='utf-8', errors='replace'))
            if isinstance(data, dict) and isinstance(data.get('retrieved_on'), str) and data['retrieved_on'].strip():
                retrieved_on = data['retrieved_on'].strip()
                has_meta = 1
    except (OSError, ValueError):
        pass
    try:
        mtime = sha_dir.stat().st_mtime
    except OSError:
        mtime = 0.0
    return (has_meta, retrieved_on, mtime, sha_dir.name)


def _check_contained(path: Path, root_real: Path, *, strict: bool) -> Path | None:
    resolved = path.resolve()
    if not resolved.is_relative_to(root_real):
        msg = f'design_catalog: symlink escapes local root: {path}'
        if strict:
            raise PathEscapeError(msg)
        print(f'Warning: {msg}', file=sys.stderr)
        return None
    return resolved


def resolve_local_design_dir(local_dir: Path, *, strict: bool = False) -> Path | None:
    """Resolve `local_dir` (root, `<sha>`, or `design-md`) to the active `design-md` directory."""
    try:
        if not local_dir.exists() or not local_dir.is_dir():
            return None
        local_root = local_dir.resolve()
        direct = local_dir / 'design-md'
        if direct.is_symlink() or direct.exists():
            resolved_direct = _check_contained(direct, local_root, strict=strict)
            if resolved_direct is not None and resolved_direct.is_dir():
                return resolved_direct
        children = list(local_dir.iterdir())
    except OSError:
        return None

    sha_candidates: list[tuple[Path, Path]] = []
    has_slug_design_md = False
    for child in children:
        try:
            if SHA_DIR_RE.fullmatch(child.name) and (child.is_symlink() or child.is_dir()):
                resolved_child = _check_contained(child, local_root, strict=strict)
                if resolved_child is None or not resolved_child.is_dir():
                    continue
                sub_design = resolved_child / 'design-md'
                if sub_design.is_symlink() or sub_design.exists():
                    resolved_sub = _check_contained(sub_design, local_root, strict=strict)
                    if resolved_sub is not None and resolved_sub.is_dir():
                        sha_candidates.append((child, resolved_sub))
            elif child.is_symlink() or child.is_dir():
                resolved_child = child.resolve()
                if resolved_child.is_relative_to(local_root) and resolved_child.is_dir():
                    design_md = resolved_child / 'DESIGN.md'
                    if (design_md.is_symlink() or design_md.exists()):
                        resolved_md = design_md.resolve()
                        if resolved_md.is_relative_to(local_root) and resolved_md.is_file():
                            has_slug_design_md = True
        except OSError:
            continue

    if sha_candidates:
        _, best_design_dir = max(sha_candidates, key=lambda pair: _sha_sort_key(local_dir, pair[0]))
        return best_design_dir
    if (local_dir.name == 'design-md' and not direct.is_symlink()) or has_slug_design_md:
        return local_root
    return None


def _build_entry(slug: str, source: str, path: Path, *, raise_on_error: bool = False) -> dict[str, Any] | None:
    try:
        with path.open('r', encoding='utf-8', errors='replace') as handle:
            head_text = handle.read(FRONTMATTER_READ_LIMIT)
    except OSError:
        if raise_on_error:
            raise
        return None

    parsed = parse_frontmatter(head_text)
    tier, redistributable, upstream_root_mit, note = classify_license(source, parsed, head_text)
    return {
        'slug': slug,
        'source': source,
        'name': parsed['name'] or slug,
        'version': parsed['version'],
        'description': parsed['description'],
        'category': parsed['category'],
        'polarity': parsed['polarity'],
        'tags': parsed['tags'],
        'colors': parsed['colors'],
        'fonts': parsed['fonts'],
        'analyzed_by': parsed['analyzedBy'],
        'upstream_license': parsed['license'],
        'license_tier': tier,
        'redistributable': redistributable,
        'upstream_root_mit': upstream_root_mit,
        'license_note': note,
        'path': str(path),
    }


def load_builtin_entries(builtin_dir: Path) -> list[dict[str, Any]]:
    """Load built-in MIT archetype entries inside `builtin_dir`."""
    entries: list[dict[str, Any]] = []
    try:
        if not builtin_dir.exists() or not builtin_dir.is_dir():
            return entries
        root_real = builtin_dir.resolve()
        paths = sorted(builtin_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return entries

    for path in paths:
        if path.suffix != '.md' or path.name.lower() == 'readme.md':
            continue
        slug = path.stem
        if not is_valid_slug(slug):
            continue
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(root_real) or not resolved.is_file():
                continue
        except OSError:
            continue
        entry = _build_entry(slug, 'builtin', resolved)
        if entry is not None:
            entries.append(entry)
    return entries


def load_local_entries(local_dir: Path) -> list[dict[str, Any]]:
    """Load optional local snapshot entries under `local_dir`."""
    design_dir = resolve_local_design_dir(local_dir, strict=False)
    if design_dir is None:
        return []
    entries: list[dict[str, Any]] = []
    try:
        local_root = local_dir.resolve()
        root_real = design_dir.resolve()
        if not root_real.is_relative_to(local_root):
            return entries
        dirs = sorted(design_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return entries

    for entry_dir in dirs:
        slug = entry_dir.name
        if not is_valid_slug(slug):
            continue
        try:
            dir_real = entry_dir.resolve()
            if not dir_real.is_relative_to(root_real) or not dir_real.is_relative_to(local_root) or not dir_real.is_dir():
                continue
            candidate = entry_dir / 'DESIGN.md'
            cand_real = candidate.resolve()
            if not cand_real.is_relative_to(root_real) or not cand_real.is_relative_to(local_root) or not cand_real.is_file():
                continue
        except OSError:
            continue
        entry = _build_entry(slug, 'local', cand_real)
        if entry is not None:
            entries.append(entry)
    return entries


def load_catalog(source: str, builtin_dir: Path, local_dir: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    if source in ('all', 'builtin'):
        entries.extend(load_builtin_entries(builtin_dir))
    if source in ('all', 'local'):
        entries.extend(load_local_entries(local_dir))
    return sorted(entries, key=lambda e: (0 if e['source'] == 'builtin' else 1, e['slug']))


def search_entries(entries: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    tokens = [tok for tok in query.lower().split() if tok]
    if not tokens:
        return []

    scored: list[tuple[int, int, int, str, dict[str, Any]]] = []
    for entry in entries:
        head_hay = ' '.join([
            entry['slug'],
            entry['name'],
            entry['category'],
            entry['polarity'],
            ' '.join(entry['tags']),
        ]).lower()
        full_hay = ' '.join([
            head_hay,
            entry['description'],
            ' '.join(entry['fonts']),
        ]).lower()
        if not all(tok in full_hay for tok in tokens):
            continue
        head_hits = sum(1 for tok in tokens if tok in head_hay)
        exact_bonus = 1 if query.strip().lower() in (entry['slug'].lower(), entry['name'].lower()) else 0
        source_rank = 0 if entry['source'] == 'builtin' else 1
        scored.append((-exact_bonus, -head_hits, source_rank, entry['slug'], entry))

    scored.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    return [item[4] for item in scored]


def _resolve_show_target(
    slug: str,
    source: str,
    builtin_dir: Path,
    local_dir: Path,
) -> tuple[dict[str, Any] | None, int, str]:
    """Resolve `slug` with strict validation and symlink containment.

    Returns `(entry_or_none, exit_code, error_message)`.
    """
    if not is_valid_slug(slug):
        return None, 2, f'design_catalog: invalid slug {slug!r}'

    matches: list[dict[str, Any]] = []

    if source in ('all', 'builtin') and slug.lower() != 'readme':
        try:
            if builtin_dir.exists() and builtin_dir.is_dir():
                builtin_real = builtin_dir.resolve()
                candidate = builtin_dir / f'{slug}.md'
                if candidate.is_symlink() or candidate.exists():
                    cand_real = candidate.resolve()
                    if not cand_real.is_relative_to(builtin_real):
                        return None, 2, f'design_catalog: path escapes builtin root for slug {slug!r}'
                    if cand_real.is_file():
                        entry = _build_entry(slug, 'builtin', cand_real, raise_on_error=True)
                        if entry is not None:
                            matches.append(entry)
        except OSError as exc:
            return None, 2, f'design_catalog: cannot read builtin entry for {slug!r}: {exc}'

    if source in ('all', 'local'):
        try:
            design_dir = resolve_local_design_dir(local_dir, strict=True)
        except PathEscapeError as exc:
            return None, 2, str(exc)
        if design_dir is not None:
            try:
                local_root = local_dir.resolve()
                local_real = design_dir.resolve()
                if not local_real.is_relative_to(local_root):
                    return None, 2, f'design_catalog: path escapes local root for slug {slug!r}'
                entry_dir = design_dir / slug
                if entry_dir.is_symlink() or entry_dir.exists():
                    dir_real = entry_dir.resolve()
                    if not dir_real.is_relative_to(local_real) or not dir_real.is_relative_to(local_root):
                        return None, 2, f'design_catalog: path escapes local root for slug {slug!r}'
                    if dir_real.is_dir():
                        candidate = entry_dir / 'DESIGN.md'
                        if candidate.is_symlink() or candidate.exists():
                            cand_real = candidate.resolve()
                            if not cand_real.is_relative_to(local_real) or not cand_real.is_relative_to(local_root):
                                return None, 2, f'design_catalog: path escapes local root for slug {slug!r}'
                            if cand_real.is_file():
                                entry = _build_entry(slug, 'local', cand_real, raise_on_error=True)
                                if entry is not None:
                                    matches.append(entry)
            except OSError as exc:
                return None, 2, f'design_catalog: cannot read local entry for {slug!r}: {exc}'

    if not matches:
        return None, 1, f'design_catalog: slug {slug!r} not found'
    if len(matches) > 1:
        sources_list = ', '.join(m['source'] for m in matches)
        return (
            None,
            1,
            f'design_catalog: slug {slug!r} is ambiguous across sources ({sources_list}); '
            'pass --source builtin or --source local',
        )
    return matches[0], 0, ''


def _license_badge(entry: dict[str, Any]) -> str:
    tier = entry['license_tier']
    if tier == 'mit-builtin':
        return 'MIT-BUILTIN (redistributable: yes)'
    if tier == 'local-non-redistributable':
        return 'LOCAL-NON-REDISTRIBUTABLE (redistributable: NO — LOCAL/INTERNAL AI USE ONLY)'
    return 'LOCAL-MIT-BRAND-STUDY (redistributable: NO — upstream root MIT; abstract tokens only)'


def _format_list_text(entries: list[dict[str, Any]]) -> str:
    if not entries:
        return 'No catalog entries found.'
    lines: list[str] = []
    for entry in entries:
        slug = sanitize_text(entry['slug'], single_line=True)
        name = sanitize_text(entry['name'], single_line=True)
        source = sanitize_text(entry['source'], single_line=True)
        badge = _license_badge(entry)
        meta_parts = [f'source: {source}', badge]
        if entry['polarity']:
            meta_parts.append(f"polarity: {sanitize_text(entry['polarity'], single_line=True)}")
        if entry['category']:
            meta_parts.append(f"category: {sanitize_text(entry['category'], single_line=True)}")
        lines.append(f'{slug} — {name} [{"; ".join(meta_parts)}]')
        if entry['fonts']:
            fonts = ', '.join(sanitize_text(f, single_line=True) for f in entry['fonts'])
            lines.append(f'  fonts: {fonts}')
        if entry['description']:
            desc = sanitize_text(entry['description'], single_line=True)
            if len(desc) > 160:
                desc = desc[:157].rstrip() + '...'
            lines.append(f'  {desc}')
    return '\n'.join(lines)


def _format_show_text(entry: dict[str, Any]) -> str:
    tier = entry['license_tier']
    redist = 'YES' if entry['redistributable'] else 'NO'
    if tier == 'mit-builtin':
        banner_head = f'LICENSE: {tier.upper()} (REDISTRIBUTABLE: {redist})'
    elif tier == 'local-non-redistributable':
        banner_head = f'WARNING — LICENSE: {tier.upper()} (REDISTRIBUTABLE: {redist})'
    else:
        banner_head = f'NOTICE — LICENSE: {tier.upper()} (REDISTRIBUTABLE: {redist} | UPSTREAM ROOT: MIT)'

    rule = '=' * 72
    lines = [
        rule,
        banner_head,
        sanitize_text(entry['license_note'], single_line=True),
        rule,
        f"Slug: {sanitize_text(entry['slug'], single_line=True)}",
        f"Name: {sanitize_text(entry['name'], single_line=True)}",
        f"Source: {sanitize_text(entry['source'], single_line=True)}",
    ]
    if entry['version']:
        lines.append(f"Version: {sanitize_text(entry['version'], single_line=True)}")
    if entry['category']:
        lines.append(f"Category: {sanitize_text(entry['category'], single_line=True)}")
    if entry['polarity']:
        lines.append(f"Polarity: {sanitize_text(entry['polarity'], single_line=True)}")
    if entry['tags']:
        tags_text = ', '.join(sanitize_text(t, single_line=True) for t in entry['tags'])
        lines.append(f'Tags: {tags_text}')
    if entry['analyzed_by']:
        lines.append(f"Analyzed by: {sanitize_text(entry['analyzed_by'], single_line=True)}")
    if entry['upstream_license']:
        lines.append(f"Declared license: {sanitize_text(entry['upstream_license'], single_line=True)}")
    lines.append(f"Path: {sanitize_text(entry['path'], single_line=True)}")

    if entry['description']:
        lines.append('')
        lines.append('Description:')
        lines.append(f"  {sanitize_text(entry['description'], single_line=True)}")

    if entry['fonts']:
        lines.append('')
        lines.append('Fonts:')
        for font in entry['fonts']:
            lines.append(f'  - {sanitize_text(font, single_line=True)}')

    if entry['colors']:
        lines.append('')
        lines.append('Colors:')
        for key, value in entry['colors'].items():
            lines.append(
                f"  {sanitize_text(key, single_line=True)}: {sanitize_text(value, single_line=True)}"
            )

    return '\n'.join(lines)


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        '--source',
        choices=('all', 'builtin', 'local'),
        default='all',
        help='Catalog sources to read (default: all; gracefully skips missing local snapshots)',
    )
    common.add_argument('--builtin-dir', type=Path, default=DEFAULT_BUILTIN, help=argparse.SUPPRESS)
    common.add_argument('--local-dir', type=Path, default=DEFAULT_LOCAL_ROOT, help=argparse.SUPPRESS)

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)

    list_cmd = sub.add_parser('list', parents=[common], help='List available DESIGN.md archetypes')
    list_cmd.add_argument('--polarity', choices=('light', 'dark', 'mixed'), default=None)
    list_cmd.add_argument('--json', action='store_true')

    search_cmd = sub.add_parser('search', parents=[common], help='Search archetypes by keyword')
    search_cmd.add_argument('query')
    search_cmd.add_argument('--json', action='store_true')

    show_cmd = sub.add_parser('show', parents=[common], help='Show one archetype with licence notice')
    show_cmd.add_argument('slug')
    mode = show_cmd.add_mutually_exclusive_group()
    mode.add_argument(
        '--raw',
        action='store_true',
        help='Print licence notice to stderr and stream unmodified Markdown to stdout '
             '(avoid raw output of untrusted local files on an interactive terminal)',
    )
    mode.add_argument('--json', action='store_true', help='Print structured JSON metadata')

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == 'list':
        entries = load_catalog(args.source, args.builtin_dir, args.local_dir)
        if args.polarity:
            entries = [e for e in entries if e['polarity'].strip().lower() == args.polarity]
        if args.json:
            print(json.dumps(entries, indent=2))
        else:
            print(_format_list_text(entries))
        return 0

    if args.command == 'search':
        entries = load_catalog(args.source, args.builtin_dir, args.local_dir)
        found = search_entries(entries, args.query)
        if args.json:
            print(json.dumps(found, indent=2))
        else:
            print(_format_list_text(found))
        return 0

    if args.command == 'show':
        entry, code, error = _resolve_show_target(args.slug, args.source, args.builtin_dir, args.local_dir)
        if entry is None:
            print(error, file=sys.stderr)
            return code
        if args.raw:
            try:
                raw_text = Path(entry['path']).read_text(encoding='utf-8', errors='replace')
            except OSError as exc:
                print(f'design_catalog: cannot read {entry["path"]}: {exc}', file=sys.stderr)
                return 2
            sys.stderr.write(
                f"# LICENSE NOTICE: {entry['license_tier']} "
                f"(redistributable={entry['redistributable']}) — {entry['license_note']}\n"
            )
            sys.stdout.write(raw_text)
            return 0
        if args.json:
            print(json.dumps(entry, indent=2))
            return 0
        print(_format_show_text(entry))
        return 0

    return 2


if __name__ == '__main__':
    sys.exit(main())
