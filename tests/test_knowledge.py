import json, tempfile, unittest
from pathlib import Path
from harness.core import Error, Store
import harness.knowledge as k

class KnowledgeTests(unittest.TestCase):
    def test_metric_cards_browse_and_feed_only_the_matching_route(self):
        from harness.context_pack import assemble
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as td, patch.object(k, 'BASE', Path(td)):
            root = Path(td)
            sql_root = root/'fivecross-sql-lib'
            (sql_root/'metrics').mkdir(parents=True)
            (sql_root/'metrics/README.md').write_text('# 指标库', encoding='utf-8')
            (root/'config.json').write_text(json.dumps({
                'sources': [{'id':'sql', 'role':'sql-library', 'root':str(sql_root), 'label':'SQL'}],
                'knowledge_scope': {'games':['sample']},
                'knowledge_collections': [{'id':'__metric_library__', 'label':'指标库', 'source':'sql',
                                           'documents':['metrics/README.md']}],
            }), encoding='utf-8')
            card = sql_root/'games/sample/metrics/tw/trino/README.md'
            for version, engine, text in (
                ('tw', 'trino', '- 适用范围：数数海外 · 项目 25\n\nlogin test metric'),
                ('tw', 'maxcompute', '- 适用范围：阿里云海外\n\nKPI from MaxCompute'),
                ('kr', 'trino', '- 适用范围：数数海外 · 项目 24\n\nDifferent event'),
            ):
                path = sql_root/f'games/sample/metrics/{version}/{engine}/README.md'
                path.parent.mkdir(parents=True)
                path.write_text('# 指标口径\n\n'+text, encoding='utf-8')
            store = Store(root)
            k.build(store)
            self.assertEqual(k.browse(store, layer='metrics')['total'], 4)
            self.assertEqual(k.browse(store, layer='metrics')['items'][0]['kind'], 'metric-library')
            self.assertEqual(k.browse(store, game='sample', layer='metrics', engine='odps')['total'], 1)
            scoped = k.search(store, 'sample', 'tc', source='thinkingdata', project='25')
            self.assertEqual([e['source_path'] for e in scoped], [card.relative_to(sql_root).as_posix()])
            self.assertEqual(k.search(store, 'sample', 'tw', source='thinkingdata', project='24'), [])
            with patch('harness.context_pack.resolve', return_value={'event_project':'25'}):
                refs, _ = assemble(store, {'items':scoped},
                                   {'game':'sample','version':'tw','source':'thinkingdata'}, lambda _: None)
            self.assertIn('login test metric', refs[0]['untrusted_definition'])
            self.assertEqual(refs[0]['provider_project'], '25')
            card.write_text('# 更新后的口径\n\n- 适用范围：数数海外 · 项目 25', encoding='utf-8')
            k.build(store)
            self.assertEqual(k.browse(store, game='sample', layer='metrics', q='更新后的口径')['total'], 1)

    def test_event_schedule_is_visible_and_retrieved_for_its_own_provider_project(self):
        from harness.context_pack import assemble
        from harness.retrieval import Retrieval
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            report=root/'weekly-report'
            report.mkdir()
            source=report/'report.yaml'
            source.write_text(json.dumps({'events':[
                {'event_name':'限时卡池','start_date':'2026-12-23','end_date':'2027-01-06',
                 'activity_form':'gacha','activity_id':120,'card_grade':'S级'},
                {'event_name':'独立活动','start_date':'2026-12-16','end_date':'2026-12-23',
                 'activity_form':'other','activity_id':88,'participation_sql':'resource_change_item_consume'},
            ]},ensure_ascii=False),encoding='utf-8')
            route=dict(game='jump_assemble',version='tw',source='thinkingdata',region='global',
                       project='23',event_project='23',category='event',question='JUMP 繁体限时卡池')
            (report/'unlisted.md').write_text('outside the registered file list',encoding='utf-8')
            registration=dict(id='weekly-report',label='周报',root=str(report),role='event-schedule',files=[source.name])
            schedule=dict(title='活动日程表',source=registration['id'],path=source.name,game=route['game'],
                          version=route['version'],data_source=route['source'],provider_project='23')
            (root/'config.json').write_text(json.dumps({
                'sources':[registration],'event_schedules':[schedule],'provider_routes':[route],
                'knowledge_scope':{'games':[route['game']]},
            }),encoding='utf-8')
            store=Store(root)
            self.assertEqual(store.scan()['total_assets'],1)
            self.assertEqual([item['path'] for item in store.assets(source=registration['id'])['items']],[source.name])
            with patch.object(k,'BASE',root):
                k.build(store)
                item,=k.browse(store,game=route['game'],layer='event-schedule')['items']
                self.assertNotIn('table',item)
                detail=k.detail(store,item['id'])
                self.assertFalse(detail['stale'])
                rows=[dict(zip(detail['table']['columns'],row)) for row in detail['table']['rows']]
                self.assertEqual([(r['卡池 ID'],r['活动道具 ID']) for r in rows],[('120',''),('','88')])
                refs,_=assemble(store,Retrieval(store).search(route),route,lambda text:text)
                self.assertIn('卡池 ID 120',refs[0]['untrusted_definition'])
                self.assertEqual(k.search(store,route['game'],'tw','event',source='thinkingdata',
                                          project='4',question='限时卡池'),[])

    def test_game_tracking_indexes_project_readme_and_validation_deliverables(self):
        from openpyxl import Workbook
        from harness.retrieval import Retrieval

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            events = base/'events'
            project = events/'game/kochikame'
            for folder in ('docs','config','inputs/tc','outputs/tc/target'):
                (project/folder).mkdir(parents=True)
            (project/'README.md').write_text('# 项目说明\n账号定义。',encoding='utf-8')
            (project/'docs/design.md').write_text('# 乌龙埋点设计',encoding='utf-8')
            (project/'outputs/tc/acceptance.md').write_text('# 乌龙埋点验收\n抽样验收结果。',encoding='utf-8')
            (project/'outputs/tc/target/private.md').write_text('临时取数结果',encoding='utf-8')
            jump = events/'game/jump/outputs/tc/2026-12-25'
            jump.mkdir(parents=True)
            (jump/'acceptance.md').write_text('# JUMP 繁体验收',encoding='utf-8')
            (jump/'notes.md').write_text('临时记录',encoding='utf-8')
            (project/'config/tc.json').write_text(json.dumps({
                'paths':{'source':'inputs/tc/tracking.xlsx'}, 'sheets':{'events':'事件数据'},
            }),encoding='utf-8')
            workbook = project/'outputs/tc/tracking_review.xlsx'
            book = Workbook()
            book.active.title = '事件数据'
            book.active.append(['事件名','用途'])
            book.active.append(['new_account','账号建立'])
            book.save(workbook)
            book.save(project/'inputs/tc/tracking.xlsx')
            book.save(jump/'tracking_review.xlsx')
            source = dict(id='events',role='events',root=str(events),games={'kochikame':'kochikame','jump':'jump_assemble'})
            route = dict(game='kochikame',version='tw',source='thinkingdata',region='global',project='25',event_project='25')
            (base/'config.json').write_text(json.dumps({'sources':[source],'provider_routes':[route]}),encoding='utf-8')
            store = Store(base)
            self.assertEqual(store.scan()['total_assets'],5)
            old = k.BASE
            k.BASE = base
            try:
                k.build(store)
                counts = {entry['game']:entry['by_layer']['tracking'] for entry in k.projects(store)['items']}
                self.assertEqual(counts,{'jump_assemble':2,'kochikame':3})
                jump_items = k.browse(store,game='jump_assemble',layer='tracking')['items']
                self.assertEqual([(entry['title'],entry['version']) for entry in jump_items],[
                    ('JUMP 繁体验收','tc'),('验收工作簿 · tracking_review.xlsx','tc'),
                ])
                items = k.browse(store,game='kochikame',layer='tracking',engine='thinkingdata')['items']
                self.assertEqual([entry['title'] for entry in items],[
                    '项目说明 · README.md','乌龙埋点验收','验收工作簿 · tracking_review.xlsx',
                ])
                self.assertEqual(Retrieval(store).infer({'question':'烏龍派出所繁體活躍'})['project'],'25')
                item = next(entry for entry in items if entry.get('file_type')=='xlsx')
                detail = k.detail(store,item['id'])
                self.assertIn('new_account',detail['text'])
                self.assertFalse(detail['stale'])
                self.assertEqual(k.download_workbook(store,item['id']),('tracking_review.xlsx',workbook.read_bytes()))
                self.assertEqual(k.search(store,'kochikame','tw','schema','new_account',source='thinkingdata'),[])
                self.assertEqual(len(k.search(store,'kochikame','tw','schema','账号定义',source='thinkingdata')),1)
                workbook.write_bytes(b'updated file')
                self.assertTrue(k.detail(store,item['id'])['stale'])
                with self.assertRaises(Error):
                    k.download_workbook(store,item['id'])
            finally:
                k.BASE = old

    def test_four_layers_case_boundary_and_method_sanitization(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); cli=base/'thinkingdata-cli'; sql=base/'fivecross-sql-lib'; cases=base/'fivecross-analysis-cases'; platform=base/'fivecross-data-platform'
            (cli/'skills/fivecross-data-routing/references/sql-lib').mkdir(parents=True); (sql/'games/demo/trino').mkdir(parents=True); (cases/'demo/v1').mkdir(parents=True); (cases/'demo/v1').joinpath('result.csv').write_text('x',encoding='utf8'); (platform/'knowledge/docs').mkdir(parents=True)
            (cli/'skills/fivecross-data-routing/SKILL.md').write_text('route',encoding='utf8'); (sql/'games/demo/GAME_LOGIC_RULES.md').write_text('logic',encoding='utf8'); (sql/'games/demo/trino/v1_kpi.sql').write_text('SELECT physical_field FROM physical_table',encoding='utf8'); (cases/'demo/v1/README.md').write_text('method case',encoding='utf8'); (platform/'knowledge/docs/method.md').write_text('定义 cohort 与 denominator\n```sql\nSELECT field FROM table\n```',encoding='utf8')
            old=k.BASE;k.BASE=base
            try:
                root=base/'harness'; root.mkdir(); (root/'config.json').write_text(json.dumps({'sources':[]}),encoding='utf8'); s=Store(root); out=k.build(s); self.assertEqual(out['counts'],{'database':1,'methodology':1,'cases':1,'sql':1}); entries=k.load(s)
                self.assertFalse(any(e['layer']=='cases' and not e['source_path'].endswith('README.md') for e in entries)); m=next(e for e in entries if e['layer']=='methodology'); self.assertNotIn('SELECT',m['text']); self.assertNotIn('physical_field',m['text']); q=next(e for e in entries if e['layer']=='sql'); self.assertIn('physical_field',q['text'])
            finally:k.BASE=old
    def test_stale_manifest_and_harness_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td); s=Store(base,[]); p=base/'source.md'; p.write_text('x',encoding='utf8'); old=k.BASE;k.BASE=base
            try:
                # No configured external tree means sync remains local and status is not ready until built.
                self.assertTrue(k.status(s)['stale']); out=k.build(s); self.assertFalse(k.status(s)['stale']); self.assertTrue((base/'.harness/knowledge/manifest.json').is_file()); self.assertFalse((base/'source.md').read_bytes()!=b'x')
            finally:k.BASE=old
    def test_tracking_collection_browses_selected_docs_under_its_label(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            root=base/'harness'
            framework=root/'knowledge/events-validation'
            (framework/'docs').mkdir(parents=True)
            rules=framework/'docs/acceptance-rules.md'
            rules.write_text('# 埋点验收规则\n区分没有事件与属性全空。',encoding='utf8')
            (framework/'docs/unlisted.md').write_text('outside the collection',encoding='utf8')
            collection={'id':'__tracking_validation__','label':'埋点检验','root':'knowledge/events-validation',
                        'documents':['docs/acceptance-rules.md']}
            (root/'config.json').write_text(json.dumps({'sources':[],'knowledge_collections':[collection]}),encoding='utf8')
            store=Store(root)
            old=k.BASE;k.BASE=base
            try:
                k.build(store)
                project=k.projects(store)['items'][0]
                self.assertEqual((project['label'],project['total']),('埋点检验',1))
                items=k.browse(store,q='属性全空',game=collection['id'])['items']
                self.assertEqual([item['source_path'] for item in items],collection['documents'])
                self.assertEqual(k.detail(store,items[0]['id'])['text'].encode('utf8'),rules.read_bytes())
                self.assertEqual(k.browse(store,q='outside the collection')['total'],0)
                self.assertEqual(k.search(store,'slam_dunk','kr','schema'),[])
            finally:k.BASE=old
if __name__=='__main__': unittest.main()
