"""Black-box subprocess tests for skills/orbyn-ui-design/scripts/design_catalog.py."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills' / 'orbyn-ui-design' / 'scripts' / 'design_catalog.py'
SHA_OLD = '1' * 40
SHA_NEW = '2' * 40


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, '-B', str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


class DesignCatalogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.builtin = self.base / 'archetypes'
        self.local = self.base / 'voltagent-awesome-design-md'
        self.builtin.mkdir(parents=True)
        (self.builtin / 'README.md').write_text('# Archetypes index\n', encoding='utf-8')

    def write_builtin(self, slug: str, content: str) -> Path:
        path = self.builtin / f'{slug}.md'
        path.write_text(content, encoding='utf-8')
        return path

    def write_local(self, slug: str, content: str, sha: str = SHA_NEW) -> Path:
        design_dir = self.local / sha / 'design-md' / slug
        design_dir.mkdir(parents=True, exist_ok=True)
        path = design_dir / 'DESIGN.md'
        path.write_text(content, encoding='utf-8')
        return path

    def test_builtin_only_and_missing_local_dir_succeed(self) -> None:
        self.write_builtin(
            'editorial-paper',
            '---\n'
            'name: Editorial Paper\n'
            'version: "1.0"\n'
            'polarity: light\n'
            'category: editorial\n'
            'tags: [serif, minimal, print]\n'
            'description: |\n'
            '  Crisp paper canvas with\n'
            '  generous editorial margins.\n'
            'colors:\n'
            '  background: "#FAF8F5"\n'
            '  ink: "#141413"\n'
            'typography:\n'
            '  display:\n'
            '    fontFamily: "Fraunces, serif"\n'
            '  body:\n'
            '    fontFamily: "Inter, sans-serif"\n'
            '  caption:\n'
            '    fontFamily: "Inter, sans-serif"\n'
            '---\n\n# Editorial Paper\n',
        )
        missing_local = self.base / 'does-not-exist'
        res = run_cli('list', '--builtin-dir', str(self.builtin), '--local-dir', str(missing_local), '--json')
        self.assertEqual(res.returncode, 0, res.stderr)
        rows = json.loads(res.stdout)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['slug'], 'editorial-paper')
        self.assertEqual(row['source'], 'builtin')
        self.assertEqual(row['license_tier'], 'mit-builtin')
        self.assertTrue(row['redistributable'])
        self.assertFalse(row['upstream_root_mit'])
        self.assertEqual(row['license_note'], 'MIT (original Orbyn unbranded archetype)')
        self.assertEqual(row['description'], 'Crisp paper canvas with\ngenerous editorial margins.')
        self.assertEqual(row['colors'], {'background': '#FAF8F5', 'ink': '#141413'})
        self.assertEqual(row['fonts'], ['Fraunces, serif', 'Inter, sans-serif'])

        search = run_cli(
            'search', 'editorial fraunces',
            '--builtin-dir', str(self.builtin),
            '--local-dir', str(missing_local),
            '--json',
        )
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertEqual([r['slug'] for r in json.loads(search.stdout)], ['editorial-paper'])

    def test_local_license_classification_mit_study_vs_pro(self) -> None:
        self.write_local(
            'alpha-brand',
            '---\n'
            'name: Alpha Brand\n'
            'description: Clean developer workspace\n'
            'analyzedBy: VoltAgent MIT study\n'
            'license: MIT\n'
            'typography:\n'
            '  mono:\n'
            '    fontFamily: JetBrains Mono\n'
            '---\n\n# Alpha Brand\n',
        )
        self.write_local(
            'pro-brand',
            '---\n'
            'name: Pro Brand\n'
            'description: Premium design tokens\n'
            'analyzedBy: DESIGN.md Pro\n'
            'license: https://getdesign.md/license\n'
            '---\n\n# Pro Brand\n',
        )

        res = run_cli('list', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local), '--json')
        self.assertEqual(res.returncode, 0, res.stderr)
        by_slug = {row['slug']: row for row in json.loads(res.stdout)}
        self.assertEqual(set(by_slug), {'alpha-brand', 'pro-brand'})

        alpha = by_slug['alpha-brand']
        self.assertEqual(alpha['license_tier'], 'local-mit-brand-study')
        self.assertFalse(alpha['redistributable'])
        self.assertTrue(alpha['upstream_root_mit'])
        self.assertIn('abstract tokens only', alpha['license_note'])

        pro = by_slug['pro-brand']
        self.assertEqual(pro['license_tier'], 'local-non-redistributable')
        self.assertFalse(pro['redistributable'])
        self.assertFalse(pro['upstream_root_mit'])
        self.assertIn('LOCAL/INTERNAL AI USE ONLY', pro['license_note'])
        self.assertIn('DO NOT copy, commit, or redistribute publicly', pro['license_note'])

        search = run_cli('search', 'jetbrains', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
        self.assertEqual(search.returncode, 0, search.stderr)
        self.assertIn('alpha-brand', search.stdout)
        self.assertNotIn('pro-brand', search.stdout)

    def test_source_and_polarity_filters(self) -> None:
        self.write_builtin('daylight-grid', '---\nname: Daylight Grid\npolarity: light\n---\n')
        self.write_builtin('midnight-console', '---\nname: Midnight Console\npolarity: dark\n---\n')
        self.write_builtin('dual-studio', '---\nname: Dual Studio\npolarity: mixed\n---\n')
        self.write_local('local-only', '---\nname: Local Only\npolarity: dark\n---\n')

        b_only = run_cli(
            'list', '--source', 'builtin', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local), '--json'
        )
        self.assertEqual(
            [r['slug'] for r in json.loads(b_only.stdout)],
            ['daylight-grid', 'dual-studio', 'midnight-console'],
        )

        l_only = run_cli(
            'list', '--source', 'local', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local), '--json'
        )
        self.assertEqual([r['slug'] for r in json.loads(l_only.stdout)], ['local-only'])

        dark_all = run_cli(
            'list', '--polarity', 'dark', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local), '--json'
        )
        self.assertEqual([r['slug'] for r in json.loads(dark_all.stdout)], ['midnight-console', 'local-only'])

    def test_show_summary_json_and_raw(self) -> None:
        raw_md = (
            '---\n'
            'name: Signal Pro\n'
            'description: >\n'
            '  High-contrast terminal\n'
            '  reference system.\n'
            'license: getdesign.md license\n'
            'colors:\n'
            '  bg: "#09090B"\n'
            '  accent: "#22C55E"\n'
            'typography:\n'
            '  mono:\n'
            '    fontFamily: "Berkeley Mono"\n'
            '---\n\n# Signal Pro\n\nExact body text.\n'
        )
        path = self.write_local('signal-pro', raw_md)

        summary = run_cli('show', 'signal-pro', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
        self.assertEqual(summary.returncode, 0, summary.stderr)
        self.assertIn('LOCAL-NON-REDISTRIBUTABLE', summary.stdout)
        self.assertIn('LOCAL/INTERNAL AI USE ONLY', summary.stdout)
        self.assertIn('#09090B', summary.stdout)
        self.assertIn('Berkeley Mono', summary.stdout)

        as_json = run_cli(
            'show', 'signal-pro', '--json', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local)
        )
        self.assertEqual(as_json.returncode, 0, as_json.stderr)
        data = json.loads(as_json.stdout)
        self.assertEqual(data['license_tier'], 'local-non-redistributable')
        self.assertFalse(data['redistributable'])
        self.assertEqual(data['colors']['accent'], '#22C55E')

        raw = run_cli(
            'show', 'signal-pro', '--raw', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local)
        )
        self.assertEqual(raw.returncode, 0, raw.stderr)
        self.assertTrue(raw.stderr.startswith('# LICENSE NOTICE: local-non-redistributable'))
        self.assertEqual(raw.stdout, raw_md)
        self.assertEqual(path.read_text(encoding='utf-8'), raw_md)

    def test_ambiguous_slug_disambiguated_by_source(self) -> None:
        self.write_builtin('shared-slug', '---\nname: Builtin Shared\n---\n')
        self.write_local('shared-slug', '---\nname: Local Shared\n---\n')

        ambig = run_cli('show', 'shared-slug', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
        self.assertEqual(ambig.returncode, 1)
        self.assertIn('--source builtin', ambig.stderr)

        b_res = run_cli(
            'show', 'shared-slug', '--source', 'builtin', '--json',
            '--builtin-dir', str(self.builtin), '--local-dir', str(self.local),
        )
        self.assertEqual(b_res.returncode, 0, b_res.stderr)
        self.assertEqual(json.loads(b_res.stdout)['source'], 'builtin')

        l_res = run_cli(
            'show', 'shared-slug', '--source', 'local', '--json',
            '--builtin-dir', str(self.builtin), '--local-dir', str(self.local),
        )
        self.assertEqual(l_res.returncode, 0, l_res.stderr)
        self.assertEqual(json.loads(l_res.stdout)['source'], 'local')

    def test_invalid_slugs_and_symlink_escapes_exit_2(self) -> None:
        outside = self.base / 'secret.md'
        outside.write_text('---\nname: Secret\n---\nTOP_SECRET\n', encoding='utf-8')
        escaped_link = self.builtin / 'escape.md'
        escaped_link.symlink_to(outside)

        local_design = self.local / SHA_NEW / 'design-md'
        local_design.mkdir(parents=True)
        outside_dir = self.base / 'outside-dir'
        outside_dir.mkdir()
        (outside_dir / 'DESIGN.md').write_text('---\nname: Escaped\n---\nLEAK\n', encoding='utf-8')
        (local_design / 'escape-local').symlink_to(outside_dir)

        for bad in ('../etc/passwd', 'a/b', 'a\\b', '.hidden', '', 'foo..bar', 'escape', 'escape-local'):
            res = run_cli('show', bad, '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
            self.assertEqual(res.returncode, 2, f'slug={bad!r} stdout={res.stdout!r} stderr={res.stderr!r}')
            self.assertNotIn('TOP_SECRET', res.stdout)
            self.assertNotIn('LEAK', res.stdout)

        missing = run_cli('show', 'not-present', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
        self.assertEqual(missing.returncode, 1)

        for readme_slug in ('README', 'readme'):
            readme_res = run_cli(
                'show', readme_slug, '--source', 'builtin', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local)
            )
            self.assertEqual(readme_res.returncode, 1)

    def test_symlinked_local_design_md_and_sha_dirs_refused(self) -> None:
        outside_design = self.base / 'outside-design-md'
        (outside_design / 'leaked-slug').mkdir(parents=True)
        (outside_design / 'leaked-slug' / 'DESIGN.md').write_text('---\nname: Leaked\n---\nSECRET_OUTSIDE\n', encoding='utf-8')

        # Case 1: local_dir/design-md -> <outside>
        root_direct_escape = self.base / 'local-direct-escape'
        root_direct_escape.mkdir()
        (root_direct_escape / 'design-md').symlink_to(outside_design)

        listed_direct = run_cli(
            'list', '--source', 'local', '--builtin-dir', str(self.builtin), '--local-dir', str(root_direct_escape), '--json'
        )
        self.assertEqual(listed_direct.returncode, 0, listed_direct.stderr)
        self.assertEqual(json.loads(listed_direct.stdout), [])
        self.assertNotIn('SECRET_OUTSIDE', listed_direct.stdout)

        show_direct = run_cli(
            'show', 'leaked-slug', '--source', 'local', '--builtin-dir', str(self.builtin), '--local-dir', str(root_direct_escape)
        )
        self.assertEqual(show_direct.returncode, 2, show_direct.stderr)
        self.assertNotIn('SECRET_OUTSIDE', show_direct.stdout)

        # Case 2: local_dir/<40-hex-sha> -> <outside>
        outside_sha = self.base / 'outside-sha'
        (outside_sha / 'design-md' / 'leaked-sha').mkdir(parents=True)
        (outside_sha / 'design-md' / 'leaked-sha' / 'DESIGN.md').write_text(
            '---\nname: LeakedSHA\n---\nSECRET_SHA\n', encoding='utf-8'
        )
        root_sha_escape = self.base / 'local-sha-escape'
        root_sha_escape.mkdir()
        (root_sha_escape / SHA_NEW).symlink_to(outside_sha)

        listed_sha = run_cli(
            'list', '--source', 'local', '--builtin-dir', str(self.builtin), '--local-dir', str(root_sha_escape), '--json'
        )
        self.assertEqual(listed_sha.returncode, 0, listed_sha.stderr)
        self.assertEqual(json.loads(listed_sha.stdout), [])
        self.assertNotIn('SECRET_SHA', listed_sha.stdout)

        show_sha = run_cli(
            'show', 'leaked-sha', '--source', 'local', '--builtin-dir', str(self.builtin), '--local-dir', str(root_sha_escape)
        )
        self.assertEqual(show_sha.returncode, 2, show_sha.stderr)
        self.assertNotIn('SECRET_SHA', show_sha.stdout)

    def test_late_getdesign_notice_beyond_1kb_classified_non_redistributable(self) -> None:
        padding = 'x' * 1400
        self.write_local(
            'late-notice',
            f'---\nname: Late Notice\ndescription: "{padding}"\n---\n\n'
            '# Late Notice\n\nLicensed under getdesign.md terms.\n',
        )
        res = run_cli('show', 'late-notice', '--json', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data['license_tier'], 'local-non-redistributable')
        self.assertFalse(data['redistributable'])

    def test_unreadable_existing_file_in_show_exits_2(self) -> None:
        if os.geteuid() == 0:
            self.skipTest('chmod 000 is bypassed as root')
        secret = self.write_builtin('unreadable-entry', '---\nname: Locked\n---\n')
        secret.chmod(0)
        try:
            res = run_cli('show', 'unreadable-entry', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
            self.assertEqual(res.returncode, 2)
            self.assertIn('cannot read', res.stderr)
        finally:
            secret.chmod(stat.S_IRUSR | stat.S_IWUSR)

    def test_control_characters_sanitized_and_malformed_non_ascii_yaml_safe(self) -> None:
        self.write_builtin(
            'tricky',
            '---\n'
            'name: "Tricky\x1b[31mName\x07\x80\x9b31m\u202eBidi\u2066Iso"\n'
            '属于: 任意内容\n'
            'broken_line_without_colon\n'
            'description: "Line\x00with\x1fcontrols"\n'
            'colors:\n'
            '  primary: "#123456"\n'
            '  nested:\n'
            '    subtle: "#654321"\n'
            'typography:\n'
            '  body:\n'
            '    fontFamily: "IBM Plex Sans\x1b[0m"\n'
            '---\n',
        )

        listed = run_cli('list', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
        self.assertEqual(listed.returncode, 0, listed.stderr)
        shown = run_cli('show', 'tricky', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local))
        self.assertEqual(shown.returncode, 0, shown.stderr)
        for output in (listed.stdout, shown.stdout):
            for forbidden in ('\x1b', '\x07', '\x00', '\x1f', '\x80', '\x9b', '\u202e', '\u2066'):
                self.assertNotIn(forbidden, output)
        self.assertIn('TrickyNameBidiIso', shown.stdout)
        self.assertIn('Linewithcontrols', shown.stdout)
        self.assertIn('#654321', shown.stdout)

    def test_local_dir_resolution_variants_and_unreadable_dir(self) -> None:
        self.write_local('older', '---\nname: Older Snapshot\n---\n', sha=SHA_OLD)
        self.write_local('newer', '---\nname: Newer Snapshot\n---\n', sha=SHA_NEW)
        (self.local / f'{SHA_OLD}.json').write_text(json.dumps({'retrieved_on': '2026-01-01'}), encoding='utf-8')
        (self.local / f'{SHA_NEW}.json').write_text(json.dumps({'retrieved_on': '2026-12-01'}), encoding='utf-8')

        from_root = run_cli('list', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local), '--json')
        self.assertEqual([r['slug'] for r in json.loads(from_root.stdout)], ['newer'])

        from_sha = run_cli(
            'list', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local / SHA_OLD), '--json'
        )
        self.assertEqual([r['slug'] for r in json.loads(from_sha.stdout)], ['older'])

        from_design_md = run_cli(
            'list', '--builtin-dir', str(self.builtin), '--local-dir', str(self.local / SHA_OLD / 'design-md'), '--json'
        )
        self.assertEqual([r['slug'] for r in json.loads(from_design_md.stdout)], ['older'])

        # Unreadable local dir must never crash.
        locked = self.base / 'locked-local'
        locked.mkdir()
        locked.chmod(0)
        self.addCleanup(lambda: locked.chmod(stat.S_IRWXU) if locked.exists() else None)
        res = run_cli('list', '--builtin-dir', str(self.builtin), '--local-dir', str(locked), '--json')
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_shipped_builtin_archetypes_load_cleanly_when_present(self) -> None:
        res = run_cli('list', '--source', 'builtin', '--json')
        self.assertEqual(res.returncode, 0, res.stderr)
        rows = json.loads(res.stdout)
        self.assertIsInstance(rows, list)
        archetypes_dir = ROOT / 'skills' / 'orbyn-ui-design' / 'references' / 'archetypes'
        md_files = [p for p in archetypes_dir.glob('*.md') if p.name.lower() != 'readme.md'] if archetypes_dir.is_dir() else []
        self.assertEqual(len(rows), len(md_files))
        for row in rows:
            self.assertEqual(row['source'], 'builtin')
            self.assertEqual(row['license_tier'], 'mit-builtin')
            self.assertTrue(row['redistributable'])
            self.assertGreaterEqual(len(row['tags']), 3, row['slug'])
            self.assertFalse(any(',' in tag for tag in row['tags']), row['tags'])


if __name__ == '__main__':
    unittest.main()
