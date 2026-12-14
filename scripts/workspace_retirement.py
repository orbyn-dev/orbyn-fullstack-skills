"""Owner-approved retirement gate for indexed, dedicated build outputs."""
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import stat
from typing import Protocol

from workspace_budget import retention_unprotected
from workspace_registry import Held, directory_identity
from workspace_runtime import atomic_json, checked_path, read_json, reject_link, store_lock, worktree_helper
from workspace_shadow import Evidence, Observation, comparison_coverage, utc_time


@dataclass(frozen=True)
class Approval:
    host: str
    revision: str
    report_digest: str
    expires_at: datetime


@dataclass(frozen=True)
class MoveProof:
    complete: bool
    recycled: bool
    receipt: str | None = None

    @property
    def verified(self):
        return (self.complete is True and self.recycled is True
                and isinstance(self.receipt, str) and bool(self.receipt.strip()))


class TrashDriver(Protocol):
    def move(self, path, before_move) -> MoveProof:
        """Bind the path and recheck usage at the move boundary. Call before_move there."""
        ...


class WindowsTrash:
    """Reuse the existing pinned-handle, open-use and Recycle Bin verification."""

    def move(self, path, before_move):
        native = worktree_helper().native
        if not native.is_windows():
            raise Held('This adapter requires Windows Recycle Bin verification')
        try:
            native.recycle([path], before_move=lambda _: before_move())
        except native.PlatformRefused as error:
            raise Held(str(error)) from error
        return MoveProof(True, True, 'Windows Shell and Recycle Bin verified')


def allowed(host, revision, report, approval, now, verify_owner, *, enabled):
    """The scheduler must supply its own authentic owner-approval verifier."""
    if enabled is not True or not isinstance(approval, Approval) or not isinstance(report, dict):
        return False
    try:
        if type(report['schema_version']) is not int or report['schema_version'] != 1:
            return False
        now = utc_time(now)
        published = utc_time(datetime.fromisoformat(report['generated_at']))
        expires = utc_time(approval.expires_at)
        current = report['hosts'][host]
        days, measurements = current['continuous_days'], current['measurements']
        if (published > now or now >= expires
                or current['ready'] is not True or type(days) not in (int, float) or not math.isfinite(days)
                or days < 7 or current['reasons'] != [] or not isinstance(measurements, list)
                or not measurements):
            return False
        observations = [Observation.from_record(entry) for entry in measurements]
        if (any(entry.evidence is not Evidence.OBSERVED or entry.at > published for entry in observations)
                or any(left.at >= right.at for left, right in zip(observations, observations[1:]))
                or comparison_coverage(observations, now)['reasons']):
            return False
        signed = {key: value for key, value in report.items() if key != 'digest'}
        digest = hashlib.sha256(json.dumps(signed, sort_keys=True).encode('utf-8')).hexdigest()
        return (report['revision'] == revision == approval.revision
                and report['digest'] == approval.report_digest == digest and approval.host == host
                and verify_owner(approval, report) is True)
    except (AttributeError, KeyError, OSError, OverflowError, TypeError, ValueError):
        return False


def guard_tree(root, max_entries=100000):
    """Hold linked, unusual, source, evidence or unreadable entries."""
    root = checked_path(root)
    legacy = worktree_helper()

    def protected(name):
        return (name.casefold() in {'.git', 'hold.json', 'keep.txt', 'retired.json', 'output'}
                or legacy.secret_name(name))

    if protected(root.name):
        raise Held('Candidate contains protected source or evidence')
    volume = root.parent.lstat().st_dev
    if root.lstat().st_dev != volume or os.path.ismount(root):
        raise Held('Candidate is a mounted directory')
    pending = [root]
    remaining = max_entries
    while pending:
        with os.scandir(checked_path(pending.pop())) as entries:
            for entry in entries:
                remaining -= 1
                if remaining < 0:
                    raise Held('Candidate exceeds the final review limit')
                path = Path(entry.path)
                info = path.lstat()
                reject_link(path, info)
                if info.st_dev != volume or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
                    raise Held('Candidate has a mounted or shared entry')
                if protected(entry.name):
                    raise Held('Candidate contains protected source or evidence')
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                elif not stat.S_ISREG(info.st_mode):
                    raise Held('Candidate contains a special file')


def coordination_path(registry, path):
    path = checked_path(Path(path).absolute())
    if path.is_relative_to(registry.managed_root):
        raise Held('Retirement coordination files must be outside the managed output root')
    return path


def registered_path(registry, row, root_identity):
    path = Path(row['path'])
    if path.parent != registry.managed_root:
        raise Held('Candidate is outside managed output paths')
    if directory_identity(registry.managed_root) != root_identity:
        raise Held('Managed output root identity changed')
    return path


def require_source_absent(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return
    raise Held('Source remains after reported recycling')


def measure_free(path, free_bytes):
    try:
        value = free_bytes(path)
        if type(value) is int and value >= 0:
            return value
    except (OSError, ValueError):
        # A missing disk measurement does not change a platform receipt.
        pass
    return None


def retire(registry, generation, *, host, revision, report, approval, verify_owner,
           enabled, legacy_eligible, check_usage, driver, lock_dir, receipts, clock,
           retention_candidate=None, free_bytes=lambda path: shutil.disk_usage(path).free):
    """Hold a registry claim and the existing workspace lock across the effect."""
    def authorization_time():
        if approval is None:
            return None
        try:
            now = utc_time(clock())
            if allowed(host, revision, report, approval, now, verify_owner, enabled=enabled()):
                return now
        except (OSError, OverflowError, TypeError, ValueError):
            return None

    if authorization_time() is None:
        return {'outcome': 'shadow', 'physical_free_delta': None}
    coordination_path(registry, registry.database)
    receipts = coordination_path(registry, receipts)
    lock_dir = coordination_path(registry, lock_dir)

    with store_lock(lock_dir):
        if authorization_time() is None:
            return {'outcome': 'shadow', 'physical_free_delta': None}
        root_identity = directory_identity(registry.managed_root)
        token = registry.claim(generation)
        move_started = False
        guard_passed = False
        receipt_file = receipts / f'{token}.json'
        receipt = {'schema_version': 1, 'claim': token, 'generation': generation, 'host': host,
                   'revision': revision, 'approval_report': approval.report_digest,
                   'managed_root_identity': root_identity, 'physical_free_delta': None}
        try:
            with registry.connection() as database:
                row = registry.lookup(database, generation)
            receipt.update(path=row['path'], identity=row['identity'])
            path = registered_path(registry, row, root_identity)

            def check_live():
                registered_path(registry, row, root_identity)
                registry.require_build_output(row)
                guard_tree(path)
                now = authorization_time()
                if now is None:
                    raise Held('Owner approval is no longer current')
                candidate = retention_candidate(path) if retention_candidate is not None else None
                if not retention_unprotected(candidate, now) or candidate.generation != generation:
                    raise Held('Current retention policy protects this output or could not be verified')
                if legacy_eligible(path) is not True or check_usage(path) is not True:
                    raise Held('Current eligibility or exclusive usage is uncertain')
                registered_path(registry, row, root_identity)
                registry.require_build_output(row)

            def final_guard():
                nonlocal guard_passed
                guard_passed = False
                check_live()
                guard_passed = True

            check_live()
            before = measure_free(path.parent, free_bytes)
            receipt['outcome'] = 'claimed'
            atomic_json(receipt_file, receipt)
            guard_passed = False
            move_started = True
            proof = driver.move(path, final_guard)
            if not guard_passed:
                raise Held('Platform did not confirm its final retirement guard')
            if not isinstance(proof, MoveProof) or not proof.verified:
                raise Held('Complete recycling is unverified')
            registered_path(registry, row, root_identity)
            require_source_absent(path)
            receipt.update(outcome='recycled', trash_receipt=proof.receipt)
            after = measure_free(path.parent, free_bytes) if before is not None else None
            if after is not None:
                receipt['physical_free_delta'] = after - before
        except (OSError, OverflowError, TypeError, ValueError) as error:
            receipt.update(outcome='held', reason=str(error))
        atomic_json(receipt_file, receipt)
        if not move_started:
            registry.cancel_claim(token)
        return receipt


def reconcile(registry, receipt_file, *, lock_dir, inspect):
    """Reconcile a claimed move using independent platform receipt inspection.

    The inspector returns verified recycling proof, 'untouched', or an unknown
    result. Unknown outcomes retain the claim and its source protections.
    """
    coordination_path(registry, registry.database)
    receipt_file = coordination_path(registry, receipt_file)
    with store_lock(coordination_path(registry, lock_dir)):
        receipt = read_json(receipt_file)
        if (not isinstance(receipt, dict) or type(receipt.get('schema_version')) is not int
                or receipt['schema_version'] != 1
                or receipt.get('outcome') not in ('claimed', 'held', 'cancelled', 'recycled')
                or not all(isinstance(receipt.get(key), str) and receipt[key]
                           for key in ('claim', 'generation', 'path', 'identity', 'managed_root_identity'))
                or receipt_file.name != f"{receipt['claim']}.json"):
            raise Held('Invalid retirement claim receipt')
        token, generation = receipt['claim'], receipt['generation']
        with registry.connection() as database:
            row = registry.lookup(database, generation)
            claim = database.execute('SELECT token FROM claim WHERE generation = ?', (generation,)).fetchone()
        if claim is None or claim['token'] != token or receipt['outcome'] == 'recycled':
            return receipt
        if receipt['path'] != row['path'] or receipt['identity'] != row['identity']:
            raise Held('Receipt does not match the registered candidate')
        root_identity = receipt['managed_root_identity']
        path = registered_path(registry, row, root_identity)
        receipt.pop('reason', None)
        try:
            proof = inspect(path, token)
            registered_path(registry, row, root_identity)
            if proof == 'untouched':
                registry.require_current(row)
                receipt['outcome'] = 'cancelled'
            elif isinstance(proof, MoveProof) and proof.verified:
                require_source_absent(path)
                receipt.update(outcome='recycled', trash_receipt=proof.receipt, physical_free_delta=None)
            else:
                raise Held('Independent inspection did not establish the move outcome')
        except (OSError, ValueError) as error:
            receipt.update(outcome='held', reason=str(error))
        atomic_json(receipt_file, receipt)
        if receipt['outcome'] == 'cancelled':
            registry.cancel_claim(token)
        return receipt
