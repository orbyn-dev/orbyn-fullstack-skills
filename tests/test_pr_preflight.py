"""Check final Markdown against the target's selected requirements."""
from pathlib import Path
import runpy
import unittest

check = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                           'skills/orbyn-workflow/scripts/pr_preflight.py'))['check']


class Preflight(unittest.TestCase):
    def test_only_filled_fields_under_the_expected_heading_count(self):
        requirements = dict(fields=[('Trial', 'Outcome')], placeholders=['insert result'])
        body = '## Trial\r\n- Outcome: passed\r\n## Notes\r\n- Outcome: unrelated'
        self.assertEqual(check('Fix search', body, **requirements), [])
        for replacement in ('<!-- passed -->', '\tTBD', 'insert\tresult', 'ok\n- Outcome: duplicate',
                            '\n```md\n- Outcome: passed\n```', 'ok\n## Trial\n- Outcome: ok'):
            with self.subTest(replacement=replacement):
                self.assertTrue(check('Fix search', body.replace('passed', replacement), **requirements))

    def test_target_specific_title_and_evidence(self):
        self.assertEqual(check('Test', '## Proof\nOne pass', title_limit=4, sections=['Proof']), [])
        self.assertEqual(check('Test', 'Local text only'), [])
        self.assertTrue(check('Tests', 'Local text only', title_limit=4))
        self.assertTrue(check('Title\nbody', 'Local text only'))
        self.assertTrue(check(' \t ', 'Local text only'))
        self.assertTrue(check('Test', '## Proof\n<!-- run me -->\n## Other\npassed', sections=['Proof']))
