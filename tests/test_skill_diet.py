"""skill_diet.py on a synthetic skills tree: counts, orphans, missing links, eval coverage and ranking."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/orbyn-skill-creator/scripts/skill_diet.py'


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def build(root):
    big = root / 'skills/big'
    write(big / 'SKILL.md', '---\nname: big\ndescription: x\n---\n' + 'word ' * 50 + '\n[a](references/a.md) [gone](references/gone.md)\n')
    write(big / 'references/a.md', 'alpha beta gamma\n[b](b.md) [c](c.md) [f](fenced.md) [d](d.md) [e](e.md) [f](f.md)\n')
    write(big / 'references/b.md', 'one two\n')
    write(big / 'references/lonely.md', 'nobody links here\n')
    write(big / 'references/fenced.md', 'see\n```\n[lonely](lonely.md)\n```\nand `[lonely](lonely.md)` inline\n')
    write(big / 'references/c.md', 'linked from a\n[ref guide][g] and [angle](<angle.md>)\n\n[g]: refstyle.md\n')
    write(big / 'references/refstyle.md', 'reached by a reference-style link\n')
    write(big / 'references/angle.md', 'reached by an angle-bracket link\n')
    write(big / 'references/quoted.md', 'reached by a link with a single-quoted title\n')
    write(big / 'references/unused.md', 'only named by an unused definition\n')
    write(big / 'references/d.md', "[q](quoted.md 'Title') and [short]\n\n[spare]: unused.md\n[short]: shortcut.md\n")
    write(big / 'references/shortcut.md', 'reached by a shortcut reference link\n')
    write(big / 'references/e.md', 'See [colon]: details\n\n[colon]: colon.md\n[titled]: titled.md "See [titled]"\n')
    write(big / 'references/colon.md', 'reached by a shortcut link followed by a colon\n')
    write(big / 'references/f.md', '[p](paren(1).md) and [s](with%20space.md) and [collapsed][]\n\n'
          '[collapsed]: collapsed.md\n[multi]: multi.md "See\n[multi]"\n')
    write(big / 'references/collapsed.md', 'reached by a collapsed reference link\n')
    write(big / 'references/multi.md', 'named only in its own two-line definition title\n')
    write(big / 'references/paren(1).md', 'a name with parentheses\n')
    write(big / 'references/with space.md', 'a name with a space\n')
    write(big / 'references/titled.md', 'only named in its own definition title\n')
    write(root / 'skills/orbyn-skill-creator/evals/executable/run-one/case.json', json.dumps({'expected_skill': 'small'}))
    write(big / 'references/data.json', '{}')
    write(root / 'skills/small/SKILL.md', '---\nname: small\ndescription: y\n---\nfew words\n')
    write(root / 'skills/orbyn-skill-creator/evals/cases.json', json.dumps({'schema_version': 1, 'cases': [
        {'id': 'one', 'expected_skills': ['big']}, {'id': 'two', 'expected_skills': ['big', 'small']}]}))


def run(root, *args):
    done = subprocess.run([sys.executable, str(SCRIPT), '--root', str(root), *args], capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


class SkillDietTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        build(self.root)
        self.addCleanup(self.tmp.cleanup)

    def rows(self, *args):
        code, out, _ = run(self.root, '--json', *args)
        self.assertEqual(code, 0)
        return {r['skill']: r for r in json.loads(out)}

    def test_counts_exclude_frontmatter(self):
        big = self.rows()['big']
        self.assertEqual(big['entry_words'], 52)
        self.assertEqual(big['references'], 20)
        self.assertEqual(big['eval_cases'], 2)

    def test_orphans_and_missing_links(self):
        big = self.rows()['big']
        self.assertEqual(big['orphans'], ['references/lonely.md', 'references/multi.md', 'references/titled.md', 'references/unused.md'])
        self.assertEqual(big['missing_links'], ['SKILL.md -> gone.md'])

    def test_links_inside_code_are_not_links(self):
        self.assertIn('references/lonely.md', self.rows()['big']['orphans'])

    def test_reference_style_and_angle_bracket_links_count(self):
        big = self.rows()['big']
        self.assertNotIn('references/refstyle.md', big['orphans'])
        self.assertNotIn('references/angle.md', big['orphans'])
        self.assertNotIn('references/quoted.md', big['orphans'])
        self.assertNotIn('references/shortcut.md', big['orphans'])
        self.assertNotIn('references/colon.md', big['orphans'])
        self.assertNotIn('references/paren(1).md', big['orphans'])
        self.assertNotIn('references/with space.md', big['orphans'])
        self.assertNotIn('references/collapsed.md', big['orphans'])
        self.assertIn('references/multi.md', big['orphans'])
        self.assertIn('references/titled.md', big['orphans'])
        self.assertIn('references/unused.md', big['orphans'])
        self.assertEqual([m for m in big['missing_links'] if 'angle' in m or 'refstyle' in m], [])

    def test_executable_cases_count(self):
        self.assertEqual(self.rows()['small']['eval_cases'], 2)

    def test_ranking_and_single_skill(self):
        code, out, _ = run(self.root, '--json')
        self.assertEqual([r['skill'] for r in json.loads(out)], ['big', 'small'])
        self.assertEqual(list(self.rows('--skill', 'small')), ['small'])

    def test_unknown_skill_fails(self):
        code, _, err = run(self.root, '--skill', 'nope')
        self.assertEqual(code, 2)
        self.assertIn('unknown skill', err)

    def test_table_output(self):
        code, out, _ = run(self.root)
        self.assertEqual(code, 0)
        self.assertIn('big', out.splitlines()[1])


if __name__ == '__main__':
    unittest.main()
