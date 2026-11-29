#!/usr/bin/env python3
"""Report how healthy each pinned upstream source is, from our own records and offline.

Per source: pins, skills using it, adapted entries versus reviewed-only entries, the latest date
in its records and a recommendation: re-review, consider dropping or keep. It suggests only;
dropping a source stays the owner's call. Reuses the pin readers in upstream_watch.py.
"""
import argparse
import datetime
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from upstream_watch import REPOSITORY, REVIEW_LISTS, SOURCE_URL, gather_pins, gather_reviewed

ROOT = Path(__file__).resolve().parents[1]
DATE = re.compile(r'\b(20\d\d-\d\d-\d\d)\b')
DATE_KEYS = ('retrieved_on', 'observed', 'date')
ORDER = {'re-review': 0, 'consider dropping': 1, 'keep': 2}


def slug_of(item):
    match = SOURCE_URL.fullmatch(item.get('source') or '')
    return match[1] if match else None


def dates_in(item):
    """Dates in an entry's relationship text, its changes text or any date-like field."""
    found = []
    for key, value in item.items():
        if key in ('relationship', 'changes') or any(part in key for part in DATE_KEYS):
            found.extend(text for text in DATE.findall(str(value)) if real_date(text))
    return found


def real_date(text):
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def collect(root):
    """slug -> {'skills', 'adapted', 'reviewed', 'dates'} from provenance and snapshots."""
    sources = {}

    def entry(slug):
        return sources.setdefault(slug, {'skills': set(), 'adapted': 0, 'reviewed': 0, 'dates': []})

    for path in sorted((root/'skills').glob('*/references/upstream/*/snapshot.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        item = entry(REPOSITORY.fullmatch(data['repository'])[1])
        item['skills'].add(path.relative_to(root).parts[1])
        item['adapted'] += 1
        item['dates'].extend(dates_in(data))
    skills = json.loads((root/'provenance.json').read_text(encoding='utf-8'))['skills']
    for skill, record in skills.items():
        for item in [record, *record.get('incorporated_material', [])]:
            slug = slug_of(item) if item.get('revision') and item.get('relationship') != 'original' else None
            if slug:
                found = entry(slug)
                found['skills'].add(skill)
                found['adapted'] += 1
                found['dates'].extend(dates_in(item))
        for item in (item for name in REVIEW_LISTS for item in record.get(name, [])):
            slug = slug_of(item)
            if slug:
                found = entry(slug)
                found['skills'].add(skill)
                found['reviewed'] += 1
                found['dates'].extend(dates_in(item))
    return sources


def recommend(adapted, reviewed, age, stale_days):
    if not adapted and reviewed:
        return 'consider dropping'
    if age is None or age > stale_days:
        return 're-review'
    return 'keep'


def report(root, today, stale_days):
    sources = collect(root)
    pins = gather_pins(root)
    for slug in gather_reviewed(root):
        sources.setdefault(slug, {'skills': set(), 'adapted': 0, 'reviewed': 0, 'dates': []})
    rows = []
    for slug, item in sources.items():
        latest = max(item['dates'], default=None)
        age = (today - datetime.date.fromisoformat(latest)).days if latest else None
        rows.append({'source': slug, 'pins': sum(pin.slug == slug for pin in pins),
                     'skills': sorted(item['skills']), 'adapted': item['adapted'], 'reviewed_only': item['reviewed'],
                     'latest_date': latest, 'days_since': age,
                     'recommendation': recommend(item['adapted'], item['reviewed'], age, stale_days)})
    return sorted(rows, key=lambda row: (ORDER[row['recommendation']], -(row['days_since'] or 0), row['source']))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=ROOT, help='library root (default: this library)')
    parser.add_argument('--today', type=datetime.date.fromisoformat, default=datetime.date.today())
    parser.add_argument('--stale-days', type=int, default=60)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    rows = report(args.root, args.today, args.stale_days)
    counts = {name: sum(row['recommendation'] == name for row in rows) for name in ORDER}
    if args.json:
        print(json.dumps({'today': args.today.isoformat(), 'stale_days': args.stale_days,
                          'summary': counts, 'sources': rows}, indent=2))
        return 0
    print(f"{'recommendation':<18}{'source':<40}{'pins':>5}{'skills':>7}{'adapted':>8}{'reviewed':>9}{'latest':>12}{'days':>6}")
    for row in rows:
        print(f"{row['recommendation']:<18}{row['source']:<40}{row['pins']:>5}{len(row['skills']):>7}"
              f"{row['adapted']:>8}{row['reviewed_only']:>9}{row['latest_date'] or '-':>12}"
              f"{'-' if row['days_since'] is None else row['days_since']:>6}")
    print(f"{len(rows)} sources: " + ', '.join(f'{n} {name}' for name, n in counts.items()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
