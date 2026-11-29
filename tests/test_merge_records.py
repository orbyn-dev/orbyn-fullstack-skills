import os
"""The record merge driver merges parallel JSON edits through real Git merges."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_tools import ROOT

SCRIPT = ROOT/'scripts/merge_records.py'
CASES = 'skills/orbyn-skill-creator/evals/cases.json'


def dump(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + '\n'


def source(name):
    return {'credit': name, 'source': f'https://example.test/{name}', 'revision': name*7, 'relationship': 'reviewed'}


def entry(name):
    return {'tool': 'Claude Code', 'model': name, 'date': '2026-11-29', 'scope': f'scope é {name}'}


def case(name, prompt='p'):
    return {'id': name, 'kind': 'routing', 'prompt': prompt, 'expected_skills': ['x']}


def provenance(authoring=(), reviewed=(), **extra):
    skill = {'relationship': 'original', 'authoring': list(authoring), 'reviewed_sources': list(reviewed), **extra}
    return {'schema_version': 1, 'skills': {'orbyn-skill-creator': skill, 'other': {'relationship': 'original'}}}


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        (self.repo/'scripts').mkdir()
        shutil.copy(SCRIPT, self.repo/'scripts/merge_records.py')
        (self.repo/'skills/orbyn-skill-creator/evals').mkdir(parents=True)
        (self.repo/'.gitattributes').write_text(
            f'provenance.json merge=orbyn-records\n{CASES} merge=orbyn-records\n')
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.email', 't@example.test')
        self.git('config', 'user.name', 'Test')

    def isolated_env(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1', HOME=str(self.repo))
        return env

    def git(self, *args, check=True):
        done = subprocess.run(['git', *args], cwd=self.repo, capture_output=True, text=True, env=self.isolated_env())
        if check and done.returncode:
            raise AssertionError(done.stderr)
        return done

    def driver(self, *args):
        return subprocess.run([sys.executable, 'scripts/merge_records.py', *args], cwd=self.repo,
                              capture_output=True, text=True, env=self.isolated_env())

    def write(self, name, value):
        (self.repo/name).write_text(dump(value), encoding='utf-8')

    def read(self, name):
        return json.loads((self.repo/name).read_text(encoding='utf-8'))

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)

    def branch_edit(self, branch, edit):
        self.git('checkout', '-q', '-b', branch, 'main')
        edit()
        self.commit(branch)
        self.git('checkout', '-q', 'main')

    def start(self, prov, cases):
        self.write('provenance.json', prov)
        self.write(CASES, {'schema_version': 1, 'cases': cases})
        self.commit('base')
        self.driver('--install')


class MergeTests(RepoCase):
    def test_parallel_appends_keep_every_entry_and_field(self):
        base_source = source('a')
        self.start(provenance([entry('m0')], [base_source]), [case('c0')])

        def edit(name):
            def run():
                prov = self.read('provenance.json')
                skill = prov['skills']['orbyn-skill-creator']
                skill['authoring'].append(entry(name))
                skill['reviewed_sources'].append(source(name))
                self.write('provenance.json', prov)
                cases = self.read(CASES)
                cases['cases'].append(case(name, prompt=f'prompt {name}'))
                self.write(CASES, cases)
            return run

        self.branch_edit('one', edit('b'))
        self.branch_edit('two', edit('c'))
        self.git('merge', '-q', 'one')
        done = self.git('merge', '-q', 'two', check=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        skill = self.read('provenance.json')['skills']['orbyn-skill-creator']
        self.assertEqual([e['model'] for e in skill['authoring']], ['m0', 'b', 'c'])
        self.assertEqual([s['credit'] for s in skill['reviewed_sources']], ['a', 'b', 'c'])
        self.assertEqual(skill['reviewed_sources'][2], source('c'))
        self.assertEqual([c['id'] for c in self.read(CASES)['cases']], ['c0', 'b', 'c'])
        self.assertEqual(self.read(CASES)['cases'][2]['prompt'], 'prompt c')
        self.assertEqual(self.read('provenance.json')['skills']['other'], {'relationship': 'original'})

    def test_changes_to_different_fields_of_one_entry_merge(self):
        self.start(provenance(reviewed=[source('a')]), [case('c0')])

        def field(key, value):
            def run():
                prov = self.read('provenance.json')
                prov['skills']['orbyn-skill-creator']['reviewed_sources'][0][key] = value
                self.write('provenance.json', prov)
            return run

        self.branch_edit('one', field('credit', 'New credit'))
        self.branch_edit('two', field('relationship', 'adapted'))
        self.git('merge', '-q', 'one')
        self.assertEqual(self.git('merge', '-q', 'two', check=False).returncode, 0)
        merged = self.read('provenance.json')['skills']['orbyn-skill-creator']['reviewed_sources']
        self.assertEqual(merged, [{**source('a'), 'credit': 'New credit', 'relationship': 'adapted'}])

    def test_removal_wins_only_when_the_other_side_left_the_element_alone(self):
        self.start(provenance(), [case('c0'), case('c1'), case('c2')])

        def drop(name):
            def run():
                cases = self.read(CASES)
                cases['cases'] = [c for c in cases['cases'] if c['id'] != name]
                self.write(CASES, cases)
            return run

        def edit_c2():
            cases = self.read(CASES)
            cases['cases'][2]['prompt'] = 'changed'
            self.write(CASES, cases)

        self.branch_edit('one', drop('c1'))
        self.branch_edit('two', edit_c2)
        self.branch_edit('three', drop('c2'))
        self.git('merge', '-q', 'one')
        self.git('merge', '-q', 'two')
        self.assertEqual([c['id'] for c in self.read(CASES)['cases']], ['c0', 'c2'])
        done = self.git('merge', '-q', 'three', check=False)
        self.assertEqual(done.returncode, 1)

    def test_scalar_conflict_exits_one_and_leaves_the_conflict(self):
        self.start(provenance(), [case('c0', 'base')])

        def prompt(text):
            def run():
                cases = self.read(CASES)
                cases['cases'][0]['prompt'] = text
                self.write(CASES, cases)
            return run

        self.branch_edit('one', prompt('left'))
        self.branch_edit('two', prompt('right'))
        self.git('merge', '-q', 'one')
        done = self.git('merge', '-q', 'two', check=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn('conflict', done.stdout + done.stderr)
        self.assertIn(CASES, self.git('diff', '--name-only', '--diff-filter=U').stdout)

    def test_unchanged_merge_is_byte_identical(self):
        self.start(provenance([entry('m0')], [source('a')]), [case('c0')])
        base, ours, theirs = (self.repo/n for n in ('base.json', 'ours.json', 'theirs.json'))
        for path in (base, ours, theirs):
            path.write_bytes((self.repo/'provenance.json').read_bytes())
        before = ours.read_bytes()
        done = self.driver(str(base), str(ours), str(theirs), 'provenance.json')
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(ours.read_bytes(), before)


class DriverTests(RepoCase):
    def files(self, base, ours, theirs):
        paths = []
        for name, value in (('b', base), ('o', ours), ('t', theirs)):
            (self.repo/name).write_text(dump(value), encoding='utf-8')
            paths.append(name)
        return paths

    def test_conflict_names_each_path_and_leaves_ours_untouched(self):
        base = {'a': {'x': 1}, 'b': 1, 'cases': [{'id': 'k', 'v': 1}]}
        ours = {'a': {'x': 2}, 'b': 1, 'cases': [{'id': 'k', 'v': 2}]}
        theirs = {'a': {'x': 3}, 'b': 5, 'cases': [{'id': 'k', 'v': 3}]}
        paths = self.files(base, ours, theirs)
        before = (self.repo/'o').read_bytes()
        done = self.driver(*paths, 'x.json')
        self.assertEqual(done.returncode, 1)
        self.assertIn('a.x', done.stderr)
        self.assertIn('cases[k].v', done.stderr)
        self.assertNotIn('conflict at b\n', done.stderr)
        self.assertEqual((self.repo/'o').read_bytes(), before)

    def test_change_against_removal_conflicts(self):
        base = {'cases': [{'id': 'k', 'v': 1}]}
        done = self.driver(*self.files(base, {'cases': []}, {'cases': [{'id': 'k', 'v': 2}]}))
        self.assertEqual(done.returncode, 1)

    def test_one_authoring_entry_edited_differently_on_both_sides_conflicts(self):
        base = {'authoring': [{'tool': 'x', 'scope': 's'}]}
        ours = {'authoring': [{'tool': 'x', 'scope': 's1'}]}
        theirs = {'authoring': [{'tool': 'x', 'scope': 's2'}]}
        paths = self.files(base, ours, theirs)
        before = (self.repo/'o').read_bytes()
        done = self.driver(*paths)
        self.assertEqual(done.returncode, 1)
        self.assertIn('authoring', done.stderr)
        self.assertEqual((self.repo/'o').read_bytes(), before)

    def test_an_authoring_edit_against_a_deletion_conflicts(self):
        base = {'authoring': [{'tool': 'x', 'scope': 's'}, {'tool': 'y'}]}
        ours = {'authoring': [{'tool': 'x', 'scope': 's1'}, {'tool': 'y'}]}
        theirs = {'authoring': [{'tool': 'y'}]}
        self.assertEqual(self.driver(*self.files(base, ours, theirs)).returncode, 1)

    def test_authoring_appends_on_both_sides_still_merge(self):
        base = {'authoring': [{'tool': 'x'}]}
        ours = {'authoring': [{'tool': 'x'}, {'tool': 'a'}]}
        theirs = {'authoring': [{'tool': 'x'}, {'tool': 'b'}]}
        self.assertEqual(self.driver(*self.files(base, ours, theirs)).returncode, 0)
        self.assertEqual(self.read('o'), {'authoring': [{'tool': 'x'}, {'tool': 'a'}, {'tool': 'b'}]})

    def test_an_empty_merged_result_fails_cleanly(self):
        paths = self.files({}, {}, {})
        for name in ('b', 'o', 't'):
            (self.repo/name).write_text('')
        done = self.driver(*paths)
        self.assertEqual(done.returncode, 1)
        self.assertNotIn('Traceback', done.stderr)

    def test_invalid_json_fails_without_touching_ours(self):
        paths = self.files({}, {}, {})
        (self.repo/'t').write_text('{broken')
        done = self.driver(*paths)
        self.assertEqual(done.returncode, 1)
        self.assertEqual((self.repo/'o').read_text(), '{}\n')

    def test_a_reorder_of_whole_content_entries_conflicts(self):
        a, b = {'tool': 'a'}, {'tool': 'b'}
        base = {'authoring': [a, b]}
        ours = {'authoring': [a, b, {'tool': 'c'}]}
        theirs = {'authoring': [b, a, {'tool': 'd'}]}
        self.assertEqual(self.driver(*self.files(base, ours, theirs)).returncode, 1)

    def test_nested_true_and_one_are_different_values(self):
        paths = self.files({'v': True, 'other': 0}, {'v': 1, 'other': 0}, {'v': True, 'other': 2})
        self.assertEqual(self.driver(*paths).returncode, 0)
        merged = json.loads((self.repo/'o').read_text())
        self.assertEqual(merged, {'v': 1, 'other': 2})
        self.assertIs(type(merged['v']), int)

    def test_add_add_with_an_empty_base(self):
        paths = self.files({}, {'a': 1}, {'b': 2})
        (self.repo/'b').write_text('')
        self.assertEqual(self.driver(*paths).returncode, 0)
        self.assertEqual(self.read('o'), {'a': 1, 'b': 2})

    def test_install_and_uninstall_touch_only_local_config(self):
        self.assertEqual(self.driver('--install').returncode, 0)
        self.assertEqual(self.git('config', '--local', 'merge.orbyn-records.driver').stdout.strip(),
                         'python3 scripts/merge_records.py %O %A %B %P')
        self.assertTrue(self.git('config', '--local', 'merge.orbyn-records.name').stdout.strip())
        self.assertEqual(self.driver('--uninstall').returncode, 0)
        self.assertEqual(self.git('config', '--local', '--get', 'merge.orbyn-records.driver', check=False).returncode, 1)
        self.assertEqual(self.driver('--uninstall').returncode, 0)

    def test_without_the_driver_git_falls_back_to_a_text_merge(self):
        self.write('provenance.json', provenance())
        self.commit('base')
        self.branch_edit('one', lambda: self.write('provenance.json', provenance(extra='x')))
        self.write('provenance.json', {**provenance(), 'schema_version': 2})
        self.commit('main')
        done = self.git('merge', '--no-ff', '-m', 'merge', 'one', check=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn('Auto-merging provenance.json', done.stdout + done.stderr)
        self.assertEqual(json.loads((self.repo/'provenance.json').read_text()), {**provenance(extra='x'), 'schema_version': 2})

    def test_without_the_driver_a_same_field_edit_is_a_text_conflict(self):
        self.write('provenance.json', provenance(note='base'))
        self.commit('base')
        self.branch_edit('one', lambda: self.write('provenance.json', provenance(note='one')))
        self.write('provenance.json', provenance(note='main'))
        self.commit('main')
        self.assertEqual(self.git('config', '--get', 'merge.orbyn-records.driver', check=False).returncode, 1)
        done = self.git('merge', '--no-ff', '-m', 'merge', 'one', check=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn('<<<<<<<', (self.repo/'provenance.json').read_text())
        self.assertEqual(self.git('diff', '--name-only', '--diff-filter=U').stdout.split(), ['provenance.json'])

    def test_repository_gitattributes_name_both_record_files(self):
        text = (ROOT/'.gitattributes').read_text()
        self.assertIn('provenance.json merge=orbyn-records', text)
        self.assertIn(f'{CASES} merge=orbyn-records', text)
        self.assertIn('skills/**/references/upstream/** -text -whitespace', text)


if __name__ == '__main__':
    unittest.main()
