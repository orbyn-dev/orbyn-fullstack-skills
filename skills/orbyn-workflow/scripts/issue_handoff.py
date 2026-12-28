#!/usr/bin/env python3
"""Prepare one issue body from local JSON snapshots. No network or file writes."""
import argparse
import json
from pathlib import Path
import re
import sys


START = '<!-- orbyn-handoff:start -->'
END = '<!-- orbyn-handoff:end -->'
PRIVATE = re.compile(
    r'file:/{1,3}|(?:^|[\s(`\[=])(?:~/|/(?:Users|home|private|tmp|var|root|mnt)/|[a-z]:[\\/]|\\\\)'
    r'|-----BEGIN .*PRIVATE KEY-----|\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{8,}'
    r'|\b(?:bearer\s+|(?:api[_-]?key|secret|token|password|signature)\s*[:=])|https?://[^/\s]+@',
    re.IGNORECASE | re.MULTILINE,
)


def read_json(path):
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict) or not isinstance(value.get('node_id'), str) or not value['node_id'].strip():
        raise ValueError('Expected a JSON object with a stable node_id')
    return value


def split_body(snapshot):
    body = snapshot['body']
    if body is None:
        body = ''
    if not isinstance(body, str):
        raise ValueError('Expected a text or null issue body')
    if '<!-- orbyn-handoff' not in body:
        return body, None, ''
    if body.count('<!-- orbyn-handoff') != 2 or body.count(START) != 1 or body.count(END) != 1:
        raise ValueError('Ambiguous handoff markers')
    prefix, _, rest = body.partition(START)
    handoff, found, suffix = rest.partition(END)
    if (not found or not handoff.startswith(('\n', '\r\n')) or not handoff.endswith('\n')
            or (prefix and not prefix.endswith('\n')) or (suffix and not suffix.startswith(('\n', '\r\n')))):
        raise ValueError('Expected ordered standalone handoff markers')
    return prefix, handoff, suffix


def prepare(base, current, summary):
    if not base['node_id'] == current['node_id'] == summary['node_id']:
        raise ValueError('Issue identity changed')
    public = summary['public_summary']
    if not isinstance(public, str) or not public.strip() or '<!--' in public or PRIVATE.search(public):
        raise ValueError('Review the public summary for empty text, markers or sensitive data')
    _, old, _ = split_body(base)
    prefix, existing, suffix = split_body(current)
    newline = '\r\n' if '\r\n' in prefix or (existing or '').startswith('\r\n') else '\n'
    desired = newline + newline.join(public.strip().splitlines()) + newline
    if existing == desired:
        return current['body']
    if old != existing:
        raise ValueError('Handoff changed remotely. Reconcile before retrying')
    if existing is None and prefix:
        prefix += newline * 2
    return prefix + START + desired + END + suffix


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--current', type=Path, required=True)
    parser.add_argument('--public-summary', type=Path, required=True)
    args = parser.parse_args()
    try:
        body = prepare(read_json(args.base), read_json(args.current), read_json(args.public_summary))
        sys.stdout.buffer.write(body.encode('utf-8'))
    except (KeyError, ValueError, OSError) as exc:
        parser.exit(1, f'Cannot prepare issue handoff: {exc}\n')


if __name__ == '__main__':
    main()
