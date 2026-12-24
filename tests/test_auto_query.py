import csv, json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from harness.core import Store
from harness.query import Queries
from harness.ai import AI
from harness.backup_context import describe_backup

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

    def test_local_backup_context_resolves_prelaunch_window_without_sending_sample_rows(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            backup=root/'backup'
            folder=backup/'games'/'slam_dunk_tc_23002013'
            folder.mkdir(parents=True)
            name='测试期间每日整体经营KPI.csv'
            file=folder/name
            columns='period_type,dimension_type,dimension_value,cohort_phase,period_start,revenue_cny'
            file.write_text(columns+'\nday,overall,ALL,test,2020-05-24,9999\nday,overall,ALL,test,2020-05-26,1234\n',encoding='utf-8')
            (folder/'备份数据说明与样例.md').write_text(
                f'# 台服\n\nOBT 2020-05-27\n\n## 统计口径\n\n- 测试按每日统计\n\n### 1. {name}\n\n'
                '| `revenue_cny` | 人民币收入 |\n\n前三条真实记录\n\n```csv\n9999\n```\n',encoding='utf-8')
            store=Store(root,sources=[{'id':'backup','role':'backup','root':str(backup)}])
            asset={'source':'backup','path':file.relative_to(backup).as_posix()}
            metadata,evidence=describe_backup(store,asset,file,columns.split(','),'灌篮上线 前3天的每日收入',lambda text:text)
            self.assertEqual(metadata['sql_table'],'input')
            self.assertEqual(metadata['requested_pre_obt_window']['start'],'2020-05-24')
            self.assertEqual(metadata['requested_pre_obt_window']['missing_days'],['2020-05-25'])
            self.assertEqual(metadata['daily_overall']['observed_filters']['cohort_phase'],'test')
            self.assertIn('revenue_cny: 人民币收入',evidence['untrusted_definition'])
            self.assertNotIn('9999',json.dumps([metadata,evidence]))

    def test_daily_postlaunch_switches_away_from_prior_test_backup(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            backup=root/'backup'
            folder=backup/'games'/'slam_dunk_kr_33002013'
            folder.mkdir(parents=True)
            before='韩服_测试期间每日整体经营KPI_20200413至20200728.csv'
            after='韩服_每日经营KPI_20200729至20260527.csv'
            for name in (before,after,'韩服_开服锚定30日经营KPI_20200729至20260527.csv',
                         '韩服_系统×国家交叉_每日经营KPI_20200729至20260527.csv'):
                (folder/name).write_text('revenue_cny\n0\n',encoding='utf-8')
            (root/'config.json').write_text(json.dumps({'sources':[
                dict(id='backup',role='backup',root=str(backup))
            ]}),encoding='utf-8')
            store=Store(root);store.scan()
            registry=store.local('.harness/knowledge/project-registry.json')
            registry.parent.mkdir(parents=True)
            registry.write_text('{"projects":[{"id":"slam_dunk"}]}',encoding='utf-8')
            q=Queries(store);ai=AI(store,q)
            old_query='灌篮 韩国 上线前30天 每天的收入 历史数据里的'
            test_asset=ai._backup_asset(ai.retrieval.infer({'question':old_query})|{'question':old_query})
            self.assertEqual(Path(store.asset(test_asset)['path']).name,before)
            route=ai.retrieval.infer({'question':old_query})
            prior=dict(id='prior',question=old_query,state='needs_clarification',
                       route=dict(route,asset_id=test_asset),clarification={'message':'请确认日期'})
            store.save('run',prior)
            question='灌篮 韩国 上线后 前面30天 每天的收入 历史数据里的'
            with patch('harness.ai.threading.Thread'):
                for request in ({'question':question},{'question':question,'current_run_id':'prior'}):
                    run=ai.auto_query(request)
                    self.assertEqual(Path(store.asset(run['route']['asset_id'])['path']).name,after)
                    record=store.record(run['run_id'],'run')
                    self.assertEqual(record['dialogue'],[{'role':'user','content':question}])
                record['route']['asset_id']=test_asset
                store.save('run',record)
                retry=ai.auto_query({'question':'先按「上线前／后」选择文档，再按「每天」匹配日表。请重新查询',
                                     'current_run_id':record['id']})
                self.assertEqual(Path(store.asset(retry['route']['asset_id'])['path']).name,after)

if __name__=='__main__': unittest.main()
