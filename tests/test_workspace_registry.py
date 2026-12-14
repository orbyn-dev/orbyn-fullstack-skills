from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_import import Inventory
from workspace_registry import Held, Owner, Process, ProcessState, Registry, directory_identity, legacy_observations
from workspace_runtime import RuntimeRefused, atomic_json


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        managed = self.root / 'managed'
        self.resource = managed / 'build'
        self.resource.mkdir(parents=True)
        self.database = self.root / 'registry.sqlite'
        self.registry = Registry(self.database, managed)
        self.owner = Owner('batch', 'feature', 'agent', 'build-command')
        self.process = Process(1, 'original-instance')
        self.assertFalse(self.database.exists())
        self.registry.initialize()
        self.generation = self.registry.register(self.resource, self.owner)

    def test_fifty_clients_only_one_writer_then_readers(self):
        start = Barrier(50)

        def writer(client):
            start.wait(timeout=10)
            try:
                return self.registry.acquire(self.generation, 'write', Process(client + 1, str(client)), 1)
            except Held:
                return None
        with ThreadPoolExecutor(max_workers=50) as clients:
            results = list(clients.map(writer, range(50)))
        writers = [token for token in results if token is not None]
        self.assertEqual(len(writers), 1)
        with self.assertRaises(Held):
            self.registry.claim(self.generation)
        self.registry.release(writers[0])
        readers = [self.registry.acquire(self.generation, 'read', self.process, 1) for _ in range(2)]
        with self.assertRaises(Held):
            self.registry.acquire(self.generation, 'write', self.process, 1)
        for token in readers:
            self.registry.release(token)
        claim = self.registry.claim(self.generation)
        with self.assertRaises(Held):
            self.registry.acquire(self.generation, 'read', self.process, 2)
        self.registry.cancel_claim(claim)
        self.assertTrue(self.registry.acquire(self.generation, 'read', self.process, 2))

    def test_stale_unknown_live_and_reused_pid(self):
        token = self.registry.acquire(self.generation, 'write', self.process, 1)
        for state in (ProcessState.UNKNOWN, ProcessState.LIVE):
            self.assertEqual(self.registry.reconcile(2, lambda _: state), 0)
            with self.assertRaises(Held):
                self.registry.claim(self.generation)
        reused = Process(self.process.pid, 'new-instance')
        probe = Mock(side_effect=lambda process: ProcessState.GONE if process != reused else ProcessState.LIVE)
        self.assertEqual(self.registry.reconcile(2, probe), 1)
        probe.assert_called_once_with(self.process)
        with self.assertRaises(Held):
            self.registry.heartbeat(token, 3)
        self.assertTrue(self.registry.acquire(self.generation, 'write', reused, 3))

    def test_stale_snapshot_cannot_release_renewed_lease(self):
        token = self.registry.acquire(self.generation, 'write', self.process, 1)
        def renewed(_):
            self.registry.heartbeat(token, 3)
            return ProcessState.GONE
        self.assertEqual(self.registry.reconcile(2, renewed), 0)
        with self.assertRaises(Held):
            self.registry.claim(self.generation)

    def test_heartbeat_at_same_timestamp_fences_stale_reconciliation(self):
        token = self.registry.acquire(self.generation, 'write', self.process, 1)

        def renewed(_):
            self.registry.heartbeat(token, 1)
            return ProcessState.GONE

        self.assertEqual(self.registry.reconcile(2, renewed), 0)
        with self.assertRaises(Held):
            self.registry.claim(self.generation)

    def test_initialize_upgrades_existing_v1_leases_without_releasing_them(self):
        token = self.registry.acquire(self.generation, 'write', self.process, 1)
        with self.registry.transaction() as db:
            db.execute('ALTER TABLE lease RENAME TO fixture_current')
            db.execute("""CREATE TABLE lease(
                token TEXT PRIMARY KEY, generation TEXT NOT NULL REFERENCES resource(generation),
                mode TEXT NOT NULL CHECK(mode IN ('read', 'write')),
                pid INTEGER NOT NULL, process_start TEXT NOT NULL, heartbeat REAL NOT NULL
            )""")
            db.execute('INSERT INTO lease SELECT token, generation, mode, pid, process_start, heartbeat '
                       'FROM fixture_current')
            db.execute('DROP TABLE fixture_current')
            db.execute('CREATE INDEX lease_generation ON lease(generation)')
        restarted = Registry(self.database, self.registry.managed_root)
        restarted.initialize()
        restarted.initialize()
        restarted.heartbeat(token, 1)
        with self.assertRaises(Held):
            restarted.claim(self.generation)
        self.assertEqual(restarted.reconcile(2, lambda _: ProcessState.GONE), 1)
        self.assertTrue(restarted.claim(self.generation))

    @staticmethod
    def write_catalog(catalog, *outputs):
        atomic_json(catalog, {'schema_version': 1, 'observations': {
            str(path): {'category': 'build-output', 'identity': directory_identity(path),
                        'disposition': 'report-only'} for path in outputs
        }})

    def test_legacy_enrollment_accumulates_exclusions_across_replacements_and_reopen(self):
        second = self.resource.parent / 'second'
        second.mkdir()
        second_generation = self.registry.register(second, self.owner)
        catalog = self.root / 'catalog.json'
        self.write_catalog(catalog, self.resource)
        self.registry.protect_legacy_catalog(catalog)
        with self.assertRaisesRegex(Held, 'report-only'):
            self.registry.acquire(self.generation, 'write', self.process, 1)

        self.write_catalog(catalog, second)
        self.registry.protect_legacy_catalog(catalog)
        self.write_catalog(catalog)
        restarted = Registry(self.database, self.registry.managed_root)
        restarted.initialize()
        for path, generation in ((self.resource, self.generation), (second, second_generation)):
            with self.subTest(path=path):
                with self.assertRaisesRegex(Held, 'report-only'):
                    restarted.register(path, self.owner)
                with self.assertRaisesRegex(Held, 'report-only'):
                    restarted.acquire(generation, 'write', self.process, 2)
                with self.assertRaisesRegex(Held, 'report-only'):
                    restarted.claim(generation)
                self.assertEqual(list(path.iterdir()), [])
        relocated = second.with_name('relocated')
        second.rename(relocated)
        with self.assertRaisesRegex(Held, 'report-only'):
            restarted.register(relocated, self.owner)
        ordinary = self.resource.parent / 'ordinary'
        ordinary.mkdir()
        generation = restarted.register(ordinary, self.owner)
        restarted.release(restarted.acquire(generation, 'write', self.process, 3))
        restarted.cancel_claim(restarted.claim(generation))

    def test_migration_backfills_path_only_catalog_and_preserves_active_ordinary_lease(self):
        ordinary = self.resource.parent / 'ordinary'
        ordinary.mkdir()
        token = self.registry.acquire(self.registry.register(ordinary, self.owner), 'write', self.process, 1)
        catalog = self.root / 'old-catalog.json'
        self.write_catalog(catalog, self.resource)
        with self.registry.transaction() as db:
            db.execute('DROP TABLE legacy_exclusion')
            db.execute('INSERT INTO legacy_catalog VALUES (?)', (str(catalog),))
        restarted = Registry(self.database, self.registry.managed_root)
        with self.assertRaisesRegex(Held, 'migrate'):
            restarted.acquire(self.generation, 'write', self.process, 2)
        restarted.initialize()
        restarted.heartbeat(token, 2)
        restarted.release(token)
        self.write_catalog(catalog)
        with self.assertRaisesRegex(Held, 'report-only'):
            restarted.claim(self.generation)

    def test_migration_with_unavailable_older_catalog_holds_without_partial_install(self):
        catalog = self.root / 'missing-catalog.json'
        with self.registry.transaction() as db:
            db.execute('DROP TABLE legacy_exclusion')
            db.execute('INSERT INTO legacy_catalog VALUES (?)', (str(catalog),))
        with self.assertRaisesRegex(Held, 'Could not verify registered legacy catalog'):
            self.registry.initialize()
        with self.registry.connection() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_schema WHERE name = 'legacy_exclusion'").fetchone())
            self.assertIsNotNone(self.registry.lookup(db, self.generation))
        with self.assertRaisesRegex(Held, 'migrate'):
            self.registry.claim(self.generation)

    def test_legacy_catalog_rejects_duplicate_keys_before_enrollment_and_preserves_protections(self):
        protected_entry = json.dumps({
            str(self.resource): {'category': 'build-output', 'identity': directory_identity(self.resource),
                                 'disposition': 'report-only'}
        })
        second = self.resource.parent / 'second'
        second.mkdir()
        second_generation = self.registry.register(second, self.owner)
        second_identity = directory_identity(second)
        second_entry = json.dumps({
            str(second): {'category': 'build-output', 'identity': second_identity,
                          'disposition': 'report-only'}
        })
        ambiguous_catalogs = (
            ('two-observations-empty-second',
             f'{{"schema_version": 1, "observations": {protected_entry}, "observations": {{}}}}'),
            ('two-schema-versions',
             f'{{"schema_version": 1, "schema_version": 1, "observations": {protected_entry}}}'),
            ('nested-duplicate-path',
             f'{{"schema_version": 1, "observations": {{{second_entry[1:-1]}, {second_entry[1:-1]}}}}}'),
            ('nested-duplicate-field',
             f'{{"schema_version": 1, "observations": {{{json.dumps(str(second))}: '
             f'{{"category": "build-output", "category": "source", '
             f'"identity": {json.dumps(second_identity)}, "disposition": "report-only"}}}}}}'),
        )
        for label, payload in ambiguous_catalogs:
            with self.subTest(case=label):
                candidate = self.root / f'{label}.json'
                candidate.write_text(payload, encoding='utf-8')
                with self.assertRaises(RuntimeRefused):
                    legacy_observations(candidate)
                with self.assertRaisesRegex(Held, 'Could not verify registered legacy catalog'):
                    self.registry.protect_legacy_catalog(candidate)
        with self.registry.connection() as db:
            self.assertEqual(db.execute('SELECT path FROM legacy_catalog').fetchall(), [])
            self.assertEqual(db.execute('SELECT path FROM legacy_exclusion').fetchall(), [])

        valid_catalog = self.root / 'valid-catalog.json'
        self.write_catalog(valid_catalog, self.resource)
        self.registry.protect_legacy_catalog(valid_catalog)

        bad_second = self.root / 'bad-second.json'
        bad_second.write_text(
            f'{{"schema_version": 1, "observations": {second_entry}, "observations": {{}}}}',
            encoding='utf-8',
        )
        with self.assertRaisesRegex(Held, 'Could not verify registered legacy catalog'):
            self.registry.protect_legacy_catalog(bad_second)
        with self.registry.connection() as db:
            self.assertEqual([row['path'] for row in db.execute('SELECT path FROM legacy_catalog')],
                             [os.path.normcase(str(valid_catalog))])
            self.assertEqual([row['path'] for row in db.execute('SELECT path FROM legacy_exclusion')],
                             [str(self.resource)])
        with self.assertRaisesRegex(Held, 'report-only'):
            self.registry.acquire(self.generation, 'write', self.process, 1)
        token = self.registry.acquire(second_generation, 'write', self.process, 1)
        self.registry.release(token)

        ambiguous_existing = f'{{"schema_version": 1, "observations": {second_entry}, "observations": {{}}}}'
        valid_catalog.write_text(ambiguous_existing, encoding='utf-8')
        with self.assertRaisesRegex(Held, 'Could not verify registered legacy catalog'):
            self.registry.protect_legacy_catalog(valid_catalog)
        with self.assertRaisesRegex(Held, 'Could not verify registered legacy catalog'):
            self.registry.acquire(self.generation, 'write', self.process, 2)
        self.write_catalog(valid_catalog)
        with self.assertRaisesRegex(Held, 'report-only'):
            self.registry.acquire(self.generation, 'write', self.process, 2)

        legacy_root = self.root / 'legacy-source'
        legacy_build = legacy_root / 'build'
        legacy_build.mkdir(parents=True)
        inventory = Inventory.begin([legacy_root])
        self.assertTrue(inventory.scan(10))
        importer_catalog = self.root / 'importer-catalog.json'
        importer_catalog.write_text(ambiguous_existing, encoding='utf-8')
        with self.assertRaises(RuntimeRefused):
            inventory.import_reviewed(importer_catalog, [str(legacy_build)])
        self.assertEqual(importer_catalog.read_text(encoding='utf-8'), ambiguous_existing)

    def test_roots_share_a_database_without_sharing_authority(self):
        second_root = self.root / 'separate-root'
        second = second_root / 'build'
        second.mkdir(parents=True)
        other = Registry(self.database, second_root)
        second_generation = other.register(second, self.owner)
        own_lease = other.acquire(second_generation, 'write', self.process, 1)
        with self.assertRaisesRegex(Held, 'root'):
            self.registry.acquire(second_generation, 'read', self.process, 1)
        with self.assertRaisesRegex(Held, 'root'):
            self.registry.release(own_lease)
        probe = Mock(return_value=ProcessState.GONE)
        self.assertEqual(self.registry.reconcile(2, probe), 0)
        probe.assert_not_called()
        other.release(own_lease)
        claim = other.claim(second_generation)
        with self.assertRaisesRegex(Held, 'root'):
            self.registry.cancel_claim(claim)
        other.cancel_claim(claim)
        reservation = other.reserve(second_generation, 10)
        with self.assertRaisesRegex(Held, 'root'):
            self.registry.release_reservation(reservation)
        other.release_reservation(reservation)

    def test_registrations_refuse_overlap_in_either_order_across_roots(self):
        nested = self.resource / 'nested'
        nested.mkdir()
        with self.assertRaisesRegex(Held, 'overlaps'):
            Registry(self.database, self.resource).register(nested, self.owner)

        parent = self.resource.with_name('another')
        child = parent / 'nested'
        child.mkdir(parents=True)
        Registry(self.database, parent).register(child, self.owner)
        with self.assertRaisesRegex(Held, 'overlaps'):
            self.registry.register(parent, self.owner)

    def test_unavailable_process_probe_holds_only_its_lease(self):
        other = self.resource.with_name('second')
        other.mkdir()
        second = self.registry.register(other, self.owner)
        unavailable = self.registry.acquire(self.generation, 'write', self.process, 1)
        self.registry.acquire(second, 'write', Process(2, 'exited'), 1)

        def probe(process):
            if process == self.process:
                raise PermissionError('identity unavailable')
            return ProcessState.GONE

        self.assertEqual(self.registry.reconcile(2, probe), 1)
        with self.assertRaises(Held):
            self.registry.claim(self.generation)
        self.registry.release(unavailable)
        self.assertTrue(self.registry.claim(second))

    def test_identity_and_owner_are_held_when_changed(self):
        self.assertEqual(self.registry.register(self.resource, self.owner), self.generation)
        (self.resource / 'artifact').write_text('valid build output', encoding='utf-8')
        self.assertEqual(self.registry.register(self.resource, self.owner), self.generation)
        with self.assertRaises(Held):
            self.registry.register(self.resource, Owner('batch', 'different', 'agent', 'command'))
        self.resource.rename(self.resource.with_name('former'))
        self.resource.mkdir()
        with self.assertRaisesRegex(Held, 'replaced'):
            self.registry.acquire(self.generation, 'read', self.process, 2)
        with self.assertRaisesRegex(Held, 'replaced'):
            self.registry.claim(self.generation)
        with self.assertRaisesRegex(Held, 'replaced'):
            self.registry.register(self.resource, self.owner)

    def test_reservation_and_claim_exclude_each_other(self):
        token = self.registry.reserve(self.generation, 50)
        with self.assertRaises(Held):
            self.registry.claim(self.generation)
        self.registry.release_reservation(token)
        claim = self.registry.claim(self.generation)
        with self.assertRaises(Held):
            self.registry.reserve(self.generation, 50)
        self.registry.cancel_claim(claim)

    def test_retirement_claim_and_writer_race_for_the_same_generation(self):
        start = Barrier(2)

        def attempt(operation):
            start.wait(timeout=10)
            try:
                return operation()
            except Held:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            lease = pool.submit(attempt, lambda: self.registry.acquire(
                self.generation, 'write', self.process, 1))
            claim = pool.submit(attempt, lambda: self.registry.claim(self.generation))
        lease_token, claim_token = lease.result(), claim.result()
        self.assertNotEqual(bool(lease_token), bool(claim_token))
        if lease_token:
            self.registry.release(lease_token)
        else:
            self.registry.cancel_claim(claim_token)

    def test_database_cannot_live_under_the_managed_output_root(self):
        database = self.resource / 'inside.sqlite'
        with self.assertRaisesRegex(Held, 'outside'):
            Registry(database, self.registry.managed_root).initialize()
        self.assertFalse(database.exists())

    def test_initialize_leaves_an_unrelated_version_zero_database_alone(self):
        database = self.root / 'unrelated.sqlite'
        unrelated = Registry(database, self.registry.managed_root)
        with unrelated.connection(create=True) as db:
            db.execute('CREATE TABLE unrelated (value TEXT)')
        with self.assertRaisesRegex(Held, 'different application'):
            unrelated.initialize()
        with unrelated.connection() as db:
            self.assertEqual([row[0] for row in db.execute(
                "SELECT name FROM sqlite_schema WHERE type='table'")], ['unrelated'])

    def test_database_failure_stops_coordination(self):
        with self.registry.connection() as db:
            db.execute('PRAGMA user_version = 9')
        with self.assertRaisesRegex(Held, 'schema'):
            self.registry.claim(self.generation)
        self.database.rename(self.root / 'moved.sqlite')
        with self.assertRaises(FileNotFoundError):
            self.registry.acquire(self.generation, 'write', self.process, 1)
        self.assertFalse(self.database.exists())
        self.database.write_text('corrupt', encoding='utf-8')
        with self.assertRaises(sqlite3.DatabaseError):
            self.registry.claim(self.generation)


if __name__ == '__main__':
    unittest.main()
