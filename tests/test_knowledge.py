import json, tempfile, unittest
from pathlib import Path
from harness.core import Store
import harness.knowledge as k

class KnowledgeTests(unittest.TestCase):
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
