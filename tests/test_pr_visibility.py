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

    def test_scope_uses_stricter_published_or_local_comparison(self):
        import sys
        parent = '2' * 40
        args = argparse.Namespace(**vars(ARGS), scope=['1', parent])
        detail = dict(PR, base=dict(PR['base'], sha=parent), additions=30, deletions=10,
                      changed_files=2, commits=1)
        with patch.object(sys, 'path', [str(PATH.parent), *sys.path]):
            import pr_scope
        for remote, local, decision in [(40, 2, 'ok'), (500, 2, 'split'), (2000, 2, 'oversize'),
                                        (40, 100, 'oversize')]:
            replies = ['refs/heads/topic', SHA, json.dumps([[PR]]),
                       json.dumps(dict(detail, additions=remote - 10)), 'refs/heads/topic', SHA]
            measured = dict(pr_scope.assess(30, 10, local, 1), base=parent, head=SHA)
            with patch.object(subprocess, 'check_output', side_effect=replies) as run, \
                    patch.object(pr_scope, 'measure', return_value=measured) as measure:
                result = tool.verify(args)
            self.assertEqual(result['scope']['decision'], decision)
            self.assertEqual(run.call_args_list[3].args[0][-1], 'repos/team/app/pulls/1')
            measure.assert_called_once_with('.', parent, SHA)

    def test_scope_cannot_reuse_a_stale_or_partial_detail(self):
        import sys
        parent = '2' * 40
        args = argparse.Namespace(**vars(ARGS), scope=['1', parent])
        detail = dict(PR, base=dict(PR['base'], sha=parent), additions=30, deletions=10,
                      changed_files=2, commits=1)
        for change in [dict(number=2), dict(base=dict(PR['base'], sha='3' * 40)),
                       dict(head=dict(PR['head'], sha='4' * 40)), dict(state='closed', merged_at=None),
                       dict(changed_files=None), dict(commits=True)]:
            replies = ['refs/heads/topic', SHA, json.dumps([[PR]]), json.dumps(dict(detail, **change))]
            with patch.object(sys, 'path', [str(PATH.parent), *sys.path]), \
                    patch.object(subprocess, 'check_output', side_effect=replies), \
                    patch.object(argparse.ArgumentParser, 'parse_args', return_value=args), \
                    patch('builtins.print') as output:
                self.assertEqual(tool.main(), 2)
                self.assertEqual(json.loads(output.call_args.args[0])['status'], 'unknown')
