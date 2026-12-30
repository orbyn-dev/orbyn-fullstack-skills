"""Suggest the first available task in a priority-ordered local JSON snapshot."""
from graphlib import CycleError, TopologicalSorter
import json
import sys


def read_snapshot(stream):
    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError('duplicate task field')
        return fields

    return json.load(stream, object_pairs_hook=unique_fields)


def valid_id(value):
    return isinstance(value, str) and value and value.strip() == value


def select(rows):
    if not isinstance(rows, list):
        raise ValueError('expected a priority-ordered list')
    tasks = {}
    graph = TopologicalSorter()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'id', 'state', 'claim', 'needs'}:
            raise ValueError('expected id, state, claim and needs')
        key, state, claim, needs = (row[k] for k in ('id', 'state', 'claim', 'needs'))
        if not valid_id(key) or key in tasks:
            raise ValueError('invalid or repeated task ID')
        if state not in ('open', 'done', 'blocked', 'unknown') or claim not in ('free', 'held', 'unknown'):
            raise ValueError('invalid state or claim')
        if needs is not None and (not isinstance(needs, list) or not all(map(valid_id, needs))):
            raise ValueError('expected dependency IDs or null')
        tasks[key] = row
        if state != 'done':
            graph.add(key, *(needs or []))

    result = {'candidate': None, 'held': {}, 'cycle': []}
    try:
        graph.prepare()
    except CycleError as error:
        result['cycle'] = error.args[1]
    for key, row in tasks.items():
        if row['state'] == 'done':
            continue
        reasons = []
        if row['state'] != 'open':
            reasons.append(row['state'])
        if row['claim'] != 'free':
            reasons.append('claim ' + row['claim'])
        if row['needs'] is None:
            reasons.append('dependencies unknown')
        else:
            for dependency in row['needs']:
                state = tasks.get(dependency, {}).get('state', 'unknown')
                if state != 'done':
                    reasons.append(f'{dependency} {state}')
        if reasons:
            result['held'][key] = reasons
        elif result['candidate'] is None:
            result['candidate'] = key
    return result


if __name__ == '__main__':
    try:
        print(json.dumps(select(read_snapshot(sys.stdin))))
    except ValueError as error:
        sys.exit(str(error))
