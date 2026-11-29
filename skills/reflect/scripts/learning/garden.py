"""Read-only memory gardening: propose revise, merge or forget; never edits."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import re

from .schema import Error, require

TICKED = re.compile(r'`([^`\n]+)`')
BARE = re.compile(r'(?<![\w/.:~-])((?:[\w.-]+/)+[\w.-]+)')
EXTENSION = re.compile(r'\.[A-Za-z][A-Za-z0-9]{0,5}$')
WORDS = re.compile(r'[a-z0-9]+')
INACTIVE = {'archived', 'superseded'}
MAX_HOPS = 40
MAX_MERGES = 200
MAX_COMPARISONS = 2_000_000


def clean(token):
    token = token.strip().rstrip('.,;:)')
    if not token or ' ' in token or '://' in token or token.startswith(('-', '~', '$', '/', '\\')) or ':' in token[:3]:
        return None
    if any(c in token for c in '*?<>{}()=|') or '..' in token.split('/'):
        return None
    return token


def named_paths(text):
    found = []
    for token in TICKED.findall(text):
        token = clean(token)
        if token and ('/' in token or EXTENSION.search(token)):
            found.append(token)
    for token in BARE.findall(TICKED.sub(' ', text)):
        token = clean(token)
        if token and not token.startswith('//'):
            found.append(token)
    return sorted(set(found))


def check_inside(root, name):
    """'missing', 'present' or 'unchecked' for `name` under `root`.

    Each component is checked before it is followed: a symlink's declared target must
    stay inside `root`, so no path outside it is ever queried. An escape, a loop or too
    many hops is 'unchecked': the lesson's path is outside what this run may check.
    """
    current, parts, hops = root, list(Path(name).parts), 0
    while parts:
        part = parts.pop(0)
        if part in ('', '.'):
            continue
        if part == '..':
            current = current.parent
            if not current.is_relative_to(root):
                return 'unchecked'
            continue
        candidate = current / part
        if not os.path.lexists(candidate):
            return 'missing'
        if os.path.islink(candidate):
            hops += 1
            link = Path(os.readlink(candidate))
            if hops > MAX_HOPS:
                return 'unchecked'
            if link.is_absolute():
                if not link.is_relative_to(root):
                    return 'unchecked'
                parts = list(link.relative_to(root).parts) + parts
                current = root
            else:
                parts = list(link.parts) + parts
            continue
        current = candidate
    return 'present'


def path_status(record, target):
    """(missing, unchecked) paths a lesson names, relative to the target."""
    text = f"{record['title']}\n{record['statement']}"
    root = Path(os.path.realpath(target))
    found = {name: check_inside(root, name) for name in named_paths(text)}
    return ([n for n, s in found.items() if s == 'missing'], [n for n, s in found.items() if s == 'unchecked'])


def word_set(record):
    return frozenset(WORDS.findall(f"{record['title']} {record['statement']}".lower()))


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


def parse_time(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(timezone.utc)


def stale(record, days, today):
    stamp = record.get('updated_at') or record.get('created_at')
    return bool(stamp) and today - parse_time(stamp) > timedelta(days=days)


def proposal(action, ids, reason):
    return {'action': action, 'ids': ids, 'reason': reason}


def garden(records, target=None, stale_days=180, threshold=0.8, today=None):
    require(stale_days >= 1 and 0 < threshold <= 1, 'Invalid garden limits')
    today = today or datetime.now(timezone.utc)
    live = sorted((r for r in records if r['status'] not in INACTIVE), key=lambda r: r['id'])
    out = []
    for record in live:
        if target is not None:
            gone, unchecked = path_status(record, target)
            if gone:
                out.append(proposal('revise', [record['id']], 'names paths missing from the target: ' + ', '.join(gone)))
            if unchecked:
                out.append(proposal('note', [record['id']], 'not checked, outside the target or a link loop: '
                                    + ', '.join(unchecked)))
        if stale(record, stale_days, today):
            out.append(proposal('forget', [record['id']], f'not updated for over {stale_days} days; revise if still true'))
    out += merge_groups(live, threshold)
    return out


def merge_groups(live, threshold):
    """One merge proposal per group of near-duplicates, at most MAX_MERGES groups."""
    sets = [(r['id'], word_set(r)) for r in live]
    placed, groups, budget = set(), [], MAX_COMPARISONS
    for i, (a, wa) in enumerate(sets):
        if a in placed:
            continue
        rest = [(b, wb) for b, wb in sets[i + 1:] if b not in placed]
        if len(rest) > budget:
            found = [proposal('merge', g, f'near-duplicate wording (Jaccard >= {threshold})') for g in groups]
            return found + [proposal('note', [], f'stopped after {MAX_COMPARISONS} comparisons; '
                                     f'{len(sets) - i} records not compared')]
        budget -= len(rest)
        group = [a] + [b for b, wb in rest if jaccard(wa, wb) >= threshold]
        if len(group) > 1:
            placed.update(group)
            groups.append(group)
            if len(groups) == MAX_MERGES:
                return [proposal('merge', g, f'near-duplicate wording (Jaccard >= {threshold})') for g in groups] + [
                    proposal('note', [], f'stopped after {MAX_MERGES} groups; garden again after merging these')]
    return [proposal('merge', g, f'near-duplicate wording (Jaccard >= {threshold})') for g in groups]


def run(memory, target, stale_days, threshold):
    if target is not None:
        target = Path(target)
        require(target.is_dir(), 'Target checkout not found')
    with memory.transaction():
        ids = [row[0] for row in memory.conn.execute('SELECT id FROM data.records ORDER BY id')]
        records = [memory._get(rid) for rid in ids]
    found = garden(records, target, stale_days, threshold)
    return {'read_only': True, 'checked': len(records), 'proposals': found,
            'next': 'Apply only with the user\'s approval, through update, archive or forget.'}
