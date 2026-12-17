"""CLI tests for the offline OpenAPI lint and diff helpers in orbyn-backend-design."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/orbyn-backend-design/scripts'
LINT = SCRIPTS / 'openapi_lint.py'
DIFF = SCRIPTS / 'spec_diff.py'


def base_spec():
    return {
        'openapi': '3.1.0',
        'info': {'title': 'Orders', 'version': '1.0.0'},
        'components': {
            'securitySchemes': {'bearerAuth': {'type': 'http', 'scheme': 'bearer'}},
            'schemas': {
                'OrderRequest': {
                    'type': 'object',
                    'required': ['status'],
                    'properties': {'status': {'type': 'string', 'enum': ['draft', 'paid']}},
                },
                'Order': {
                    'type': 'object',
                    'properties': {'id': {'type': 'string'}, 'state': {'type': 'string', 'enum': ['open']}},
                },
            },
        },
        'security': [{'bearerAuth': []}],
        'paths': {
            '/orders': {
                'post': {
                    'operationId': 'createOrder',
                    'parameters': [{'name': 'Idempotency-Key', 'in': 'header', 'schema': {'type': 'string'}}],
                    'requestBody': {'required': True, 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/OrderRequest'}}}},
                    'responses': {
                        '201': {'description': 'Created', 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Order'}}}},
                        '400': {'description': 'Bad Request'},
                        '500': {'description': 'Server Error'},
                    },
                },
            },
            '/orders/{id}': {
                'get': {
                    'operationId': 'getOrder',
                    'parameters': [{'name': 'id', 'in': 'path', 'required': True, 'schema': {'type': 'string'}}],
                    'responses': {
                        '200': {'description': 'OK', 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Order'}}}},
                        '404': {'description': 'Not Found'},
                        'default': {'description': 'Error'},
                    },
                },
            },
        },
    }


class ApiContractAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def write_json(self, name, doc):
        path = self.dir / name
        path.write_text(json.dumps(doc), encoding='utf-8')
        return path

    def run_cli(self, script, *args):
        return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)

    def test_lint_clean_spec_passes(self):
        spec = self.write_json('clean.json', base_spec())
        res = self.run_cli(LINT, str(spec), '--format', 'json')
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data['verdict'], 'PASS')
        self.assertEqual(data['findings'], [])

    def test_lint_catches_missing_errors_anonymous_and_broken_ref(self):
        doc = base_spec()
        doc['paths']['/orders/{id}']['get']['security'] = []
        doc['paths']['/orders/{id}']['get']['responses'] = {
            '200': {'description': 'OK', 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Missing'}}}},
        }
        spec = self.write_json('bad.json', doc)
        res = self.run_cli(LINT, str(spec), '--format', 'json')
        self.assertEqual(res.returncode, 3)
        rules = {f['rule'] for f in json.loads(res.stdout)['findings']}
        self.assertTrue({'OAL002', 'OAL005', 'OAL006', 'OAL013'}.issubset(rules), rules)

    def test_lint_refuses_yaml(self):
        yml = self.dir / 'spec.yaml'
        yml.write_text('openapi: 3.1.0\npaths: {}\n', encoding='utf-8')
        res = self.run_cli(LINT, str(yml))
        self.assertEqual(res.returncode, 2)
        self.assertIn('YAML', res.stderr)

    def test_diff_additive_change_passes(self):
        old_doc = base_spec()
        new_doc = copy.deepcopy(old_doc)
        new_doc['components']['schemas']['Order']['properties']['note'] = {'type': 'string'}
        new_doc['paths']['/health'] = {'get': {'operationId': 'health', 'responses': {'200': {'description': 'OK'}}}}
        res = self.run_cli(DIFF, str(self.write_json('old.json', old_doc)), str(self.write_json('new.json', new_doc)), '--format', 'json')
        self.assertEqual(res.returncode, 0, res.stderr)
        findings = json.loads(res.stdout)['findings']
        self.assertEqual([(f['rule'], f['category']) for f in findings], [('path-added', 'info')])

    def test_diff_flags_breaking_changes(self):
        old_doc = base_spec()
        new_doc = copy.deepcopy(old_doc)
        del new_doc['paths']['/orders/{id}']
        req = new_doc['components']['schemas']['OrderRequest']
        req['properties']['status']['enum'] = ['draft']
        req['properties']['currency'] = {'type': 'string'}
        req['required'].append('currency')
        res = self.run_cli(DIFF, str(self.write_json('old.json', old_doc)), str(self.write_json('new.json', new_doc)), '--format', 'json')
        self.assertEqual(res.returncode, 1)
        breaking = {f['rule'] for f in json.loads(res.stdout)['findings'] if f['category'] == 'breaking'}
        self.assertTrue({'removed-path', 'required-field-added', 'enum-narrowed'}.issubset(breaking), breaking)

    def test_diff_notes_oneof_anyof_and_dangerous_gate(self):
        old_doc = base_spec()
        new_doc = copy.deepcopy(old_doc)
        new_doc['components']['schemas']['Order']['properties']['state']['enum'].append('closed')
        new_doc['components']['schemas']['Order']['properties']['extra'] = {'oneOf': [{'type': 'string'}, {'type': 'integer'}]}
        old_doc['components']['schemas']['Order']['properties']['extra'] = {'type': 'string'}
        old_path, new_path = self.write_json('old.json', old_doc), self.write_json('new.json', new_doc)
        default_res = self.run_cli(DIFF, str(old_path), str(new_path), '--format', 'json')
        self.assertEqual(default_res.returncode, 0, default_res.stderr)
        rules = {(f['rule'], f['category']) for f in json.loads(default_res.stdout)['findings']}
        self.assertIn(('composition-not-compared', 'info'), rules)
        self.assertIn(('enum-value-added', 'dangerous'), rules)
        strict_res = self.run_cli(DIFF, str(old_path), str(new_path), '--fail-on', 'dangerous')
        self.assertEqual(strict_res.returncode, 1)

    def test_diff_required_field_added_only_breaks_requests(self):
        old_doc = base_spec()
        resp_new = copy.deepcopy(old_doc)
        resp_new['components']['schemas']['Order']['properties']['createdAt'] = {'type': 'string'}
        resp_new['components']['schemas']['Order']['required'] = ['createdAt']
        resp_res = self.run_cli(DIFF, str(self.write_json('old.json', old_doc)), str(self.write_json('resp_new.json', resp_new)), '--format', 'json')
        self.assertEqual(resp_res.returncode, 0, resp_res.stderr)
        self.assertEqual(json.loads(resp_res.stdout)['findings'], [])
        req_new = copy.deepcopy(old_doc)
        req_new['components']['schemas']['OrderRequest']['properties']['region'] = {'type': 'string'}
        req_new['components']['schemas']['OrderRequest']['required'].append('region')
        req_res = self.run_cli(DIFF, str(self.write_json('old2.json', old_doc)), str(self.write_json('req_new.json', req_new)), '--format', 'json')
        self.assertEqual(req_res.returncode, 1)
        rules = {(f['rule'], f['category']) for f in json.loads(req_res.stdout)['findings']}
        self.assertIn(('required-field-added', 'breaking'), rules)


if __name__ == '__main__':
    unittest.main()
