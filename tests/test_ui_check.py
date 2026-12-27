"""The interface check flags objective defects and stays quiet on legitimate code."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/'skills/orbyn-ui-design/scripts/ui_check.py'


class UiCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def run_check(self, **files):
        for name, text in files.items():
            (self.root/name.replace('__', '.')).write_text(text)
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root)], capture_output=True, text=True, timeout=30)
        return result.returncode, json.loads(result.stdout) if result.stdout else {}

    def rules(self, **files):
        return self.run_check(**files)[1]['rules']

    def test_removed_focus_ring_without_a_replacement_fails(self):
        code, report = self.run_check(a__css='button:focus { outline: none; }')
        self.assertEqual((code, report['rules']), (0, {'focus-ring-removed': 1}))

    def test_focus_ring_with_a_replacement_passes(self):
        self.assertEqual(self.rules(a__css='button:focus { outline: none; box-shadow: 0 0 0 2px blue; }'), {})
        self.assertEqual(self.rules(b__css='.x:focus { outline: 0 } .x:focus-visible { outline: 2px solid; }'), {})
        self.assertEqual(self.rules(c__css='.panel { outline: none; }'), {})

    def test_script_focus_targets_are_left_alone(self):
        self.assertEqual(self.rules(a__css='h1:focus { outline: none; } main:focus { outline: 0; }'), {})
        self.assertEqual(self.rules(a__css='[tabindex="-1"]:focus { outline: none; }'), {})

    def test_a_class_selector_only_warns(self):
        code, report = self.run_check(a__css='.main:focus { outline: none; }')
        self.assertEqual((code, report['rules']), (0, {'focus-ring-removed': 1}))
        self.assertEqual(report['errors'], 0)

    def test_tailwind_focus_ring(self):
        self.assertIn('focus-ring-removed', self.rules(a__tsx='<a className="outline-none p-2" href="/x">Go</a>'))
        self.assertNotIn('focus-ring-removed',
                         self.rules(a__tsx='<a className="outline-none focus-visible:ring-2" href="/x">Go</a>'))

    def test_icon_only_button_needs_a_name(self):
        code, report = self.run_check(a__tsx='<button onClick={() => go()}><svg viewBox="0 0 1 1"><path/></svg></button>')
        self.assertEqual((code, report['rules']), (0, {'control-without-name': 1}))
        self.assertEqual(self.rules(a__tsx='<button aria-label="Close"><CloseIcon /></button>'), {})
        for child in ('<X size={16}/>', '<IconX/>', '<i class="fa fa-x"></i>', '<span></span>', '<img src="/x.png" alt="">', '&nbsp;'):
            self.assertEqual(self.rules(a__tsx=f'<button>{child}</button>'), {'control-without-name': 1}, child)

    def test_text_expressions_and_spreads_are_not_accused(self):
        self.assertEqual(self.rules(a__tsx='<button>Save</button>'), {})
        self.assertEqual(self.rules(a__tsx='<button onClick={() => a > b}>{label}</button>'), {})
        self.assertEqual(self.rules(a__tsx='<button {...props}><Icon /></button>'), {})

    def test_images_need_alt_and_empty_alt_is_legitimate(self):
        self.assertEqual(self.rules(a__tsx='<img src="/a.png" />'), {'image-without-alt': 1})
        self.assertEqual(self.rules(a__tsx='<img src="/a.png" alt="" />'), {})

    def test_zoom_lock_fails(self):
        html = '<meta name="viewport" content="width=device-width, user-scalable=no">'
        self.assertEqual(self.rules(a__html=html), {'zoom-disabled': 1})
        self.assertEqual(self.rules(a__html='<meta name="viewport" content="width=device-width">'), {})

    def test_warnings_do_not_fail_the_run(self):
        code, report = self.run_check(a__tsx='<div onClick={go}>x</div>', b__css='.a { transition: all .2s; }')
        self.assertEqual(code, 0)
        self.assertEqual(report['rules'], {'clickable-div': 1, 'transition-all': 1})

    def test_clickable_div_with_a_role_passes(self):
        self.assertEqual(self.rules(a__tsx='<div role="button" tabIndex={0} onClick={go}>x</div>'), {})

    def test_positive_tabindex(self):
        self.assertEqual(self.rules(a__tsx='<input tabIndex={3} aria-label="x" />'), {'positive-tabindex': 1})
        self.assertEqual(self.rules(a__tsx='<input tabIndex={0} aria-label="x" />'), {})

    def test_reduced_motion_is_a_project_level_warning(self):
        keyframes = '@keyframes spin { to { rotate: 1turn; } }'
        self.assertEqual(self.rules(a__css=keyframes), {'reduced-motion-missing': 1})
        self.assertEqual(self.rules(b__css='@media (prefers-reduced-motion: reduce) { * { animation: none; } }'), {})

    def test_taste_is_never_judged(self):
        tasteful = ('<h1 className="font-black bg-gradient-to-r from-purple-500">Welcome back, Alex!</h1>'
                    '<p>🚀 Ship Faster</p><span>{name.toLowerCase()}</span>')
        self.assertEqual(self.rules(a__tsx=tasteful), {})

    def test_comments_tests_and_vendored_code_are_ignored(self):
        self.assertEqual(self.rules(a__css='/* button:focus { outline: none; } */'), {})
        self.assertEqual(self.rules(a__test__tsx='<img src="/a.png" />'), {})
        (self.root/'node_modules').mkdir()
        (self.root/'node_modules/x.tsx').write_text('<img src="/a.png" />')
        self.assertEqual(self.rules(b__tsx='<p>hi</p>'), {})

    def test_inventory_counts_shared_and_raw_controls(self):
        report = self.run_check(a__tsx='<Button>a</Button><button>b</button><button>c</button>')[1]
        self.assertEqual((report['inventory']['raw button'], report['inventory']['shared Button']), (2, 1))

    def test_only_two_rules_can_fail_a_run(self):
        code, report = self.run_check(a__tsx='<button><Icon/></button><div onClick={go}/>', b__css='a:focus{outline:none} .x{transition:all 1s}')
        self.assertEqual((code, report['errors']), (0, 0))
        self.assertEqual(self.run_check(c__tsx='<img src="/a.png" />')[0], 1)

    def test_comments_and_markup_in_strings_are_not_findings(self):
        for source in ('{/* <img src="/a.png" /> */}', '// <img src="/a.png" />', '<!-- <img src="/a.png"> -->',
                       'const html = `<img src="/a.png">`;', 'const html = "<img src=x>";', '/* <meta name="viewport" content="user-scalable=no"> */'):
            self.assertEqual(self.rules(a__tsx=source), {}, source)

    def test_real_markup_next_to_quotes_is_still_read(self):
        source = '<p className="x"><a href="/y"><Icon/></a><img src="/a.png" /></p>\n<div className="a">it\'s</div><button onClick={go}>Go</button>'
        report = self.run_check(a__tsx=source)[1]
        self.assertEqual(report['rules'], {'control-without-name': 1, 'image-without-alt': 1})
        self.assertEqual(report['inventory']['raw button'], 1)

    def test_scss_line_comments_are_ignored(self):
        self.assertEqual(self.rules(a__scss='// button:focus { outline: none; }\n.a { color: red; }'), {})

    def test_script_focus_elements_with_tailwind_are_left_alone(self):
        for tag in ('<div role="dialog" tabIndex={-1} className="outline-none">x</div>', '<h1 tabIndex={-1} className="outline-none">x</h1>'):
            self.assertEqual(self.rules(a__tsx=tag), {}, tag)

    def test_tailwind_focus_replacements_are_recognised(self):
        for classes in ('outline-none data-[focus-visible]:ring-2', 'outline-none focus-visible:outline', 'outline-none focus-within:ring-2'):
            self.assertNotIn('focus-ring-removed', self.rules(a__tsx=f'<a className="{classes}" href="/x">Go</a>'), classes)

    def test_classnames_through_a_helper_are_read(self):
        self.assertIn('focus-ring-removed', self.rules(a__tsx='<button className={cn("outline-none", x)}>Go</button>'))

    def test_css_focus_decisions(self):
        for css in ('input{outline:none} input:focus{box-shadow:0 0 0 2px blue}', '.menu button:focus-visible{background:#eee;outline:none}',
                    '.search input{outline:none} .search:focus-within{color:black}', 'button{outline:none} :focus-visible{outline:2px solid}',
                    'div:focus-within{outline:none}', 'button:active{outline:none}', 'a:hover{outline:none}', '@media print{button{outline:none}}'):
            self.assertNotIn('focus-ring-removed', self.rules(a__css=css), css)
        for css in ('button{border:none;background:none;outline:none;cursor:pointer}', 'button:focus{outline:none;border:none}',
                    'a:focus{outline:none} .card:focus-visible{outline:2px solid}', 'a:focus{outline:0px}', 'a:focus{outline-width:0}', ':focus{outline:none}'):
            self.assertIn('focus-ring-removed', self.rules(a__css=css), css)

    def test_framework_attribute_forms(self):
        for source in ('<img {src} {alt} />', '<img :src="s" :alt="a" />', '<img v-bind="attrs" />', '<img aria-label="Acme" src="/a.png" />',
                       '<img role="presentation" src="/a.png" />'):
            self.assertEqual(self.rules(a__svelte=source), {}, source)
        self.assertEqual(self.rules(a__tsx='<button><svg><title>Close</title></svg></button>'), {})
        self.assertEqual(self.rules(a__tsx='<button><svg aria-label="Close"/></button>'), {})
        self.assertEqual(self.rules(a__tsx='<a href="/x" aria-hidden="true" tabIndex={-1}><Icon/></a>'), {})

    def test_lookalike_attributes_do_not_count(self):
        self.assertEqual(self.rules(a__tsx='<img data-alt="x" src="/a.png" />'), {'image-without-alt': 1})
        self.assertEqual(self.rules(a__tsx='<button data-title="x"><Icon/></button>'), {'control-without-name': 1})

    def test_visible_elements_are_not_hidden_by_unrelated_attributes(self):
        for source in (
            '<button tabindex="-1"><Icon/></button>',
            '<button tabIndex={-1}><Icon/></button>',
            '<button data-hidden><Icon/></button>',
            '<button title2="not hidden here"><Icon/></button>',
            "<button data-note='aria-hidden=\"true\"'><Icon/></button>",
            '<button hidden={false}><Icon/></button>',
            '<button aria-hidden="true"><Icon/></button>',
            '<a href="/x" aria-hidden="true"><Icon/></a>',
            '<a href="/x" aria-hidden="true" disabled><Icon/></a>',
            '<button onClick={() => { if (x) { const hidden = 1; } }}><Icon/></button>',
            '<button onClick={() => { const s = \'aria-hidden="true"\'; if (a) { if (b) { return hidden; } } }}><Icon/></button>',
            '<button aria-hidden="true" disabled={false}><Icon/></button>',
        ):
            with self.subTest(source=source):
                self.assertEqual(self.rules(a__tsx=source), {'control-without-name': 1})
        for source in (
            '<img tabIndex={-1} src="/a.png" />',
            '<img data-hidden src="/a.png" />',
            '<img title2="not hidden here" src="/a.png" />',
            "<img data-note='aria-hidden=\"true\"' src='/a.png' />",
            '<img hidden={false} src="/a.png" />',
        ):
            with self.subTest(source=source):
                self.assertEqual(self.rules(a__tsx=source), {'image-without-alt': 1})

    def test_explicit_hidden_elements_remain_exempt(self):
        for source in (
            '<button hidden><Icon/></button>',
            '<button\n hidden><Icon/></button>',
            '<button hidden=\"\"><Icon/></button>',
            '<button hidden={true}><Icon/></button>',
            '<button hidden={ true }><Icon/></button>',
            '<button hidden={"true"}><Icon/></button>',
            "<button hidden={ 'True' }><Icon/></button>",
            "<button aria-hidden = 'true' tabindex='-1'><Icon/></button>",
            '<button aria-hidden="true" disabled><Icon/></button>',
            '<button aria-hidden="true" disabled={"true"}><Icon/></button>',
            '<button aria-hidden=true tabindex=-1><Icon/></button>',
            '<button aria-hidden={"true"} tabIndex={-1}><Icon/></button>',
            "<button aria-hidden={ 'true' } tabIndex={ \"-1\" }><Icon/></button>",
            '<img hidden src="/a.png" />',
            '<img aria-hidden={true} src="/a.png" />',
            '<img aria-hidden=true src="/a.png"/>',
            '<img aria-hidden={"true"} src="/a.png" />',
            '<a href="/x" aria-hidden="true" tabIndex={-1}><Icon/></a>',
        ):
            with self.subTest(source=source):
                self.assertEqual(self.rules(a__tsx=source), {})

    def test_html_visible_controls_and_images_with_lookalike_attributes(self):
        source = ('<button tabindex="-1"><i></i></button>'
                  '<img data-hidden title2="not hidden here" src="/a.png">')
        self.assertEqual(self.rules(a__html=source),
                         {'control-without-name': 1, 'image-without-alt': 1})

    def test_zoom_forms(self):
        self.assertEqual(self.rules(a__html='<meta content="width=device-width, maximum-scale=1" name="viewport">'), {'zoom-disabled': 1})
        self.assertEqual(self.rules(a__html='<meta name="viewport" content="maximum-scale=1.5">'), {})
        self.assertEqual(self.rules(a__tsx='export const viewport = { userScalable: false };'), {'zoom-disabled': 1})

    def test_a_comment_with_an_apostrophe_cannot_hide_a_tag(self):
        self.assertEqual(self.rules(a__tsx='<img\n  // do not lazy load\n  // don\'t\n  src="/a.png"\n/>'), {'image-without-alt': 1})

    def test_folder_names_are_judged_below_the_root_and_skips_are_reported(self):
        (self.root/'build').mkdir()
        target = self.root/'build'/'page.tsx'
        target.write_text('<img src="/a.png" />')
        result = subprocess.run([sys.executable, str(SCRIPT), str(target)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1, 'an explicit file is always read')
        report = self.run_check(ok__tsx='<p>x</p>')[1]
        self.assertEqual(report['skipped_count'], 1)
        self.assertIn('build', report['skipped'][0]['reason'])
        (self.root/'big.tsx').write_text('x' * 2_100_000)
        report = self.run_check()[1]
        self.assertIn('over 2 MB', [item['reason'] for item in report['skipped']])

    def test_embedded_styles_report_their_real_line(self):
        report = self.run_check(a__vue='<template>\n<p/>\n</template>\n<style>\nbutton:focus { outline: none; }\n</style>')[1]
        self.assertEqual(report['findings'][0]['line'], 5)

    def test_nothing_to_check_is_not_a_pass(self):
        (self.root/'notes.md').write_text('x')
        self.assertEqual(self.run_check()[0], 2)
        result = subprocess.run([sys.executable, str(SCRIPT), '/no/such/path'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)

    def run_args(self, *args, **files):
        for name, content in files.items():
            target = self.root/name.replace('__', '.')
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                target.write_bytes(content)
            else:
                target.write_text(content)
        result = subprocess.run([sys.executable, str(SCRIPT), *args, str(self.root)],
                                capture_output=True, text=True, timeout=30)
        return result.returncode, json.loads(result.stdout) if result.stdout else {}, result.stderr

    def run_fresh(self, *args, **files):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, content in files.items():
                target = root/name.replace('__', '.')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content) if isinstance(content, bytes) else target.write_text(content)
            result = subprocess.run([sys.executable, str(SCRIPT), *args, str(root)],
                                    capture_output=True, text=True, timeout=30)
            return result.returncode, json.loads(result.stdout) if result.stdout else {}, result.stderr

    def test_hygiene_flags_mechanical_defects_and_default_stays_quiet(self):
        bad = (
            '<html class="dark">\n'
            '<head><title>Acme</title><title>Acme 2</title>'
            '<meta name="description" content=" acme "></head>\n'
            '<body>\n'
            '  <p>Lorem ipsum dolor sit amet</p>\n'
            '  <p>[PLACEHOLDER] [YOUR NAME] [INSERT LOGO] [TODO: copy] (sample)</p>\n'
            '  <form action="#"><button>Go</button></form>\n'
            '  <form action=""><button>Go 2</button></form>\n'
            '  <img src="/a.png" alt="Hero" />\n'
            '  <img src="/b.png" alt="Partial" width="100" />\n'
            '  <video src="/v.mp4" autoplay />\n'
            '</body></html>'
        )
        code, report, _ = self.run_args(a__html=bad)
        self.assertEqual((code, report['rules']), (0, {}))
        self.assertNotIn('baseline_drift', report)

        code, report, _ = self.run_args('--hygiene', a__html=bad)
        self.assertEqual((code, report['errors']), (0, 0))
        self.assertEqual(report['rules'], {
            'placeholder-residue': 6,
            'dead-form-action': 2,
            'img-missing-dimensions': 2,
            'video-autoplay-unmuted': 1,
            'html-missing-lang': 1,
            'meta-title-description': 2,
        })

    def test_hygiene_respects_valid_forms_spreads_comments_and_svg_titles(self):
        good = (
            '<html lang="en">\n'
            '<head><title>Acme</title><meta name="description" content="Acme task tracker"></head>\n'
            '<body>\n'
            '  <!-- [PLACEHOLDER] lorem ipsum -->\n'
            '  <form action="/submit"><button><svg><title>Icon 1</title></svg><svg><title>Icon 2</title></svg></button></form>\n'
            '  <img src="/a.png" alt="" width="100" height="50" />\n'
            '  <img src="/b.png" alt="" {...props} />\n'
            '  <img src="/c.png" alt="" :width="w" :height="h" />\n'
            '  <img src="/d.png" alt="" {width} {height} />\n'
            '  <img src="/e.png" alt="" style="aspect-ratio: 16/9" />\n'
            '  <img src="/f.png" alt="" style="width: 100px; height: 80px" />\n'
            '  <video src="/v.mp4" autoPlay muted />\n'
            '  <video src="/v2.mp4" autoPlay {...vProps} />\n'
            '</body></html>'
        )
        code, report, _ = self.run_args('--hygiene', a__tsx=good)
        self.assertEqual((code, report['rules']), (0, {}))

        dup_meta = '<head><title>App</title><meta name="description" content="One"><meta name="description" content="Two"></head>'
        code, report, _ = self.run_args('--hygiene', b__html=dup_meta)
        self.assertEqual((code, report['rules']), (0, {'meta-title-description': 1}))

    def test_check_assets_valid_mismatch_budget_and_asset_only_dir(self):
        valid_assets = {
            'a__png': b'\x89PNG\r\n\x1a\n' + b'\x00' * 32,
            'b__jpg': b'\xff\xd8\xff\xe0' + b'\x00' * 32,
            'c__gif': b'GIF89a' + b'\x00' * 32,
            'd__webp': b'RIFF\x00\x00\x00\x00WEBP' + b'\x00' * 32,
            'e__avif': b'\x00\x00\x00\x1cftypavif\x00\x00\x00\x00avif' + b'\x00' * 16,
        }
        code, report, _ = self.run_args('--check-assets', **valid_assets)
        self.assertEqual((code, report['scanned'], report['rules']), (0, 0, {}))

        bad_svg = b'<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"/></svg>'
        bad_html = b'<!DOCTYPE html><html><body>404</body></html>'
        (self.root/'build').mkdir()
        (self.root/'build'/'ignored.png').write_bytes(b'not-a-png')
        (self.root/'sym.png').symlink_to(self.root/'a.png')
        code, report, _ = self.run_args('--check-assets', '--max-image-kib', '1',
                                        disguised__png=bad_svg,
                                        fake__webp=bad_html,
                                        heavy__jpg=b'\xff\xd8\xff' + b'x' * 1200)
        self.assertEqual((code, report['errors']), (0, 0))
        self.assertEqual(report['rules'], {'asset-type-mismatch': 2, 'image-over-budget': 1})
        mismatches = {Path(f['path']).name: f['value'] for f in report['findings'] if f['rule'] == 'asset-type-mismatch'}
        self.assertIn('SVG/XML', mismatches['disguised.png'])
        self.assertIn('HTML', mismatches['fake.webp'])
        self.assertEqual(report['skipped_count'], 1)

        code, _, err = self.run_args('--check-assets', '--max-image-kib', '0', a__png=b'\x89PNG\r\n\x1a\n')
        self.assertEqual(code, 2)
        self.assertIn('max-image-kib', err)

    def test_baseline_save_compare_and_error_exits(self):
        baseline_file = self.root/'baseline.json'
        css_v1 = (
            'body { font-family: "Inter",  sans-serif; border-radius: 9999px; }\n'
            '.avatar { border-radius: 50%; font-family: inherit; }\n'
            '.card { border-radius: 8px; font-family: var(--font-body); }\n'
        )
        html_v1 = '<style>.btn { border-radius: 0px; }</style><p>ok</p>'
        code, report, _ = self.run_args('--save-baseline', str(baseline_file), a__css=css_v1, b__html=html_v1)
        self.assertEqual(code, 0)
        self.assertNotIn('baseline_drift', report)
        saved = json.loads(baseline_file.read_text())
        self.assertEqual(saved, {
            'schema_version': 1,
            'font_families': ['"inter", sans-serif'],
            'border_radii': ['8px'],
            'motion_durations': [],
            'motion_easings': [],
        })

        code, report, _ = self.run_args('--baseline', str(baseline_file))
        self.assertEqual((code, report['rules']), (0, {}))
        self.assertEqual(report['baseline_drift'], {
            'added_font_families': [],
            'added_border_radii': [],
            'total_non_pill_radii': 1,
            'added_motion_durations': [],
            'added_motion_easings': [],
        })

        css_v2 = css_v1 + '.promo { font-family: "Comic Sans", cursive; border-radius: 14px; }\n.pill2 { border-radius: 999px; }\n'
        code, report, _ = self.run_args('--baseline', str(baseline_file), a__css=css_v2)
        self.assertEqual((code, report['errors']), (0, 0))
        self.assertEqual(report['rules'], {'font-family-drift': 1, 'radius-scale-drift': 1})
        self.assertEqual(report['baseline_drift'], {
            'added_font_families': ['"comic sans", cursive'],
            'added_border_radii': ['14px'],
            'total_non_pill_radii': 2,
            'added_motion_durations': [],
            'added_motion_easings': [],
        })

        corrupt = self.root/'corrupt.json'
        corrupt.write_text('{bad json')
        self.assertEqual(self.run_args('--baseline', str(corrupt))[0], 2)
        bad_schema = self.root/'bad_schema.json'
        bad_schema.write_text(json.dumps({'schema_version': 2, 'font_families': [], 'border_radii': []}))
        self.assertEqual(self.run_args('--baseline', str(bad_schema))[0], 2)
        self.assertEqual(self.run_args('--baseline', str(self.root/'missing.json'))[0], 2)

        link = self.root/'link.json'
        link.symlink_to(baseline_file)
        self.assertEqual(self.run_args('--save-baseline', str(link))[0], 2)
        broken_link = self.root/'broken_link.json'
        broken_link.symlink_to(self.root/'nonexistent_target.json')
        self.assertEqual(self.run_args('--save-baseline', str(broken_link))[0], 2)
        self.assertEqual(self.run_args('--save-baseline', str(self.root/'no_dir'/'out.json'))[0], 2)

    def test_hygiene_sample_and_script_and_string_literals_and_self_closing_svg(self):
        quiet_code = (
            'const a = play(sample);\n'
            'type Fn = (sample: string) => void;\n'
            'const b = items.map((sample) => sample.id);\n'
            'function f() { return (sample); }\n'
            'const c = (sample) + 1;\n'
            'const tpl = "<html><form action=\'#\'><video autoplay></video></form><head><title>X</title><title>Y</title></head></html>";\n'
            'const tpl2 = `<form action=""><video autoPlay /></form>`;\n'
            'export const View = () => (\n'
            '  <div>\n'
            '    <img\n      src="/a.png"\n      alt="Ok"\n      width={800}\n      height={600}\n    />\n'
            '  </div>\n'
            ');\n'
        )
        code, report, _ = self.run_fresh('--hygiene', a__tsx=quiet_code)
        self.assertEqual((code, report['rules']), (0, {}))

        prose = '<p>Acme (sample)</p><h1>Pricing (sample)</h1>'
        code, report, _ = self.run_fresh('--hygiene', b__html=prose)
        self.assertEqual((code, report['rules']), (0, {'placeholder-residue': 2}))

        script_html = (
            '<script src="/a.js" />\n'
            '<form action="/ok"><button>Go</button></form>\n'
            '<script>\n'
            'const s = "<html class=\\"x\\"><form action=\\"#\\"><video autoplay></video></form></html>";\n'
            '</script>\n'
        )
        code, report, _ = self.run_fresh('--hygiene', c__html=script_html)
        self.assertEqual((code, report['rules']), (0, {}))

        self_closing_svg = (
            '<svg className="icon" />\n'
            '<head><title>A</title><title>B</title></head>\n'
            '<svg><title>Icon</title></svg>\n'
        )
        code, report, _ = self.run_fresh('--hygiene', d__tsx=self_closing_svg)
        self.assertEqual((code, report['rules']), (0, {'meta-title-description': 1}))

    def test_hygiene_masks_quoted_attribute_values_and_handles_edge_forms(self):
        repros = (
            '<html data-url="https://x.example/?lang=en"><body>ok</body></html>\n'
            '<img src="https://cdn.example/p.jpg?width=800&height=600" alt="Hero" />\n'
            '<img aria-label="width: 100px; height: 100px" src="/a.png" alt="Hero" />\n'
            '<video src="https://cdn.example/v.mp4?muted=1" autoplay></video>\n'
            '<video title="muted preview" autoplay src="/v.mp4"></video>\n'
            '<video autoplay muted={false} src="/v.mp4"></video>\n'
        )
        code, report, _ = self.run_fresh('--hygiene', a__tsx=repros)
        self.assertEqual((code, report['rules']), (0, {
            'html-missing-lang': 1,
            'img-missing-dimensions': 2,
            'video-autoplay-unmuted': 3,
        }))

        for empty_lang in ('<html lang=""><body>x</body></html>', '<html lang="   "><body>x</body></html>'):
            code, report, _ = self.run_fresh('--hygiene', a__html=empty_lang)
            self.assertEqual(report['rules'], {'html-missing-lang': 1}, empty_lang)

        quiet_forms = (
            '<html lang="en"><body>\n'
            '<video src="https://cdn.example/v.mp4?autoplay=1" controls></video>\n'
            '<video aria-label="autoplay demo" src="/v.mp4" controls></video>\n'
            '<video autoPlay="false" src="/v.mp4"></video>\n'
            '<video autoPlay={false} src="/v.mp4"></video>\n'
            '</body></html>'
        )
        code, report, _ = self.run_fresh('--hygiene', a__tsx=quiet_forms)
        self.assertEqual((code, report['rules']), (0, {}))

    def test_assets_and_baseline_hardening_edge_cases(self):
        heic_as_avif = b'\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic'
        long_avif = b'\x00\x00\x00\x24ftypmif1\x00\x00\x00\x00mif1miafiso6avif'
        code, report, _ = self.run_args('--check-assets',
                                        heic__avif=heic_as_avif,
                                        valid36__avif=long_avif,
                                        empty__png=b'',
                                        short__webp=b'RIFF\x00\x00\x00\x00WEB')
        self.assertEqual((code, report['rules']), (0, {'asset-type-mismatch': 3}))
        bad_names = sorted(Path(f['path']).name for f in report['findings'])
        self.assertEqual(bad_names, ['empty.png', 'heic.avif', 'short.webp'])

        explicit = self.root/'valid36.avif'
        res = subprocess.run([sys.executable, str(SCRIPT), '--check-assets', str(explicit)],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0)
        self.assertEqual(json.loads(res.stdout)['rules'], {})

        baseline_file = self.root/'b.json'
        self.assertEqual(self.run_args('--save-baseline', str(baseline_file),
                                       v__css='.x { border-radius: var(--r-md); font-family: var(--f-sans); }')[0], 0)
        self.assertEqual(json.loads(baseline_file.read_text()),
                         {'schema_version': 1, 'font_families': [], 'border_radii': [],
                          'motion_durations': [], 'motion_easings': []})

        for bad_payload in (
            [],
            {'schema_version': 1.0, 'font_families': [], 'border_radii': []},
            {'schema_version': True, 'font_families': [], 'border_radii': []},
            {'schema_version': 1, 'font_families': [123], 'border_radii': []},
        ):
            bad_file = self.root/'bad_base.json'
            bad_file.write_text(json.dumps(bad_payload))
            self.assertEqual(self.run_args('--baseline', str(bad_file))[0], 2)

        sys.path.insert(0, str(SCRIPT.parent))
        try:
            import ui_check
            for bad_kib in (True, False, 1.5, float('nan')):
                with self.assertRaises(ValueError):
                    ui_check.check([str(self.root)], check_assets=True, max_image_kib=bad_kib)
            for bad_budget in (True, False, 0, -1, 1.5, float('nan')):
                with self.assertRaises(ValueError):
                    ui_check.check([str(self.root)], motion_budget=bad_budget)
        finally:
            sys.path.remove(str(SCRIPT.parent))

    def test_motion_budget_css_tailwind_motion_and_default_quiet(self):
        css = (
            '@media (prefers-reduced-motion: reduce) { * { animation: none; } }\n'
            '.ok-ms { transition-duration: 200ms; }\n'
            '.ok-s { transition-delay: .25s; }\n'
            '.over-s { transition-duration: 0.45s; }\n'
            '.over-list { transition: opacity 200ms ease-out, transform 0.5s cubic-bezier(0.22, 1, 0.36, 1) 350ms; }\n'
            '.var-ignored { transition-duration: var(--dur, 900ms); }\n'
            '.spin-shorthand { animation: spin 1.5s linear infinite; }\n'
            '.spin-prop { animation: spin 1.2s linear; animation-iteration-count: infinite; }\n'
            '.once-anim { animation: fadeIn 500ms ease-in; }\n'
            '/* transition: opacity 9s */\n'
            '.none-and-zero { transition: none; animation-duration: 0s; }\n'
            '.steps-delay { transition: opacity 0s, transform 0.2s steps(4, end) 1s; }\n'
            '.anim-delay { animation: fade 200ms ease 2s; }\n'
            '.list-inf { animation: spin 3s linear infinite, pop 2s ease-out; }\n'
            '.list-iter { animation-name: spin, pop; animation-duration: 3s, 2s; animation-iteration-count: infinite, 1; }\n'
            '.list-wrap { animation-name: a, b, c; animation-duration: 3s; animation-iteration-count: infinite, 1; }\n'
            '.shorthand-reset { animation-iteration-count: infinite; animation: pop 2s; }\n'
        )
        tsx = (
            'const ok = <div className="duration-200 delay-150 duration-[0.25s]" />;\n'
            'const bad = <div className="duration-500 delay-400 duration-[350ms] duration-[0.4s]" />;\n'
            'const motionOk = <motion.div transition={{ duration: 0.2, delay: 0.1 }} />;\n'
            'const motionBad = <motion.div transition={{ duration: 0.45 }} />;\n'
            'const motionInf = <motion.div transition={{ duration: 0.9, repeat: Infinity, opacity: { duration: 3 }, scale: { duration: 3, inherit: true } }} />;\n'
            'const motionPosInf = <motion.div transition={{ duration: 0.9, repeat: Number.POSITIVE_INFINITY }} />;\n'
            'const springOk = <motion.div transition={{ type: "spring", stiffness: 400, damping: 28 }} />;\n'
            'const springBad = <motion.div transition={{ type: \'spring\', stiffness: 400, damping: 10 }} />;\n'
            'const springOverdamped1 = <motion.div transition={{ type: "spring", stiffness: 100, damping: 28 }} />;\n'
            'const springOverdamped2 = <motion.div transition={{ type: "spring", stiffness: 300, damping: 40 }} />;\n'
            'const springBare = <motion.div transition={{ type: "spring" }} />;\n'
            'const springDampZero = <motion.div transition={{ type: "spring", damping: 0 }} />;\n'
            'const springMassBad = <motion.div transition={{ type: "spring", damping: 28, mass: 2 }} />;\n'
            'const springDurOk = <motion.div transition={{ type: "spring", damping: 10, duration: 0.2 }} />;\n'
            'const springDurBad = <motion.div transition={{ type: "spring", damping: 10, duration: 0.5 }} />;\n'
            'const springVisualDurBad = <motion.div transition={{ type: "spring", visualDuration: 0.9, bounce: 0.2 }} />;\n'
            'const nonMotion = () => { toast({ duration: 5000 }); setTimeout(() => {}, 5000); return { duration: 120 }; };\n'
            'const msToken = { transition: { duration: 200 } };\n'
            'const inString = "transition: { duration: 9 }";\n'
            '// transition={{ duration: 9 }}\n'
            'const prose = <p>Use the delay-1000 utility sparingly.</p>;\n'
            'const cnExpr = <div className={cn("duration-200", active && `delay-500`)} />;\n'
        )
        ts = (
            'export const modalTransition = { duration: 0.45 };\n'
            'export const theme = { transition: { duration: 250 } };\n'
        )
        html = '<p>Use the delay-1000 utility sparingly.</p>\n'
        astro = (
            '<div class:list={[\'duration-500\', { \'delay-400\': active }, \'duration-200\']} />\n'
        )

        # Without --motion-budget, no motion rules are emitted.
        code, report, _ = self.run_fresh(a__css=css, b__tsx=tsx, c__ts=ts, d__html=html, e__astro=astro)
        self.assertEqual((code, report['rules']), (0, {}))

        # With --motion-budget 300, assert exact (file, line, rule) findings.
        code, report, _ = self.run_fresh('--motion-budget', '300', a__css=css, b__tsx=tsx, c__ts=ts, d__html=html, e__astro=astro)
        self.assertEqual((code, report['errors']), (0, 0))
        flagged = sorted((Path(f['path']).name, f['line'], f['rule']) for f in report['findings'])
        expected = sorted([
            ('a.css', 4, 'motion-over-budget'),
            ('a.css', 5, 'motion-over-budget'),
            ('a.css', 5, 'motion-over-budget'),
            ('a.css', 9, 'motion-over-budget'),
            ('a.css', 12, 'motion-over-budget'),
            ('a.css', 13, 'motion-over-budget'),
            ('a.css', 14, 'motion-over-budget'),
            ('a.css', 15, 'motion-over-budget'),
            ('a.css', 16, 'motion-over-budget'),
            ('a.css', 17, 'motion-over-budget'),
            ('b.tsx', 2, 'motion-over-budget'),
            ('b.tsx', 2, 'motion-over-budget'),
            ('b.tsx', 2, 'motion-over-budget'),
            ('b.tsx', 2, 'motion-over-budget'),
            ('b.tsx', 4, 'motion-over-budget'),
            ('b.tsx', 5, 'motion-over-budget'),
            ('b.tsx', 8, 'spring-settle-over-budget'),
            ('b.tsx', 9, 'spring-settle-over-budget'),
            ('b.tsx', 10, 'spring-settle-over-budget'),
            ('b.tsx', 11, 'spring-settle-over-budget'),
            ('b.tsx', 13, 'spring-settle-over-budget'),
            ('b.tsx', 15, 'motion-over-budget'),
            ('b.tsx', 16, 'motion-over-budget'),
            ('b.tsx', 18, 'motion-units-suspect'),
            ('b.tsx', 22, 'motion-over-budget'),
            ('c.ts', 1, 'motion-over-budget'),
            ('c.ts', 2, 'motion-units-suspect'),
            ('e.astro', 1, 'motion-over-budget'),
            ('e.astro', 1, 'motion-over-budget'),
        ])
        self.assertEqual(flagged, expected)

        # Animation shorthand second time literal (fade 200ms ease 2s) is reported as a delay.
        anim_delay = [f for f in report['findings'] if Path(f['path']).name == 'a.css' and f['line'] == 13]
        self.assertEqual(len(anim_delay), 1)
        self.assertIn('delay', anim_delay[0]['value'].lower())

        # Suspect ms-unit findings include the guidance message.
        suspect = [f for f in report['findings'] if f['rule'] == 'motion-units-suspect']
        self.assertEqual(len(suspect), 2)
        for item in suspect:
            self.assertIn('value >= 20 s; Motion durations are seconds - check units', item['value'])

        # Invalid CLI budget values exit 2.
        for bad in ('0', '-1', 'abc'):
            code, _, _ = self.run_fresh('--motion-budget', bad, a__css='.a { color: red; }')
            self.assertEqual(code, 2, bad)

    def test_motion_baseline_drift_and_old_baseline_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'a.css').write_text(
                '@media (prefers-reduced-motion: reduce) { * { transition: none; } }\n'
                '.a { transition: opacity 0.2s cubic-bezier(.22, 1.0, 0.36, 1), transform 250ms ease-out; }\n'
                '.b { transition: opacity 0s, transform 0.2s steps(4, end) 1s; }\n'
                '.c { animation: spin 1s linear; }\n'
            )
            (root/'b.tsx').write_text(
                # Tailwind easing tokens use the `tw:` prefix so they are never conflated with CSS keywords.
                'export const C = () => <motion.div className="duration-200 ease-out" '
                'transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }} />;\n'
                'export const msTokens = { transition: { duration: 200, ease: "linear" } };\n'
                'export const prose = <p>Use the ease-in utility sparingly.</p>;\n'
            )

            # Old baseline without motion_durations / motion_easings loads cleanly and skips motion drift.
            old_base = root/'old_baseline.json'
            old_base.write_text(json.dumps({
                'schema_version': 1,
                'font_families': [],
                'border_radii': [],
            }))
            res = subprocess.run([sys.executable, str(SCRIPT), '--baseline', str(old_base), str(root)],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0)
            old_report = json.loads(res.stdout)
            self.assertEqual(old_report['rules'], {})
            self.assertNotIn('added_motion_durations', old_report['baseline_drift'])
            self.assertNotIn('added_motion_easings', old_report['baseline_drift'])

            # Save new baseline, verify normalized motion keys (200s ms-suspect excluded, tw: prefix separate).
            new_base = root/'baseline.json'
            res = subprocess.run([sys.executable, str(SCRIPT), '--save-baseline', str(new_base), str(root)],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0)
            saved = json.loads(new_base.read_text())
            self.assertEqual(saved['motion_durations'], ['1000ms', '200ms', '250ms'])
            self.assertEqual(saved['motion_easings'], [
                'cubic-bezier(0.22, 1, 0.36, 1)', 'ease-out', 'linear', 'steps(4, end)', 'tw:ease-out',
            ])

            # Equivalent normalized values produce zero drift.
            res = subprocess.run([sys.executable, str(SCRIPT), '--baseline', str(new_base), str(root)],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0)
            self.assertEqual(json.loads(res.stdout)['rules'], {})

            # Adding a new easing emits motion-token-drift warning under baseline_drift.
            (root/'c.tsx').write_text('<motion.div transition={{ duration: 0.2, ease: [0.4, 0, 0.2, 1] }} />\n')
            res = subprocess.run([sys.executable, str(SCRIPT), '--baseline', str(new_base), str(root)],
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0)
            drift_report = json.loads(res.stdout)
            self.assertEqual(drift_report['errors'], 0)
            self.assertEqual(drift_report['rules'], {'motion-token-drift': 1})
            self.assertEqual(drift_report['baseline_drift']['added_motion_easings'],
                             ['cubic-bezier(0.4, 0, 0.2, 1)'])


    def test_viewport_uses_real_attributes_and_directive_names(self):
        locked = (
            '<meta name = "viewport" content="user-scalable=no">',
            '<META NAME="VIEWPORT" CONTENT="USER-SCALABLE=NO">',
            "<meta CONTENT='width=device-width, MAXIMUM-SCALE = 1.0' NAME='VIEWPORT'>",
            '<meta content=user-scalable=0 name=viewport>',
            '<meta name=viewport content=user-scalable=no/>',
            '<meta name={"viewport"} content={"width=device-width, user-scalable=no"} />',
        )
        quiet = (
            '<meta data-name="viewport" content="user-scalable=no">',
            '<meta name="viewport" data-example="maximum-scale=1" content="width=device-width">',
            '<meta name="viewport" content="maximum-scale=1.5">',
            '<meta name="viewport" content="x-user-scalable=no">',
            '<meta name="viewport" content="initial-scale=1, foo=maximum-scale=1">',
            '<meta name="viewport" content="user-scalable=yes" title="maximum-scale=1">',
            "<meta data-example='name=viewport user-scalable=no' content='width=device-width'>",
        )
        for source in locked:
            with self.subTest(source=source):
                self.assertEqual(self.rules(a__html=source), {'zoom-disabled': 1})
        for source in quiet:
            with self.subTest(source=source):
                self.assertEqual(self.rules(a__html=source), {})

    def test_hygiene_reveal_no_fallback_triggers_and_exemptions(self):
        unscoped_css = (
            '@media (prefers-reduced-motion: no-preference) {\n'
            '  .reveal { opacity: 0; transform: translateY(16px); }\n'
            '}\n'
            '.scroll-reveal { opacity: 0; }\n'
            '.fade-in-up { opacity: 0 !important; }\n'
        )
        # Default run without --hygiene stays quiet.
        code, report, _ = self.run_fresh(a__css=unscoped_css)
        self.assertEqual((code, report['rules']), (0, {}))

        # With --hygiene and no .js/.has-js scoping or <noscript> opacity reset, all 3 trigger as warnings.
        code, report, _ = self.run_fresh(
            '--hygiene',
            a__css=unscoped_css,
            index__html='<html lang="en"><head><title>App</title></head><body><noscript><p>Enable JS</p></noscript></body></html>',
        )
        self.assertEqual((code, report['errors'], report['rules']), (0, 0, {'reveal-no-fallback': 3}))
        self.assertEqual([f['line'] for f in report['findings']], [2, 4, 5])

        # Embedded <style> in HTML without fallback also triggers.
        code, report, _ = self.run_fresh(
            '--hygiene',
            page__html='<html lang="en"><head><title>App</title><style>.reveal { opacity: 0; }</style></head><body></body></html>',
        )
        self.assertEqual((code, report['rules']), (0, {'reveal-no-fallback': 1}))

        # Scoped behind .js, .has-js, or [data-js], or paired with <noscript> opacity reset across files passes.
        scoped_css = (
            '@media (prefers-reduced-motion: reduce) { .reveal { opacity: 1; } }\n'
            '.js .reveal { opacity: 0; }\n'
            'html.has-js .scroll-reveal { opacity: 0; }\n'
            'html[data-js] .fade-in-up { opacity: 0; }\n'
            '@keyframes revealFade { from { opacity: 0; } to { opacity: 1; } }\n'
            '.reveal-button { opacity: 0; }\n'
            '.modal.is-hidden { opacity: 0; }\n'
            '.reveal:hover { opacity: 0; }\n'
            '.reveal.is-in { opacity: 1; }\n'
        )
        code, report, _ = self.run_fresh('--hygiene', a__css=scoped_css)
        self.assertEqual((code, report['rules']), (0, {}))

        # section.reveal, [data-reveal], [data-scroll-reveal], and [data-aos] without JS scoping trigger.
        code, report, _ = self.run_fresh(
            '--hygiene',
            s__css=(
                'section.reveal { opacity: 0; }\n'
                '[data-reveal] { opacity: 0; }\n'
                '[data-scroll-reveal="up"] { opacity: 0; }\n'
                '[data-aos="fade-up"] { opacity: 0; }\n'
            ),
        )
        self.assertEqual((code, report['rules']), (0, {'reveal-no-fallback': 4}))

        # html[data-js] [data-reveal] and :is()/:where() commas inside .js scoping pass (P4-4, P4-5).
        code, report, _ = self.run_fresh(
            '--hygiene',
            s__css=(
                'html[data-js] [data-reveal] { opacity: 0; }\n'
                '.js :is(.reveal, .scroll-reveal) { opacity: 0; }\n'
                'html.has-js :where([data-reveal], .fade-in-up) { opacity: 0; }\n'
            ),
        )
        self.assertEqual((code, report['rules']), (0, {}))

        # Cross-file <noscript> opacity reset protects unscoped .reveal rules.
        code, report, _ = self.run_fresh(
            '--hygiene',
            a__css='.reveal { opacity: 0; }\n',
            index__html='<html lang="en"><head><title>App</title><noscript><style>.reveal{opacity:1!important}</style></noscript></head><body></body></html>',
        )
        self.assertEqual((code, report['rules']), (0, {}))

        # P4-2: opacity: 1 outside <noscript> or inside <script> must NOT suppress reveal-no-fallback.
        code, report, _ = self.run_fresh(
            '--hygiene',
            a__css='.reveal { opacity: 0; }\n',
            index__html=(
                '<html lang="en"><head><title>App</title>'
                '<script>const x = "<noscript><style>.reveal{opacity:1}</style></noscript>";</script>'
                '</head><body>'
                '<noscript><p>Enable JS</p></noscript>'
                '<div style="opacity: 1">ok</div>'
                '<noscript><p>Fallback</p></noscript>'
                '</body></html>'
            ),
        )
        self.assertEqual((code, report['rules']), (0, {'reveal-no-fallback': 1}))

    def test_hygiene_lcp_lazy_triggers_and_below_fold_exemptions(self):
        bad_html = (
            '<html lang="en"><head><title>App</title></head><body>\n'
            '  <header><img src="/brand.jpg" alt="Brand" loading="lazy" width="120" height="40"></header>\n'
            '  <section class="py-12 hero"><img src="/hero.jpg" alt="Hero" loading="lazy" width="1200" height="600"></section>\n'
            '  <div id="hero"><img src="/banner.jpg" alt="Banner" loading="lazy" width="1200" height="500"></div>\n'
            '  <section data-hero><img src="/splash.jpg" alt="Splash" loading="lazy" width="1000" height="500"></section>\n'
            '  <main><img src="/lcp.jpg" alt="LCP" loading="lazy" fetchpriority="high" width="800" height="600"></main>\n'
            '  <img class="hero" src="/self-hero.jpg" alt="Self Hero" loading="lazy" width="1200" height="600">\n'
            '  <img id="hero" src="/self-id.jpg" alt="Self ID" loading="lazy" width="1200" height="600">\n'
            '  <img data-hero src="/self-data.jpg" alt="Self Data" loading="lazy" width="1200" height="600">\n'
            '</body></html>\n'
        )
        code, report, _ = self.run_fresh(a__html=bad_html)
        self.assertEqual((code, report['rules']), (0, {}))

        code, report, _ = self.run_fresh('--hygiene', a__html=bad_html)
        self.assertEqual((code, report['errors'], report['rules']), (0, 0, {'lcp-lazy': 8}))

        # JSX forms, TS generics/string literals, and explicit non-triggers (P4-3).
        tsx = (
            'const hint = "Use <header> for top nav";\n'
            'const [hdr, setHdr] = useState<Header | null>(null);\n'
            'const list: Array<Header> = [];\n'
            'const View = () => (\n'
            '  <>\n'
            '    <Header><img src="/nav-logo.jpg" alt="Nav" loading="lazy" width={120} height={40} /></Header>\n'
            '    <Header className="hero"><img src="/hdr-hero.jpg" alt="Hero" loading="lazy" width={1200} height={600} /></Header>\n'
            '    <section className="hero"><img src="/hero.jpg" alt="Hero" fetchPriority="high" width={1200} height={600} /></section>\n'
            '    <section className="hero"><img src="/hero2.jpg" alt="Hero 2" loading={"lazy"} width={1200} height={600} /></section>\n'
            '    <section className="features"><img src="/feat.jpg" alt="Feature" loading="lazy" width={400} height={300} /></section>\n'
            '    <div className="hero-thumbnail"><img src="/thumb.jpg" alt="Thumb" loading="lazy" width={200} height={150} /></div>\n'
            '    <div data-hero="false"><img src="/later.jpg" alt="Later" loading="lazy" width={400} height={300} /></div>\n'
            '    <img src="/dyn.jpg" alt="Dyn" loading={isLazy ? "lazy" : "eager"} fetchPriority="high" width={800} height={600} />\n'
            '  </>\n'
            ');\n'
        )
        code, report, _ = self.run_fresh('--hygiene', a__tsx=tsx)
        self.assertEqual((code, report['rules']), (0, {'lcp-lazy': 2}))

    def test_hygiene_photo_placeholder_box_triggers_and_exemptions(self):
        bad = (
            '<html lang="en"><head><title>App</title></head><body>\n'
            '  <div class="box">[Photo: Founder at workbench]</div>\n'
            '  <figure>[Image: System architecture diagram]</figure>\n'
            '  <p>[photo: studio interior]</p>\n'
            '  <div>[Photo: A]</div><div>[Photo: B]</div>\n'
            '  <p>[Photo: ] [Click here]</p>\n'
            '</body></html>\n'
        )
        code, report, _ = self.run_fresh(a__html=bad)
        self.assertEqual((code, report['rules']), (0, {}))

        code, report, _ = self.run_fresh('--hygiene', a__html=bad)
        self.assertEqual((code, report['errors'], report['rules']), (0, 0, {'photo-placeholder-box': 5}))

        tsx = (
            'type MediaPair = [image: string, caption: string];\n'
            'type A = readonly [photo: File];\n'
            'type B = null | [image: string];\n'
            'type C = [[photo: File], [image: string]];\n'
            'const tupleFn = (arg: [photo: File]) => arg;\n'
            'export const View = () => (\n'
            '  <main>\n'
            '    {/* [Photo: ignored in JSX comment] */}\n'
            '    <p>Click [View Image] to expand.</p>\n'
            '    <p>Hero: [photo: founder at workbench]</p>\n'
            '    <p>Hero: [photo: hero]</p>\n'
            '    <img src="/real.jpg" alt="Photo: mountain ridge" width={800} height={600} />\n'
            '    <div className="slot">[Image: Product preview]</div>\n'
            '  </main>\n'
            ');\n'
        )
        code, report, _ = self.run_fresh('--hygiene', a__tsx=tsx)
        self.assertEqual((code, report['rules']), (0, {'photo-placeholder-box': 3}))



if __name__ == '__main__':
    unittest.main()
