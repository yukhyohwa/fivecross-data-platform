import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from harness.core import Store
from harness.query import Queries
from harness.ai import AI
from harness.dashboards import Dashboards, _next_daily


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / 'backup').mkdir()
        (root / 'backup' / 'rows.csv').write_text('day,amount\n2026-12-01,12\n2026-12-02,14\n', encoding='utf-8')
        (root / 'config.json').write_text(json.dumps({'sources': [dict(id='backup', role='backup', root=str(root / 'backup'))]}), encoding='utf-8')
        self.store = Store(root)
        self.store.scan()
        self.queries = Queries(self.store)
        self.ai = AI(self.store, self.queries)
        self.queries.ai = self.ai
        self.dash = Dashboards(self.store, self.queries, self.ai)
        self.asset = self.store.assets(source='backup')['items'][0]['id']

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self):
        run = self.queries.submit(dict(source='local', region='local', project='backup', asset_id=self.asset,
                                       sql='SELECT day, SUM(amount) AS income FROM input GROUP BY day ORDER BY day',
                                       execution_confirmed=True))
        for _ in range(100):
            run = self.queries.get(run['id'])
            if run['state'] in ('completed', 'failed'):
                break
            import time
            time.sleep(0.1)
        self.assertEqual(run['state'], 'completed', run.get('error'))
        return run

    def test_create_defaults_line_and_manual(self):
        run = self._run()
        w = self.dash.create(dict(run_id=run['id']))
        self.assertEqual(w['viz']['type'], 'line')
        self.assertEqual(w['viz']['x'], 'day')
        self.assertEqual(w['refresh']['mode'], 'manual')
        self.assertEqual(w['refresh']['strategy'], 'sql')
        self.assertIsNone(w['next_run_at'])
        self.assertEqual(self.dash.result(w['id'])['total'], 2)
        analysis={'summary':'已有解读'}
        self.queries.save(dict(run,analysis=analysis))
        self.assertEqual(self.dash.result(w['id'])['analysis'],analysis)

    def test_daily_schedule_and_refresh_sql(self):
        run = self._run()
        w = self.dash.create(dict(run_id=run['id'], refresh=dict(mode='daily', time='09:00', strategy='sql')))
        self.assertIsNotNone(w['next_run_at'])
        due = datetime.fromisoformat(w['next_run_at'])
        self.assertGreater(due, datetime.now().astimezone())
        self.assertEqual((due.hour, due.minute), (9, 0))
        out = self.dash.refresh(w['id'])
        self.assertNotEqual(out['run_id'], run['id'])
        for _ in range(100):
            r = self.queries.get(out['run_id'])
            if r['state'] in ('completed', 'failed'):
                break
            import time
            time.sleep(0.1)
        self.assertEqual(r['state'], 'completed', r.get('error'))
        self.assertEqual(self.dash.result(w['id'])['total'], 2)
        self.assertIsNone(self.dash.result(w['id'])['analysis'])

    def test_update_viz_and_reject_bad_columns(self):
        run = self._run()
        w = self.dash.create(dict(run_id=run['id']))
        w = self.dash.update(w['id'], dict(viz=dict(type='bar', x='day', y=['income'])))
        self.assertEqual(w['viz']['type'], 'bar')
        with self.assertRaises(Exception):
            self.dash.update(w['id'], dict(viz=dict(type='line', x='nope', y=['income'])))
        with self.assertRaises(Exception):
            self.dash.update(w['id'], dict(refresh=dict(mode='daily', time='25:00')))

    def test_delete(self):
        run = self._run()
        w = self.dash.create(dict(run_id=run['id']))
        self.dash.delete(w['id'])
        self.assertEqual(self.dash.list()['items'], [])

    def test_next_daily_rolls_to_tomorrow_when_passed(self):
        base = datetime.now().astimezone().replace(hour=23, minute=59, second=0, microsecond=0)
        nxt = datetime.fromisoformat(_next_daily('09:00', base))
        self.assertEqual(nxt.date(), (base + timedelta(days=1)).date())


if __name__ == '__main__':
    unittest.main()
