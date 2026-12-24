import json
import tempfile
import unittest
from pathlib import Path
from harness.core import Store
from harness.retrieval import Retrieval

class NaturalLanguageRoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / 'config.json').write_text(json.dumps({'sources': [], 'provider_routes': [
            {'game': 'crayon_shinchan', 'version': 'tw', 'source': 'thinkingdata', 'region': 'global',
             'project': '18', 'event_project': '18'}
        ]}), encoding='utf-8')
        (root / '.harness/knowledge').mkdir(parents=True)
        (root / '.harness/knowledge/project-registry.json').write_text(json.dumps({'projects': [
            {'id': 'crayon_shinchan'}, {'id': 'slam_dunk'}
        ]}), encoding='utf-8')
        self.r = Retrieval(Store(root))

    def tearDown(self):
        self.tmp.cleanup()

    def test_chinese_auto_route_and_category(self):
        out = self.r.infer({'question': '韩国 蜡笔小新 12月的收入'})
        self.assertTrue(out['inferred'])
        self.assertEqual({out[k] for k in ('game', 'version', 'category', 'source')},
                         {'crayon_shinchan', 'kr', 'payment', 'thinkingdata'})
        self.assertEqual(out['adapter'], 'cli')

    def test_region_is_not_a_project_and_ambiguity_is_structured(self):
        out = self.r.infer({'question': '韩国 12月的收入'})
        self.assertFalse(out['inferred'])
        self.assertEqual([x['field'] for x in out['clarification']['fields']], ['game'])
        self.assertNotIn('韩国', self.r.projects())

    def test_shinchan_traditional_and_dau_resolve_in_one_turn(self):
        for question in ('过去 7 天的每日活跃用户数是多少？繁体小新', '繁體蠟筆小新每日活躍用戶', '臺灣小新 DAU', '小新 TC 日活'):
            with self.subTest(question=question):
                result=self.r.infer({'question':question})
                self.assertTrue(result['inferred'])
                self.assertEqual((result['game'],result['version'],result['category'],result['project']),
                                 ('crayon_shinchan','tw','kpi','18'))

    def test_metric_mapping(self):
        self.assertEqual(self.r.infer({'question': '韩国 蜡笔小新 DAU 和留存'})['category'], 'kpi')
        self.assertEqual(self.r.infer({'question': '韩国 蜡笔小新 活动'})['category'], 'event')
        self.assertEqual(self.r.infer({'question':'韩国 蜡笔小新 收入，沿用 KPI 参考 SQL'})['category'],'payment')
        self.assertFalse(self.r.infer({'question':'韩国 蜡笔小新 收入和活跃'})['inferred'])

if __name__ == '__main__':
    unittest.main()
