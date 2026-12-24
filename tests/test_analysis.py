import json
import tempfile
import time
import unittest
from pathlib import Path

from harness.core import Store
from harness.query import Queries
from harness.ai import AI
from harness.conversation import analysis_intent

PLAN = json.dumps(dict(summary='商品A占比最高；商品B环比下滑。', composition=[dict(name='A', value=12, share=0.6)],
                       declines=[dict(name='B', current=4, previous=8, change_pct=-50)],
                       findings=[], caveats=['本月为进行中月份，仅作部分期对比。']), ensure_ascii=False)


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / 'backup').mkdir()
        (root / 'backup' / 'rows.csv').write_text('product,period,amount\nA,cur,12\nB,cur,4\nA,prev,10\nB,prev,8\n', encoding='utf-8')
        (root / 'config.json').write_text(json.dumps({'sources': [dict(id='backup', role='backup', root=str(root / 'backup'))]}), encoding='utf-8')
        self.store = Store(root)
        self.store.scan()
        self.queries = Queries(self.store)
        self.ai = AI(self.store, self.queries)
        self.queries.ai = self.ai
        self.asset = self.store.assets(source='backup')['items'][0]['id']

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self):
        run = self.queries.submit(dict(source='local', region='local', project='backup', asset_id=self.asset,
                                       sql='SELECT product, period, SUM(amount) AS amount FROM input GROUP BY product, period',
                                       execution_confirmed=True))
        for _ in range(100):
            run = self.queries.get(run['id'])
            if run['state'] in ('completed', 'failed'):
                break
            time.sleep(0.1)
        self.assertEqual(run['state'], 'completed', run.get('error'))
        return run

    def test_intent_detection(self):
        self.assertTrue(analysis_intent('本月收入各个商品构成，哪些有明显下滑？'))
        self.assertFalse(analysis_intent('过去 7 天的每日活跃用户数是多少？'))

    def test_analyze_persists_bounded_interpretation(self):
        run = self._run()
        captured = []
        self.ai.chat = lambda messages, config=None: (captured.append(messages), PLAN)[1]
        obj = self.ai.analyze(run['id'], '本月收入各个商品构成，哪些有明显下滑？')
        self.assertEqual(obj['request_rows'], 4)
        self.assertEqual(obj['declines'][0]['name'], 'B')
        payload = json.loads(captured[0][1]['content'])
        self.assertEqual(payload['columns'], ['product', 'period', 'amount'])
        self.assertEqual(len(payload['rows']), 4)
        self.assertEqual(self.queries.get(run['id'])['analysis']['summary'], obj['summary'])

    def test_analyze_rejects_uncompleted(self):
        run = self._run()
        run['state'] = 'running'
        self.queries.save(run)
        with self.assertRaises(Exception):
            self.ai.analyze(run['id'])


if __name__ == '__main__':
    unittest.main()