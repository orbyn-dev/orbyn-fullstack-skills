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
import math
import os
from pathlib import Path
import re
import sys

MARKUP = {'.tsx', '.jsx', '.html', '.vue', '.svelte', '.astro'}
STYLES = {'.css', '.scss'}
SCRIPTS = {'.js', '.ts'}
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
def _iter_tag_attrs(opening):
    """Yield (lowercased_name, raw_value_or_None) for attributes in an opening tag."""
    end = len(opening)
    if opening.endswith('/>'):
        end -= 2
    elif opening.endswith('>'):
        end -= 1
    at = 0
    while at < end and opening[at].isspace():
        at += 1
    if at < end and opening[at] == '<':
        at += 1
        while at < end and not opening[at].isspace():
            at += 1
    while at < end:
        while at < end and opening[at].isspace():
            at += 1
        if at >= end:
            break
        if opening[at] == '/':
            at += 1
            continue
        if opening[at] == '{':
            expr_end = brace_end(opening, at, end)
            at = expr_end if expr_end >= 0 else end
            continue
        name_start = at
        while at < end and not opening[at].isspace() and opening[at] != '=':
            at += 1
        name = opening[name_start:at].lower()
        pos = at
        while pos < end and opening[pos].isspace():
            pos += 1
        if pos < end and opening[pos] == '=':
            pos += 1
            while pos < end and opening[pos].isspace():
                pos += 1
            if pos >= end:
                if name:
                    yield name, ''
                break
            ch = opening[pos]
            if ch in ('"', "'"):
                val_start = pos
                pos += 1
                while pos < end and opening[pos] != ch:
                    pos += 1
                if pos < end:
                    pos += 1
                val = opening[val_start:pos]
            elif ch == '{':
                val_start = pos
                expr_end = brace_end(opening, pos, end)
                pos = expr_end if expr_end >= 0 else end
                val = opening[val_start:pos]
            else:
                val_start = pos
                while pos < end and not opening[pos].isspace() and opening[pos] != '>':
                    pos += 1
                val = opening[val_start:pos]
            if name:
                yield name, val
            at = pos
        else:
            if name:
                yield name, None
            at = pos


def _is_truthy_bool_attr(value):
    if value is None:
        return True
    norm = value.strip().lower()
    if not norm.startswith('{'):
        return True
    if norm.endswith('}'):
        return norm[1:-1].strip() in ('true', '"true"', "'true'")
    return False


def _attr_matches(value, target):
    if value is None:
        return False
    norm = value.strip().lower()
    if norm.startswith('{') and norm.endswith('}'):
        norm = norm[1:-1].strip()
    return norm in (target, f'"{target}"', f"'{target}'")


def is_hidden(opening, *, control=False, can_disable=False):
    # A hidden attribute hides an element. An aria-hidden control is exempt only
    # when it is also disabled (where valid) or removed from sequential keyboard navigation.
    aria_hidden = excluded = False
    for name, value in _iter_tag_attrs(opening):
        if name == 'hidden' and _is_truthy_bool_attr(value):
            return True
        if name == 'aria-hidden' and _attr_matches(value, 'true'):
            aria_hidden = True
        if name == 'tabindex' and _attr_matches(value, '-1'):
            excluded = True
        if can_disable and name == 'disabled' and _is_truthy_bool_attr(value):
            excluded = True
    return aria_hidden and (not control or excluded)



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


def tags(text, name, flags=0):
    """Yield (start, opening tag text, inner text) for each element called name."""
    for match in re.finditer(rf'<{name}(?=[\s/>])', text, flags):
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


# Consume complete attribute values so examples in unrelated strings are not
# interpreted as viewport attributes. Dynamic JSX expressions stay unknown.
META_ATTR = re.compile(
    r'''([^\s=/>]+)(?:\s*=\s*("[^"]*"|'[^']*'|\{\s*(?:"[^"]*"|'[^']*')\s*\}|\{[^{}]*\}|[^\s>]+))?'''
)


def viewport_zoom_locked(opening):
    attributes = re.sub(r'^<meta(?=[\s/>])', '', opening, count=1, flags=re.I)
    values = {}
    for match in META_ATTR.finditer(attributes):
        key, value = match.group(1).lower(), match.group(2)
        if value is None or key not in ('name', 'content') or key in values:
            continue
        if opening.endswith('/>') and value.endswith('/') and match.end() == len(attributes) - 1:
            value = value[:-1]
        if value.startswith('{') and value.endswith('}'):
            value = value[1:-1].strip()
            if len(value) < 2 or value[0] not in "\"'" or value[-1] != value[0]:
                continue
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        values[key] = value.strip().lower()
    if values.get('name') != 'viewport':
        return False
    for directive in re.split(r'[,;]', values.get('content', '')):
        key, separator, value = directive.partition('=')
        if not separator:
            continue
        key, value = key.strip(), value.strip()
        if key == 'user-scalable' and value in ('no', '0'):
            return True
        if key == 'maximum-scale' and re.fullmatch(r'1(?:\.0+)?', value):
            return True
    return False


def check_markup(text):
    found = []
    for name in ('button', 'a'):
        for start, opening, inner in tags(text, name):
            if inner is None or NAME_ATTRIBUTES.search(opening) or SPREAD.search(opening) or is_hidden(opening, control=True, can_disable=(name == 'button')) or has_name(inner):
                continue
            if name == 'a' and not attribute('(?:href|:href)').search(opening):
                continue
            found.append(('control-without-name', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'img'):
        if not (ALT.search(opening) or re.search(r'\{alt\}|:alt\s*=', opening) or SPREAD.search(opening)
                or NAME_ATTRIBUTES.search(opening) or ROLE_NONE.search(opening) or is_hidden(opening)):
            found.append(('image-without-alt', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'div'):
        if re.search(r'\bon[cC]lick\s*=|@click\s*=', opening) and not re.search(r'\b(?:role|tab[iI]ndex)\s*=', opening) \
                and not SPREAD.search(opening):
            found.append(('clickable-div', start, opening[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'meta', flags=re.I):
        if viewport_zoom_locked(opening):
            found.append(('zoom-disabled', start, opening[:60]))
    found += [('zoom-disabled', m.start(), m.group(0)) for m in NEXT_ZOOM.finditer(text)]
    found += [('positive-tabindex', m.start(), m.group(0)) for m in POSITIVE_TAB.finditer(text)]
    return found + check_classes(text)


PLACEHOLDER_TEXT = re.compile(
    r'(?i:\blorem\s+ipsum\b)|\[(?:YOUR|INSERT)\s+[^\]\n]+\]|\[PLACEHOLDER\]|\[TODO:\s*[^\]\n]+\]'
)
PHOTO_PLACEHOLDER_BOX = re.compile(r'(?i)\[(?:Photo|Image)\s*:\s*[^\]\n]*[^\s\]][^\]\n]*\]')
TS_TUPLE_PREFIX = re.compile(r'(?::|=>|=|<|\(|\[|,|\||&|\breadonly)\s*$')
JSX_TEXT_COLON = re.compile(r'(?<!=)>\s*[A-Za-z_][^<>{};=()\[\]]*:\s*$')
TS_TUPLE_VALUE = re.compile(
    r'^\s*(?:photo|image)\s*:\s*(?:(?:readonly|typeof|keyof|infer)\s+)*'
    r'(?:[A-Za-z_$][\w$.]*(?:<[^>\n]+>)?(?:\[\])*|\'[^\'\n]*\'|"[^"\n]*"|\{[^}\n]*\}|\([^)\n]*\))'
    r'(?:\s*[|&]\s*(?:(?:readonly|typeof|keyof|infer)\s+)*(?:[A-Za-z_$][\w$.]*(?:<[^>\n]+>)?(?:\[\])*|\'[^\'\n]*\'|"[^"\n]*"|\{[^}\n]*\}|\([^)\n]*\)))*'
    r'(?:\s*,.*)?$',
    re.S,
)
REVEAL_SELECTOR = re.compile(
    r'(?:\.(?:scroll[-_]?reveal|reveal(?:[-_](?!(?:btn|button|toggle|trigger|password|icon|label)\b)[\w-]+)?|fade[-_](?:in|up)(?:[-_](?:up|down|left|right))?|animate[-_](?:in|on[-_]scroll)|aos-init)(?![\w-])|\[data-(?:scroll-)?reveal(?:=[^\]]*)?\]|\[data-aos(?:=[^\]]*)?\])',
    re.I,
)
REVEAL_JS_SCOPE = re.compile(r'(?:\.(?:js|has-js)|\[data-js(?:=[^\]]*)?\])(?![\w-])')
REVEAL_NON_HIDE_STATE = re.compile(
    r':(?:hover|focus|focus-visible|active)\b|\[(?:hidden|aria-hidden\s*=\s*["\']?true["\']?)\]|\.(?:is-hidden|is-leaving|is-exiting)\b',
    re.I,
)
OPACITY_ZERO = re.compile(r'(?<![\w-])opacity\s*:\s*0(?:\.0+)?(?:\s*!important)?\s*(?:;|$)', re.I | re.M)
NOSCRIPT_OPACITY_RESET = re.compile(
    r'<noscript\b[^>]*>(?:(?!</noscript>).)*?(?<![\w-])opacity\s*:\s*(?:1(?:\.0+)?|initial|revert)\b(?:(?!</noscript>).)*?</noscript>',
    re.I | re.S,
)
VOID_TAGS = frozenset({
    'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
    'link', 'meta', 'param', 'source', 'track', 'wbr',
})
TAG_TOKEN = re.compile(r'<(/?)([A-Za-z][A-Za-z0-9.:-]*)(?=[\s/>])')
HERO_CLASS_WORD = re.compile(r'(?<![\w-])hero(?![\w-])', re.I)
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


def is_ts_tuple_type(text, start, end):
    before = text[max(0, start - 200):start]
    if not TS_TUPLE_PREFIX.search(before) or JSX_TEXT_COLON.search(before):
        return False
    return bool(TS_TUPLE_VALUE.match(text[start + 1:end - 1]))


def is_hero_container(raw_name, opening, suffix=''):
    if raw_name == 'header' or (suffix not in ('.tsx', '.jsx') and raw_name.lower() == 'header'):
        return True
    for attr_name, val in _iter_tag_attrs(opening):
        if attr_name in ('class', 'classname', ':class', 'class:list') and val and HERO_CLASS_WORD.search(val):
            return True
        if attr_name == 'id' and _attr_matches(val, 'hero'):
            return True
        if attr_name == 'data-hero' and not _attr_matches(val, 'false'):
            return True
    return False


def hero_img_offsets(text, suffix=''):
    """Return offsets of <img> tags inside or carrying <header>, .hero, #hero, or [data-hero]."""
    hero_imgs, stack, pos = set(), [], 0
    is_jsx = suffix in ('.tsx', '.jsx')
    while True:
        match = TAG_TOKEN.search(text, pos)
        if not match:
            break
        if is_jsx and in_js_string_on_line(text, match.start()):
            pos = match.end()
            continue
        is_close, raw_name = match.group(1), match.group(2)
        name = raw_name.lower()
        if is_close:
            end = text.find('>', match.end())
            if end < 0:
                break
            for idx in range(len(stack) - 1, -1, -1):
                if stack[idx][0] == name:
                    del stack[idx:]
                    break
            pos = end + 1
            continue
        if is_jsx and match.start() > 0 and re.match(r'[\w$.)\]]', text[match.start() - 1]):
            pos = match.end()
            continue
        end = tag_end(text, match.end())
        if end < 0:
            pos = match.end()
            continue
        opening = text[match.start():end]
        if name == 'img' and (any(is_hero for _, is_hero in stack) or is_hero_container(raw_name, opening, suffix)):
            hero_imgs.add(match.start())
        if not opening.endswith('/>') and name not in VOID_TAGS:
            stack.append((name, is_hero_container(raw_name, opening, suffix)))
        pos = end
    return hero_imgs


def check_reveal_css(css_text):
    """Return (offset, selector_snippet) for unscoped opacity: 0 reveal rules."""
    candidates = []
    body = re.sub(r'@media\s+print[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}', blank, css_text)
    for match in CSS_RULE.finditer(body):
        selector = match.group(1).strip().split(';')[-1].strip()
        block = match.group(2)
        if not OPACITY_ZERO.search(block):
            continue
        for part, _ in split_top_level_commas(selector, 0):
            part = part.strip()
            if (
                REVEAL_SELECTOR.search(part)
                and not REVEAL_NON_HIDE_STATE.search(part)
                and not REVEAL_JS_SCOPE.search(part)
            ):
                candidates.append((match.start(2), part[:70]))
                break
    return candidates


def check_hygiene(text, suffix=''):
    text = blank_elements(text, 'script')
    if suffix != '.html':
        text = HYGIENE_MARKUP_IN_STRING.sub(lambda m: m.group(1) + re.sub(r'[^\n]', ' ', m.group(0)[len(m.group(1)):]), text)
    found = [(m.start(), m.group(0)[:60].replace('\n', ' ')) for m in PLACEHOLDER_TEXT.finditer(text)]
    found += [(m.start(), m.group(0)) for m in PROSE_SAMPLE.finditer(text) if is_prose_sample(text, m.start(), m.end())]
    results = [('placeholder-residue', at, val) for at, val in found]
    for m in PHOTO_PLACEHOLDER_BOX.finditer(text):
        if suffix == '.tsx' and is_ts_tuple_type(text, m.start(), m.end()):
            continue
        results.append(('photo-placeholder-box', m.start(), m.group(0)[:60].replace('\n', ' ')))
    for start, opening, _ in tags(text, 'form'):
        if re.search(r'(?<![\w-])action\s*=\s*(?:"\s*#?\s*"|\'\s*#?\s*\')', opening):
            results.append(('dead-form-action', start, opening[:60].replace('\n', ' ')))
    hero_imgs = hero_img_offsets(text, suffix)
    for start, opening, _ in tags(text, 'img'):
        masked = mask_quoted_attrs(opening)
        if not (SPREAD.search(opening) or style_has_dimensions(opening)
                or (DIM_WIDTH.search(masked) and DIM_HEIGHT.search(masked))):
            results.append(('img-missing-dimensions', start, opening[:60].replace('\n', ' ')))
        is_lazy = False
        high_priority = False
        for attr_name, val in _iter_tag_attrs(opening):
            if attr_name == 'loading' and _attr_matches(val, 'lazy'):
                is_lazy = True
            elif attr_name == 'fetchpriority' and _attr_matches(val, 'high'):
                high_priority = True
        if is_lazy and (high_priority or start in hero_imgs):
            results.append(('lcp-lazy', start, opening[:60].replace('\n', ' ')))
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


CSS_DELIM = re.compile(r'\\.|["\'{}();]')
CSS_TIME = re.compile(r'(?<![\w.-])(-?(?:\d+\.?\d*|\.\d+))(ms|s)(?![\w-])', re.I)
CSS_INFINITE = re.compile(r'(?<![\w-])infinite(?![\w-])', re.I)
CUBIC_BEZIER = re.compile(
    r'(?<![\w-])cubic-bezier\(\s*'
    r'(-?(?:\d+\.?\d*|\.\d+))\s*,\s*'
    r'(-?(?:\d+\.?\d*|\.\d+))\s*,\s*'
    r'(-?(?:\d+\.?\d*|\.\d+))\s*,\s*'
    r'(-?(?:\d+\.?\d*|\.\d+))\s*\)',
    re.I,
)
CSS_EASE_KW = re.compile(r'(?<![\w-])(ease-in-out|ease-in|ease-out|ease|linear)(?![\w-])', re.I)
CSS_STEPS_FN = re.compile(r'(?<![\w-])steps\(\s*([^()]+?)\s*\)', re.I)
CSS_LINEAR_FN = re.compile(r'(?<![\w-])linear\(\s*([^()]+?)\s*\)', re.I)
CLASS_ATTR_START = re.compile(
    r'(?<![\w-])(?:(?::|v-bind:)?class(?:Name)?|class:list)\s*=\s*'
    r'|(?<![\w-])class:(?!list\s*=)([A-Za-z0-9_:-]+(?:\[[^\]]+\])?)'
)
TW_MOTION_TIME = re.compile(
    r'(?:^|[\s"\'`:])(duration|delay)-(?:(\d+)|\[((?:\d+\.?\d*|\.\d+)(?:ms|s))\])(?=[\s"\'`},;)]|$)'
)
TW_MOTION_EASE = re.compile(
    r'(?:^|[\s"\'`:])(ease-(?:linear|in-out|in|out)|ease-\[([^\]]+)\])(?=[\s"\'`},;)]|$)'
)
JS_TRANSITION_START = re.compile(
    r'(?:(?<![\w$."\'`])transition\s*=\s*\{\s*\{'
    r'|(?<![\w$."\'`])transition\s*:\s*\{'
    r'|(?:^|[\s;(,])(?:[A-Za-z_$][\w$]*[Tt]ransition|\btransition)\s*(?::\s*[^=\n;{}]+?)?=\s*\{)'
)
JS_TYPE_SPRING = re.compile(r'(?<![\w$.])type\s*:\s*([\'"])spring\1')
JS_REPEAT_INF = re.compile(r'(?<![\w$.])repeat\s*:\s*(?:Number\s*\.\s*POSITIVE_INFINITY|Infinity)(?![\w$.])')
JS_REPEAT_FINITE = re.compile(r'(?<![\w$.])repeat\s*:\s*(?:0|false)\b')
JS_INHERIT_TRUE = re.compile(r'(?<![\w$.])inherit\s*:\s*true(?![\w$.])')
JS_TIME_PROP = re.compile(r'(?<![\w$.])(duration|visualDuration|delay)\s*:\s*(\d+(?:\.\d+)?|\.\d+)(?![\w$.])(?!\s*[*/])')
JS_STIFFNESS = re.compile(r'(?<![\w$.])stiffness\s*:\s*(\d+(?:\.\d+)?|\.\d+)(?![\w$.])(?!\s*[*/])')
JS_DAMPING = re.compile(r'(?<![\w$.])damping\s*:\s*(\d+(?:\.\d+)?|\.\d+)(?![\w$.])(?!\s*[*/])')
JS_MASS = re.compile(r'(?<![\w$.])mass\s*:\s*(\d+(?:\.\d+)?|\.\d+)(?![\w$.])(?!\s*[*/])')
JS_EASE_ARRAY = re.compile(
    r'(?<![\w$.])ease\s*:\s*\[\s*'
    r'(-?(?:\d+\.?\d*|\.\d+))\s*,\s*'
    r'(-?(?:\d+\.?\d*|\.\d+))\s*,\s*'
    r'(-?(?:\d+\.?\d*|\.\d+))\s*,\s*'
    r'(-?(?:\d+\.?\d*|\.\d+))\s*\]'
)
JS_EASE_STR = re.compile(
    r'(?<![\w$.])ease\s*:\s*([\'"])'
    r'(easeInOut|easeIn|easeOut|ease-in-out|ease-in|ease-out|ease|linear|cubic-bezier\([^)]+\)|steps\([^)]+\)|linear\([^)]+\))'
    r'\1'
)
JS_EASE_MAP = {'easeIn': 'ease-in', 'easeOut': 'ease-out', 'easeInOut': 'ease-in-out', 'linear': 'linear'}
MOTION_UNITS_SUSPECT_SEC = 20.0
DEFAULT_SPRING_STIFFNESS = 100.0
DEFAULT_SPRING_DAMPING = 10.0
DEFAULT_SPRING_MASS = 1.0
MOTION_CSS_PROPS = {
    'transition', 'transition-duration', 'transition-delay',
    'animation', 'animation-duration', 'animation-delay',
}
EASING_CSS_PROPS = {'transition', 'transition-timing-function', 'animation', 'animation-timing-function'}


def fmt_num(val):
    num = round(float(val), 6)
    if num == 0:
        num = 0.0
    return f'{int(num)}' if num == int(num) else f'{num:g}'


def format_ms(ms):
    rounded = round(float(ms), 4)
    if rounded == 0:
        rounded = 0.0
    return f'{int(rounded)}ms' if rounded == int(rounded) else f'{rounded:g}ms'


def norm_cubic_bezier(a, b, c, d):
    return f'cubic-bezier({fmt_num(a)}, {fmt_num(b)}, {fmt_num(c)}, {fmt_num(d)})'


def record_token(locs, token, path, raw, offset):
    if token not in locs:
        locs[token] = (path, line_of(raw, offset))


def blank_var_calls(text):
    out, idx = list(text), 0
    while True:
        found = re.search(r'(?<![\w-])var\s*\(', text[idx:], re.I)
        if not found:
            break
        start = idx + found.start()
        at = idx + found.end()
        depth = 1
        while at < len(text) and depth > 0:
            if text[at] == '(':
                depth += 1
            elif text[at] == ')':
                depth -= 1
            at += 1
        for pos in range(start, at):
            if out[pos] != '\n':
                out[pos] = ' '
        idx = at
    return ''.join(out)


def iter_css_blocks(css_text):
    stack, quote, paren_depth, decl_start = [[]], '', 0, 0
    for match in CSS_DELIM.finditer(css_text):
        tok = match.group(0)
        if quote:
            if tok == quote:
                quote = ''
            continue
        if tok in ('"', "'"):
            quote = tok
        elif tok == '(':
            paren_depth += 1
        elif tok == ')':
            paren_depth = max(0, paren_depth - 1)
        elif paren_depth > 0:
            continue
        elif tok == '{':
            stack.append([])
            decl_start = match.end()
        elif tok in (';', '}'):
            stmt = css_text[decl_start:match.start()]
            prop, sep, val = stmt.partition(':')
            if sep and re.match(r'^[a-zA-Z-][a-zA-Z0-9-]*$', prop.strip()):
                stack[-1].append((prop.strip().lower(), val, decl_start + len(prop) + 1))
            decl_start = match.end()
            if tok == '}' and len(stack) > 1:
                yield stack.pop()
    for block in stack:
        if block:
            yield block


def split_top_level_commas(text, base_offset):
    items, start, quote, paren_depth = [], 0, '', 0
    for idx, ch in enumerate(text):
        if quote:
            if ch == quote and (idx == 0 or text[idx - 1] != '\\'):
                quote = ''
        elif ch in ('"', "'"):
            quote = ch
        elif ch == '(':
            paren_depth += 1
        elif ch == ')':
            paren_depth = max(0, paren_depth - 1)
        elif ch == ',' and paren_depth == 0:
            items.append((text[start:idx], base_offset + start))
            start = idx + 1
    items.append((text[start:], base_offset + start))
    return items


def blank_span(chars, start, end):
    for pos in range(start, end):
        if chars[pos] != '\n':
            chars[pos] = ' '


def norm_fn_args(inner):
    return re.sub(r'\s*,\s*', ', ', ' '.join(inner.lower().split()))


def extract_css_easings(text, base_offset, path, raw, ease_locs):
    rest = list(text)
    for m in CUBIC_BEZIER.finditer(text):
        norm = norm_cubic_bezier(*m.groups())
        record_token(ease_locs, norm, path, raw, base_offset + m.start())
        blank_span(rest, m.start(), m.end())
    for m in CSS_STEPS_FN.finditer(text):
        record_token(ease_locs, f'steps({norm_fn_args(m.group(1))})', path, raw, base_offset + m.start())
        blank_span(rest, m.start(), m.end())
    for m in CSS_LINEAR_FN.finditer(text):
        record_token(ease_locs, f'linear({norm_fn_args(m.group(1))})', path, raw, base_offset + m.start())
        blank_span(rest, m.start(), m.end())
    for m in CSS_EASE_KW.finditer(''.join(rest)):
        record_token(ease_locs, m.group(0).lower(), path, raw, base_offset + m.start())


def check_css_motion(css_text, path, raw, motion_budget, dur_locs, ease_locs, collect_tokens):
    results = []
    for block in iter_css_blocks(css_text):
        anim_names = None
        anim_durs = None
        anim_delays = None
        anim_shorthand = None
        anim_iter_counts = []
        for prop, raw_val, val_offset in block:
            if prop not in MOTION_CSS_PROPS and prop not in EASING_CSS_PROPS and prop not in ('animation-name', 'animation-iteration-count'):
                continue
            val = re.sub(r'\s*!important\b.*$', '', blank_var_calls(raw_val), flags=re.I | re.S)
            if prop in EASING_CSS_PROPS and collect_tokens:
                extract_css_easings(val, val_offset, path, raw, ease_locs)
            if prop == 'animation-name':
                anim_names = [part.strip() for part, _ in split_top_level_commas(val, val_offset) if part.strip()]
            elif prop == 'animation-iteration-count':
                anim_iter_counts = [bool(CSS_INFINITE.search(part)) for part, _ in split_top_level_commas(val, 0)]
            elif prop == 'animation-duration':
                anim_durs = split_top_level_commas(val, val_offset)
            elif prop == 'animation-delay':
                anim_delays = split_top_level_commas(val, val_offset)
            elif prop == 'animation':
                items = split_top_level_commas(val, val_offset)
                anim_shorthand = items
                anim_names = None
                anim_durs = None
                anim_delays = None
                anim_iter_counts = [bool(CSS_INFINITE.search(part)) for part, _ in items]
            elif prop in ('transition', 'transition-duration', 'transition-delay'):
                is_shorthand = prop == 'transition'
                is_duration_prop = prop == 'transition-duration'
                is_delay_prop = prop == 'transition-delay'
                for item, item_offset in split_top_level_commas(val, val_offset):
                    for idx, m in enumerate(CSS_TIME.finditer(item)):
                        num = float(m.group(1))
                        ms = num if m.group(2).lower() == 'ms' else num * 1000.0
                        at = item_offset + m.start()
                        is_delay = is_delay_prop or (is_shorthand and idx >= 1)
                        if motion_budget is not None and ms > motion_budget:
                            prefix = 'delay ' if is_delay else ''
                            results.append(('motion-over-budget', at,
                                            f'{prefix}{m.group(0)} ({format_ms(ms)} > {motion_budget}ms budget)'))
                        if collect_tokens and ms > 0 and (is_duration_prop or (is_shorthand and idx == 0)):
                            record_token(dur_locs, format_ms(ms), path, raw, at)

        dur_items = anim_durs if anim_durs is not None else (anim_shorthand or [])
        delay_items = anim_delays if anim_delays is not None else ([] if anim_durs is not None else (anim_shorthand or []))
        if anim_durs is not None or anim_delays is not None or anim_shorthand is not None:
            if anim_names is not None:
                n_anims = len(anim_names)
            else:
                n_anims = max(len(dur_items), len(delay_items))

            def non_exempt_slots(items_len):
                if not items_len:
                    return set()
                if not anim_iter_counts:
                    return set(range(items_len))
                bad = set()
                for i in range(n_anims):
                    if not anim_iter_counts[i % len(anim_iter_counts)]:
                        bad.add(i % items_len)
                return bad

            dur_from_shorthand = anim_durs is None and anim_shorthand is not None
            for item_idx, (item, item_offset) in enumerate(dur_items):
                exempt = item_idx not in non_exempt_slots(len(dur_items))
                times = list(CSS_TIME.finditer(item))
                if dur_from_shorthand:
                    times = times[:1]
                for m in times:
                    num = float(m.group(1))
                    ms = num if m.group(2).lower() == 'ms' else num * 1000.0
                    at = item_offset + m.start()
                    if motion_budget is not None and not exempt and ms > motion_budget:
                        results.append(('motion-over-budget', at,
                                        f'{m.group(0)} ({format_ms(ms)} > {motion_budget}ms budget)'))
                    if collect_tokens and ms > 0:
                        record_token(dur_locs, format_ms(ms), path, raw, at)

            delay_from_shorthand = anim_delays is None and anim_shorthand is not None
            for item_idx, (item, item_offset) in enumerate(delay_items):
                exempt = item_idx not in non_exempt_slots(len(delay_items))
                times = list(CSS_TIME.finditer(item))
                if delay_from_shorthand:
                    times = times[1:]
                for m in times:
                    num = float(m.group(1))
                    ms = num if m.group(2).lower() == 'ms' else num * 1000.0
                    at = item_offset + m.start()
                    if motion_budget is not None and not exempt and ms > motion_budget:
                        results.append(('motion-over-budget', at,
                                        f'delay {m.group(0)} ({format_ms(ms)} > {motion_budget}ms budget)'))
    return results


def iter_expr_string_spans(text, start, end):
    """Yield (span_text, span_offset) for string and template-literal segments inside a JSX {expr}."""
    idx, quote, escape, seg_start, tmpl_stack = start, '', False, -1, []
    while idx < end:
        ch = text[idx]
        if escape:
            escape = False
            idx += 1
            continue
        if quote:
            if ch == '\\':
                escape = True
            elif quote == '`' and ch == '$' and idx + 1 < end and text[idx + 1] == '{':
                if seg_start >= 0:
                    yield text[seg_start:idx], seg_start
                    seg_start = -1
                tmpl_stack.append(1)
                quote = ''
                idx += 2
                continue
            elif ch == quote:
                if seg_start >= 0:
                    yield text[seg_start:idx], seg_start
                    seg_start = -1
                quote = ''
        else:
            if ch in ('"', "'", '`'):
                quote = ch
                seg_start = idx + 1
            elif tmpl_stack:
                if ch == '{':
                    tmpl_stack[-1] += 1
                elif ch == '}':
                    tmpl_stack[-1] -= 1
                    if tmpl_stack[-1] == 0:
                        tmpl_stack.pop()
                        quote = '`'
                        seg_start = idx + 1
        idx += 1


def iter_class_attr_spans(text, suffix):
    is_jsx = suffix in ('.tsx', '.jsx')
    for m in CLASS_ATTR_START.finditer(text):
        if is_jsx and in_js_string_on_line(text, m.start()):
            continue
        if m.group(1) is not None:
            yield m.group(1), m.start(1)
            continue
        at = m.end()
        if at >= len(text):
            continue
        ch = text[at]
        if ch in ('"', "'"):
            pos = at + 1
            while pos < len(text) and text[pos] != ch:
                if text[pos] == '\\':
                    pos += 2
                else:
                    pos += 1
            if pos < len(text):
                yield text[at + 1:pos], at + 1
        elif ch == '{':
            end = brace_end(text, at)
            if end > at + 1:
                yield from iter_expr_string_spans(text, at + 1, end - 1)


def check_tailwind_motion(text, suffix, path, raw, motion_budget, dur_locs, ease_locs, collect_tokens):
    results = []
    for span_text, span_offset in iter_class_attr_spans(text, suffix):
        for m in TW_MOTION_TIME.finditer(span_text):
            kind = m.group(1)
            if m.group(2) is not None:
                ms = float(m.group(2))
                lit = f'{kind}-{m.group(2)}'
            else:
                raw_time = m.group(3)
                lit = f'{kind}-[{raw_time}]'
                if raw_time.endswith('ms'):
                    ms = float(raw_time[:-2])
                else:
                    ms = float(raw_time[:-1]) * 1000.0
            at = span_offset + m.start(1)
            if motion_budget is not None and ms > motion_budget:
                results.append(('motion-over-budget', at, f'{lit} ({format_ms(ms)} > {motion_budget}ms budget)'))
            if collect_tokens and kind == 'duration' and ms > 0:
                record_token(dur_locs, format_ms(ms), path, raw, at)
        if collect_tokens:
            for m in TW_MOTION_EASE.finditer(span_text):
                at = span_offset + m.start(1)
                if m.group(2) is not None:
                    inner = m.group(2).replace('_', ' ')
                    cb = CUBIC_BEZIER.search(inner)
                    if cb:
                        record_token(ease_locs, f'tw:{norm_cubic_bezier(*cb.groups())}', path, raw, at)
                else:
                    record_token(ease_locs, f'tw:{m.group(1).lower()}', path, raw, at)
    return results


def in_js_string_on_line(text, pos):
    line_start = text.rfind('\n', 0, pos) + 1
    quote, escape = '', False
    for idx in range(line_start, pos):
        ch = text[idx]
        if escape:
            escape = False
        elif quote:
            if ch == '\\':
                escape = True
            elif ch == quote:
                quote = ''
        elif ch in ('"', "'", '`'):
            prev = text[idx - 1] if idx > line_start else ''
            if not prev or not (prev.isalnum() or prev == '_'):
                quote = ch
    return bool(quote)


def brace_end(text, start, end=None):
    limit = len(text) if end is None else end
    depth, quote, escape, tmpl_stack, at = 0, '', False, [], start
    while at < limit:
        ch = text[at]
        if escape:
            escape = False
        elif quote:
            if ch == '\\':
                escape = True
            elif quote == '`' and ch == '$' and at + 1 < limit and text[at + 1] == '{':
                tmpl_stack.append(depth)
                quote = ''
                depth += 1
                at += 2
                continue
            elif ch == quote:
                quote = ''
        elif ch in ('"', "'", '`'):
            quote = ch
        elif ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if tmpl_stack and depth == tmpl_stack[-1]:
                tmpl_stack.pop()
                quote = '`'
            elif depth == 0:
                return at + 1
        at += 1
    return -1


def enclosing_brace_start(text, pos):
    depth, at = 0, pos - 1
    while at >= 0:
        ch = text[at]
        if ch == '}':
            depth += 1
        elif ch == '{':
            if depth == 0:
                return at
            depth -= 1
        at -= 1
    return -1


def split_object_levels(obj_text, base_offset):
    """Return top-level text (nested {...} blanked) and list of immediate child (start, end) spans."""
    out = list(obj_text)
    children, depth, quote, escape, child_start = [], 0, '', False, -1
    for idx, ch in enumerate(obj_text):
        if escape:
            escape = False
        elif quote:
            if ch == '\\':
                escape = True
            elif ch == quote:
                quote = ''
        elif ch in ('"', "'", '`'):
            quote = ch
        elif ch == '{':
            if depth == 1:
                child_start = idx
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 1 and child_start >= 0:
                children.append((base_offset + child_start, base_offset + idx + 1))
                child_start = -1
        if depth >= 2 and out[idx] != '\n':
            out[idx] = ' '
    return ''.join(out), children


def spring_settle_seconds(stiffness, damping, mass):
    disc = damping * damping - 4.0 * stiffness * mass
    if disc < 0:
        return 8.0 * mass / damping
    p_slow = (2.0 * stiffness) / (damping + math.sqrt(disc))
    return 4.0 / p_slow if p_slow > 0 else 0.0


def check_js_motion(text, path, raw, motion_budget, dur_locs, ease_locs, collect_tokens):
    results, seen, queue = [], set(), []
    for m in JS_TRANSITION_START.finditer(text):
        if in_js_string_on_line(text, m.start()):
            continue
        open_idx = m.end() - 1
        close_idx = brace_end(text, open_idx)
        if close_idx > open_idx and (open_idx, close_idx) not in seen:
            seen.add((open_idx, close_idx))
            queue.append((open_idx, close_idx, True, False))
    for m in JS_TYPE_SPRING.finditer(text):
        if in_js_string_on_line(text, m.start()):
            continue
        open_idx = enclosing_brace_start(text, m.start())
        if open_idx < 0:
            continue
        close_idx = brace_end(text, open_idx)
        if close_idx > m.end() and (open_idx, close_idx) not in seen:
            seen.add((open_idx, close_idx))
            queue.append((open_idx, close_idx, False, False))

    while queue:
        obj_start, obj_end, is_transition_ctx, parent_infinite = queue.pop(0)
        top_text, children = split_object_levels(text[obj_start:obj_end], obj_start)
        is_spring = bool(JS_TYPE_SPRING.search(top_text))
        is_infinite = bool(JS_REPEAT_INF.search(top_text)) or (
            parent_infinite and bool(JS_INHERIT_TRUE.search(top_text)) and not JS_REPEAT_FINITE.search(top_text)
        )
        if is_transition_ctx:
            for child_start, child_end in children:
                if (child_start, child_end) not in seen:
                    seen.add((child_start, child_end))
                    queue.append((child_start, child_end, True, is_infinite))
        if not is_transition_ctx and not is_spring:
            continue
        has_duration_key = bool(re.search(r'(?<![\w$.])(?:duration|visualDuration)\s*:', top_text))
        for m in JS_TIME_PROP.finditer(top_text):
            kind, sec_str = m.group(1), m.group(2)
            sec = float(sec_str)
            at = obj_start + m.start()
            if sec >= MOTION_UNITS_SUSPECT_SEC:
                if motion_budget is not None and not is_infinite:
                    results.append(('motion-units-suspect', at,
                                    f'{m.group(0)}: value >= 20 s; Motion durations are seconds - check units'))
                continue
            ms = sec * 1000.0
            if motion_budget is not None and not is_infinite and ms > motion_budget:
                results.append(('motion-over-budget', at,
                                f'{m.group(0)} ({format_ms(ms)} > {motion_budget}ms budget)'))
            if collect_tokens and kind in ('duration', 'visualDuration') and ms > 0:
                record_token(dur_locs, format_ms(ms), path, raw, at)
        if is_spring and not has_duration_key and not is_infinite and motion_budget is not None:
            stiff_key = re.search(r'(?<![\w$.])stiffness\s*:', top_text)
            stiff_m = JS_STIFFNESS.search(top_text) if stiff_key else None
            damp_key = re.search(r'(?<![\w$.])damping\s*:', top_text)
            damp_m = JS_DAMPING.search(top_text) if damp_key else None
            mass_key = re.search(r'(?<![\w$.])mass\s*:', top_text)
            mass_m = JS_MASS.search(top_text) if mass_key else None
            if (not stiff_key or stiff_m) and (not damp_key or damp_m) and (not mass_key or mass_m):
                stiffness = float(stiff_m.group(1)) if stiff_m else DEFAULT_SPRING_STIFFNESS
                damping = float(damp_m.group(1)) if damp_m else DEFAULT_SPRING_DAMPING
                mass = float(mass_m.group(1)) if mass_m else DEFAULT_SPRING_MASS
                if damping > 0 and stiffness > 0 and mass > 0:
                    settle_ms = spring_settle_seconds(stiffness, damping, mass) * 1000.0
                    if settle_ms > motion_budget:
                        results.append(('spring-settle-over-budget', obj_start,
                                        f'~{format_ms(settle_ms)} settle (stiffness {fmt_num(stiffness)}, '
                                        f'damping {fmt_num(damping)}, mass {fmt_num(mass)} > {motion_budget}ms budget)'))
        if collect_tokens:
            for m in JS_EASE_ARRAY.finditer(top_text):
                record_token(ease_locs, norm_cubic_bezier(*m.groups()), path, raw, obj_start + m.start())
            for m in JS_EASE_STR.finditer(top_text):
                raw_ease = m.group(2)
                low = raw_ease.lower()
                if low.startswith('cubic-bezier('):
                    cb = CUBIC_BEZIER.search(raw_ease)
                    if cb:
                        record_token(ease_locs, norm_cubic_bezier(*cb.groups()), path, raw, obj_start + m.start())
                elif low.startswith('steps('):
                    st = CSS_STEPS_FN.search(raw_ease)
                    if st:
                        record_token(ease_locs, f'steps({norm_fn_args(st.group(1))})', path, raw, obj_start + m.start())
                elif low.startswith('linear('):
                    ln = CSS_LINEAR_FN.search(raw_ease)
                    if ln:
                        record_token(ease_locs, f'linear({norm_fn_args(ln.group(1))})', path, raw, obj_start + m.start())
                else:
                    record_token(ease_locs, JS_EASE_MAP.get(raw_ease, low), path, raw, obj_start + m.start())
    return results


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
    motion_fields = {}
    for key in ('motion_durations', 'motion_easings'):
        if key in data:
            val = data[key]
            if not isinstance(val, list) or not all(isinstance(item, str) for item in val):
                raise ValueError(f'Invalid baseline field {key!r} in {path}')
            motion_fields[key] = set(val)
        else:
            motion_fields[key] = None
    return set(data['font_families']), set(data['border_radii']), motion_fields['motion_durations'], motion_fields['motion_easings']


def validate_save_baseline(path_str):
    target = Path(path_str)
    if target.is_symlink():
        raise ValueError(f'Refusing to write baseline to symlink: {target}')
    if target.exists() and target.is_dir():
        raise ValueError(f'Baseline target is a directory: {target}')
    if not target.parent.is_dir():
        raise ValueError(f'Baseline parent directory does not exist: {target.parent}')
    return target


def write_baseline(target, font_locs, radius_locs, dur_locs, ease_locs):
    payload = json.dumps({
        'schema_version': 1,
        'font_families': sorted(font_locs),
        'border_radii': sorted(radius_locs),
        'motion_durations': sorted(dur_locs),
        'motion_easings': sorted(ease_locs),
    }, indent=2) + '\n'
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


def apply_baseline(base_data, font_locs, radius_locs, dur_locs, ease_locs, findings):
    base_fonts, base_radii, base_durs, base_eases = base_data
    added_fonts = sorted(font_locs.keys() - base_fonts)
    added_radii = sorted(radius_locs.keys() - base_radii)
    for val in added_fonts:
        findings.append(finding('font-family-drift', *font_locs[val], val))
    for val in added_radii:
        findings.append(finding('radius-scale-drift', *radius_locs[val], val))
    drift = {'added_font_families': added_fonts, 'added_border_radii': added_radii, 'total_non_pill_radii': len(radius_locs)}
    if base_durs is not None:
        added_durs = sorted(dur_locs.keys() - base_durs)
        for val in added_durs:
            findings.append(finding('motion-token-drift', *dur_locs[val], val))
        drift['added_motion_durations'] = added_durs
    if base_eases is not None:
        added_eases = sorted(ease_locs.keys() - base_eases)
        for val in added_eases:
            findings.append(finding('motion-token-drift', *ease_locs[val], val))
        drift['added_motion_easings'] = added_eases
    return drift


def check(paths, hygiene=False, check_assets=False, max_image_kib=400, save_baseline=None, baseline=None, motion_budget=None):
    if type(max_image_kib) is not int or max_image_kib < 1:
        raise ValueError('--max-image-kib must be >= 1')
    if motion_budget is not None and (type(motion_budget) is not int or motion_budget < 1):
        raise ValueError('--motion-budget must be >= 1')
    base_data = load_baseline(baseline) if baseline is not None else None
    save_target = validate_save_baseline(save_baseline) if save_baseline is not None else None
    collect_motion = base_data is not None or save_target is not None
    run_motion = motion_budget is not None or collect_motion
    base_motion_active = base_data is not None and (base_data[2] is not None or base_data[3] is not None)
    findings, counts, scanned, assets_checked, skipped = [], Counter(), 0, 0, []
    font_locs, radius_locs, dur_locs, ease_locs, animates, respects = {}, {}, {}, {}, None, False
    reveal_candidates, has_noscript_override = [], False
    exclude_ext = RASTER_EXTS if check_assets else ()
    source_exts = (MARKUP | STYLES | SCRIPTS) if motion_budget is not None else (MARKUP | STYLES)
    for path in walk_files(paths, skipped, source_exts, is_source=True, exclude_ext=exclude_ext):
        scanned += 1
        raw = path.read_text(errors='replace')
        suffix = path.suffix.lower()
        text = clean_source(raw, suffix)
        if suffix in SCRIPTS:
            results = check_js_motion(text, path, raw, motion_budget, dur_locs, ease_locs, collect_motion)
            findings += [finding(rule, path, line_of(raw, at), value) for rule, at, value in results]
            continue
        results = check_styles(text) if suffix in STYLES else check_markup(text)
        if hygiene and suffix in MARKUP:
            results += check_hygiene(text, suffix)
            if NOSCRIPT_OPACITY_RESET.search(blank_elements(text, 'script')):
                has_noscript_override = True
        css_text = text if suffix in STYLES else (style_blocks(text) if suffix in EMBEDDED_STYLE else '')
        if suffix in EMBEDDED_STYLE:
            results += check_styles(css_text)
        if hygiene and css_text:
            for at, val in check_reveal_css(css_text):
                reveal_candidates.append((path, line_of(raw, at), val))
        if css_text and collect_motion:
            extract_style_tokens(css_text, path, raw, font_locs, radius_locs)
        if run_motion:
            if css_text:
                results += check_css_motion(css_text, path, raw, motion_budget, dur_locs, ease_locs, collect_motion)
            if suffix in MARKUP:
                results += check_tailwind_motion(text, suffix, path, raw, motion_budget, dur_locs, ease_locs, collect_motion)
            if suffix in ('.tsx', '.jsx'):
                results += check_js_motion(text, path, raw, motion_budget, dur_locs, ease_locs, collect_motion)
        if suffix in MARKUP:
            inventory(text, counts)
        findings += [finding(rule, path, line_of(raw, at), value) for rule, at, value in results]
        respects = respects or 'prefers-reduced-motion' in raw or 'useReducedMotion' in raw
        if animates is None and ANIMATES.search(text):
            animates = path
    if motion_budget is None and (save_target is not None or base_motion_active):
        for path in walk_files(paths, [], SCRIPTS, is_source=True, exclude_ext=exclude_ext):
            raw = path.read_text(errors='replace')
            text = clean_source(raw, path.suffix.lower())
            check_js_motion(text, path, raw, None, dur_locs, ease_locs, True)
    if check_assets:
        for asset in walk_files(paths, skipped, RASTER_EXTS, is_source=False):
            assets_checked += 1
            findings += check_asset_file(asset, max_image_kib)
    if not scanned and not assets_checked:
        raise ValueError('No interface source found, so nothing was checked')
    if animates and not respects:
        findings.append(finding('reduced-motion-missing', animates, 1, 'animation found, and prefers-reduced-motion appears nowhere'))
    if hygiene and reveal_candidates and not has_noscript_override:
        for r_path, r_line, r_val in reveal_candidates:
            findings.append(finding('reveal-no-fallback', r_path, r_line, r_val))
    if save_target is not None:
        write_baseline(save_target, font_locs, radius_locs, dur_locs, ease_locs)
    baseline_drift = apply_baseline(base_data, font_locs, radius_locs, dur_locs, ease_locs, findings) if base_data is not None else None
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
    parser.add_argument('--motion-budget', type=int, default=None,
                        help='warn on one-shot motion durations/delays above this budget in ms')
    parser.add_argument('--save-baseline', help='write normalized CSS font-family, border-radius and motion token baseline JSON')
    parser.add_argument('--baseline', help='compare normalized CSS font-family, border-radius and motion tokens against baseline JSON')
    options = parser.parse_args()
    try:
        report = check(options.paths, hygiene=options.hygiene, check_assets=options.check_assets,
                       max_image_kib=options.max_image_kib, save_baseline=options.save_baseline,
                       baseline=options.baseline, motion_budget=options.motion_budget)
    except (OSError, ValueError) as error:
        print(f'ui_check: {error}', file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 1 if report['errors'] else 0


if __name__ == '__main__':
    sys.exit(main())
