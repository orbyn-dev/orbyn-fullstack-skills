#!/usr/bin/env python3
"""Preview and save opt-in preferences for workspace runtime capabilities."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import sys

from workspace_runtime import atomic_json, checked_path, store_lock


SCHEMA = 1
CAPABILITIES = {
    'pinned-runtime': 'Run new workspace tasks through the version-pinned runtime',
}


def valid_name(name):
    return isinstance(name, str) and bool(name.strip())


def valid_choices(choices):
    return isinstance(choices, dict) and all(
        valid_name(name) and type(value) is bool for name, value in choices.items())


def read_record(path):
    def unique(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError(f'Preferences contain a duplicate field: {path}')
        return fields

    checked_path(path)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f'Expected a regular preferences file: {path}')
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)


def valid_shape(record, fields):
    return (isinstance(record, dict) and set(record) == {'schema_version', *fields}
            and type(record['schema_version']) is int and record['schema_version'] == SCHEMA)


def load(path, scope):
    """Parse only the fields belonging to a scope. Missing files use defaults."""
    field = 'disable' if scope == 'repository' else 'capabilities'
    default = [] if scope == 'repository' else {}
    if path is None:
        return default
    try:
        record = read_record(path)
    except FileNotFoundError:
        return default
    if not valid_shape(record, (field,)):
        raise ValueError(f'Incompatible {scope} preferences: {path}')
    entries = record[field]
    if scope == 'repository':
        valid = isinstance(entries, list) and all(valid_name(entry) for entry in entries)
    else:
        valid = valid_choices(entries)
    if not valid:
        raise ValueError(f'Invalid {scope} capabilities: {path}')
    return entries


def effective(shared, host, disabled):
    return {
        capability: capability not in disabled and host.get(capability, shared.get(capability, False))
        for capability in CAPABILITIES
    }


class Preferences:
    def __init__(self, host_dir, shared=None, repository=None):
        self.host_dir = Path(host_dir).absolute()
        self.host = self.host_dir / 'preferences.json'
        self.backup = self.host_dir / 'preferences.backup.json'
        self.pending = self.host_dir / 'preferences.pending.json'
        self.shared = Path(shared).absolute() if shared else None
        self.repository = Path(repository).absolute() if repository else None
        if {self.host, self.backup, self.pending} & {self.shared, self.repository}:
            raise ValueError('Select separate host and shared or repository preference files')

    def preview(self, proposed=None):
        return self._preview(self._layers(), proposed)

    def _layers(self):
        self._require_distinct_files()
        return load(self.shared, 'shared'), load(self.host, 'host'), load(self.repository, 'repository')

    def _require_distinct_files(self):
        policy_files = [path for path in (self.shared, self.repository) if path is not None]
        for path in (self.host, self.backup, self.pending):
            for policy in policy_files:
                try:
                    if checked_path(path).samefile(checked_path(policy)):
                        raise ValueError('Select separate host and shared or repository preference files')
                except FileNotFoundError:
                    continue

    @staticmethod
    def _preview(state, proposed):
        proposed = {} if proposed is None else proposed
        if not valid_choices(proposed) or proposed.keys() - CAPABILITIES.keys():
            raise ValueError('Select valid choices for supported capabilities')
        shared, host, disabled = state
        layers = json.dumps([shared, host, sorted(set(disabled))], sort_keys=True).encode('utf-8')
        return {'settings_digest': hashlib.sha256(layers).hexdigest(),
                'pending': [name for name in CAPABILITIES if name not in host],
                'before': effective(shared, host, disabled),
                'after': effective(shared, {**host, **proposed}, disabled),
                'proposed_host_choices': dict(proposed)}

    def save(self, before, choices, *, revise=None):
        if self.preview(choices) != before:
            raise ValueError('Preferences changed during setup. Open a fresh preview.')
        if not choices:
            return False
        checked_path(self.host_dir, missing=True).mkdir(mode=0o700, parents=True, exist_ok=True)
        with store_lock(checked_path(self.host_dir)):
            state = self._layers()
            if self._preview(state, choices) != before:
                raise ValueError('Preferences changed during setup. Open a fresh preview.')
            self._recover_save()
            _, current, _ = state
            if revise is not None:
                if choices.keys() != {revise} or revise not in current:
                    raise ValueError('Revise one saved local choice at a time')
                if choices[revise] == current[revise]:
                    return False
            elif choices.keys() & current.keys():
                raise ValueError('These capabilities already have local choices')
            load(self.backup, 'host')
            updated = {**current, **choices}
            pending = {'schema_version': SCHEMA, 'before': current, 'after': updated}
            if revise is not None:
                pending['revised'] = revise
            atomic_json(checked_path(self.pending, missing=True), pending)
            self.write(self.host, updated)
            self._recover_save()
            return True

    def _recover_save(self):
        """Finalize the previous choices only when the matching host save committed."""
        try:
            pending = read_record(self.pending)
        except FileNotFoundError:
            return
        revision = isinstance(pending, dict) and 'revised' in pending
        fields = ('before', 'after', 'revised') if revision else ('before', 'after')
        if (not valid_shape(pending, fields)
                or not all(valid_choices(pending[key]) for key in ('before', 'after'))
                or pending['before'] == pending['after']):
            raise ValueError('Incompatible pending preferences save')
        before, after = pending['before'], pending['after']
        if revision:
            name = pending['revised']
            if (not valid_name(name) or before.keys() != after.keys()
                    or {key for key in before if before[key] != after[key]} != {name}):
                raise ValueError('Incompatible pending preferences revision')
        elif not before.items() <= after.items():
            raise ValueError('Incompatible pending preferences save')
        current = load(self.host, 'host')
        if current == pending['after']:
            load(self.backup, 'host')
            self.write(self.backup, pending['before'])
        elif current != pending['before']:
            raise ValueError('Host preferences differ from both states of the interrupted save')
        self.pending.unlink()

    def restore(self):
        with store_lock(checked_path(self.host_dir)):
            self._require_distinct_files()
            self._recover_save()
            checked_path(self.backup)
            previous = load(self.backup, 'host')
            load(self.host, 'host')
            self.write(self.host, previous)

    @staticmethod
    def write(path, choices):
        checked_path(path, missing=True)
        atomic_json(path, {'schema_version': SCHEMA, 'capabilities': choices})

    def setup(self, prompt, show, *, revise=None):
        """Offer new capabilities or one expressly selected saved choice."""
        def answer_to(message):
            answer = prompt(message)
            return '' if answer is None else answer.strip().lower()

        initial = self.preview()
        if revise is not None and (revise not in CAPABILITIES or revise in initial['pending']):
            raise ValueError('Select a saved local choice to revise')
        names = initial['pending'] if revise is None else (revise,)
        choices = {}
        try:
            for name in names:
                answer = answer_to(f'{CAPABILITIES[name]}? [y/n/skip] ')
                if answer in ('y', 'n'):
                    choices[name] = answer == 'y'
            if not choices:
                return 'unchanged'
            preview = self.preview(choices)
            if preview['settings_digest'] != initial['settings_digest']:
                raise ValueError('Preferences changed during setup. Open a fresh preview.')
            show(preview)
            if answer_to('Save these local choices? [y/N] ') != 'y':
                return 'unchanged'
        except EOFError:
            return 'unchanged'
        return 'saved' if self.save(preview, choices, revise=revise) else 'unchanged'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host-dir', required=True, help='Operator-owned local preferences directory')
    parser.add_argument('--shared', help='Optional portable owner preferences JSON')
    parser.add_argument('--repository', help='Optional repository restrictions JSON')
    parser.add_argument('--revise', choices=CAPABILITIES, help='Revisit one saved local choice during setup')
    parser.add_argument('command', choices=('preview', 'setup', 'restore'))
    args = parser.parse_args(argv)
    if args.revise is not None and args.command != 'setup':
        parser.error('--revise requires setup')
    try:
        preferences = Preferences(args.host_dir, args.shared, args.repository)
        if args.command == 'setup':
            result = preferences.setup(input, lambda preview: print(json.dumps(preview, indent=2)),
                                       revise=args.revise)
            print(result)
        elif args.command == 'restore':
            preferences.restore()
        else:
            print(json.dumps(preferences.preview(), indent=2))
    except (OSError, ValueError) as error:
        print(f'Preferences: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
