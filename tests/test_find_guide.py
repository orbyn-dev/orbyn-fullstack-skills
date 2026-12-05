"""orbyn-modern-web find_guide.py: offline search and listing over the bundled guides."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / 'skills/orbyn-modern-web/scripts/find_guide.py'


def run(*args):
    return subprocess.run([sys.executable, '-I', str(TOOL), *args], capture_output=True, text=True)


class FixtureGuides(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.guide('ui-behaviors', 'light-dismiss-a-dialog', 'Light-Dismiss a Dialog',
                   'Close a dialog when the backdrop is clicked with closedby.')
        self.guide('ui-components', 'dialog', 'Dialog', 'Use the native dialog element.')
        self.guide('css', 'container-queries', 'Size-aware styling',
                   'Style a component from its container size. A dialog may use it too.')

    def guide(self, category, stem, title, text):
        path = self.root / category / f'{stem}.md'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'# {title}\n\n{text}\n')

    def search(self, query, *extra):
        result = run('search', query, '--json', '--root', str(self.root), *extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [row['id'] for row in json.loads(result.stdout)]

    def test_title_match_outranks_body_mention(self):
        self.assertEqual(self.search('dialog backdrop'),
                         ['light-dismiss-a-dialog', 'dialog', 'container-queries'])

    def test_plural_query_finds_singular_title(self):
        self.assertIn('dialog', self.search('dialogs'))

    def test_one_stray_word_does_not_hide_a_match(self):
        self.assertEqual(self.search('dialog confirmation')[0], 'dialog')

    def test_mostly_unknown_words_return_nothing(self):
        self.assertEqual(self.search('zebra quantum dialog'), [])
        text = run('search', 'zebra quantum', '--root', str(self.root))
        self.assertIn('No guide matches', text.stdout)

    def test_limit_caps_results(self):
        self.assertEqual(len(self.search('dialog', '--limit', '1')), 1)

    def test_list_filters_by_category(self):
        result = run('list', '--category', 'css', '--json', '--root', str(self.root))
        rows = json.loads(result.stdout)
        self.assertEqual([(r['category'], r['id'], r['title']) for r in rows],
                         [('css', 'container-queries', 'Size-aware styling')])
        self.assertTrue(rows[0]['description'].startswith('Style a component'))

    def test_unknown_category_fails_and_names_known_ones(self):
        result = run('list', '--category', 'nope', '--root', str(self.root))
        self.assertEqual(result.returncode, 2)
        self.assertIn('css', result.stderr)

    def test_missing_guides_fail(self):
        result = run('list', '--root', str(self.root / 'missing'))
        self.assertEqual(result.returncode, 2)
        self.assertIn('no guides', result.stderr)


class BundledGuides(unittest.TestCase):
    def test_bundled_snapshot_answers_common_queries(self):
        expected = {
            'light dismiss dialog': 'light-dismiss-a-dialog',
            'sanitize html': 'sanitize-untrusted-html',
            'dark mode': 'dark-mode',
        }
        for query, guide in expected.items():
            with self.subTest(query=query):
                result = run('search', query, '--json', '--limit', '3')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(guide, [row['id'] for row in json.loads(result.stdout)])


if __name__ == '__main__':
    unittest.main()
