import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/'skills/orbyn-setup/scripts/consumer_impact.py'


def git(root, *args):
    subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True,
                   env={'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.invalid',
                        'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.invalid',
                        'PATH': '/usr/bin:/bin:/opt/homebrew/bin', 'HOME': str(root)})


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class ConsumerImpact(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        base = Path(self.folder.name)
        self.library = base/'library'
        write(self.library/'skills/tdd/SKILL.md', 'v1\n')
        write(self.library/'skills/why/SKILL.md', 'v1\n')
        write(self.library/'skills/how/SKILL.md', 'v1\n')
        git(self.library, 'init', '-q')
        git(self.library, 'add', '-A')
        git(self.library, 'commit', '-q', '-m', 'one')
        write(self.library/'skills/tdd/SKILL.md', 'v2\n')
        write(self.library/'skills/why/references/new.md', 'new\n')
        write(self.library/'README.md', 'not a skill\n')
        git(self.library, 'add', '-A')
        git(self.library, 'commit', '-q', '-m', 'two')
        self.workspace = base/'repo'
        app = self.workspace/'app'
        write(app/'AGENTS.md', '# App\nUse the `tdd` skill for every change.\nAsk why before reverting.\n')
        write(app/'.claude/skills/local/SKILL.md', 'Run /why before reverting.\n')
        write(app/'packages/api/AGENTS.md', 'The tdd skill applies here too.\n')
        git(app, 'init', '-q')
        write(self.workspace/'quiet/AGENTS.md', '# Show however you like; tdd-style is not tdd-ish\n')
        write(app/'node_modules/pkg/AGENTS.md', 'tdd inside a dependency\n')
        write(app/'.claude/node_modules/pkg/README.md', 'Run /why here.\n')
        git(self.workspace/'quiet', 'init', '-q')
        write(self.workspace/'app-wt/feature/AGENTS.md', 'tdd\n')
        (self.workspace/'app-wt/.git').mkdir(parents=True)
        write(self.workspace/'notes/AGENTS.md', 'tdd but not a git root\n')

    def tearDown(self):
        self.folder.cleanup()

    def run_script(self, *extra):
        return subprocess.run([sys.executable, str(SCRIPT), '--from', 'HEAD~1', '--library', str(self.library),
                               '--workspace', str(self.workspace), *extra], capture_output=True, text=True)

    def test_reports_changed_skills_and_where_each_target_names_them(self):
        result = self.run_script('--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['changed_skills'], ['tdd', 'why'])
        targets = {item['target']: item for item in data['targets']}
        self.assertEqual(set(targets), {'app', 'quiet'})
        self.assertEqual(targets['app']['mentioned']['tdd'], ['AGENTS.md:2', 'packages/api/AGENTS.md:1'])
        self.assertEqual(targets['app']['mentioned']['why'], ['.claude/skills/local/SKILL.md:1'])
        self.assertEqual(targets['quiet']['not_mentioned'], ['tdd', 'why'])

    def test_a_rename_reports_both_skill_folders(self):
        (self.library/'skills/newer').mkdir()
        git(self.library, 'mv', 'skills/how/SKILL.md', 'skills/newer/SKILL.md')
        git(self.library, 'commit', '-q', '-m', 'move')
        result = self.run_script('--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['changed_skills'], ['how', 'newer'])

    def test_text_report_names_unmentioned_skills(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('2 changed skill(s): tdd, why', result.stdout)
        self.assertIn('may still apply through the library: tdd, why', result.stdout)

    def test_targets_are_left_untouched(self):
        before = (self.workspace/'app/AGENTS.md').read_text()
        self.run_script()
        self.assertEqual((self.workspace/'app/AGENTS.md').read_text(), before)

    def test_a_bad_revision_fails_cleanly(self):
        result = subprocess.run([sys.executable, str(SCRIPT), '--from', 'no-such-rev', '--library', str(self.library),
                                 '--workspace', str(self.workspace)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('git failed', result.stderr)


if __name__ == '__main__':
    unittest.main()
