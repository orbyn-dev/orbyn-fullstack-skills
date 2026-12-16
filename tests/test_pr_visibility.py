"""Read-only PR receipts distinguish absent, stale and inaccessible work."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / 'skills/orbyn-workflow/scripts/pr_visibility.py'
spec = importlib.util.spec_from_file_location('pr_visibility', PATH)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
SHA = '1' * 40
ARGS = argparse.Namespace(repo='team/app', head_repo='owner/app', base='parent', target='.')
PR = dict(number=1, state='open', draft=True, html_url='https://github.com/team/app/pull/1',
          head=dict(repo=dict(full_name='owner/app'), ref='topic', sha=SHA),
          base=dict(repo=dict(full_name='team/app'), ref='parent'))


class Visibility(unittest.TestCase):
    def query(self, pages, final=SHA):
        replies = ['refs/heads/topic', SHA, json.dumps(pages), 'refs/heads/topic', final]
        with patch.object(subprocess, 'check_output', side_effect=replies) as run:
            result = tool.verify(ARGS)
            command = run.call_args_list[2].args[0]
            for arg in ['GET', '--paginate', '--slurp', 'head=owner:topic', 'state=all']:
                self.assertIn(arg, command)
            return result

    def test_resume_and_retarget(self):
        closed = dict(PR, state='closed', merged_at='2026-01-01')
        self.assertEqual(self.query([[]])['status'], 'absent')
        self.assertEqual(self.query([[closed]])['previous'][0]['state'], 'merged')
        result = self.query([[closed], [PR]])
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['open'][0]['url'], PR['html_url'])
        self.assertTrue(result['open'][0]['draft'])
        stale = dict(PR, head=dict(PR['head'], sha='2' * 40))
        wrong_base = dict(PR, base=dict(PR['base'], ref='main'))
        for pages in ([[stale]], [[wrong_base]], [[PR], [wrong_base]]):
            self.assertEqual(self.query(pages)['status'], 'mismatch')

    def test_incomplete_or_untrusted_results_never_prove_absence(self):
        for pages in ([], [None], [[dict(PR, html_url='https://example.org')]],
                      [[dict(PR, head=dict(PR['head'], repo=dict(full_name='other/app')))]]):
            with self.assertRaises(ValueError):
                self.query(pages)
        with self.assertRaises(ValueError):
            self.query([[]], final='2' * 40)
        with patch.object(argparse.ArgumentParser, 'parse_args', return_value=ARGS), \
                patch.object(subprocess, 'check_output', side_effect=subprocess.TimeoutExpired('gh', 30)), \
                patch('builtins.print') as output:
            self.assertEqual(tool.main(), 2)
            self.assertEqual(json.loads(output.call_args.args[0])['status'], 'unknown')
