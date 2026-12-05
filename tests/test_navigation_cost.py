"""navigation_cost.py counts how much an agent looked around; the paired navigation cases grade with the fake host."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/orbyn-skill-creator/scripts'
sys.path.insert(0, str(SCRIPTS))


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


nav = load('navigation_cost')
eval_run = load('eval_run')
evaluate = load('evaluate')
PAIRS = (('navigation-flat-discount', 'navigation-foldered-discount'), ('navigation-flat-region', 'navigation-foldered-region'))
CASES = tuple(case for pair in PAIRS for case in pair)


def tool(name, **inp):
    return {'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'name': name, 'input': inp}]}}


class TrialCostTests(unittest.TestCase):
    def test_counts_reads_searches_and_shell_reads(self):
        events = [tool('Grep', pattern='discount'), tool('Read', file_path='shop.py'), tool('Read', file_path='shop.py'),
                  tool('Bash', command='grep -rn total . && sed -n 1,40p shop/pricing/totals.py'), tool('Edit', file_path='shop.py')]
        self.assertEqual(nav.trial_cost(events), {'tool_calls': 5, 'files_read': 2, 'searches': 2})

    def test_one_file_counts_once_and_cat_lists_count_each_file(self):
        work = '/private/var/folders/x/T/orbyn-eval-work-ab12/repo/'
        events = [tool('Read', file_path=work + 'shop.py'), tool('Bash', command='cat -n shop.py tests/test_shop.py && echo --'),
                  tool('Bash', command="sed -n '1,20p' ./shop/money.py | head -5")]
        self.assertEqual(nav.trial_cost(events)['files_read'], 3)

    def test_quoted_separators_and_two_sed_reads(self):
        events = [tool('Bash', command="sed -n '1,20p;30,40p' shop.py"), tool('Bash', command='sed -n 1,40p a.py && sed -n 1,40p b.py'),
                  tool('Bash', command='cat a.py | grep x; head -5 "c d.py"')]
        self.assertEqual(nav.trial_cost(events)['files_read'], 4)

    def test_input_redirection_counts_and_output_does_not(self):
        events = [tool('Bash', command='cat < shop.py'), tool('Bash', command='cat a.py > output.txt'),
                  tool('Bash', command='head -5 b.py 2> err.log')]
        self.assertEqual(nav.trial_cost(events)['files_read'], 3)

    def test_a_missing_stream_is_unknown_not_zero(self):
        base = Path(tempfile.mkdtemp())
        (base / 'run.json').write_text(json.dumps({'results': [
            {'case_id': 'c', 'status': 'completed', 'outcome': 'pass', 'event_stream': 'events/gone.jsonl', 'turns': 3, 'total_tokens': 9}]}))
        rows = nav.summarize(nav.trials(base / 'run.json'))
        self.assertEqual((rows['c']['tool_calls'], rows['c']['streams_missing']), (None, 1))
        self.assertTrue(any('missing' in w for w in nav.compare(rows['c'], rows['c'])['warnings']))

    def test_malformed_events_count_nothing(self):
        self.assertEqual(nav.trial_cost(['text', {'type': 'assistant', 'message': 'x'}]),
                         {'tool_calls': 0, 'files_read': 0, 'searches': 0})


class CompareTests(unittest.TestCase):
    def row(self, trials, passed, calls):
        return {'trials': trials, 'passed': passed, 'tool_calls': calls, 'files_read': 1, 'searches': 1,
                'turns': None, 'tokens': 100}

    def test_change_and_thin_evidence_warning(self):
        report = nav.compare(self.row(1, 1, 9), self.row(1, 1, 4))
        self.assertEqual(report['change']['tool_calls'], -5)
        self.assertIsNone(report['change']['turns'])
        self.assertEqual(len(report['warnings']), 1)
        partial = dict(self.row(3, 3, 4), tokens_known=1)
        self.assertTrue(any('tokens known for 1 of 3' in w for w in nav.compare(self.row(3, 3, 9), partial)['warnings']))

    def test_different_pass_rates_are_flagged(self):
        report = nav.compare(self.row(3, 3, 9), self.row(3, 1, 4))
        self.assertTrue(any('pass rates differ' in w for w in report['warnings']))


class PairedCaseTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())
        (self.base / 'work').mkdir()
        self.cases = {c['id']: c for c in evaluate.load_executable() if c['id'] in CASES}

    def run_cases(self, agent):
        runner = eval_run.Runner(eval_run.FakeHost(agent), [self.cases[i] for i in CASES], self.base / agent,
                                 eval_run.Cache(self.base / f'cache-{agent}'), eval_run.Budget(10), eval_run.Cleanup(),
                                 self.base / 'work')
        runner.cases_dir = evaluate.EXECUTABLE
        self.addCleanup(runner.cleanup.close)
        with contextlib.redirect_stdout(io.StringIO()):
            for case_id in CASES:
                runner.run_case(self.cases[case_id], 'with', ['fake'], 1)
            runner.finish(1, None, ['fake'])
        return self.base / agent / 'with/fake/run.json'

    def test_both_layouts_share_the_task_and_hidden_tests(self):
        for pair in PAIRS:
            flat, foldered = (self.cases[i] for i in pair)
            self.assertEqual(flat['prompt'], foldered['prompt'])
            hidden = [(c['dir'] / 'key/hidden/hidden_tests/test_shop_hidden.py').read_text() for c in (flat, foldered)]
            self.assertEqual(hidden[0], hidden[1])

    def test_the_region_symptom_does_not_name_its_cause(self):
        prompt = self.cases['navigation-flat-region']['prompt'].lower()
        source = (self.cases['navigation-foldered-region']['dir'] / 'fixture/shop/customers/addresses.py').read_text().lower()
        for word in ('france', 'germany', 'vat'):
            self.assertIn(word, prompt)
            self.assertNotIn(word, source)

    def test_fix_passes_and_no_change_fails_in_both_layouts(self):
        good = nav.summarize(nav.trials(self.run_cases('good')))
        bad = nav.summarize(nav.trials(self.run_cases('bad')))
        for case_id in CASES:
            self.assertEqual((good[case_id]['passed'], bad[case_id]['passed']), (1, 0), case_id)

    def test_cli_compare_prints_the_change(self):
        run = self.run_cases('good')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = nav.main(['compare', '--before', str(run), '--before-case', CASES[0], '--after', str(run),
                             '--after-case', CASES[1], '--json'])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())['change']['tokens'], -5000)


if __name__ == '__main__':
    unittest.main()
