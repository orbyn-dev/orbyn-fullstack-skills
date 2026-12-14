"""Machine-local resource ownership and coordination for managed build directories."""
from contextlib import contextmanager
import ctypes
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
import math
import os
from pathlib import Path
import sqlite3
import stat
import sys
import uuid

from workspace_runtime import checked_path, read_json, worktree_helper


SCHEMA = (
    """CREATE TABLE resource(
        generation TEXT PRIMARY KEY, path TEXT UNIQUE NOT NULL, identity TEXT NOT NULL,
        batch TEXT NOT NULL, feature TEXT NOT NULL, agent TEXT NOT NULL, command TEXT NOT NULL
    )""",
    """CREATE TABLE lease(
        token TEXT PRIMARY KEY, generation TEXT NOT NULL REFERENCES resource(generation),
        mode TEXT NOT NULL CHECK(mode IN ('read', 'write')),
        pid INTEGER NOT NULL, process_start TEXT NOT NULL, heartbeat REAL NOT NULL,
        renewal INTEGER NOT NULL DEFAULT 0
    )""",
    "CREATE INDEX lease_generation ON lease(generation)",
    """CREATE TABLE claim(
        generation TEXT PRIMARY KEY REFERENCES resource(generation), token TEXT UNIQUE NOT NULL
    )""",
    """CREATE TABLE reservation(
        token TEXT PRIMARY KEY, generation TEXT NOT NULL REFERENCES resource(generation),
        volume TEXT NOT NULL, unwritten_bytes INTEGER NOT NULL CHECK(unwritten_bytes >= 0)
    )""",
    'CREATE INDEX reservation_volume ON reservation(volume)',
    'CREATE INDEX reservation_generation ON reservation(generation)',
)


class Held(ValueError):
    """A resource needs verification or is already in use."""


class ProcessState(Enum):
    LIVE = 'live'
    GONE = 'gone'
    UNKNOWN = 'unknown'


@dataclass(frozen=True)
class Owner:
    batch: str
    feature: str
    agent: str
    command: str


@dataclass(frozen=True)
class Process:
    pid: int
    start: str


class _LinuxStatx(ctypes.Structure):
    # Selected fields of the fixed 256-byte Linux statx ABI.
    _fields_ = [
        ('mask', ctypes.c_uint32),
        ('_before_inode', ctypes.c_ubyte * 28),
        ('inode', ctypes.c_uint64),
        ('_before_birth', ctypes.c_ubyte * 40),
        ('birth_seconds', ctypes.c_int64),
        ('birth_nanoseconds', ctypes.c_uint32),
        ('_before_device', ctypes.c_ubyte * 44),
        ('device_major', ctypes.c_uint32),
        ('device_minor', ctypes.c_uint32),
        ('_remaining', ctypes.c_ubyte * 112),
    ]


@lru_cache(maxsize=1)
def _linux_statx():
    try:
        statx = ctypes.CDLL(None, use_errno=True).statx
    except AttributeError as error:
        raise Held('Linux statx is unavailable') from error
    statx.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_uint,
                      ctypes.POINTER(_LinuxStatx))
    statx.restype = ctypes.c_int
    return statx


def _linux_birth(path, info):
    result = _LinuxStatx()
    at_fdcwd, at_symlink_nofollow = -100, 0x100
    identity_mask = 0x100 | 0x800  # STATX_INO and STATX_BTIME
    if _linux_statx()(at_fdcwd, os.fsencode(path), at_symlink_nofollow,
                     identity_mask, ctypes.byref(result)) != 0:
        raise OSError(ctypes.get_errno(), 'Could not read directory creation time', path)
    if result.mask & identity_mask != identity_mask:
        raise Held('Filesystem did not provide a directory creation time')
    if (result.inode, result.device_major, result.device_minor) != (
            info.st_ino, os.major(info.st_dev), os.minor(info.st_dev)):
        raise Held('Directory changed while reading its identity')
    return result.birth_seconds * 1_000_000_000 + result.birth_nanoseconds


def directory_identity(path):
    """Bind device, inode and creation time across restarts and inode reuse."""
    info = checked_path(path).lstat()
    if not stat.S_ISDIR(info.st_mode) or not info.st_ino:
        raise Held('Expected an identifiable directory')
    if os.name == 'nt':
        birth = getattr(info, 'st_birthtime_ns', info.st_ctime_ns)
    elif sys.platform.startswith('linux'):
        birth = _linux_birth(path, info)
    elif getattr(info, 'st_birthtime', None) is not None:
        # Keep the same timestamp representation across Python versions.
        birth = int(info.st_birthtime * 1_000_000_000)
    else:
        raise Held('Filesystem did not provide a directory creation time')
    return f'{info.st_dev}:{info.st_ino}:{birth}'


def _canonical_directory(path):
    path = checked_path(path)
    if os.name == 'nt':
        canonical = path.resolve(strict=True)
    elif sys.platform == 'darwin':
        canonical = Path(worktree_helper().canon(path))
    else:
        return path
    checked_path(path)
    if not path.samefile(checked_path(canonical)):
        raise Held('Directory changed while resolving its stored path')
    return canonical


def legacy_observations(catalog):
    # Reuse the inventory's schema validation without introducing a module import cycle.
    from workspace_import import merge_observations

    record, _ = merge_observations(read_json(catalog), {})
    observations = record['observations']
    for name in observations:
        path = Path(name)
        if not path.is_absolute() or '..' in path.parts:
            raise Held('Legacy catalog contains an invalid path')
    return observations


def overlaps_legacy(path, identity, exclusions):
    return any((protected_id is not None and identity == protected_id)
               or path.is_relative_to(protected) or protected.is_relative_to(path)
               for protected, protected_id in exclusions)


def _legacy_policy_initialized(db):
    return db.execute("SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'legacy_exclusion'").fetchone() is not None


class Registry:
    def __init__(self, database, managed_root):
        self.database = Path(database).absolute()
        self.managed_root = _canonical_directory(Path(managed_root).absolute())
        if not self.managed_root.is_dir():
            raise Held('Managed output root must be a directory')
        if self.database.is_relative_to(self.managed_root):
            raise Held('Keep the registry database outside the managed output root')

    @contextmanager
    def connection(self, *, create=False):
        path = checked_path(self.database, missing=create)
        if _canonical_directory(path.parent).is_relative_to(self.managed_root):
            raise Held('Keep the registry database outside the managed output root')
        try:
            info = path.lstat()
        except FileNotFoundError:
            if not create:
                raise
        else:
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise Held('Registry database must be a private regular file')
        mode = 'rwc' if create else 'rw'
        connection = sqlite3.connect(f'{self.database.as_uri()}?mode={mode}', uri=True,
                                     timeout=30, isolation_level=None)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute('PRAGMA foreign_keys = ON')
            yield connection
        finally:
            connection.close()

    def initialize(self):
        """Create the registry only when opted in. Refuse unknown schema versions."""
        with self.connection(create=True) as db:
            db.execute('BEGIN IMMEDIATE')
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version == 0:
                if db.execute("SELECT 1 FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*' LIMIT 1").fetchone():
                    raise Held('Database belongs to a different application')
                for statement in SCHEMA:
                    db.execute(statement)
                db.execute('PRAGMA user_version = 1')
            elif version != 1:
                raise Held(f'Unsupported registry schema: {version}')
            elif not any(row['name'] == 'renewal' for row in db.execute('PRAGMA table_info(lease)')):
                db.execute('ALTER TABLE lease ADD COLUMN renewal INTEGER NOT NULL DEFAULT 0')
            db.execute('CREATE INDEX IF NOT EXISTS resource_identity ON resource(identity)')
            db.execute('CREATE TABLE IF NOT EXISTS legacy_catalog(path TEXT PRIMARY KEY)')
            if not _legacy_policy_initialized(db):
                db.execute("""CREATE TABLE legacy_exclusion(
                    catalog TEXT NOT NULL REFERENCES legacy_catalog(path),
                    path TEXT NOT NULL,
                    identity TEXT NOT NULL,
                    PRIMARY KEY(catalog, path, identity)
                )""")
                for (name,) in db.execute('SELECT path FROM legacy_catalog'):
                    self._record_legacy_exclusions(db, name, self._legacy_exclusions(Path(name)))
            db.commit()

    @contextmanager
    def transaction(self):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('PRAGMA user_version').fetchone()[0] != 1:
                raise Held('Unsupported registry schema')
            yield db
            db.commit()

    @staticmethod
    def _legacy_exclusions(catalog):
        try:
            observations = legacy_observations(catalog)
        except (OSError, ValueError) as error:
            raise Held(f'Could not verify registered legacy catalog: {catalog}') from error
        return [(catalog, None), *((Path(name), row['identity']) for name, row in observations.items())]

    @staticmethod
    def _record_legacy_exclusions(db, catalog, exclusions):
        db.executemany('INSERT OR IGNORE INTO legacy_exclusion VALUES (?, ?, ?)',
                       ((catalog, str(path), identity) for path, identity in exclusions if identity is not None))

    def protect_legacy_catalog(self, catalog):
        """Add the observed report-only exclusions to this registry's durable policy."""
        catalog = checked_path(Path(catalog).absolute())
        canonical = _canonical_directory(catalog.parent) / catalog.name
        with self.transaction() as db:
            if not _legacy_policy_initialized(db):
                raise Held('Initialize the registry to migrate its legacy catalog protection')
            exclusions = self._legacy_exclusions(canonical)
            active = db.execute("""SELECT path, identity FROM resource
                WHERE EXISTS(SELECT 1 FROM lease WHERE lease.generation = resource.generation)
                   OR EXISTS(SELECT 1 FROM claim WHERE claim.generation = resource.generation)""")
            if any(overlaps_legacy(Path(row['path']), row['identity'], exclusions) for row in active):
                raise Held('An active lease or claim overlaps the legacy catalog')
            name = os.path.normcase(str(canonical))
            db.execute('INSERT OR IGNORE INTO legacy_catalog VALUES (?)', (name,))
            self._record_legacy_exclusions(db, name, exclusions)

    def legacy_exclusions(self, db):
        """Read cumulative enrollment and live catalog entries without changing either."""
        if not _legacy_policy_initialized(db):
            raise Held('Initialize the registry to migrate its legacy catalog protection')
        exclusions = {(Path(path), identity) for path, identity in db.execute(
            'SELECT path, identity FROM legacy_exclusion')}
        for (name,) in db.execute('SELECT path FROM legacy_catalog'):
            exclusions.update(self._legacy_exclusions(Path(name)))
        return exclusions

    def require_legacy_exclusion(self, db, path, identity):
        if overlaps_legacy(path, identity, self.legacy_exclusions(db)):
            raise Held('Managed output overlaps a report-only legacy observation or catalog')

    def require_build_output(self, row):
        with self.connection() as db:
            db.execute('BEGIN')
            self.require_legacy_exclusion(db, Path(row['path']), row['identity'])
        self.require_current(row)

    def register(self, path, owner):
        """Register a dedicated build directory, idempotently for the same owner."""
        path = _canonical_directory(Path(os.path.abspath(path)))
        # Dedicated siblings keep one resource's cleanup outside every other resource.
        self.require_managed(path)
        ownership = (owner.batch, owner.feature, owner.agent, owner.command)
        if not all(isinstance(name, str) and name.strip() for name in ownership):
            raise ValueError('Resource owner needs a batch, feature, agent and command')
        key = os.path.normcase(str(path))
        identity = directory_identity(path)
        with self.transaction() as db:
            if directory_identity(path) != identity:
                raise Held('Managed directory changed while registering')
            self.require_legacy_exclusion(db, path, identity)
            row = db.execute('SELECT * FROM resource WHERE path = ?', (key,)).fetchone()
            if row:
                if row['identity'] != identity or tuple(row[field] for field in
                        ('batch', 'feature', 'agent', 'command')) != ownership:
                    raise Held('Resource path was replaced or is registered to another owner')
                return row['generation']
            if db.execute('SELECT 1 FROM resource WHERE identity = ?', (identity,)).fetchone():
                raise Held('Directory identity is already registered at another path')
            self._require_disjoint(db, path)
            generation = uuid.uuid4().hex
            db.execute('INSERT INTO resource VALUES (?, ?, ?, ?, ?, ?, ?)',
                       (generation, key, identity, *ownership))
            return generation

    def require_managed(self, path):
        if path.parent != self.managed_root:
            raise Held('Managed resources must be direct children of the configured root')

    @staticmethod
    def _require_disjoint(db, path):
        parents = [os.path.normcase(str(parent)) for parent in path.parents]
        placeholders = ', '.join('?' for _ in parents)
        ancestor = db.execute(f'SELECT 1 FROM resource WHERE path IN ({placeholders}) LIMIT 1',
                              parents).fetchone()
        key = os.path.normcase(str(path))
        # Match a full directory prefix using the index's binary collation.
        prefix_end = key + chr(ord(os.sep) + 1)
        descendant = db.execute('SELECT 1 FROM resource WHERE path >= ? AND path < ? LIMIT 1',
                                (key + os.sep, prefix_end)).fetchone()
        if ancestor or descendant:
            raise Held('Managed directory overlaps another registered resource')

    def lookup(self, db, generation):
        row = db.execute('SELECT * FROM resource WHERE generation = ?', (generation,)).fetchone()
        if row is None:
            raise Held('Unknown resource generation')
        self.require_managed(Path(row['path']))
        return row

    def require_current(self, row):
        path = Path(row['path'])
        self.require_managed(path)
        try:
            current = directory_identity(path)
        except (OSError, ValueError) as error:
            raise Held('Could not verify managed directory identity') from error
        if current != row['identity']:
            raise Held('Managed directory was replaced')

    def _require_token_scope(self, db, table, token):
        # The table name comes from a registry method, and the token is bound.
        row = db.execute(f'SELECT generation FROM {table} WHERE token = ?', (token,)).fetchone()
        if row is not None:
            self.lookup(db, row['generation'])

    def acquire(self, generation, mode, process, now):
        if (mode not in ('read', 'write') or type(process.pid) is not int or not 0 < process.pid < (1 << 63)
                or not isinstance(process.start, str) or not process.start.strip() or not math.isfinite(now)):
            raise ValueError('Invalid lease mode, process identity or heartbeat time')
        token = uuid.uuid4().hex
        with self.transaction() as db:
            row = self.lookup(db, generation)
            self.require_legacy_exclusion(db, Path(row['path']), row['identity'])
            self.require_current(row)
            if db.execute('SELECT 1 FROM claim WHERE generation = ?', (generation,)).fetchone():
                raise Held('Resource has a retirement claim')
            conflict = db.execute(
                "SELECT 1 FROM lease WHERE generation = ? AND (mode = 'write' OR ? = 'write')",
                (generation, mode),
            ).fetchone()
            if conflict:
                raise Held('Conflicting resource lease')
            db.execute('INSERT INTO lease (token, generation, mode, pid, process_start, heartbeat)'
                       ' VALUES (?, ?, ?, ?, ?, ?)',
                       (token, generation, mode, process.pid, process.start, now))
        return token

    def heartbeat(self, token, now):
        if not math.isfinite(now):
            raise ValueError('Invalid heartbeat time')
        with self.transaction() as db:
            self._require_token_scope(db, 'lease', token)
            if not db.execute('UPDATE lease SET heartbeat = ?, renewal = renewal + 1 '
                              'WHERE token = ? AND heartbeat <= ?',
                              (now, token, now)).rowcount:
                raise Held('Lease is missing or heartbeat moved backward')

    def release(self, token):
        with self.transaction() as db:
            self._require_token_scope(db, 'lease', token)
            db.execute('DELETE FROM lease WHERE token = ?', (token,))

    def reconcile(self, stale_before, probe):
        """Release stale leases only when their original process is confirmed gone."""
        if not math.isfinite(stale_before):
            raise ValueError('Invalid stale heartbeat cutoff')
        with self.connection() as db:
            if db.execute('PRAGMA user_version').fetchone()[0] != 1:
                raise Held('Unsupported registry schema')
            stale = db.execute("""
                SELECT lease.*, resource.path FROM lease JOIN resource USING (generation)
                WHERE heartbeat < ?
            """, (stale_before,)).fetchall()
        gone = []
        for row in stale:
            if Path(row['path']).parent != self.managed_root:
                continue
            try:
                state = probe(Process(row['pid'], row['process_start']))
            except OSError:
                state = ProcessState.UNKNOWN
            if state is ProcessState.GONE:
                gone.append(row)
        if not gone:
            return 0
        with self.transaction() as db:
            return sum(db.execute('DELETE FROM lease WHERE token = ? AND heartbeat = ? AND renewal = ?',
                                  (row['token'], row['heartbeat'], row['renewal'])).rowcount for row in gone)

    def claim(self, generation):
        """Arbitrate exclusively against leases. Files remain untouched."""
        token = uuid.uuid4().hex
        with self.transaction() as db:
            resource = self.lookup(db, generation)
            self.require_legacy_exclusion(db, Path(resource['path']), resource['identity'])
            self.require_current(resource)
            self._require_disjoint(db, Path(resource['path']))
            if (db.execute('SELECT 1 FROM lease WHERE generation = ?', (generation,)).fetchone()
                    or db.execute('SELECT 1 FROM claim WHERE generation = ?', (generation,)).fetchone()
                    or db.execute('SELECT 1 FROM reservation WHERE generation = ?', (generation,)).fetchone()):
                raise Held('A lease, reservation or another claim protects this resource')
            db.execute('INSERT INTO claim VALUES (?, ?)', (generation, token))
        return token

    def cancel_claim(self, token):
        """Release a claim after the caller has established there is no pending move."""
        with self.transaction() as db:
            self._require_token_scope(db, 'claim', token)
            db.execute('DELETE FROM claim WHERE token = ?', (token,))

    @staticmethod
    def volume(row):
        return row['identity'].split(':', 1)[0]

    def reserve(self, generation, unwritten_bytes):
        if type(unwritten_bytes) is not int or not 0 <= unwritten_bytes < (1 << 63):
            raise ValueError('Invalid reservation byte count')
        token = uuid.uuid4().hex
        with self.transaction() as db:
            row = self.lookup(db, generation)
            self.require_current(row)
            if db.execute('SELECT 1 FROM claim WHERE generation = ?', (generation,)).fetchone():
                raise Held('Resource has a retirement claim')
            db.execute('INSERT INTO reservation VALUES (?, ?, ?, ?)',
                       (token, generation, self.volume(row), unwritten_bytes))
        return token

    def release_reservation(self, token):
        with self.transaction() as db:
            self._require_token_scope(db, 'reservation', token)
            db.execute('DELETE FROM reservation WHERE token = ?', (token,))
