"""Protect the shared issue description on retries and conflicting edits."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_tools import ROOT, module

SCRIPT = ROOT/'skills/orbyn-workflow/scripts/issue_handoff.py'
handoff = module('issue_handoff', SCRIPT)


class IssueHandoffTests(unittest.TestCase):
    def test_preserves_human_edits_and_accepts_replay_after_lost_reply(self):
        base = dict(node_id='issue-A', body=None)
        first = dict(node_id='issue-A', public_summary='First checkpoint')
        old = dict(base, body=handoff.prepare(base, base, first))
        current = dict(base, body='New context\r\n' + old['body'] + '\r\nNext question')
        update = dict(first, public_summary='Check reconnect')
        result = handoff.prepare(old, current, update)
        self.assertTrue(result.startswith('New context\r\n'))
        self.assertTrue(result.endswith('\r\nNext question'))
        self.assertIn('Check reconnect', result)
        self.assertNotIn('First checkpoint', result)
        self.assertEqual(handoff.prepare(old, dict(current, body=result), update), result)

    def test_conflicting_issue_or_handoff_never_produces_a_body(self):
        base = dict(node_id='issue-A', body='')
        summary = dict(node_id='issue-A', public_summary='Compare revisions')
        remote = handoff.prepare(base, base, dict(summary, public_summary='New work'))
        for current in (dict(base, node_id='issue-B'), dict(base, body=remote),
                        dict(base, body=remote + remote), dict(base, body=handoff.START)):
            with self.subTest(current=current), self.assertRaises(ValueError):
                handoff.prepare(base, current, summary)

    def test_cli_rejects_private_summary_without_echoing_the_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'input.json'
            path.write_text(json.dumps(dict(node_id='a', body='Original', public_summary='/home/example/notes')),
                            encoding='utf-8')
            result = subprocess.run([sys.executable, SCRIPT, '--base', path, '--current', path,
                                     '--public-summary', path], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b'')
            self.assertNotIn(b'/home/example', result.stderr)
