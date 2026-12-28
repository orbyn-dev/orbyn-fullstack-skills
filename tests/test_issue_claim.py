import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/orbyn-workflow/scripts/issue_claim.py'
spec = importlib.util.spec_from_file_location('issue_claim', SCRIPT)
claim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(claim)

ACTOR = {'login': 'Dev', 'type': 'User'}
PATH = 'repos/example/project/issues/42'
OPEN = {'state': 'open', 'url': 'https://api.github.com/' + PATH, 'assignees': []}
MINE = dict(OPEN, assignees=[ACTOR])
OTHER = {'login': 'other'}


class IssueClaim(unittest.TestCase):
    def test_default_read_only_and_idempotent_claim(self):
        for issue, expected, requested in [(OPEN, 'unassigned', None), (MINE, 'assigned-to-you', 'dev')]:
            api = Mock(side_effect=[ACTOR, issue, [[]]])
            self.assertEqual(claim.check('example/project', 42, requested, read=api)['status'], expected)
            self.assertEqual(api.call_count, 3)

    def test_claim_requires_authoritative_readback(self):
        for issue in (MINE, OPEN, dict(OPEN, assignees=[ACTOR, OTHER])):
            api = Mock(side_effect=[ACTOR, OPEN, [[]], MINE, issue, [[]]])
            if issue == MINE:
                self.assertEqual(claim.check('example/project', 42, 'Dev', read=api)['status'], 'assigned-to-you')
            else:
                with self.assertRaises(ValueError):
                    claim.check('example/project', 42, 'Dev', read=api)
            self.assertEqual([call.args for call in api.call_args_list if call.kwargs.get('add')],
                             [(PATH + '/assignees',)])

    def test_unsafe_or_incomplete_input_never_writes(self):
        for login, issue, pages in [
            ('other', OPEN, [[]]), ('dev', dict(OPEN, pull_request={}), [[]]),
            ('dev', dict(OPEN, url='https://api.github.com/repos/other/project/issues/42'), [[]]),
            ('dev', dict(OPEN, state='closed'), [[]]), ('dev', dict(OPEN, assignees=[OTHER]), [[]]),
            ('dev', OPEN, []), ('dev', OPEN, [[{'state': 'closed'}], [{'state': 'open'}]]),
        ]:
            api = Mock(side_effect=[ACTOR, issue, pages])
            with self.assertRaises(ValueError):
                claim.check('example/project', 42, login, read=api)
            self.assertFalse(any('add' in call.kwargs for call in api.call_args_list))

    @patch.object(claim.subprocess, 'run')
    def test_adapter_paginates_and_adds_only_self(self, run):
        run.return_value.stdout = b'{}'
        claim.api(PATH + '/dependencies/blocked_by', pages=True)
        self.assertEqual(run.call_args.args[0][-2:], ['--paginate', '--slurp'])
        claim.api(PATH + '/assignees', add='dev')
        self.assertEqual(run.call_args.args[0][-4:], ['--method', 'POST', '-f', 'assignees[]=dev'])
