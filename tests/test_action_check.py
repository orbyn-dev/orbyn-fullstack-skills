"""Offline external action decisions. No provider, tool execution or live approvals."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'skills/orbyn-workflow'


class ActionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.record = json.loads((ROOT / 'examples/contract-handoff.json').read_bytes())
        contract = self.record['contract']
        contract['permitted'].append('create_pr')
        contract['next'].update(kind='create_pr', target='demo/example:fix/82->main')
        self.record['next_action'] = 'Create the requested draft.'
        self.request = dict(contract['next'], task_id=contract['task_id'],
                            generation=contract['generation'], draft=True, payload_sha256='f' * 64)
        now = datetime.now(timezone.utc)
        self.scope = dict(request=self.request.copy(), authorized=True,
                          checked_at=(now - timedelta(seconds=5)).isoformat(),
                          expires_at=(now + timedelta(minutes=2)).isoformat())
        self.observed = dict(request=self.request.copy(), state='absent', observed_at=now.isoformat(),
                             pending=None, safe_replay=False)

    def expect(self, decision):
        for name, data in [('record', self.record), ('request', self.request)]:
            (self.root / name).write_text(json.dumps(data), encoding='utf-8')
        fresh = json.dumps(dict(scope=self.scope, readback=self.observed))
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/action_check.py'), 'record', 'request'],
                                cwd=self.root, input=fresh, text=True, capture_output=True)
        self.assertEqual(result.stdout.strip(), decision, result.stderr)
        self.assertEqual(result.returncode, {'proceed': 0, 'hold': 1, 'skip': 3}[decision])

    def test_lost_response_needs_readback_and_safe_replay(self):
        self.expect('proceed')
        self.observed.update(pending=self.request.copy(), state='unknown')
        self.expect('hold')
        self.observed.update(state='applied')
        self.expect('skip')
        self.observed.update(state='absent')
        self.expect('hold')
        self.observed.update(safe_replay=True)
        self.expect('proceed')
        self.observed['pending']['payload_sha256'] = 'b' * 64
        self.expect('hold')

    def test_scope_and_observation_must_match_current_operation(self):
        for source in (self.scope, self.observed):
            for field, value in [('task_id', 'other'), ('generation', 3), ('revision', 'a' * 40),
                                 ('target', 'other'), ('kind', 'merge'), ('draft', 1),
                                 ('payload_sha256', 'b' * 64)]:
                with self.subTest(field=field):
                    source['request'] = dict(self.request, **{field: value})
                    self.expect('hold')
            source['request'] = self.request.copy()
        self.scope['authorized'] = False
        self.expect('hold')
        self.scope.update(authorized=True, expires_at=self.observed['observed_at'])
        self.expect('hold')

    def test_scope_cannot_widen_a_draft_or_resume_a_blocked_task(self):
        self.record['status'] = 'blocked'
        self.expect('hold')
        self.record['status'] = 'in_progress'
        for request in (self.request, self.scope['request'], self.observed['request']):
            request['draft'] = False
        self.expect('hold')

        contract = self.record['contract']
        contract['delivery_limit'] = 'explicit'
        for kind in ('create_pr', 'update_pr'):
            contract['next']['kind'] = kind
            for request in (self.request, self.scope['request'], self.observed['request']):
                request['kind'] = kind
            self.expect('hold')
            contract['prohibited'].remove('ready')
            self.expect('hold')
            contract['permitted'].append('ready')
            self.expect('proceed')
            contract['permitted'].remove('ready')
            contract['prohibited'].append('ready')

    def test_argument_error_cannot_signal_applied(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/action_check.py')],
                                cwd=self.root, text=True, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
