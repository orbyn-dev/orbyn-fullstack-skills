import os
"""copy_check.py flags copied and closely paraphrased text and passes independent writing."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_tools import ROOT

SCRIPT = ROOT/'scripts/copy_check.py'
UPSTREAM = ('Always restate the goal in your own words before planning any work. Name the actual problem, '
            'the people it affects and the evidence that it exists, then list what would change if you were wrong. '
            'Keep the restatement short enough to read in one breath.')


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), 'compare', *map(str, args)], capture_output=True, text=True)



PADDING = ' '.join(f'independent{n} words{n} of{n} our{n} own{n}' for n in range(40))

class CopyCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.upstream = self.write('upstream.md', UPSTREAM)

    def write(self, name, text):
        path = self.dir/name
        path.write_text(text, encoding='utf-8')
        return path

    def test_identical_text_fails(self):
        ours = self.write('ours.md', UPSTREAM)
        result = run(ours, self.upstream)
        self.assertEqual(result.returncode, 1)
        self.assertIn('record as adapted', result.stdout)

    def test_markup_and_case_do_not_hide_a_copy(self):
        ours = self.write('ours.md', '## Goal\n\n**ALWAYS** restate the goal -- in your own words, before planning any work!')
        self.assertEqual(run(ours, self.upstream).returncode, 1)

    def test_paraphrase_with_a_twelve_word_run_fails_with_line_numbers(self):
        ours = self.write('ours.md', 'Short lead line of our own.\n'
                          'Our method: name the actual problem, the people it affects and the evidence that it exists, '
                          'then decide what to do next.\nClosing line.\n' + PADDING)
        result = run(ours, self.upstream, '--json')
        data = json.loads(result.stdout)
        self.assertEqual(result.returncode, 1)
        runs = data['results'][0]['runs']
        self.assertEqual(len(runs), 1)
        self.assertGreaterEqual(runs[0]['words'], 12)
        self.assertEqual((runs[0]['first_line'], runs[0]['last_line']), (2, 2))
        self.assertLess(data['results'][0]['overlap'], data['threshold'])

    def test_a_revision_that_looks_like_an_option_is_refused(self):
        ours = self.write('ours.md', 'anything')
        result = run(ours, 'git:/tmp:--output=/tmp/x:path')
        self.assertEqual(result.returncode, 2)
        self.assertIn('may not start with', result.stderr + result.stdout)

    def test_non_ascii_words_are_compared(self):
        text = 'один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать'
        ours, theirs = self.write('ours.md', text), self.write('theirs.md', text)
        self.assertEqual(run(ours, theirs).returncode, 1)

    def test_two_shorter_copies_from_different_places_are_not_one_run(self):
        numbers = 'one two three four five six seven eight nine ten eleven twelve'.split()
        padding = ' '.join(f'pad{n}' for n in range(100))
        ours = self.write('ours.md', ' '.join(numbers) + ' ' + padding)
        theirs = self.write('theirs.md', ' '.join(numbers[:10]) + ' separator ' + ' '.join(numbers[2:]))
        result = run(ours, theirs, '--json')
        data = json.loads(result.stdout)['results'][0]
        self.assertLess(data['overlap'], 0.10)
        self.assertEqual(data['runs'], [])
        self.assertEqual(result.returncode, 0)

    def test_a_run_shorter_than_the_window_is_refused(self):
        ours = self.write('ours.md', 'seven words that match on both sides')
        self.assertEqual(run(ours, ours, '--run', '7').returncode, 2)

    def test_repeated_text_reports_only_the_longest_run(self):
        text = ' '.join(['echo'] * 13)
        ours = self.write('ours.md', text)
        data = json.loads(run(ours, ours, '--json').stdout)['results'][0]
        self.assertEqual([r['words'] for r in data['runs']], [13])

    def test_a_git_source_is_read_as_utf8(self):
        repo = self.dir/'utf8repo'
        repo.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env['PYTHONIOENCODING'] = 'cp1252'
        git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True, text=True, env=env)
        git('init', '-q')
        git('config', 'user.email', 't@example.invalid')
        git('config', 'user.name', 't')
        text = ' '.join(['café'] * 12)
        (repo/'f.md').write_text(text, encoding='utf-8')
        git('add', '.')
        git('commit', '-q', '-m', 'one')
        ours = self.write('ours.md', text)
        self.assertEqual(run(ours, f'git:{repo}:HEAD:f.md').returncode, 1)

    def test_git_output_is_decoded_as_utf8_whatever_the_locale(self):
        import importlib.util
        from unittest import mock
        spec = importlib.util.spec_from_file_location('copy_check_under_test', ROOT/'scripts/copy_check.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        seen = {}
        def fake_run(args, **kwargs):
            seen.update(kwargs)
            return subprocess.CompletedProcess(args, 0, stdout='text', stderr='')
        with mock.patch.object(module.subprocess, 'run', fake_run):
            module.read_source('git:/repo:HEAD:file.md')
        self.assertEqual(seen.get('encoding'), 'utf-8')

    def test_independent_text_on_the_same_topic_passes(self):
        ours = self.write('ours.md', 'Before you plan, say what the user asked for in a sentence. If the request hides a '
                          'different underlying need, name it and check it with them. Plans built on a misread goal waste '
                          'the whole effort, however good the execution turns out to be.')
        result = run(ours, self.upstream)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn('below both limits', result.stdout)

    def test_threshold_option_controls_the_overlap_limit(self):
        ours = self.write('ours.md', 'Name the actual problem, the people it affects and the evidence. ' + 'unrelated words here ' * 30)
        self.assertEqual(run(ours, self.upstream, '--run', '99').returncode, 0)
        self.assertEqual(run(ours, self.upstream, '--run', '99', '--threshold', '0.01').returncode, 1)

    def test_git_source_reads_a_revision_without_checkout(self):
        repo = self.dir/'repo'
        repo.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True, text=True, env=env)
        git('init', '-q')
        git('config', 'user.email', 't@example.invalid')
        git('config', 'user.name', 't')
        (repo/'skill.md').write_text(UPSTREAM, encoding='utf-8')
        git('add', '.')
        git('commit', '-q', '-m', 'one')
        rev = git('rev-parse', 'HEAD').stdout.strip()
        (repo/'skill.md').write_text('changed entirely', encoding='utf-8')
        git('commit', '-qam', 'two')
        ours = self.write('ours.md', UPSTREAM)
        self.assertEqual(run(ours, f'git:{repo}:{rev}:skill.md').returncode, 1)
        self.assertEqual(run(ours, f'git:{repo}:HEAD:skill.md').returncode, 0)

    def test_unreadable_source_exits_two(self):
        ours = self.write('ours.md', UPSTREAM)
        self.assertEqual(run(ours, self.dir/'missing.md').returncode, 2)
        self.assertEqual(run(ours, 'git:/nonexistent:HEAD:x').returncode, 2)


if __name__ == '__main__':
    unittest.main()
