"""Offline black-box tests for the extract-taste wrapper taste_measure.mjs."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from test_tools import ROOT

WRAPPER = ROOT / 'skills/orbyn-ui-design/scripts/taste_measure.mjs'
NODE = shutil.which('node')


def _make_stub_tree(base: Path, *, tamper: bool = False, marker: Path | None = None) -> Path:
    """Create a disposable skill tree with a stub measure.mjs and matching snapshot.json."""
    scripts_dir = base / 'scripts'
    upstream_dir = base / 'references/upstream/extract-taste'
    scripts_dir.mkdir(parents=True, exist_ok=True)
    upstream_dir.mkdir(parents=True, exist_ok=True)

    wrapper_copy = scripts_dir / 'taste_measure.mjs'
    wrapper_copy.write_bytes(WRAPPER.read_bytes())

    marker_line = (
        f"import {{ writeFileSync }} from 'node:fs';\n"
        f"writeFileSync({json.dumps(str(marker))}, 'spawned');\n"
        if marker is not None
        else ''
    )
    stub_source = (
        f"{marker_line}"
        "process.stdout.write(JSON.stringify(process.argv.slice(2)) + '\\n');\n"
    ).encode('utf-8')
    stub_sha = hashlib.sha256(stub_source).hexdigest()

    measure_copy = upstream_dir / 'measure.mjs'
    measure_copy.write_bytes(stub_source + (b' ' if tamper else b''))

    snapshot = {
        'schema_version': 1,
        'repository': 'https://github.com/ibelick/skills',
        'revision': 'aa3806d9817883d1c9d7a0a31d14d22d2da06571',
        'retrieved_on': '2026-12-07',
        'license': 'MIT',
        'files': {
            'measure.mjs': {
                'source_path': 'skills/extract-taste/measure.mjs',
                'sha256': stub_sha,
            },
        },
        'license_files': ['LICENSE'],
    }
    (upstream_dir / 'snapshot.json').write_text(json.dumps(snapshot), encoding='utf-8')
    return wrapper_copy


@unittest.skipIf(NODE is None, 'node is required on PATH for taste_measure.mjs tests')
class TasteMeasureWrapperTests(unittest.TestCase):
    def _run(self, *args: str, script: Path = WRAPPER) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [NODE, str(script), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_help_documents_subcommands_and_allow_local(self):
        for flag in ('--help', '-h'):
            with self.subTest(flag=flag):
                res = self._run(flag)
                self.assertEqual(res.returncode, 0, res.stderr)
                for cmd in ('site', 'image', 'grid', 'crop', 'pick', 'check', 'shot', '--allow-local'):
                    self.assertIn(cmd, res.stdout)

    def test_unknown_subcommand_exits_2(self):
        res = self._run('bogus', 'arg')
        self.assertEqual(res.returncode, 2)
        self.assertIn('unknown', res.stderr.lower())

    def test_site_rejects_non_http_and_local_or_private_urls(self):
        blocked_urls = [
            'file:///etc/passwd',
            'chrome://settings',
            'data:text/html,hi',
            'javascript:alert(1)',
            'http://localhost:3000',
            'http://sub.localhost:3000',
            'http://localhost.:3000',
            'http://127.0.0.1:8080',
            'http://169.254.169.254/latest/meta-data/',
            'http://10.0.0.5/',
            'http://192.168.1.1/',
            'http://172.16.0.1/',
            'http://[::1]:8080/',
            'http://[::]:8080/',
            'http://[::ffff:127.0.0.1]/',
            'http://[fe80::1]/',
            'http://[fc00::1]/',
            'http://[fd12::1]/',
            'http://0.0.0.0/',
            'http://2130706433/',
        ]
        for url in blocked_urls:
            with self.subTest(url=url):
                res = self._run('site', url, '/tmp/unused-out')
                self.assertEqual(res.returncode, 2, f'{url} should have exited 2: {res.stdout} {res.stderr}')

    def test_shot_rejects_dangerous_schemes_and_local_urls_without_flag(self):
        blocked_targets = [
            'file:///etc/passwd',
            'chrome://settings',
            'data:text/html,x',
            'javascript:alert(1)',
            'http://127.0.0.1:8080',
        ]
        for target in blocked_targets:
            with self.subTest(target=target):
                res = self._run('shot', target, 'out.png')
                self.assertEqual(res.returncode, 2, f'{target} should have exited 2')

    def test_site_allow_local_forwards_stripped_args_to_stub(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub_wrapper = _make_stub_tree(Path(tmp))
            variants = [
                ('site', '--allow-local', 'http://127.0.0.1:9', 'out-dir'),
                ('site', 'http://127.0.0.1:9', 'out-dir', '--allow-local'),
                ('--allow-local', 'site', 'http://127.0.0.1:9', 'out-dir'),
            ]
            for argv in variants:
                with self.subTest(argv=argv):
                    res = self._run(*argv, script=stub_wrapper)
                    self.assertEqual(res.returncode, 0, res.stderr)
                    self.assertEqual(
                        json.loads(res.stdout.strip()),
                        ['site', 'http://127.0.0.1:9', 'out-dir'],
                    )

    def test_shot_local_file_with_query_and_allow_local_url_forward_to_stub(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            stub_wrapper = _make_stub_tree(base)
            html = base / 'index.html'
            html.write_text('<!doctype html><p>hi</p>', encoding='utf-8')

            res_file = self._run('shot', f'{html}?solo=palette', 'out.png', '--w', '1280', '--full', script=stub_wrapper)
            self.assertEqual(res_file.returncode, 0, res_file.stderr)
            self.assertEqual(
                json.loads(res_file.stdout.strip()),
                ['shot', f'{html}?solo=palette', 'out.png', '--w', '1280', '--full'],
            )

            res_local = self._run('shot', 'http://127.0.0.1:8080', 'out.png', '--allow-local', script=stub_wrapper)
            self.assertEqual(res_local.returncode, 0, res_local.stderr)
            self.assertEqual(
                json.loads(res_local.stdout.strip()),
                ['shot', 'http://127.0.0.1:8080', 'out.png'],
            )

    def test_check_rejects_unsafe_template_ids_and_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            missing = self._run('check', str(base / 'does-not-exist.html'))
            self.assertEqual(missing.returncode, 2)

            bad_templates = [
                '<template id="../escape" data-name="Palette · a"></template>',
                "<template id='sub/dir' data-name='Palette · a'></template>",
                '<template id="a\\b" data-name="Palette · a"></template>',
                '<template id=".." data-name="Palette · a"></template>',
                '<template ID=../escape data-name="Palette · a"></template>',
                '<template data-name="a > b" id="../escape"></template>',
            ]
            for idx, snippet in enumerate(bad_templates):
                with self.subTest(snippet=snippet):
                    html = base / f'bad-{idx}.html'
                    html.write_text(f'<!doctype html><body>{snippet}</body>', encoding='utf-8')
                    res = self._run('check', str(html))
                    self.assertEqual(res.returncode, 2, f'Expected exit 2 for {snippet}')

    def test_check_accepts_safe_template_id_and_creates_unique_temp_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            stub_wrapper = _make_stub_tree(base)
            html = base / 'index.html'
            html.write_text(
                '<!doctype html><body><template id="palette-main" data-name="Palette · main"></template></body>',
                encoding='utf-8',
            )
            created_dirs: list[Path] = []
            try:
                for _ in range(2):
                    res = self._run('check', str(html), script=stub_wrapper)
                    self.assertEqual(res.returncode, 0, res.stderr)
                    forwarded = json.loads(res.stdout.strip())
                    self.assertEqual(forwarded[0], 'check')
                    self.assertEqual(forwarded[1], str(html))
                    out_dir = Path(forwarded[2])
                    self.assertTrue(out_dir.is_dir())
                    self.assertTrue(out_dir.name.startswith('orbyn-taste-check-'))
                    self.assertIn(str(out_dir), res.stderr)
                    created_dirs.append(out_dir)
                self.assertNotEqual(created_dirs[0], created_dirs[1])
            finally:
                for d in created_dirs:
                    shutil.rmtree(d, ignore_errors=True)

    def test_crop_rejects_invalid_zoom_and_box(self):
        bad_invocations = [
            ('crop', 'img.png', '0,0,10,10', 'out.png', '--zoom'),
            ('crop', 'img.png', '0,0,10,10', 'out.png', '--zoom', '0'),
            ('crop', 'img.png', '0,0,10,10', 'out.png', '--zoom', '-2'),
            ('crop', 'img.png', '0,0,10,10', 'out.png', '--zoom', 'abc'),
            ('crop', 'img.png', '0,0,10,10', 'out.png', '--zoom', '33'),
            ('crop', 'img.png', '0,0,10,0', 'out.png'),
            ('crop', 'img.png', '0,0,0,10', 'out.png'),
            ('crop', 'img.png', '0,0,10', 'out.png'),
            ('crop', 'img.png', 'a,0,10,10', 'out.png'),
        ]
        for argv in bad_invocations:
            with self.subTest(argv=argv):
                res = self._run(*argv)
                self.assertEqual(res.returncode, 2)

    def test_tampered_measure_mjs_fails_before_spawning(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            marker = base / 'spawned.txt'
            stub_wrapper = _make_stub_tree(base, tamper=True, marker=marker)
            res = self._run('site', 'https://example.com', str(base / 'out'), script=stub_wrapper)
            self.assertEqual(res.returncode, 2)
            self.assertIn('sha-256', res.stderr.lower())
            self.assertFalse(marker.exists(), 'tampered measure.mjs must never be spawned')


if __name__ == '__main__':
    unittest.main()
