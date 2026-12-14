"""Cross-process acceptance tests for the GC-05 lease registry."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from uuid import uuid4


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_registry import Held, Owner, Process, ProcessState, Registry


WAIT_SECONDS = 20


def hold_lease(database, managed, generation, mode, exit_behavior):
    registry = Registry(database, managed)
    identity = Process(os.getpid(), uuid4().hex)
    token = registry.acquire(generation, mode, identity, 1)
    try:
        print(json.dumps((identity.pid, identity.start, token)), flush=True)
        sys.stdin.readline()
    finally:
        if exit_behavior == 'release':
            registry.release(token)


class RegistryAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.managed = self.fixture / 'managed'
        self.managed.mkdir()
        self.database = self.fixture / 'registry.sqlite'
        self.registry = Registry(self.database, self.managed)
        self.registry.initialize()
        self.build = self.register('build')
        self.other_build = self.register('other-build')
        self.test_process = Process(os.getpid(), 'acceptance-parent')

    def register(self, name):
        directory = self.managed / name
        directory.mkdir()
        return self.registry.register(directory, Owner('batch', name, 'fixture-agent', 'build'))

    def start_holder(self, mode, *, release_on_exit=True):
        entry = 'import sys; from test_gc05_acceptance import hold_lease; hold_lease(*sys.argv[1:])'
        holder = subprocess.Popen(
            [sys.executable, '-EB', '-c', entry, str(self.database), str(self.managed),
             self.build, mode, 'release' if release_on_exit else 'leave'],
            cwd=Path(__file__).resolve().parent, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8',
        )
        self.addCleanup(self.close_holder, holder)
        with ThreadPoolExecutor(max_workers=1) as reader:
            try:
                ready = reader.submit(holder.stdout.readline).result(timeout=WAIT_SECONDS)
            except TimeoutError:
                holder.kill()
                raise
        if not ready:
            _, errors = holder.communicate(timeout=WAIT_SECONDS)
            self.fail(f'Lease holder exited before acknowledging its lease: {errors}')
        pid, start, token = json.loads(ready)
        self.assertEqual(pid, holder.pid)
        return holder, Process(pid, start), token

    @staticmethod
    def close_holder(holder):
        if holder.poll() is None:
            holder.stdin.close()
            try:
                holder.wait(timeout=WAIT_SECONDS)
            except subprocess.TimeoutExpired:
                holder.kill()
                holder.wait(timeout=WAIT_SECONDS)
        for pipe in (holder.stdin, holder.stdout, holder.stderr):
            pipe.close()

    def finish_holder(self, holder):
        _, errors = holder.communicate('\n', timeout=WAIT_SECONDS)
        self.assertEqual(holder.returncode, 0, errors)

    def test_writer_waits_for_last_reader_across_processes(self):
        first, _, _ = self.start_holder('read')
        second, _, _ = self.start_holder('read')
        requester = Registry(self.database, self.managed)

        with self.assertRaisesRegex(Held, 'Conflicting resource lease'):
            requester.acquire(self.build, 'write', self.test_process, 2)
        sibling = requester.acquire(self.other_build, 'write', self.test_process, 2)
        requester.release(sibling)

        self.finish_holder(first)
        with self.assertRaisesRegex(Held, 'Conflicting resource lease'):
            requester.acquire(self.build, 'write', self.test_process, 3)
        self.finish_holder(second)
        writer = requester.acquire(self.build, 'write', self.test_process, 4)
        requester.release(writer)

    def test_confirmed_exit_releases_stale_writer_without_blocking_other_builds(self):
        holder, identity, stale_token = self.start_holder('write', release_on_exit=False)
        requester = Registry(self.database, self.managed)
        observed = []

        def observe_original_process(candidate):
            observed.append(candidate)
            if candidate != identity:
                return ProcessState.UNKNOWN
            return ProcessState.LIVE if holder.poll() is None else ProcessState.GONE

        self.assertEqual(requester.reconcile(2, observe_original_process), 0)
        self.assertEqual(observed, [identity])
        self.finish_holder(holder)
        restarted = Registry(self.database, self.managed)
        with self.assertRaisesRegex(Held, 'Conflicting resource lease'):
            restarted.acquire(self.build, 'write', self.test_process, 3)

        probe_entered, resume_probe = Event(), Event()

        def blocked_probe(candidate):
            probe_entered.set()
            if not resume_probe.wait(WAIT_SECONDS):
                raise TimeoutError('Another build could not acquire a lease during the process probe')
            return observe_original_process(candidate)

        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(restarted.reconcile, 2, blocked_probe)
            try:
                self.assertTrue(probe_entered.wait(WAIT_SECONDS), 'Reconciliation did not reach the probe')
                unrelated = requester.acquire(self.other_build, 'write', self.test_process, 3)
                requester.release(unrelated)
            finally:
                resume_probe.set()
            self.assertEqual(pending.result(timeout=WAIT_SECONDS), 1)

        self.assertEqual(observed, [identity, identity])
        with self.assertRaises(Held):
            requester.heartbeat(stale_token, 4)
        fresh = requester.acquire(self.build, 'write', self.test_process, 4)
        self.assertNotEqual(fresh, stale_token)
        requester.release(fresh)


if __name__ == '__main__':
    unittest.main()
