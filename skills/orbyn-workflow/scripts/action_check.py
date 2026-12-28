#!/usr/bin/env python3
"""Compare an intended external operation with fresh scope and readback. Never execute it."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

from check_handoff import LOCAL, fields, validate


def timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)', value):
        raise ValueError('Expected an absolute timestamp')
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def matches(actual, expected):
    # JSON booleans must never compare equal to generation numbers or draft flags.
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def check(record, request, fresh):
    validate(record)
    if record['schema_version'] != 3 or record['status'] != 'in_progress':
        raise ValueError('Expected an active v3 handoff')
    contract = record['contract']
    action = contract['next']
    fields(request, ['task_id', 'generation', 'kind', 'target', 'revision',
                     'payload_sha256', 'draft'], 'request')
    if (action['kind'] in LOCAL or type(request['generation']) is not int
            or any(request[k] != contract[k] for k in ('task_id', 'generation'))
            or any(request[k] != value for k, value in action.items())
            or not re.fullmatch('[0-9a-f]{64}', request['payload_sha256'])):
        raise ValueError('Mismatched action identity')
    draft = request['draft']
    if action['kind'] in ('create_pr', 'update_pr'):
        if type(draft) is not bool or (not draft and 'ready' not in contract['permitted']):
            raise ValueError('Unexpected PR delivery state')
    elif draft is not None:
        raise ValueError('Unexpected draft flag')

    fields(fresh, ['scope', 'readback'], 'fresh observations')
    scope, observed = fresh['scope'], fresh['readback']
    fields(scope, ['request', 'authorized', 'checked_at', 'expires_at'], 'scope')
    fields(observed, ['request', 'observed_at', 'state', 'pending', 'safe_replay'], 'readback')
    now = datetime.now(timezone.utc)
    if not (timestamp(scope['checked_at']) <= timestamp(observed['observed_at'])
            <= now < timestamp(scope['expires_at'])):
        raise ValueError('Refresh observations')
    if scope['authorized'] is not True or not matches(scope['request'], request):
        raise ValueError('Scope changed')
    if not matches(observed['request'], request) or type(observed['safe_replay']) is not bool:
        raise ValueError('Unbound readback')
    pending = observed['pending']
    if pending is not None and not matches(pending, request):
        raise ValueError('Resolve the earlier operation separately')
    if observed['state'] == 'applied':
        return 'skip'
    if observed['state'] == 'absent' and (pending is None or observed['safe_replay']):
        return 'proceed'
    return 'hold'


def unique_keys(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError('Duplicate field')
    return result


def read(stream):
    raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError('Input exceeds 64 KiB')
    return json.loads(raw, object_pairs_hook=unique_keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('handoff', type=Path)
    parser.add_argument('request', type=Path)
    args = parser.parse_args()
    try:
        with args.handoff.open('rb') as handoff, args.request.open('rb') as request:
            decision = check(read(handoff), read(request), read(sys.stdin.buffer))
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        # Raw errors can include paths or parts of an untrusted request.
        decision = 'hold'
    print(decision)
    return {'proceed': 0, 'hold': 1, 'skip': 3}[decision]


if __name__ == '__main__':
    raise SystemExit(main())
