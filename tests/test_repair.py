import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness.ai import AI
from harness.connectors import remote_sql_reason
from harness.core import Store
from harness.query import Queries


class RemoteSqlReasonTests(unittest.TestCase):
    def envelope(self, code, message):
        return {'ok': False, 'meta': {'error': {'code': code, 'message': message}}}

    def test_exposes_column_resolution_error(self):
        out = remote_sql_reason(self.envelope('QUERY_FAILED', "line 137:45: Column 'w.end_date' cannot be resolved"))
        self.assertIn("Column 'w.end_date' cannot be resolved", out)

    def test_hides_non_sql_or_secret_like_text(self):
        self.assertEqual(remote_sql_reason(self.envelope('INTERNAL', 'line 1:1: Column x cannot be resolved')), '')
        self.assertEqual(remote_sql_reason(self.envelope('QUERY_FAILED', 'connect to https://internal.host failed token abc')), '')
        self.assertEqual(remote_sql_reason(self.envelope('QUERY_FAILED', 'Query exceeded memory limit')), '')

    def test_caps_length(self):
        out = remote_sql_reason(self.envelope('QUERY_FAILED', 'line 1:1: Column ' + 'x' * 500 + ' cannot be resolved'))
        self.assertLessEqual(len(out), 240)


class RepairableTests(unittest.TestCase):
    def test_only_sql_semantic_failures_are_repairable(self):
        self.assertTrue(AI._repairable({'error': "ThinkingData CLI request failed (ASYNC_RUN_TERMINAL_FAILURE): line 3:5: Column 'a' cannot be resolved"}))
        self.assertFalse(AI._repairable({'error': 'ThinkingData CLI request failed (ASYNC_RUN_TERMINAL_FAILURE); inspect the Harness run receipt'}))
        self.assertFalse(AI._repairable({'error': 'ThinkingData CLI request failed (UNKNOWN): connect to https://internal.host token abc'}))
        self.assertFalse(AI._repairable({'error': 'Result exceeds size limit'}))


if __name__ == '__main__':
    unittest.main()