import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness.core import Store
from harness.query import Queries
from harness.ai import AI, protect


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


class ModelOptionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / 'config.json').write_text(json.dumps({'sources': []}), encoding='utf-8')
        self.store = Store(root)
        self.queries = Queries(self.store)
        self.ai = AI(self.store, self.queries)
        self.blob = protect('sk-test-key')
        self.cfg = dict(base_url='https://gateway.example/v1', model='m1', key_protected=self.blob)
        self.ai.config = lambda: dict(self.cfg)

    def tearDown(self):
        self.tmp.cleanup()

    def test_lists_sorted_unique_models(self):
        payload = {'data': [{'id': 'b'}, {'id': 'a'}, {'id': 'b'}, {'nope': 1}]}
        with patch('harness.ai.requests.get', return_value=FakeResponse(200, payload)) as get:
            out = self.ai.model_options('https://gateway.example/v1')
        self.assertEqual(out['items'], ['a', 'b'])
        self.assertTrue(get.call_args.args[0].endswith('/models'))

    def test_http_error_is_reported_not_raised(self):
        with patch('harness.ai.requests.get', return_value=FakeResponse(401, {})):
            out = self.ai.model_options()
        self.assertEqual(out['items'], [])
        self.assertIn('401', out['error'])

    def test_missing_key_reports_error(self):
        self.cfg['key_protected'] = ''
        out = self.ai.model_options()
        self.assertEqual(out['items'], [])
        self.assertIn('密钥', out['error'])

    def test_rejects_non_https(self):
        with self.assertRaises(Exception):
            self.ai.model_options('http://gateway.example/v1')

    def test_unsaved_host_does_not_receive_the_configured_key(self):
        with patch('harness.ai.requests.get') as get:
            out = self.ai.model_options('https://other.example/v1')
        self.assertEqual(out['items'], [])
        get.assert_not_called()


if __name__ == '__main__':
    unittest.main()
