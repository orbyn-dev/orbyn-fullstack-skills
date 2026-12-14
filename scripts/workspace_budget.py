"""Per-volume build admission and retention ordering for managed outputs."""
from dataclasses import dataclass
from datetime import UTC, datetime
import math
from pathlib import Path
import shutil

from workspace_registry import Held


QUEUE = """CREATE TABLE IF NOT EXISTS build_queue(
    position INTEGER PRIMARY KEY AUTOINCREMENT,
    request TEXT UNIQUE NOT NULL,
    generation TEXT NOT NULL REFERENCES resource(generation),
    volume TEXT NOT NULL,
    unwritten_bytes INTEGER NOT NULL,
    reserve_floor INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('queued', 'reserved', 'completed'))
)"""


class BuildBudget:
    def __init__(self, registry, free_bytes=lambda path: shutil.disk_usage(path).free):
        self.registry, self.free_bytes = registry, free_bytes

    def initialize(self):
        with self.registry.transaction() as db:
            db.execute(QUEUE)
            db.execute('CREATE INDEX IF NOT EXISTS queue_volume ON build_queue(volume, state, position)')
            db.execute('CREATE INDEX IF NOT EXISTS queue_generation ON build_queue(generation, state)')

    def volume_usage(self, db, resource):
        try:
            free = self.free_bytes(Path(resource['path']))
        except OSError:
            free = None
        if type(free) is not int or free < 0:
            free = None
        volume = self.registry.volume(resource)
        broken = db.execute("""
            SELECT 1 FROM build_queue AS q
            LEFT JOIN reservation AS r ON r.token = 'budget:' || q.request
            WHERE q.volume = ? AND q.state = 'reserved'
              AND (r.token IS NULL OR r.generation != q.generation OR r.volume != q.volume
                   OR r.unwritten_bytes > q.unwritten_bytes)
            LIMIT 1
        """, (volume,)).fetchone()
        if broken:
            raise Held('A build on this volume is missing a valid reservation')
        reserved = sum(row[0] for row in db.execute(
            'SELECT unwritten_bytes FROM reservation WHERE volume = ?', (volume,)))
        floor = db.execute("SELECT COALESCE(MAX(reserve_floor), 0) FROM build_queue "
                           "WHERE volume = ? AND state = 'reserved'", (volume,)).fetchone()[0]
        return free, reserved, floor

    def pressure(self, generation):
        """Report physical and reserved bytes alongside queue demand on this volume."""
        with self.registry.connection() as db:
            db.execute('BEGIN')
            if db.execute('PRAGMA user_version').fetchone()[0] != 1:
                raise ValueError('Unsupported registry schema')
            resource = self.registry.lookup(db, generation)
            self.registry.require_current(resource)
            free, reserved, floor = self.volume_usage(db, resource)
            volume = self.registry.volume(resource)
            queued_bytes = [row[0] for row in db.execute(
                "SELECT unwritten_bytes FROM build_queue WHERE volume = ? AND state = 'queued'", (volume,))]
        return {'volume': volume, 'physical_free_bytes': free, 'unwritten_reserved_bytes': reserved,
                'unreserved_bytes': max(0, free - reserved) if free is not None else None,
                'reserve_floor_bytes': floor, 'queued_builds': len(queued_bytes),
                'queued_write_estimate_bytes': sum(queued_bytes)}

    @staticmethod
    def require_reservation(db, entry):
        rows = db.execute('SELECT token, volume, unwritten_bytes FROM reservation WHERE generation = ?',
                          (entry['generation'],)).fetchall()
        limit = entry['unwritten_bytes'] if entry['state'] == 'reserved' else 0
        if (len(rows) != 1 or rows[0]['token'] != f"budget:{entry['request']}"
                or rows[0]['volume'] != entry['volume'] or not 0 <= rows[0]['unwritten_bytes'] <= limit):
            raise Held('Build budget reservation is missing, duplicated or inconsistent')

    def admit(self, request, generation, unwritten_bytes, reserve_floor):
        if (not isinstance(request, str) or not request.strip()
                or any(type(value) is not int or not 0 <= value < (1 << 63)
                       for value in (unwritten_bytes, reserve_floor))):
            raise ValueError('Supply a stable request ID, byte estimate and free-space floor')
        with self.registry.transaction() as db:
            entry = db.execute('SELECT * FROM build_queue WHERE request = ?', (request,)).fetchone()
            if entry:
                if (entry['generation'], entry['unwritten_bytes'], entry['reserve_floor']) != (
                        generation, unwritten_bytes, reserve_floor):
                    raise ValueError('A build request already exists with different budget inputs')
                if entry['state'] == 'completed':
                    return 'completed'
            resource = self.registry.lookup(db, generation)
            self.registry.require_current(resource)
            volume = self.registry.volume(resource)
            if entry:
                if entry['volume'] != volume:
                    raise Held('Build budget volume changed')
                self.require_reservation(db, entry)
                if entry['state'] == 'reserved':
                    return 'reserved'
            else:
                if db.execute('SELECT 1 FROM claim WHERE generation = ?', (generation,)).fetchone():
                    return 'held'
                if db.execute("SELECT 1 FROM build_queue WHERE generation = ? AND state != 'completed'",
                              (generation,)).fetchone():
                    raise ValueError('This generation already has an outstanding build budget')
                if db.execute('SELECT 1 FROM reservation WHERE generation = ?', (generation,)).fetchone():
                    return 'held'
                db.execute("INSERT INTO build_queue(request, generation, volume, unwritten_bytes, reserve_floor, state)"
                           " VALUES (?, ?, ?, ?, ?, 'queued')",
                           (request, generation, volume, unwritten_bytes, reserve_floor))
                db.execute('INSERT INTO reservation VALUES (?, ?, ?, 0)',
                           (f'budget:{request}', generation, volume))
            # A confirmed read-only reuse with no floor consumes no write capacity.
            if unwritten_bytes or reserve_floor:
                first = db.execute("SELECT request FROM build_queue WHERE volume = ? AND state = 'queued' "
                                   "AND (unwritten_bytes > 0 OR reserve_floor > 0) "
                                   "ORDER BY position LIMIT 1", (volume,)).fetchone()
                if first['request'] != request:
                    return 'queued'
                physical, outstanding, active_floor = self.volume_usage(db, resource)
                if physical is None or physical - outstanding < max(reserve_floor, active_floor) + unwritten_bytes:
                    return 'queued'
                self.registry.require_current(resource)
            db.execute('UPDATE reservation SET unwritten_bytes = ? WHERE token = ?',
                       (unwritten_bytes, f'budget:{request}'))
            db.execute("UPDATE build_queue SET state = 'reserved' WHERE request = ?", (request,))
            return 'reserved'

    def reconcile(self, request, remaining_bytes):
        """Reduce a reservation once its writes are reflected in physical space."""
        if type(remaining_bytes) is not int or not 0 <= remaining_bytes < (1 << 63):
            raise ValueError('Supply a nonnegative remaining write estimate')
        with self.registry.transaction() as db:
            entry = db.execute('SELECT * FROM build_queue WHERE request = ?', (request,)).fetchone()
            if entry is None or entry['state'] != 'reserved':
                raise ValueError('Build request does not hold a reservation')
            self.registry.require_current(self.registry.lookup(db, entry['generation']))
            self.require_reservation(db, entry)
            updated = db.execute('UPDATE reservation SET unwritten_bytes = ? WHERE token = ? AND unwritten_bytes >= ?',
                                 (remaining_bytes, f'budget:{request}', remaining_bytes))
            if not updated.rowcount:
                raise ValueError('Reservation is missing or the unwritten estimate increased')

    def finish(self, request):
        """Release the reservation after the writer has finished or the request was cancelled."""
        with self.registry.transaction() as db:
            entry = db.execute('SELECT generation, state FROM build_queue WHERE request = ?', (request,)).fetchone()
            if entry is None:
                return
            self.registry.lookup(db, entry['generation'])
            if entry['state'] == 'completed':
                return
            if entry['state'] == 'reserved' and db.execute(
                    "SELECT 1 FROM lease WHERE generation = ? AND mode = 'write'", (entry['generation'],),
            ).fetchone():
                raise Held('A writer still holds the build output')
            db.execute('DELETE FROM reservation WHERE token = ?', (f'budget:{request}',))
            db.execute("UPDATE build_queue SET state = 'completed' WHERE request = ?", (request,))


@dataclass(frozen=True)
class RetentionCandidate:
    generation: str
    allocated_bytes: int
    rebuild_seconds: float
    warm_until: datetime
    preview_pinned: bool


def nonnegative_seconds(value):
    try:
        return type(value) in (int, float) and value >= 0 and math.isfinite(value)
    except OverflowError:
        return False


def retention_unprotected(candidate, now):
    """A pinned preview or an unexpired warm deadline holds a candidate."""
    return (isinstance(now, datetime) and now.utcoffset() is not None
            and isinstance(candidate, RetentionCandidate) and candidate.preview_pinned is False
            and isinstance(candidate.warm_until, datetime) and candidate.warm_until.utcoffset() is not None
            and candidate.warm_until.astimezone(UTC) <= now.astimezone(UTC))


def rank_candidates(candidates, now, *, eligible):
    """Order current eligible entries for a read-only retention report."""
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError('Supply a timezone-aware retention time')
    available = []
    for entry in candidates:
        if (not isinstance(entry.generation, str) or not entry.generation.strip()
                or not retention_unprotected(entry, now)
                or type(entry.allocated_bytes) is not int or not 0 < entry.allocated_bytes < (1 << 63)
                or not nonnegative_seconds(entry.rebuild_seconds)):
            continue
        try:
            current = eligible(entry.generation)
        except (OSError, ValueError):
            continue
        if current is True:
            available.append(entry)
    return sorted(available, key=lambda item: (item.rebuild_seconds / item.allocated_bytes,
                                              item.rebuild_seconds, item.generation))


def retention_order(candidates, now, *, approved, eligible):
    """Return a proposal order only with current, verified approval."""
    try:
        authorized = approved()
    except (OSError, ValueError):
        authorized = False
    return rank_candidates(candidates, now, eligible=eligible) if authorized is True else []


def compare_measurements(baseline, candidate):
    """Compute deltas only when the paired runs use the same workload and metrics."""
    required = ('workload', 'measurement_scope', 'compute_seconds', 'resume_seconds')
    if any(key not in baseline or key not in candidate for key in required):
        raise ValueError('The paired workload or measurements are incomplete')
    if any(not isinstance(baseline[key], str) or not baseline[key].strip()
           or baseline[key] != candidate[key] for key in required[:2]):
        raise ValueError('The baseline and candidate runs are not comparable')
    keys = required[2:]
    if any(not nonnegative_seconds(row[key]) for row in (baseline, candidate) for key in keys):
        raise ValueError('Time measurements must be finite and nonnegative')
    return {key: candidate[key] - baseline[key] for key in keys}
