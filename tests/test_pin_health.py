"""pin_health.py ranks upstream sources from a synthetic provenance and snapshot tree."""
import datetime
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_tools import ROOT

SCRIPT = ROOT/'scripts/pin_health.py'
REV = 'a'*40


def adapted(slug, revision=REV, **extra):
    return {'relationship': 'adapted', 'source': f'https://github.com/{slug}/blob/{revision}/x/SKILL.md',
            'revision': revision, 'license': 'MIT', **extra}


def reviewed(slug, relationship):
    return {'source': f'https://github.com/{slug}/tree/{REV}', 'revision': REV, 'relationship': relationship}


class PinHealthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        skills = {
            'alpha': {'relationship': 'original', 'source': 'https://github.com/own/lib/tree/main/skills/alpha',
                      'incorporated_material': [adapted('acme/fresh', relationship='adapted 2026-11-20'),
                                                adapted('acme/old', relationship='adapted 2026-01-05')],
                      'reviewed_inspiration': [reviewed('acme/ideas', 'reviewed 2026-11-25; no text imported')]},
            'beta': {'relationship': 'original', 'source': 'https://github.com/own/lib/tree/main/skills/beta',
                     'incorporated_material': [adapted('acme/undated')],
                     'reviewed_sources': [reviewed('acme/fresh', 'reviewed 2026-11-27')]},
        }
        (self.root/'provenance.json').write_text(json.dumps({'schema_version': 1, 'skills': skills}), encoding='utf-8')
        snap = self.root/'skills/alpha/references/upstream/snapped'
        snap.mkdir(parents=True)
        (snap/'snapshot.json').write_text(json.dumps({
            'repository': 'https://github.com/acme/snapped', 'revision': REV, 'retrieved_on': '2026-11-01',
            'license': 'MIT', 'files': {'SOURCE.md': {'source_path': 'SKILL.md'}}}), encoding='utf-8')

    def report(self, *extra):
        result = subprocess.run([sys.executable, str(SCRIPT), '--root', str(self.root), '--today', '2026-11-29',
                                 '--json', *extra], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        return data, {row['source']: row for row in data['sources']}

    def test_recommendations(self):
        _, rows = self.report()
        self.assertEqual(rows['acme/fresh']['recommendation'], 'keep')
        self.assertEqual(rows['acme/old']['recommendation'], 're-review')
        self.assertEqual(rows['acme/undated']['recommendation'], 're-review')
        self.assertEqual(rows['acme/ideas']['recommendation'], 'consider dropping')
        self.assertEqual(rows['acme/snapped']['recommendation'], 'keep')

    def test_counts_and_dates(self):
        _, rows = self.report()
        fresh = rows['acme/fresh']
        self.assertEqual((fresh['adapted'], fresh['reviewed_only'], fresh['pins']), (1, 1, 1))
        self.assertEqual(fresh['skills'], ['alpha', 'beta'])
        self.assertEqual((fresh['latest_date'], fresh['days_since']), ('2026-11-27', 2))
        self.assertEqual(rows['acme/snapped']['latest_date'], '2026-11-01')
        self.assertNotIn('own/lib', rows)

    def test_stale_days_option_and_ordering(self):
        data, rows = self.report('--stale-days', '10')
        self.assertEqual(rows['acme/snapped']['recommendation'], 're-review')
        order = [row['recommendation'] for row in data['sources']]
        self.assertEqual(order, sorted(order, key={'re-review': 0, 'consider dropping': 1, 'keep': 2}.get))
        self.assertEqual(sum(data['summary'].values()), len(data['sources']))

    def test_text_output_ends_with_a_summary_line(self):
        result = subprocess.run([sys.executable, str(SCRIPT), '--root', str(self.root), '--today', '2026-11-29'],
                                capture_output=True, text=True)
        self.assertEqual(result.stdout.splitlines()[-1], '5 sources: 2 re-review, 1 consider dropping, 2 keep')



class ImpossibleDates(unittest.TestCase):
    def test_an_impossible_date_is_skipped_not_fatal(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
        import pin_health
        found = pin_health.dates_in({'relationship': 'reviewed 2026-02-30, then 2026-03-01'})
        self.assertEqual(found, ['2026-03-01'])

if __name__ == '__main__':
    unittest.main()
