#!/usr/bin/env python3
"""Find objective interface defects in source: things that break for someone, not taste.

Reads source files, writes nothing (unless --save-baseline is passed) and prints JSON. Exit 0: no errors. Exit 1: an image
without alternative text, or zoom disabled. Exit 2: the check could not run. Everything else
is a warning to read against the code. It reads text, so a clean run proves nothing about
layout, contrast or how the screen looks. Standard library only.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys

MARKUP = {'.tsx', '.jsx', '.html', '.vue', '.svelte', '.astro'}
STYLES = {'.css', '.scss'}
EMBEDDED_STYLE = {'.html', '.vue', '.svelte', '.astro'}
RASTER_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.avif'}
SKIP_DIRS = {'node_modules', '.git', 'dist', 'build', '.next', 'generated', 'coverage', 'upstream'}
SKIP_NAME = re.compile(r'\.(test|spec|stories)\.|\.min\.')
TEXT_LIMIT = 2_000_000
ERRORS = {'image-without-alt', 'zoom-disabled'}

CSS_RULE = re.compile(r'([^{}]+)\{([^{}]*)\}')
OUTLINE_OFF = re.compile(r'outline(?:-style)?\s*:\s*(?:none|0(?:px)?)\b|outline-width\s*:\s*0(?:px)?\b')
RING = re.compile(r'\boutline\s*:\s*(?!none|0)\S|\bbox-shadow\s*:\s*(?!none)\S|\bborder(?:-[a-z]+)*\s*:\s*(?!none|0|transparent)\S|\bbackground(?:-color)?\s*:\s*(?!none|transparent|inherit)\S')
TRANSITION_ALL = re.compile(r'transition(?:-property)?\s*:\s*all\b|\btransition-all\b')
SCRIPT_FOCUS = re.compile(r'(?:^|[\s,>])(?:h[1-6]|main|section|article)(?![\w-])|\[tabindex=.?-1')
CONTROL = re.compile(r'(?:^|[\s,>+~])(?:\*|button|a|input|select|textarea)(?![\w-])')
CLASS_ATTR = re.compile(r'class(?:Name)?=(?:"([^"]*)"|\'([^\']*)\'|\{`([^`]*)`\}|\{(?:cn|clsx|cx|twMerge)\(([^)]*)\)\})')
TAILWIND_OUTLINE = re.compile(r'(?:^|[\s"\'])(?:focus(?:-visible)?:)?outline-(?:none|0)(?=[\s"\']|$)')
TAILWIND_FOCUS = re.compile(r'(?:focus(?:-visible|-within)?|data-\[focus[^\]]*\]|(?:group|peer)-focus\S*):(?:ring|outline(?!-none|-0)|border|bg|shadow)')
TAG_BEFORE = re.compile(r'<([A-Za-z][\w.]*)[^<]*$', re.S)
POSITIVE_TAB = re.compile(r'tab[iI]ndex=(?:"([1-9]\d*)"|\{([1-9]\d*)\})')
ANIMATES = re.compile(r'@keyframes|\banimation(?:-name)?\s*:|\banimate-[a-z]')
BLOCK_COMMENT = re.compile(r'/\*.*?\*/|<!--.*?-->', re.S)
LINE_COMMENT = re.compile(r'(?:(?<=[\s,;{}()])|^)//[^\n]*', re.M)
# A string value only starts after these, which keeps a closing quote from opening a match.
MARKUP_IN_STRING = re.compile(r"""([=(,:\[]\s*)(?:"[^"\n]*<(?:img|meta|button|a)\b[^"\n]*"|'[^'\n]*<(?:img|meta|button|a)\b[^'\n]*'|`[^`]*<(?:img|meta|button|a)\b[^`]*`)""")
NEXT_ZOOM = re.compile(r'\buserScalable\s*:\s*false\b|\bmaximumScale\s*:\s*1(?:\.0+)?(?![\d.])')
SPREAD = re.compile(r'\{\s*\.\.\.|\bv-bind\s*[=:]|\bv-bind\b')
HIDDEN = re.compile(r'aria-hidden=(?:"true"|\{true\})|\bhidden(?=[\s/>])|tab[iI]ndex=(?:"-1"|\{-1\})')


def blank(match):
    return re.sub(r'[^\n]', ' ', match.group(0))


def line_of(text, index):
    return text.count('\n', 0, index) + 1


def clean_source(text, suffix):
    """Same length and lines as the source, so reported lines stay true."""
    text = BLOCK_COMMENT.sub(blank, text)
    if suffix in STYLES:
        return LINE_COMMENT.sub(blank, text) if suffix == '.scss' else text
    if suffix not in ('.html', '.astro'):
        text = LINE_COMMENT.sub(blank, text)
    return MARKUP_IN_STRING.sub(lambda m: m.group(1) + re.sub(r'[^\n]', ' ', m.group(0)[len(m.group(1)):]), text)


def tag_end(text, start):
    """Index just past an opening tag, skipping braces and quotes in its attributes."""
    depth, quote, at = 0, '', start
    while at < len(text):
        char = text[at]
        if quote:
            quote = '' if char == quote else quote
        elif char in '"\'`':
            quote = char
        elif char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
        elif char == '>' and depth <= 0:
            return at + 1
        at += 1
    return -1


def tags(text, name):
    """Yield (start, opening tag text, inner text) for each element called name."""
    for match in re.finditer(rf'<{name}(?=[\s/>])', text):
        end = tag_end(text, match.end())
        if end < 0:
            continue
        opening = text[match.start():end]
        if opening.endswith('/>'):
            yield match.start(), opening, ''
            continue
        closing = text.find(f'</{name}>', end)
        yield match.start(), opening, text[end:closing] if closing >= 0 else None


def attribute(name):
    return re.compile(rf'(?<![\w-]){name}\s*=')


NAME_ATTRIBUTES = re.compile(r'(?<![\w-])(?:aria-label|aria-labelledby|title)\s*=')
ALT = attribute('alt')
ROLE_NONE = re.compile(r'role=["\'](?:presentation|none)["\']')


def has_name(inner):
    """True when a child could supply a name: visible text, an expression or a titled image."""
    if re.search(r'<svg\b[^>]*(?<![\w-])aria-label\s*=|<title>\s*\S', inner):
        return True
    if re.search(r'<img\b[^>]*(?<![\w-])alt\s*=\s*(?:"[^"\s][^"]*"|\{)', inner):
        return True
    stripped = re.sub(r'<svg\b.*?</svg>', '', inner, flags=re.S)
    stripped = re.sub(r'<[A-Za-z][\w.]*\b(?:[^<>]|=>)*/>', '', stripped)  # A self-closed element shows no text here.
    stripped = re.sub(r'<(i|span)\b[^>]*>\s*</\1>', '', stripped)
    stripped = re.sub(r'\{/\*.*?\*/\}', '', stripped, flags=re.S).replace('&nbsp;', '')
    stripped = re.sub(r'</?[A-Za-z][^<>]*>', '', stripped)
    return bool(stripped.strip())


def replaced(base, rules):
    """A focus rule for the same selector, for every element or around this one shows focus."""
    wrapper = base.split()[0] if ' ' in base else None
    for other, inner, _ in rules:
        for part in other.split(','):
            part = part.strip()
            if wrapper and part == f'{wrapper}:focus-within' and inner.strip():
                return True
            if ':focus' in part and RING.search(inner) and re.sub(r':focus(?:-visible)?', '', part).strip() in (base, '', '*'):
                return True
    return False


def outline_finding(selector, block, rules):
    """The selector whose outline goes without a replacement, or None."""
    for part in selector.split(','):
        part = part.strip()
        focused = ':focus' in part and ':focus-within' not in part
        if re.search(r':(?:hover|active|focus-within)', part) or (not focused and not CONTROL.search(f' {part}')):
            continue
        if SCRIPT_FOCUS.search(part) and not CONTROL.search(f' {part}'):
            continue  # A heading or landmark focused by script needs no ring.
        if focused and RING.search(OUTLINE_OFF.sub('', block)):
            continue
        if not replaced(re.sub(r':focus(?:-visible)?', '', part).strip(), rules):
            return part
    return None


def check_styles(text):
    found = []
    body = re.sub(r'@media\s+print[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}', blank, text)
    rules = [(m.group(1).strip().split(';')[-1].strip(), m.group(2), m.start(2)) for m in CSS_RULE.finditer(body)]
    for selector, block, at in rules:
        part = outline_finding(selector, block, rules) if OUTLINE_OFF.search(block) else None
        if part:
            found.append(('focus-ring-removed', at, part[:70]))
    found += [('transition-all', m.start(), m.group(0)) for m in TRANSITION_ALL.finditer(body)]
    return found


def check_classes(text):
    found = []
    for match in CLASS_ATTR.finditer(text):
        classes = next(filter(None, match.groups()), '')
        if not TAILWIND_OUTLINE.search(classes) or TAILWIND_FOCUS.search(classes):
            continue
        tag = TAG_BEFORE.search(text[max(0, match.start() - 600):match.start()])
        name = tag.group(1) if tag else ''
        # A plain element takes script focus; a control or component is where a ring matters.
        if name in ('button', 'a', 'input', 'select', 'textarea') or name[:1].isupper():
            found.append(('focus-ring-removed', match.start(), classes[:70]))
    return found


def check_markup(text):
    found = []
    for name in ('button', 'a'):
        for start, opening, inner in tags(text, name):
            if inner is None or NAME_ATTRIBUTES.search(opening) or SPREAD.search(opening) or HIDDEN.search(opening) or has_name(inner):
                continue
            if name == 'a' and not attribute('(?:href|:href)').search(opening):
                continue
            found.append(('control-without-name', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'img'):
        if not (ALT.search(opening) or re.search(r'\{alt\}|:alt\s*=', opening) or SPREAD.search(opening)
                or NAME_ATTRIBUTES.search(opening) or ROLE_NONE.search(opening) or HIDDEN.search(opening)):
            found.append(('image-without-alt', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'div'):
        if re.search(r'\bon[cC]lick\s*=|@click\s*=', opening) and not re.search(r'\b(?:role|tab[iI]ndex)\s*=', opening) \
                and not SPREAD.search(opening):
            found.append(('clickable-div', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'meta'):
        viewport = re.search(r'name=["\']viewport["\']', opening)
        locked = re.search(r'user-scalable\s*=\s*(?:no|0)\b|maximum-scale\s*=\s*1(?:\.0+)?(?![\d.])', opening)
        if viewport and locked:
            found.append(('zoom-disabled', start, opening[:60]))
    found += [('zoom-disabled', m.start(), m.group(0)) for m in NEXT_ZOOM.finditer(text)]
    found += [('positive-tabindex', m.start(), m.group(0)) for m in POSITIVE_TAB.finditer(text)]
    return found + check_classes(text)


PLACEHOLDER_TEXT = re.compile(
    r'(?i:\blorem\s+ipsum\b)|\[(?:YOUR|INSERT)\s+[^\]\n]+\]|\[PLACEHOLDER\]|\[TODO:\s*[^\]\n]+\]'
)
PROSE_SAMPLE = re.compile(r'(?i)\(sample\)')
HYGIENE_MARKUP_IN_STRING = re.compile(
    r"""([=(,:\[]\s*)(?:"[^"\n]*<(?:form|video|html|head|title)\b[^"\n]*"|'[^'\n]*<(?:form|video|html|head|title)\b[^'\n]*'|`[^`]*<(?:form|video|html|head|title)\b[^`]*`)"""
)
QUOTED_ATTR = re.compile(r'"([^"]*)"|\'([^\']*)\'')
NON_STYLE_QUOTED_ATTR = re.compile(r'(?<![\w-])(?!style\b\s*=)[A-Za-z_:][\w:.-]*\s*=\s*(?:"[^"]*"|\'[^\']*\')')
STYLE_ATTR = re.compile(r'(?<![\w-])style\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|\{\{([^}]*)\}\})', re.S)
DIM_WIDTH = re.compile(r'(?<![\w:-])(?::?width\s*=|\{width\})')
DIM_HEIGHT = re.compile(r'(?<![\w:-])(?::?height\s*=|\{height\})')
AUTOPLAY_ON = re.compile(r'(?<![\w-])auto[pP]lay(?=[\s/>=])')
AUTOPLAY_OFF = re.compile(r'(?<![\w-])auto[pP]lay\s*=\s*(?:\{\s*false\s*\}|["\']false["\'])')
MUTED_ON = re.compile(r'(?<![\w:-])(?::?muted(?=[\s/>=])|\{muted\})')
MUTED_OFF = re.compile(r'(?<![\w-])muted\s*=\s*(?:\{\s*false\s*\}|["\']false["\'])')
LANG_ATTR = re.compile(r'(?<![\w:-])(?::?lang\s*=\s*(?!["\']\s*["\'])|\{lang\})')
FONT_FAMILY_DECL = re.compile(r'(?<![\w-])font-family\s*:\s*([^;{}]+)')
BORDER_RADIUS_DECL = re.compile(r'(?<![\w-])border-radius\s*:\s*([^;{}]+)')
IGNORE_RADII = {'', '0', '0px', '50%', '9999px', '999px', 'inherit', 'initial', 'unset'}
IGNORE_FONTS = {'', 'inherit', 'initial', 'unset'}


def mask_quoted_attrs(opening):
    def repl(match):
        val = match.group(1) if match.group(1) is not None else match.group(2)
        norm = val.strip().lower()
        return '""' if not norm else ('"false"' if norm == 'false' else '"_"')
    return QUOTED_ATTR.sub(repl, opening)


def blank_elements(text, name):
    out, pos = [], 0
    for start, opening, inner in tags(text, name):
        if start < pos or opening.endswith('/>') or inner is None:
            continue
        end = start + len(opening) + len(inner) + len(f'</{name}>')
        out.append(text[pos:start])
        out.append(re.sub(r'[^\n]', ' ', text[start:end]))
        pos = end
    out.append(text[pos:])
    return ''.join(out)


def is_prose_sample(text, start, end):
    before, after = text[:start], text[end:].lstrip(' \t')
    if before and not before[-1].isspace() and before[-1] != '>':
        return False
    if re.search(r'(?:[=(\[+\-*/!&|?:,;{}]|(?:\b(?:return|throw|await|typeof|yield|case|else|new|delete|void)))\s*$', before):
        return False
    return not re.match(r'(?:=>|[+\-*/%=!?;:\])\[({]|<(?!/[A-Za-z]))', after)


def style_has_dimensions(opening):
    match = STYLE_ATTR.search(NON_STYLE_QUOTED_ATTR.sub(' ', opening))
    if not match:
        return False
    css = next((g for g in match.groups() if g is not None), '')
    if re.search(r'\baspect-?ratio\b', css, re.I):
        return True
    return bool(re.search(r'(?<![\w-])width\s*:', css) and re.search(r'(?<![\w-])height\s*:', css))


def check_hygiene(text, suffix=''):
    text = blank_elements(text, 'script')
    if suffix != '.html':
        text = HYGIENE_MARKUP_IN_STRING.sub(lambda m: m.group(1) + re.sub(r'[^\n]', ' ', m.group(0)[len(m.group(1)):]), text)
    found = [(m.start(), m.group(0)[:60].replace('\n', ' ')) for m in PLACEHOLDER_TEXT.finditer(text)]
    found += [(m.start(), m.group(0)) for m in PROSE_SAMPLE.finditer(text) if is_prose_sample(text, m.start(), m.end())]
    results = [('placeholder-residue', at, val) for at, val in found]
    for start, opening, _ in tags(text, 'form'):
        if re.search(r'(?<![\w-])action\s*=\s*(?:"\s*#?\s*"|\'\s*#?\s*\')', opening):
            results.append(('dead-form-action', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'img'):
        masked = mask_quoted_attrs(opening)
        if not (SPREAD.search(opening) or style_has_dimensions(opening)
                or (DIM_WIDTH.search(masked) and DIM_HEIGHT.search(masked))):
            results.append(('img-missing-dimensions', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'video'):
        masked = mask_quoted_attrs(opening)
        has_auto = AUTOPLAY_ON.search(masked) and not AUTOPLAY_OFF.search(masked)
        has_muted = MUTED_ON.search(masked) and not MUTED_OFF.search(masked)
        if has_auto and not has_muted and not SPREAD.search(opening):
            results.append(('video-autoplay-unmuted', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'html'):
        masked = mask_quoted_attrs(opening)
        if not SPREAD.search(opening) and not LANG_ATTR.search(masked):
            results.append(('html-missing-lang', start, opening[:60].replace('\n', ' ')))
    no_svg = blank_elements(text, 'svg')
    if re.search(r'<head(?=[\s>])|<title(?=[\s>])', no_svg):
        titles = [(start, inner) for start, _, inner in tags(no_svg, 'title') if inner is not None]
        for start, _ in titles[1:]:
            results.append(('meta-title-description', start, 'duplicate <title>'))
        title_norm = ' '.join(titles[0][1].split()).lower() if titles else ''
        desc_count = 0
        for start, opening, _ in tags(no_svg, 'meta'):
            if not re.search(r'(?<![\w-])name\s*=\s*["\']description["\']', opening, re.I):
                continue
            desc_count += 1
            if desc_count > 1:
                results.append(('meta-title-description', start, 'duplicate <meta name="description">'))
            m = re.search(r'(?<![\w-])content\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', opening)
            desc_val = next((g for g in m.groups() if g is not None), '') if m else ''
            desc_norm = ' '.join(desc_val.split()).lower()
            if title_norm and desc_norm and title_norm == desc_norm:
                results.append(('meta-title-description', start, '<title> matches <meta name="description">'))
    return results


def style_blocks(text):
    """Only the contents of <style>, at their original offsets."""
    kept = re.sub(r'[^\n]', ' ', text)
    for match in re.finditer(r'<style[^>]*>(.*?)</style>', text, re.S):
        kept = kept[:match.start(1)] + match.group(1) + kept[match.end(1):]
    return kept


def norm_decl(raw_val):
    val = re.sub(r'\s*!important$', '', ' '.join(raw_val.strip().lower().split()))
    return re.sub(r'\s*,\s*', ', ', val)


def extract_style_tokens(css_text, path, raw, font_locs, radius_locs):
    for match in FONT_FAMILY_DECL.finditer(css_text):
        val = norm_decl(match.group(1))
        if val not in IGNORE_FONTS and not val.startswith('var(') and val not in font_locs:
            font_locs[val] = (path, line_of(raw, match.start()))
    for match in BORDER_RADIUS_DECL.finditer(css_text):
        val = norm_decl(match.group(1))
        if val not in IGNORE_RADII and not val.startswith('var(') and val not in radius_locs:
            radius_locs[val] = (path, line_of(raw, match.start()))


def valid_avif(h):
    if len(h) < 16 or h[4:8] != b'ftyp':
        return False
    box_size = int.from_bytes(h[:4], 'big')
    if box_size != 0 and box_size < 16:
        return False
    box_end = len(h) if box_size == 0 else min(len(h), box_size)
    brands = [h[8:12]] + [h[i:i + 4] for i in range(16, box_end - 3, 4)]
    return any(b in (b'avif', b'avis') for b in brands)


RASTER_MAGIC = {
    '.png': lambda h: h.startswith(b'\x89PNG\r\n\x1a\n'),
    '.jpg': lambda h: h.startswith(b'\xff\xd8\xff'),
    '.jpeg': lambda h: h.startswith(b'\xff\xd8\xff'),
    '.gif': lambda h: h.startswith((b'GIF87a', b'GIF89a')),
    '.webp': lambda h: len(h) >= 12 and h[:4] == b'RIFF' and h[8:12] == b'WEBP',
    '.avif': valid_avif,
}


def check_asset_file(path, max_image_kib):
    found, ext = [], path.suffix.lower()
    with path.open('rb') as fh:
        head = fh.read(128)
    if not RASTER_MAGIC[ext](head):
        sniff = head.lstrip().lower()
        kind = ' (looks like SVG/XML)' if sniff.startswith((b'<svg', b'<?xml')) else (
            ' (looks like HTML)' if sniff.startswith((b'<!doctype', b'<html')) else '')
        found.append(finding('asset-type-mismatch', path, 1, f'extension {ext} does not match content{kind}'))
    size = path.stat().st_size
    if size > max_image_kib * 1024:
        found.append(finding('image-over-budget', path, 1, f'{size} bytes exceeds {max_image_kib} KiB budget'))
    return found


def walk_files(paths, skipped, exts, is_source=True, exclude_ext=()):
    for root in paths:
        root = Path(root)
        if not root.exists():
            raise ValueError(f'No such path: {root}')
        if root.is_file():
            if (is_source and root.suffix.lower() not in exclude_ext) or (not is_source and root.suffix.lower() in exts):
                yield root
            continue
        for path in sorted(root.rglob('*')):
            parts = set(path.relative_to(root).parts[:-1])
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in exts:
                continue
            if parts & {'node_modules', '.git'} or (is_source and SKIP_NAME.search(path.name)):
                continue
            if parts & SKIP_DIRS:
                skipped.append({'path': str(path), 'reason': f'in {sorted(parts & SKIP_DIRS)[0]}/'})
            elif is_source and path.stat().st_size > TEXT_LIMIT:
                skipped.append({'path': str(path), 'reason': 'over 2 MB'})
            else:
                yield path


def load_baseline(path_str):
    path = Path(path_str)
    if not path.is_file():
        raise ValueError(f'Baseline file not found: {path}')
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f'Invalid baseline JSON in {path}: {exc}') from exc
    if not isinstance(data, dict) or type(data.get('schema_version')) is not int or data['schema_version'] != 1:
        raise ValueError(f'Invalid baseline schema in {path}')
    for key in ('font_families', 'border_radii'):
        val = data.get(key)
        if not isinstance(val, list) or not all(isinstance(item, str) for item in val):
            raise ValueError(f'Invalid baseline field {key!r} in {path}')
    return set(data['font_families']), set(data['border_radii'])


def validate_save_baseline(path_str):
    target = Path(path_str)
    if target.is_symlink():
        raise ValueError(f'Refusing to write baseline to symlink: {target}')
    if target.exists() and target.is_dir():
        raise ValueError(f'Baseline target is a directory: {target}')
    if not target.parent.is_dir():
        raise ValueError(f'Baseline parent directory does not exist: {target.parent}')
    return target


def write_baseline(target, font_locs, radius_locs):
    payload = json.dumps({'schema_version': 1, 'font_families': sorted(font_locs), 'border_radii': sorted(radius_locs)}, indent=2) + '\n'
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(target, flags, 0o644), 'w', encoding='utf-8') as fh:
        fh.write(payload)


def inventory(text, counts):
    counts['raw button'] += len(re.findall(r'<button(?=[\s>])', text))
    counts['raw input'] += len(re.findall(r'<input(?=[\s/>])', text))
    counts['raw select'] += len(re.findall(r'<select(?=[\s>])', text))
    counts['shared Button'] += len(re.findall(r'<Button(?=[\s/>])', text))
    counts['shared Input'] += len(re.findall(r'<(?:Input|TextInput)(?=[\s/>])', text))
    counts['shared Select'] += len(re.findall(r'<Select(?=[\s/>])', text))


def finding(rule, path, line, value):
    return {'rule': rule, 'severity': 'error' if rule in ERRORS else 'warn', 'path': str(path), 'line': line, 'value': value}


def apply_baseline(base_data, font_locs, radius_locs, findings):
    base_fonts, base_radii = base_data
    added_fonts = sorted(font_locs.keys() - base_fonts)
    added_radii = sorted(radius_locs.keys() - base_radii)
    for val in added_fonts:
        findings.append(finding('font-family-drift', *font_locs[val], val))
    for val in added_radii:
        findings.append(finding('radius-scale-drift', *radius_locs[val], val))
    return {'added_font_families': added_fonts, 'added_border_radii': added_radii, 'total_non_pill_radii': len(radius_locs)}


def check(paths, hygiene=False, check_assets=False, max_image_kib=400, save_baseline=None, baseline=None):
    if type(max_image_kib) is not int or max_image_kib < 1:
        raise ValueError('--max-image-kib must be >= 1')
    base_data = load_baseline(baseline) if baseline is not None else None
    save_target = validate_save_baseline(save_baseline) if save_baseline is not None else None
    findings, counts, scanned, assets_checked, skipped = [], Counter(), 0, 0, []
    font_locs, radius_locs, animates, respects = {}, {}, None, False
    exclude_ext = RASTER_EXTS if check_assets else ()
    for path in walk_files(paths, skipped, MARKUP | STYLES, is_source=True, exclude_ext=exclude_ext):
        scanned += 1
        raw = path.read_text(errors='replace')
        suffix = path.suffix.lower()
        text = clean_source(raw, suffix)
        results = check_styles(text) if suffix in STYLES else check_markup(text)
        if hygiene and suffix in MARKUP:
            results += check_hygiene(text, suffix)
        css_text = text if suffix in STYLES else (style_blocks(text) if suffix in EMBEDDED_STYLE else '')
        if suffix in EMBEDDED_STYLE:
            results += check_styles(css_text)
        if css_text and (base_data is not None or save_target is not None):
            extract_style_tokens(css_text, path, raw, font_locs, radius_locs)
        if suffix in MARKUP:
            inventory(text, counts)
        findings += [finding(rule, path, line_of(raw, at), value) for rule, at, value in results]
        respects = respects or 'prefers-reduced-motion' in raw or 'useReducedMotion' in raw
        if animates is None and ANIMATES.search(text):
            animates = path
    if check_assets:
        for asset in walk_files(paths, skipped, RASTER_EXTS, is_source=False):
            assets_checked += 1
            findings += check_asset_file(asset, max_image_kib)
    if not scanned and not assets_checked:
        raise ValueError('No interface source found, so nothing was checked')
    if animates and not respects:
        findings.append(finding('reduced-motion-missing', animates, 1, 'animation found, and prefers-reduced-motion appears nowhere'))
    if save_target is not None:
        write_baseline(save_target, font_locs, radius_locs)
    baseline_drift = apply_baseline(base_data, font_locs, radius_locs, findings) if base_data is not None else None
    rules = Counter(item['rule'] for item in findings)
    errors = sum(item['severity'] == 'error' for item in findings)
    report = {'status': 'fail' if errors else 'pass', 'scanned': scanned, 'skipped': skipped[:50], 'skipped_count': len(skipped),
              'errors': errors, 'warnings': len(findings) - errors, 'rules': dict(rules.most_common()), 'inventory': dict(counts),
              'findings': findings,
              'limits': ['Reads source text, so it cannot see computed styles, layout or contrast',
                         'Only a missing alt and disabled zoom are errors; read every warning against the code',
                         'A control named by a spread is skipped, not proven named',
                         'Run orbyn-ui-design visual review as well; a pass says nothing about design']}
    if baseline_drift is not None:
        report['baseline_drift'] = baseline_drift
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('paths', nargs='+')
    parser.add_argument('--hygiene', action='store_true', help='warn on mechanical markup hygiene defects')
    parser.add_argument('--check-assets', action='store_true', help='verify raster image headers and size budgets')
    parser.add_argument('--max-image-kib', type=int, default=400, help='maximum raster image size in KiB (default: 400)')
    parser.add_argument('--save-baseline', help='write normalized CSS font-family and border-radius baseline JSON')
    parser.add_argument('--baseline', help='compare normalized CSS font-family and border-radius values against baseline JSON')
    options = parser.parse_args()
    try:
        report = check(options.paths, hygiene=options.hygiene, check_assets=options.check_assets,
                       max_image_kib=options.max_image_kib, save_baseline=options.save_baseline, baseline=options.baseline)
    except (OSError, ValueError) as error:
        print(f'ui_check: {error}', file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 1 if report['errors'] else 0


if __name__ == '__main__':
    sys.exit(main())
