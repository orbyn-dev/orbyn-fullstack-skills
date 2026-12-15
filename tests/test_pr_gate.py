"""The PR gate asks for review only when disclosure is complete and CI is green."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from test_tools import ROOT, module

gate = module('pr_gate', ROOT/'scripts/pr_gate.py')
authoring = module('check_authoring', ROOT/'scripts/check-authoring.py')

GOOD = """## Problem and resulting behavior

Agents had no owner for this.
- Decision: none

## Agent disclosure

- Tools: Claude Code
- Models: claude-opus-5-5 (lead), claude-sonnet-5-5 (worker)
- Effort: medium
- Human role: Reviewed the result and decided scope
- Requested by: human (the maintainer, in chat)
- External sources: none

## Evidence

- Static/helper checks: check-library OK
- Recorded host trials: not run

## Attribution and publication boundary

- [x] I can contribute this material under MIT.
"""
GREEN = [{'name': name, 'conclusion': 'SUCCESS'} for name in gate.REQUIRED_CHECKS]


def commits(count):
    return [{'oid': f'{n + 1:040x}'} for n in range(count)]


def pr(body=GOOD, checks=GREEN, **extra):
    return {'author': {'login': 'someone'}, 'body': body, 'isDraft': False, 'statusCheckRollup': checks,
            'additions': 7, 'deletions': 3, 'changedFiles': 1, 'commits': commits(1), **extra}


class CheckTests(unittest.TestCase):
    def test_a_complete_description_passes(self):
        self.assertEqual(gate.check(GOOD), [])

    def test_the_shipped_template_cannot_pass_unfilled(self):
        template = (ROOT/'.github/pull_request_template.md').read_text()
        problems = ' '.join(gate.check(template))
        for name in ('Tools', 'Models', 'Effort', 'Human role', 'Confirm every item'):
            self.assertIn(name, problems)

    def test_the_shipped_template_has_every_section_the_gate_reads(self):
        template = (ROOT/'.github/pull_request_template.md').read_text()
        for title in ('Problem and resulting behavior', 'Agent disclosure', 'Evidence',
                      'Attribution and publication boundary'):
            self.assertIsNotNone(gate.section(template, title), title)
        self.assertIn('Decision:', template)

    def test_each_disclosure_field_is_required(self):
        for name in gate.DISCLOSURE_FIELDS:
            for value in ('', 'none', 'N/A', 'TBD', '`unknown`'):
                body = GOOD.replace(gate.field(GOOD, name), value)
                self.assertTrue(any(name in p for p in gate.check(body)), (name, value))

    def test_a_family_name_is_not_a_model(self):
        self.assertTrue(gate.check(GOOD.replace('claude-opus-5-5 (lead), claude-sonnet-5-5 (worker)', 'sonnet')))
        self.assertEqual(gate.check(GOOD.replace('claude-opus-5-5 (lead), claude-sonnet-5-5 (worker)', 'gpt-6.1-terra')), [])

    def test_a_missing_section_or_unticked_box_fails(self):
        self.assertTrue(gate.check(GOOD.replace('## Agent disclosure', '## Something else')))
        self.assertTrue(gate.check(GOOD.replace('- [x]', '- [ ]')))
        self.assertTrue(gate.check(''))
        self.assertTrue(gate.check(None))

    def test_text_hidden_in_a_comment_does_not_count(self):
        body = GOOD.replace('- Tools: Claude Code', '<!-- - Tools: Claude Code -->\n- Tools:')
        self.assertTrue(any('Tools' in p for p in gate.check(body)))

    def test_windows_line_endings_are_read(self):
        self.assertEqual(gate.check(GOOD.replace('\n', '\r\n')), [])


class SourceTests(unittest.TestCase):
    SOURCE = 'https://github.com/acme/skill/tree/802057409787133703c56001080169e347305572 MIT, adapted'

    def body(self, value):
        return GOOD.replace('- External sources: none', f'- External sources: {value}')

    def test_none_is_a_valid_answer_but_blank_is_not(self):
        self.assertEqual(gate.check(GOOD), [])
        self.assertTrue(gate.check(self.body('')))
        self.assertTrue(gate.check(GOOD.replace('- External sources: none\n', '')))

    def test_a_pinned_mit_source_passes(self):
        self.assertEqual(gate.check(self.body(self.SOURCE)), [])

    def test_a_source_needs_a_link_a_commit_and_a_licence(self):
        self.assertTrue(any('Link' in p for p in gate.check(self.body('acme skill 802057409787133703c56001080169e347305572 MIT'))))
        self.assertTrue(any('commit' in p for p in gate.check(self.body('https://github.com/acme/skill MIT'))))
        self.assertTrue(any('licence' in p for p in gate.check(self.body('https://github.com/acme/skill/tree/8020574'))))

    def test_copying_disallowed_material_fails(self):
        value = 'https://github.com/acme/a/tree/8020574 MIT; https://github.com/acme/b/tree/8020575 GPL, adapted'
        self.assertTrue(any('credit alone' in p for p in gate.check(self.body(value))))
        for name in ('AGPL-3.0', 'LGPL-3.0', 'MPL-2.0', 'CC-BY-NC-4.0', 'no licence', 'proprietary'):
            value = f'https://github.com/acme/b/tree/8020575 {name}, copied'
            self.assertTrue(any('credit alone' in p for p in gate.check(self.body(value))), name)

    def test_copying_credit_only_licences_passes(self):
        for name in ('Apache-2.0', 'BSD-3-Clause', 'ISC', 'CC0-1.0', 'CC-BY-4.0', 'Unlicense'):
            value = f'https://github.com/acme/a/tree/8020574 {name}, adapted'
            self.assertEqual(gate.check(self.body(value)), [], name)

    def test_a_reviewed_only_source_may_have_another_licence(self):
        value = 'https://github.com/acme/a/tree/8020574 MIT reviewed; https://github.com/acme/b/tree/8020575 GPL reviewed'
        self.assertEqual(gate.check(self.body(value)), [])

    def test_a_web_page_reviewed_for_ideas_needs_an_observed_date_not_a_commit(self):
        page = 'https://example.org/article, no licence, reviewed for ideas, observed 2026-11-05'
        self.assertEqual(gate.check(self.body(page)), [])
        self.assertTrue(any('commit' in p for p in gate.check(self.body(page.replace(', observed 2026-11-05', '')))))
        self.assertTrue(any('commit' in p for p in gate.check(self.body(page.replace('reviewed', 'adapted')))))


class DecideTests(unittest.TestCase):
    def test_review_is_requested_only_when_complete_and_green(self):
        result = gate.decide(pr())
        self.assertEqual((result['state'], result['request'], result['add']), ('ready', True, [gate.READY]))

    def test_an_incomplete_pr_is_never_requested(self):
        result = gate.decide(pr(body='Fixes things'))
        self.assertEqual((result['state'], result['request'], result['add']), ('incomplete', False, [gate.NEEDS]))
        self.assertIn(gate.READY, result['remove'])

    def test_pending_or_failing_ci_does_not_request(self):
        pending = [{'name': gate.REQUIRED_CHECKS[0], 'conclusion': ''}]
        self.assertEqual(gate.decide(pr(checks=pending))['state'], 'waiting')
        self.assertFalse(gate.decide(pr(checks=pending))['request'])
        failing = [{'name': gate.REQUIRED_CHECKS[0], 'conclusion': 'FAILURE'}]
        self.assertEqual(gate.decide(pr(checks=failing))['state'], 'failing')
        self.assertFalse(gate.decide(pr(checks=failing))['request'])

    def test_a_draft_stays_quiet(self):
        self.assertFalse(gate.decide(pr(isDraft=True))['request'])

    def test_a_dependency_bot_needs_no_disclosure_but_needs_a_human(self):
        bot = pr(body='Bump', author={'login': 'dependabot[bot]'})
        self.assertEqual(gate.decide(bot)['state'], 'needs-human')
        self.assertEqual(gate.decide({**bot, 'labels': [{'name': gate.REVIEWED}]})['state'], 'ready')
        waiting = gate.decide({**bot, 'statusCheckRollup': []})
        self.assertEqual((waiting['state'], waiting['add']), ('waiting', [gate.AGENT]))

    def test_an_agent_requested_pr_waits_for_a_human_review_label(self):
        agent = pr(body=GOOD.replace('Requested by: human (the maintainer, in chat)',
                                     'Requested by: agent: a peer session'))
        result = gate.decide(agent)
        self.assertEqual((result['state'], result['add'], result['request']), ('needs-human', [gate.AGENT], True))
        self.assertIn(gate.READY, result['remove'])
        self.assertEqual(gate.decide({**agent, 'labels': [{'name': gate.REVIEWED}]})['state'], 'ready')

    def test_scope_failure_preserves_the_agent_request_after_an_edit(self):
        body = GOOD.replace('human (the maintainer, in chat)', 'agent: a peer session')
        for record in (pr(body=body, changedFiles=25), pr(body=body, commits=None),
                       pr(body=body.split('## Evidence')[0], additions=2000)):
            blocked = gate.decide(record)
            self.assertEqual((blocked['state'], blocked['request']), ('incomplete', False))
            corrected = pr(labels=[{'name': name} for name in blocked['add']])
            self.assertEqual(gate.decide(corrected)['state'], 'needs-human')

    def test_an_agent_label_outlives_editing_the_line_to_human(self):
        labelled = pr(labels=[{'name': gate.AGENT}])
        self.assertEqual(gate.decide(labelled)['state'], 'needs-human')

    def test_a_relayed_human_line_still_counts_as_an_agent(self):
        relayed = pr(body=GOOD.replace('human (the maintainer, in chat)', 'human (relayed by the Engineering session)'))
        self.assertEqual(gate.decide(relayed)['state'], 'needs-human')

    def test_an_agent_pr_waits_for_ci_before_asking_a_human(self):
        agent = pr(body=GOOD.replace('human (the maintainer, in chat)', 'agent: a peer session'),
                   checks=[{'name': gate.REQUIRED_CHECKS[0], 'conclusion': 'FAILURE'}])
        result = gate.decide(agent)
        self.assertEqual((result['state'], result['request'], result['add']), ('failing', False, [gate.AGENT]))

    def test_requested_by_must_name_a_human_or_an_agent(self):
        self.assertTrue(any('Requested by' in p for p in gate.check(GOOD.replace('- Requested by: human (the maintainer, in chat)\n', ''))))
        self.assertTrue(any('Start "Requested by"' in p for p in gate.check(GOOD.replace('human (the maintainer, in chat)', 'someone'))))
        self.assertEqual(gate.decide(pr())['state'], 'ready')


ATOMIC = '\n- Atomic reason: The parser and its fixtures must change together.\n- Review plan: Read the parser before the fixtures.\n'


class ApplyTests(unittest.TestCase):
    def run_apply(self, record, maintainer='kinqsradio'):
        calls = []
        def fake(*args):
            calls.append(args)
            if args[:2] == ('pr', 'view'):
                self.assertTrue({'additions', 'deletions', 'changedFiles', 'commits'} <= set(args[-1].split(',')))
            return json.dumps(record) if args[:2] == ('pr', 'view') else ''
        with mock.patch.object(gate, 'gh', side_effect=fake), mock.patch.dict('os.environ', {'GH_REPO': 'o/r'}), \
                mock.patch('builtins.print'):
            code = gate.apply('7', maintainer)
        return code, [c for c in calls if '--add-reviewer' in c]

    def test_scope_blocks_before_ci_and_for_reviewed_bots(self):
        for record in (pr(additions=497, checks=[]), pr(changedFiles=25),
                       pr(commits=commits(10)), pr(additions=1997, body=GOOD + ATOMIC),
                       pr(author={'login': 'update[bot]'}, labels=[{'name': gate.REVIEWED}],
                          body=ATOMIC, commits=commits(25))):
            self.assertEqual(self.run_apply(record), (1, []))
            self.assertIn(gate.READY, gate.decide(record)['remove'])
        self.assertEqual(gate.decide(pr(changedFiles=25, body=GOOD + ATOMIC))['state'], 'ready')

    def test_hidden_or_placeholder_justification_cannot_pass(self):
        for text in ('<!--' + ATOMIC + '-->', '- Atomic reason: none\n- Review plan: see below',
                     ATOMIC.replace('Read the parser before the fixtures.', 'TODO TODO TODO'),
                     '- Atomic reason: Same text here\n- Review plan: same text here.',
                     ATOMIC.split('- Review plan')[0], '- Atomic reason: ...\n- Review plan: TODO'):
            self.assertEqual(self.run_apply(pr(changedFiles=25, body=GOOD + '\n' + text)), (1, []))

    def test_missing_or_invalid_totals_fail_closed(self):
        missing = pr()
        del missing['changedFiles']
        for record in (missing, pr(additions=True), pr(deletions=-1), pr(commits='abc'), pr(commits=None), pr(commits=[])):
            self.assertEqual(self.run_apply(record), (1, []))
        self.assertEqual(self.run_apply(pr(isDraft=True, commits=None)), (0, []))

    def test_a_ready_pr_requests_the_maintainer_once(self):
        self.assertEqual(self.run_apply(pr())[1][0][-1], 'kinqsradio')
        record = pr(reviewRequests=[{'login': 'kinqsradio'}])
        self.assertEqual(self.run_apply(record)[1], [])

    def test_the_maintainers_own_pr_is_not_self_requested(self):
        self.assertEqual(self.run_apply(pr(author={'login': 'kinqsradio'}))[1], [])

    def test_an_incomplete_pr_exits_one_and_requests_nobody(self):
        code, requests = self.run_apply(pr(body='nope'))
        self.assertEqual((code, requests), (1, []))

    def test_a_push_after_human_review_needs_a_new_review(self):
        reviewed = pr(body=GOOD.replace('human (the maintainer, in chat)', 'agent: a peer session'),
                      labels=[{'name': gate.AGENT}, {'name': gate.REVIEWED}])
        calls = []
        def fake(*args):
            calls.append(args)
            return json.dumps(reviewed) if args[:2] == ('pr', 'view') else ''
        with mock.patch.object(gate, 'gh', side_effect=fake), mock.patch.dict('os.environ', {'GH_REPO': 'o/r'}), \
                mock.patch('builtins.print'):
            code = gate.apply('7', 'kinqsradio', action='synchronize')
        self.assertEqual(code, 1)
        self.assertTrue(any('--remove-label' in c and gate.REVIEWED in c for c in calls))

    def test_an_unreviewed_agent_pr_keeps_the_gate_red_while_ci_runs_or_fails(self):
        body = GOOD.replace('human (the maintainer, in chat)', 'agent: a peer session')
        for checks in ([{'name': gate.REQUIRED_CHECKS[0], 'conclusion': ''}],
                       [{'name': gate.REQUIRED_CHECKS[0], 'conclusion': 'FAILURE'}]):
            with self.subTest(checks=checks):
                self.assertEqual(self.run_apply(pr(body=body, checks=checks))[0], 1)
        reviewed = pr(body=body, labels=[{'name': gate.REVIEWED}],
                      checks=[{'name': gate.REQUIRED_CHECKS[0], 'conclusion': ''}])
        self.assertEqual(self.run_apply(reviewed)[0], 0)

    def test_an_agent_requested_pr_fails_the_gate_and_asks_the_maintainer(self):
        agent = pr(body=GOOD.replace('human (the maintainer, in chat)', 'agent: a peer session'))
        code, requests = self.run_apply(agent)
        self.assertEqual((code, requests[0][-1]), (1, 'kinqsradio'))


class WorkflowTests(unittest.TestCase):
    def test_the_gate_never_touches_pr_code(self):
        text = (ROOT/'.github/workflows/pr-gate.yml').read_text()
        self.assertIn('default_branch', text)
        self.assertNotIn('head.sha', text)
        self.assertNotIn('head.ref', text)
        self.assertNotIn('${{ github.event.pull_request.body', text)
        self.assertNotIn('${{ github.event.pull_request.title', text)

    def test_nobody_is_tagged_before_the_gate(self):
        owners = (ROOT/'.github/CODEOWNERS').read_text()
        self.assertFalse([l for l in owners.split('\n') if l.strip() and not l.startswith('#')])

    def test_issue_forms_require_the_tool_and_model(self):
        for name in ('bug_report.yml', 'skill_proposal.yml'):
            text = (ROOT/'.github/ISSUE_TEMPLATE'/name).read_text()
            self.assertIn('id: agent', text)


class AuthoringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.patch = mock.patch.object(authoring, 'ROOT', self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.git('init', '-q', '-b', 'main')
        (self.root/'skills/a').mkdir(parents=True)
        (self.root/'skills/a/SKILL.md').write_text('x')
        self.record([])
        self.commit('base')
        self.base = self.git('rev-parse', 'HEAD').strip()

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.root), *args], check=True, capture_output=True, text=True).stdout

    def commit(self, message):
        self.git('add', '.')
        self.git('-c', 'user.name=T', '-c', 'user.email=t@example.test', 'commit', '-qm', message)

    def record(self, entries):
        (self.root/'provenance.json').write_text(json.dumps({'skills': {'a': {'authoring': entries}}}))

    def test_a_changed_skill_needs_a_new_entry(self):
        (self.root/'skills/a/SKILL.md').write_text('y')
        self.commit('edit')
        self.assertEqual(authoring.missing(self.base), ['a'])

    def test_a_new_entry_satisfies_it(self):
        (self.root/'skills/a/SKILL.md').write_text('y')
        self.record([{'tool': 'Claude Code', 'model': 'claude-sonnet-5-5'}])
        self.commit('edit')
        self.assertEqual(authoring.missing(self.base), [])

    def test_generated_index_changes_do_not_count(self):
        (self.root/'skills/README.md').write_text('index')
        self.commit('index')
        self.assertEqual(authoring.missing(self.base), [])


class LicenceTests(unittest.TestCase):
    contracts = module('gate_contracts', ROOT/'scripts/skill_contracts.py')

    def test_only_allowed_licences_may_be_bundled(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root/'skills/a/references/upstream/x'
            source.mkdir(parents=True)
            (source/'snapshot.json').write_text('{"license": "MIT"}')
            self.assertEqual(self.contracts.check_licences(root, 'a', {'license': 'MIT'}), [])
            (source/'snapshot.json').write_text('{"license": "Apache-2.0"}')
            self.assertEqual(self.contracts.check_licences(root, 'a', {'license': 'MIT'}), [])
            (source/'snapshot.json').write_text('{"license": "BSD-3-Clause"}')
            self.assertEqual(self.contracts.check_licences(root, 'a', {'license': 'MIT'}), [])
            (source/'snapshot.json').write_text('{"license": "GPL-3.0"}')
            self.assertIn('GPL', self.contracts.check_licences(root, 'a', {'license': 'MIT'})[0])
            self.assertTrue(self.contracts.check_licences(root, 'b', {'license': 'GPL-3.0'}))
            record = {'license': 'MIT', 'incorporated_material': [{'license': 'GPL-3.0', 'source': 'x'}]}
            self.assertTrue(self.contracts.check_licences(root, 'b', record))
            parts = {'license': 'CC-BY-4.0', 'source': 'x', 'license_parts': {'code': 'MIT', 'content': 'CC-BY-4.0'}}
            self.assertEqual(self.contracts.check_licences(root, 'b', {'license': 'MIT', 'incorporated_material': [parts]}), [])
            for bad in ({'code': 'GPL-3.0', 'content': 'CC-BY-4.0'}, {'code': 'MIT'}):
                record = {'license': 'MIT', 'incorporated_material': [{**parts, 'license_parts': bad}]}
                self.assertIn('license_parts', self.contracts.check_licences(root, 'b', record)[0])
            top = {'license': 'MIT', 'license_parts': {'code': 'MIT', 'content': 'CC-BY-4.0'}}
            self.assertEqual(self.contracts.check_licences(root, 'b', top), [])
            self.assertIn('license_parts', self.contracts.check_licences(
                root, 'b', {**top, 'license_parts': {'code': 'GPL-3.0', 'content': 'MIT'}})[0])

    def test_the_library_bundles_only_allowed_licences(self):
        records = json.loads((ROOT/'provenance.json').read_text())['skills']
        for name, record in records.items():
            self.assertEqual(self.contracts.check_licences(ROOT, name, record), [], name)


class RegistryTests(unittest.TestCase):
    def test_every_skill_records_how_it_was_authored(self):
        records = json.loads((ROOT/'provenance.json').read_text())['skills']
        for name, record in records.items():
            self.assertTrue(record.get('authoring'), name)
            for entry in record['authoring']:
                self.assertTrue(entry['tool'] and entry['model'] and entry['date'], name)


class ConfigWeakeningTests(unittest.TestCase):
    def test_changing_or_deleting_an_existing_config_is_flagged(self):
        diff = 'M\teslint.config.js\nD\tpkg/.prettierrc.json\nM\tsrc/app.ts\nM\tpkg/tsconfig.base.json\n'
        self.assertEqual(gate.weakened_configs(diff), [('M', 'eslint.config.js'),
                                                       ('D', 'pkg/.prettierrc.json'),
                                                       ('M', 'pkg/tsconfig.base.json')])

    def test_adding_a_new_config_or_editing_source_is_not_flagged(self):
        self.assertEqual(gate.weakened_configs('A\truff.toml\nM\tscripts/ruff_helper.py\nM\tdocs/eslint.md\n'), [])

    def test_warnings_name_the_file_and_never_block(self):
        warnings = gate.config_warnings([('D', 'biome.json'), ('M', 'ruff.toml')])
        self.assertIn('biome.json was deleted', warnings[0])
        self.assertIn('ruff.toml was changed', warnings[1])

    def test_the_command_exits_zero_on_a_flagged_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            git = lambda *a: subprocess.run(['git', '-C', tmp, '-c', 'user.name=t', '-c', 'user.email=t@t', *a],
                                            check=True, capture_output=True, text=True)
            git('init', '-q', '-b', 'main')
            Path(tmp, 'ruff.toml').write_text('line-length = 80\n')
            git('add', '.')
            git('commit', '-q', '-m', 'base')
            git('checkout', '-q', '-b', 'change')
            Path(tmp, 'ruff.toml').write_text('line-length = 400\n')
            git('commit', '-q', '-am', 'loosen')
            run = subprocess.run([sys.executable, str(ROOT/'scripts/pr_gate.py'), 'config-check', '--base', 'main'],
                                 cwd=tmp, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('ruff.toml was changed', run.stdout)


class SizeCheckTests(unittest.TestCase):
    def _git_repo(self, tmp):
        def git(*args):
            return subprocess.run(['git', '-C', tmp, '-c', 'user.name=t', '-c', 'user.email=t@t', *args],
                                  check=True, capture_output=True, text=True)
        git('init', '-q', '-b', 'main')
        Path(tmp, 'README.md').write_text('base\n')
        git('add', '.')
        git('commit', '-q', '-m', 'base')
        git('checkout', '-q', '-b', 'change')
        return git

    def _run_size_check(self, tmp, github_actions='false'):
        env = {**os.environ, 'GITHUB_ACTIONS': github_actions}
        return subprocess.run(
            [sys.executable, str(ROOT/'scripts/pr_gate.py'), 'size-check', '--base', 'main'],
            cwd=tmp, env=env, capture_output=True, text=True,
        )

    def test_under_limit_and_two_areas_passes_without_warnings(self):
        numstat = '10\t2\tscripts/pr_gate.py\n5\t0\tAGENTS.md\n-\t-\tassets/logo.png\n'
        report = gate.size_analysis(numstat)
        self.assertEqual(report['lines'], 17)
        self.assertEqual(report['size'], 'size: s')
        self.assertEqual(report['areas'], ['area: ci', 'area: hosts'])
        self.assertEqual(report['warnings'], [])

        with tempfile.TemporaryDirectory() as tmp:
            git = self._git_repo(tmp)
            Path(tmp, 'AGENTS.md').write_text('updated\n')
            git('add', '.')
            git('commit', '-q', '-m', 'small')
            run = self._run_size_check(tmp)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('Advisory label size:', run.stdout)
            self.assertNotIn('warning:', run.stdout.lower())

    def test_generated_files_are_excluded_from_line_count(self):
        numstat = (
            '4500\t200\tdistribution/manifest.json\n'
            '1200\t50\tprovenance.json\n'
            '12\t3\tskills/orbyn-workflow/SKILL.md\n'
        )
        report = gate.size_analysis(numstat)
        self.assertEqual(report['lines'], 15)
        self.assertEqual(report['size'], 'size: s')
        self.assertEqual(report['warnings'], [])

    def test_large_and_xl_diffs_warn_and_exit_zero(self):
        large = gate.size_analysis('500\t0\tskills/orbyn-workflow/SKILL.md\n')
        self.assertEqual(large['size'], 'size: l')
        self.assertEqual(len(large['warnings']), 1)
        self.assertIn('size: l', large['warnings'][0])

        xl = gate.size_analysis('1500\t500\tskills/orbyn-workflow/SKILL.md\n')
        self.assertEqual(xl['size'], 'size: xl')
        self.assertEqual(len(xl['warnings']), 1)
        self.assertIn('size: xl', xl['warnings'][0])

        with tempfile.TemporaryDirectory() as tmp:
            git = self._git_repo(tmp)
            Path(tmp, 'notes.md').write_text('\n'.join(f'line {i}' for i in range(520)) + '\n')
            git('add', '.')
            git('commit', '-q', '-m', 'large')
            local = self._run_size_check(tmp, github_actions='false')
            self.assertEqual(local.returncode, 0, local.stderr)
            self.assertIn('warning: PR changes 520 non-generated lines (size: l)', local.stdout)
            actions = self._run_size_check(tmp, github_actions='true')
            self.assertEqual(actions.returncode, 0, actions.stderr)
            self.assertIn('::warning::PR changes 520 non-generated lines (size: l)', actions.stdout)

    def test_three_or_more_areas_warns_and_exits_zero(self):
        numstat = (
            '5\t0\tdocs/agents/models.json\n'
            '5\t0\t.github/workflows/validate.yml\n'
            '5\t0\tAGENTS.md\n'
        )
        report = gate.size_analysis(numstat)
        self.assertEqual(report['areas'], ['area: harness', 'area: ci', 'area: hosts'])
        self.assertEqual(len(report['warnings']), 1)
        self.assertIn('3 distinct areas', report['warnings'][0])
        for area in ('area: harness', 'area: ci', 'area: hosts'):
            self.assertIn(area, report['warnings'][0])

        with tempfile.TemporaryDirectory() as tmp:
            git = self._git_repo(tmp)
            Path(tmp, 'docs/agents').mkdir(parents=True)
            Path(tmp, 'docs/agents/models.json').write_text('{}\n')
            Path(tmp, '.github/workflows').mkdir(parents=True)
            Path(tmp, '.github/workflows/validate.yml').write_text('name: v\n')
            Path(tmp, 'AGENTS.md').write_text('# Agents\n')
            git('add', '.')
            git('commit', '-q', '-m', 'three areas')
            run = self._run_size_check(tmp, github_actions='true')
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('::warning::PR touches 3 distinct areas', run.stdout)

    def test_mixed_pr_excludes_test_files_from_effective_line_count(self):
        numstat = (
            '50\t0\tscripts/pr_gate.py\n'
            '250\t0\ttests/test_pr_gate.py\n'
            '150\t0\tpkg/handler_test.go\n'
            '120\t0\tweb/app.test.tsx\n'
            '80\t0\tscripts/test_helper.py\n'
        )
        report = gate.size_analysis(numstat)
        self.assertEqual(report['lines'], 50)
        self.assertEqual(report['size'], 'size: s')
        self.assertEqual(report['warnings'], [])

        with tempfile.TemporaryDirectory() as tmp:
            git = self._git_repo(tmp)
            Path(tmp, 'src').mkdir()
            Path(tmp, 'src/app.py').write_text('\n'.join(f'x_{i} = {i}' for i in range(50)) + '\n')
            Path(tmp, 'tests').mkdir()
            Path(tmp, 'tests/test_app.py').write_text('\n'.join(f'def test_{i}(): pass' for i in range(600)) + '\n')
            git('add', '.')
            git('commit', '-q', '-m', 'mixed code and tests')
            run = self._run_size_check(tmp)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('Advisory label size: 50 non-generated lines (size: s)', run.stdout)
            self.assertNotIn('warning:', run.stdout.lower())

    def test_test_only_pr_counts_test_lines_normally(self):
        report = gate.size_analysis('600\t0\ttests/test_pr_gate.py\n1000\t0\tdistribution/manifest.json\n')
        self.assertEqual(report['lines'], 600)
        self.assertEqual(report['size'], 'size: l')
        self.assertEqual(len(report['warnings']), 1)
        self.assertIn('size: l', report['warnings'][0])

        with tempfile.TemporaryDirectory() as tmp:
            git = self._git_repo(tmp)
            Path(tmp, 'tests').mkdir()
            Path(tmp, 'tests/test_app.py').write_text('\n'.join(f'def test_{i}(): pass' for i in range(600)) + '\n')
            git('add', '.')
            git('commit', '-q', '-m', 'test only dump')
            run = self._run_size_check(tmp)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('warning: PR changes 600 non-generated lines (size: l)', run.stdout)


if __name__ == '__main__':
    unittest.main()
