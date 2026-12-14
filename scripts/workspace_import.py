"""Bounded, resumable observation and reviewed import of legacy workspace paths."""
from dataclasses import dataclass, field
import argparse
import json
import os
from pathlib import Path
import stat
import sys

from workspace_registry import Held, directory_identity
from workspace_runtime import atomic_json, checked_path, read_json, reject_link, store_lock, worktree_helper


CATEGORIES = {
    'target': 'build-output',
    'dist': 'build-output',
    'build': 'build-output',
    'node_modules': 'dependency-cache',
    '.venv': 'dependency-cache',
    'output': 'evidence',
}
CHECKPOINT_SCHEMA = 2


def canonical_path(path, *, missing=False):
    path = checked_path(Path(os.path.abspath(path)), missing=missing)
    if os.name == 'nt':
        path = path.resolve(strict=not missing)
    elif sys.platform == 'darwin':
        path = Path(worktree_helper().canon(path))
    return checked_path(path, missing=missing)


def selected_roots(roots):
    selected = []
    for root in roots:
        try:
            path = canonical_path(root)
        except (OSError, ValueError):
            path = Path(os.path.abspath(root))
        if any(path.is_relative_to(other) or other.is_relative_to(path) for other in selected):
            raise ValueError('Select distinct, nonoverlapping legacy inventory roots')
        selected.append(path)
    if not selected:
        raise ValueError('Select one or more legacy inventory roots')
    return tuple(map(str, selected))


def state_path(path, roots, kind):
    path = canonical_path(path, missing=True)
    if any(path.is_relative_to(root) for root in map(Path, roots)):
        raise ValueError(f'Place the {kind} outside every selected source root')
    if path.name.casefold() == '.cleanup.lock':
        raise ValueError(f'Use a separate file for the {kind}')
    return path


def classify(path):
    marker = path / '.git'
    try:
        info = marker.lstat()
    except FileNotFoundError:
        return CATEGORIES.get(path.name.casefold())
    reject_link(marker, info)
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise Held('Unrecognized source marker')
    return 'source'


def valid_finding(row):
    return (isinstance(row, dict) and row.keys() == {'category', 'identity'}
            and row['category'] in (*CATEGORIES.values(), 'source')
            and isinstance(row['identity'], str) and bool(row['identity']))


def observation_only(row):
    return (isinstance(row, dict) and row.get('disposition') == 'report-only'
            and valid_finding({key: value for key, value in row.items() if key != 'disposition'}))


def merge_observations(current, observations):
    """Merge report-only metadata atomically in memory before publishing a catalog."""
    if (not isinstance(current, dict) or current.keys() != {'schema_version', 'observations'}
            or type(current['schema_version']) is not int or current['schema_version'] != 1
            or not isinstance(current['observations'], dict)
            or not all(observation_only(row) for row in current['observations'].values())):
        raise Held('Incompatible legacy import catalog')
    rows = current['observations'].copy()
    for name, row in observations.items():
        if not observation_only(row):
            raise Held('Legacy catalog accepts only report-only observations')
        if name in rows and rows[name] != row:
            raise Held(f'Existing legacy observation differs: {name}')
        rows[name] = row
    return {'schema_version': 1, 'observations': rows}, len(rows) - len(current['observations'])


@dataclass
class Inventory:
    """A caller-owned checkpoint. The selected source roots remain read-only."""

    roots: tuple[str, ...]
    root_identities: dict[str, str]
    pending: list[dict] = field(default_factory=list)
    findings: dict[str, dict] = field(default_factory=dict)
    faults: dict[str, str] = field(default_factory=dict)

    @classmethod
    def begin(cls, roots):
        inventory = cls(selected_roots(roots), {})
        for name in reversed(inventory.roots):
            try:
                expected = directory_identity(Path(name))
            except (OSError, ValueError) as error:
                inventory.faults[name] = str(error)
                continue
            if expected in inventory.root_identities.values():
                raise ValueError('Two legacy roots refer to the same directory')
            inventory.root_identities[name] = expected
            inventory.pending.append({'path': name, 'identity': expected})
        return inventory

    def checkpoint(self, path):
        path = state_path(path, self.roots, 'inventory checkpoint')
        atomic_json(path, {'schema_version': CHECKPOINT_SCHEMA, 'roots': self.roots,
                           'root_identities': self.root_identities, 'pending': self.pending,
                           'findings': self.findings, 'faults': self.faults})

    @classmethod
    def resume(cls, path, roots):
        selected = selected_roots(roots)
        value = read_json(state_path(path, selected, 'inventory checkpoint'))
        if (isinstance(value, dict) and type(value.get('schema_version')) is int
                and value['schema_version'] == 1):
            raise Held('Legacy checkpoint lacks directory identities; rescan with a new checkpoint')
        if (not isinstance(value, dict) or type(value.get('schema_version')) is not int
                or value['schema_version'] != CHECKPOINT_SCHEMA
                or value.get('roots') != list(selected) or not isinstance(value.get('pending'), list)
                or not isinstance(value.get('root_identities'), dict)
                or not isinstance(value.get('findings'), dict) or not isinstance(value.get('faults'), dict)):
            raise Held('Legacy inventory checkpoint does not match selected roots')
        identities = value['root_identities']
        if (not identities.keys() <= set(selected)
                or not all(isinstance(identity, str) and identity for identity in identities.values())
                or len(set(identities.values())) != len(identities)):
            raise Held('Legacy inventory root identities are invalid')
        queued = set()
        for item in value['pending']:
            if (not isinstance(item, dict) or item.keys() != {'path', 'identity'}
                    or not isinstance(item['path'], str) or item['path'] in queued
                    or not isinstance(item['identity'], str) or not item['identity']):
                raise Held('Legacy inventory checkpoint is invalid')
            if cls.require_scoped(item['path'], selected) not in identities:
                raise Held('Pending path lacks a selected root identity')
            queued.add(item['path'])
        for name, finding in value['findings'].items():
            if cls.require_scoped(name, selected) not in identities or not valid_finding(finding):
                raise Held('Legacy inventory finding is invalid')
        for name, fault in value['faults'].items():
            cls.require_scoped(name, selected)
            if not isinstance(fault, str):
                raise Held('Legacy inventory fault is invalid')
        return cls(selected, identities, value['pending'], value['findings'], value['faults'])

    @staticmethod
    def require_scoped(name, roots):
        path = Path(name)
        if path.is_absolute() and '..' not in path.parts:
            for root in roots:
                if path.is_relative_to(root):
                    return root
        raise Held('Legacy inventory path is outside selected roots')

    def require_original_root(self, root):
        if directory_identity(Path(root)) != self.root_identities.get(root):
            raise Held('Selected root identity changed during inventory')
        return Path(root).lstat().st_dev

    @staticmethod
    def require_same_filesystem(path, info, root_device):
        # Windows junctions and mounted folders are rejected by their reparse attribute.
        if info.st_dev != root_device or (os.name != 'nt' and os.path.ismount(path)):
            raise Held('Nested mount requires its own selected root')

    def scan(self, visits, *, max_entries=1000):
        if type(visits) is not int or visits <= 0 or type(max_entries) is not int or max_entries <= 0:
            raise ValueError('Supply positive visit and directory entry limits')
        for _ in range(visits):
            if not self.pending:
                break
            item = self.pending.pop()
            self.visit(item['path'], item['identity'], max_entries)
        return not self.pending

    def visit(self, name, expected, max_entries):
        root = self.require_scoped(name, self.roots)
        path = Path(name)
        try:
            root_device = self.require_original_root(root)
            info = checked_path(path).lstat()
            if path != Path(root):
                self.require_same_filesystem(path, info, root_device)
            identity = directory_identity(path)
            if identity != expected:
                raise Held('Pending directory identity changed')
            category = classify(path)
            if category is not None:
                self.findings[name] = {'category': category, 'identity': identity}
                if category != 'source':
                    return
            children = []
            child_faults = {}
            with os.scandir(path) as entries:
                for index, entry in enumerate(entries):
                    if index == max_entries:
                        raise Held('Directory exceeds the per-visit entry limit')
                    if entry.name == '.git':
                        continue
                    child = Path(entry.path)
                    try:
                        child_info = child.lstat()
                        reject_link(child, child_info)
                        if stat.S_ISDIR(child_info.st_mode):
                            self.require_same_filesystem(child, child_info, root_device)
                            children.append({'path': str(child), 'identity': directory_identity(child)})
                    except (OSError, ValueError) as error:
                        child_faults[str(child)] = str(error)
            self.require_original_root(root)
            if directory_identity(path) != identity or path.lstat().st_mtime_ns != info.st_mtime_ns:
                raise Held('Directory changed during observation')
            self.pending.extend(sorted(children, key=lambda child: child['path'], reverse=True))
            self.faults.update(child_faults)
        except (OSError, ValueError) as error:
            self.findings.pop(name, None)
            self.faults[name] = str(error)

    def groups(self):
        result = {}
        for name, finding in sorted(self.findings.items()):
            result.setdefault(finding['category'], []).append(name)
        return result

    def import_reviewed(self, catalog, approved_paths):
        """Register reviewed observations as report-only in a separate catalog."""
        if self.pending:
            raise Held('Complete the bounded inventory before importing')
        path = state_path(catalog, self.roots, 'legacy catalog')
        approved = set(approved_paths)
        if not approved <= self.findings.keys():
            raise Held('Approve only paths that appear in the completed inventory')
        if not approved:
            return 0
        return self._update_catalog(path, approved)

    def reviewed_observation(self, name):
        """Recheck a selected finding without writing or granting any permission."""
        if self.pending or name not in self.findings:
            raise Held('Review only paths in the completed inventory')
        root = self.require_scoped(name, self.roots)
        path = Path(name)
        root_device = self.require_original_root(root)
        info = checked_path(path).lstat()
        if path != Path(root):
            self.require_same_filesystem(path, info, root_device)
        observed = self.findings[name]
        if directory_identity(path) != observed['identity']:
            raise Held(f'Inventory identity changed before import: {name}')
        if classify(path) != observed['category']:
            raise Held(f'Inventory category changed before import: {name}')
        return {**observed, 'disposition': 'report-only'}

    def _update_catalog(self, path, approved):
        with store_lock(checked_path(path.parent)):
            try:
                current = read_json(path)
            except FileNotFoundError:
                current = {'schema_version': 1, 'observations': {}}
            observations = {name: self.reviewed_observation(name) for name in sorted(approved)}
            updated, inserted = merge_observations(current, observations)
            if inserted:
                atomic_json(path, updated)
            return inserted


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', action='append', required=True, help='Owner-selected legacy source root')
    parser.add_argument('--checkpoint', type=Path, required=True)
    sub = parser.add_subparsers(dest='command', required=True)
    scan = sub.add_parser('scan')
    scan.add_argument('--visits', type=int, default=100)
    scan.add_argument('--max-entries', type=int, default=1000)
    register = sub.add_parser('import')
    register.add_argument('--catalog', required=True)
    register.add_argument('--approve', action='append', required=True)
    args = parser.parse_args(argv)
    try:
        roots = selected_roots(args.root)
        checkpoint = state_path(args.checkpoint, roots, 'inventory checkpoint')
        if args.command == 'scan':
            with store_lock(checked_path(checkpoint.parent)):
                inventory = Inventory.resume(checkpoint, roots) if checkpoint.exists() else Inventory.begin(roots)
                complete = inventory.scan(args.visits, max_entries=args.max_entries)
                inventory.checkpoint(checkpoint)
            result = {'complete': complete, 'groups': inventory.groups(), 'faults': inventory.faults}
        else:
            catalog = state_path(args.catalog, roots, 'legacy catalog')
            if catalog == checkpoint or (catalog.exists() and checkpoint.exists() and catalog.samefile(checkpoint)):
                raise ValueError('Use separate files for the inventory checkpoint and legacy catalog')
            inventory = Inventory.resume(checkpoint, roots)
            result = {'registered': inventory.import_reviewed(catalog, args.approve)}
        print(json.dumps(result, indent=2))
    except (OSError, ValueError) as error:
        print(f'Legacy inventory: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
