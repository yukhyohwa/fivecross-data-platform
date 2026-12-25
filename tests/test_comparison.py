import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import hashlib

from harness.ai import AI
from harness.core import Error, Store
from harness.query import Queries, validate_sql
from harness.retrieval import Retrieval
from harness.routing import validate_tables


class ComparisonTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root/'config.json').write_text(json.dumps({'sources': [], 'provider_routes': [
            dict(game='slam_dunk',version='cn',source='odps',region='china',project='g13001230',product_schema='g13002010'),
            dict(game='crayon_shinchan',version='tw',source='thinkingdata',region='global',project='18',event_project='18'),
            dict(game='crayon_shinchan',version='kr',source='thinkingdata',region='global',project='24',event_project='24'),
        ]}),encoding='utf-8')
        self.store = Store(root)
        registry = self.store.local('.harness/knowledge/project-registry.json')
        registry.parent.mkdir(parents=True)
        registry.write_text('{"projects":[{"id":"slam_dunk"},{"id":"crayon_shinchan"}]}',encoding='utf-8')

    def test_pair_each_game_with_its_explicit_version_and_engine(self):
        retrieval = Retrieval(self.store)
        route = retrieval.infer({'question':'比较小新韩国和小新台湾、灌篮中国的日活'})
        self.assertEqual([(t['game'], t['version'], t['source'], t['project']) for t in route['targets']], [
            ('crayon_shinchan','kr','thinkingdata','24'), ('crayon_shinchan','tw','thinkingdata','18'),
            ('slam_dunk','cn','odps','g13001230'),
        ])
        route = retrieval.infer({'question':'小新韩国和台湾过去 7 天收入'})
        self.assertEqual({t['project'] for t in route['targets']}, {'18','24'})
        route = retrieval.infer({'question':'小新台湾 CBT、OBT 的日活'})
        self.assertEqual({(t['project'], t['edition']) for t in route['targets']}, {('18','cbt'),('18','obt')})
        route = retrieval.infer({'question':'小新韩国日活'})
        self.assertEqual(route['project'],'24')
        with self.assertRaises(Error):
            validate_tables('SELECT day FROM g99999999.daily_user_snapshot',
                            {'source':'odps','auto':True,'category':'kpi'}, {'product_schema':'g13002010'})

    def test_month_and_shared_project_hint_do_not_override_target_projects(self):
        retrieval = Retrieval(self.store)
        question = '生成数数海外所有项目 12月收入；项目id 你为什么找不到 只知道12 请继续'
        self.assertEqual(retrieval.detect(question)['project'], [])
        route = retrieval.infer({'question':question})
        self.assertEqual({(t['version'],t['project']) for t in route['targets']}, {('tw','18'),('kr','24')})
        route = retrieval.infer({'question':'比较小新繁体和韩国旧报表，之前只查了项目 18'})
        self.assertEqual({(t['version'],t['project']) for t in route['targets']}, {('tw','18'),('kr','24')})
        self.assertEqual(retrieval.infer({'question':'数数海外项目 18 的收入'})['project'], '18')

    def test_trino_any_value_is_allowed_for_read_only_queries(self):
        validate_sql('SELECT ANY_VALUE("#account_id") FROM ta.v_event_12', 'thinkingdata')
        with self.assertRaisesRegex(Error, 'ANY_VALUE'):
            validate_sql('SELECT ANY_VALUE(account_id) FROM daily_users', 'odps')
        validate_sql('SELECT IS_FINITE(amount) FROM ta.v_event_10', 'thinkingdata')

    def test_comparison_aligns_equivalent_names_without_merging_currencies_or_grains(self):
        queries = Queries(self.store)
        children = []
        for index, raw in enumerate((
            b'avg_daily_dau,usd_revenue\n100,200\n',
            b'avg_dau,revenue_cny\n300,400\n',
            b'dau,revenue_usd\n500,600\n',
        )):
            rid = str(index)
            path = self.store.local('workspace/'+rid)
            path.mkdir(parents=True)
            (path/'result.csv').write_bytes(raw)
            self.store.save('run', dict(id=rid, path='workspace/'+rid, state='completed',
                                        sha256=hashlib.sha256(raw).hexdigest()))
            children.append(dict(query_run_id=rid,status='completed',route={'project':rid}))
        target = self.store.local('workspace/combined')
        target.mkdir()
        report = queries.combine_comparison({'path':'workspace/combined'},children)
        self.assertTrue(report['comparison_schema_mismatch'])
        self.assertEqual(report['columns'][5:], ['avg_dau','revenue_usd','revenue_cny','dau'])
        self.assertIn(',300,,400,', (target/'result.csv').read_text(encoding='utf-8-sig'))

    def test_reviews_check_grain_coverage_and_currency_before_any_optional_model_call(self):
        queries = Queries(self.store)
        ai = AI(self.store,queries)
        children=[]
        for rid,version,raw in (
            ('daily','tw',b'stat_date,revenue_usd,dau\n2026-12-01,20,400\n2026-12-02,18,425\n'),
            ('monthly','kr',b'avg_dau,revenue_cny_total,days_with_data\n400,100,2\n'),
        ):
            path = self.store.local('workspace/'+rid)
            path.mkdir(parents=True)
            (path/'result.csv').write_bytes(raw)
            self.store.save('run',dict(id=rid,path='workspace/'+rid,state='completed',
                                       sha256=hashlib.sha256(raw).hexdigest(),sql='SELECT 42',
                                       ai={'revisions':[{'model':'original-primary'}]}))
            children.append(dict(query_run_id=rid,status='completed',
                                 route=dict(game='crayon_shinchan',version=version,project='fixture')))
        self.store.local('workspace/report').mkdir()
        self.store.save('run',dict(id='report',path='workspace/report',state='completed',comparison_results=children,
                                   created_at='2026-12-25T10:00:00Z',question='12月收入 日均DAU'))
        with (
            patch.object(ai,'config',return_value={'model':'primary','review_model':'reviewer'}),
            patch.object(ai,'chat',return_value='{"summary":"需要核对粒度和覆盖范围。","findings":["部分项目只有两天。"]}') as chat,
        ):
            rules=ai.review_comparison('report')
            chat.assert_not_called()
            self.assertEqual(rules['checks']['window'], ['2026-12-01','2026-12-24'])
            self.assertEqual({check['code'] for check in rules['checks']['issues']}, {'grain','coverage','columns','currency'})
            reviewed=ai.review_comparison('report',use_model=True)
            self.assertEqual(reviewed['review']['model'],'reviewer')
            self.assertEqual(chat.call_args.args[1]['model'],'reviewer')
            self.assertNotIn('425',chat.call_args.args[0][1]['content'])
            chat.side_effect=Error('AI 模型余额不足',402)
            unavailable=ai.review_comparison('report',use_model=True)
            self.assertEqual(unavailable['review']['state'],'unavailable')
            self.assertEqual(unavailable['checks'],rules['checks'])
        with (
            patch.object(ai,'config',return_value={'model':'current','review_model':'original-primary'}),
            patch.object(ai,'chat') as chat,
        ):
            with self.assertRaisesRegex(Error,'相同'):
                ai.review_comparison('report',use_model=True)
            chat.assert_not_called()

    def test_continue_resolves_targets_from_a_previous_zero_result_run(self):
        self.store.save('run', dict(
            id='previous', state='completed', status='completed',
            question='数数海外所有项目 12月收入',
            comparison_summary={'total':2,'completed':0},
            route={'targets':[
                dict(game='crayon_shinchan',version=version,source='thinkingdata',project='12',inferred=False)
                for version in ('tw','kr')
            ]},
        ))
        queries = Queries(self.store)
        ai = AI(self.store, queries)
        with patch('harness.ai.threading.Thread'):
            started = ai.auto_query({'question':'继续','current_run_id':'previous'})
        self.assertNotEqual(started['run_id'], 'previous')
        self.assertEqual({target['project'] for target in started['route']['targets']}, {'18','24'})

    def test_normal_ask_publishes_results_with_partial_failure(self):
        queries = Queries(self.store)
        ai = AI(self.store, queries)
        with patch('harness.ai.threading.Thread'):
            start = ai.auto_query({'question':'小新韩国和灌篮中国昨天日活'})
        run = queries.get(start['run_id'])
        execution = 'test-result'
        path = self.store.local('workspace/'+execution)
        path.mkdir(parents=True)
        csv = b'day,dau\n2026-12-23,42\n'
        (path/'result.csv').write_bytes(csv)
        self.store.save('run', dict(id=execution, path='workspace/'+execution, state='completed',
                                    sha256=hashlib.sha256(csv).hexdigest(), row_count=1))
        self.store.save('run', dict(id='success', state='completed', query_run_id=execution))
        self.store.save('run', dict(id='failure', state='failed', error='测试连接失败'))
        with patch.object(ai,'auto_query',side_effect=[{'run_id':'success'},{'run_id':'failure'}]) as ask:
            ai._auto_worker(run,{})
        self.assertEqual([call.args[0]['project'] for call in ask.call_args_list], ['24','g13001230'])
        finished = queries.get(start['run_id'])
        self.assertEqual(finished['comparison_summary'], {'total':2,'completed':1})
        self.assertEqual(finished['result']['rows'][0][-2:], ['2026-12-23','42'])
        self.assertEqual(finished['result']['rows'][1][4], '测试连接失败')

    def test_all_failed_targets_keep_diagnostics_without_creating_a_report(self):
        queries = Queries(self.store)
        ai = AI(self.store, queries)
        with patch('harness.ai.threading.Thread'):
            start = ai.auto_query({'question':'小新韩国和灌篮中国昨天日活'})
        run = queries.get(start['run_id'])
        self.store.save('run', dict(id='failure', state='failed', error='测试连接失败'))
        with patch.object(ai, 'auto_query', return_value={'run_id':'failure'}):
            ai._auto_worker(run,{})
        finished = queries.get(start['run_id'])
        self.assertEqual(finished['state'], 'failed')
        self.assertEqual(finished['comparison_summary'], {'total':2,'completed':0})
        self.assertEqual([r['route']['project'] for r in finished['comparison_results']], ['24','g13001230'])
        self.assertNotIn('result', finished)
        self.assertFalse(self.store.local(f"{finished['path']}/result.csv").exists())
