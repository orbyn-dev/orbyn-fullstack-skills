"""Read-only memory gardening: propose revise, merge or forget; never edits."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re

from .schema import Error, require

TICKED = re.compile(r'`([^`\n]+)`')
BARE = re.compile(r'(?<![\w/.:~-])((?:[\w.-]+/)+[\w.-]+)')
EXTENSION = re.compile(r'\.[A-Za-z][A-Za-z0-9]{0,5}$')
WORDS = re.compile(r'[a-z0-9]+')
INACTIVE = {'archived', 'superseded'}


def clean(token):
    token = token.strip().rstrip('.,;:)')
    if not token or ' ' in token or token.startswith(('-', 'http', '~', '$', '/', '\\')) or ':' in token[:3]:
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


def missing_paths(record, target):
    text = f"{record['title']}\n{record['statement']}"
    root = Path(target).resolve()
    missing = []
    for name in named_paths(text):
        path = (root / name).resolve()
        if path.is_relative_to(root) and not path.exists():
            missing.append(name)
    return missing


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
            gone = missing_paths(record, target)
            if gone:
                out.append(proposal('revise', [record['id']], 'names paths missing from the target: ' + ', '.join(gone)))
        if stale(record, stale_days, today):
            out.append(proposal('forget', [record['id']], f'not updated for over {stale_days} days; revise if still true'))
    sets = [(r['id'], word_set(r)) for r in live]
    for i, (a, wa) in enumerate(sets):
        for b, wb in sets[i + 1:]:
            if jaccard(wa, wb) >= threshold:
                out.append(proposal('merge', [a, b], f'near-duplicate wording (Jaccard >= {threshold})'))
    return out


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
