import csv, json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from harness.core import Store
from harness.query import Queries
from harness.ai import AI

class AutoQueryTests(unittest.TestCase):
    def test_local_stub_runs_and_persists_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); (root/'backup').mkdir(); (root/'backup'/'rows.csv').write_text('amount,date\n12,2026-12-01\n',encoding='utf-8')
            (root/'config.json').write_text(json.dumps({'sources':[{'id':'backup','role':'backup','root':str(root/'backup')}]}),encoding='utf-8')
            (root/'.harness'/'knowledge').mkdir(parents=True)
            (root/'.harness'/'knowledge'/'project-registry.json').write_text(json.dumps({'projects':[{'id':'crayon_shinchan'}]}),encoding='utf-8')
            s=Store(root); s.scan(); q=Queries(s); a=AI(s,q); q.ai=a
            asset=s.assets(source='backup')['items'][0]
            request={'question':'韩国 蜡笔小新 12月的收入','game':'crayon_shinchan','version':'kr','category':'payment','source':'local','region':'local','project':'backup','asset_id':asset['id']}
            plan=json.dumps({'sql':'SELECT COUNT(*) AS rows, SUM(amount) AS revenue FROM input','clarification':'','assumptions':'','date_window':'','currency':'','grain_identity':'','exclusions':'','caveats':''})
            with patch.object(a,'chat',return_value=plan):
                started=a.auto_query(request)
                for _ in range(100):
                    run=s.record(started['run_id'],'run')
                    if run.get('status') in ('completed','failed'): break
                    time.sleep(.1)
            self.assertEqual(run.get('status'),'completed',run)
            self.assertEqual(run['verification']['technical']['row_count'],1)
            self.assertTrue(run.get('sql').startswith('SELECT COUNT'))
            self.assertTrue((root/run['path']/'run.json').is_file())
            follow=a.auto_query({'question':'数据呢','current_run_id':started['run_id']})
            self.assertTrue(follow['follow_up'])

    def test_sample_route_is_deterministic(self):
        s=Store(); a=AI(s,None)
        route=a.retrieval.infer({'question':'韩国 蜡笔小新 12月的收入'})
        self.assertEqual((route['game'],route['version'],route['category'],route['source'],route['adapter']),('crayon_shinchan','kr','payment','thinkingdata','cli'))

if __name__=='__main__': unittest.main()
