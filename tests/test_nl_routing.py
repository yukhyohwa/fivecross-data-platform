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
        (root / 'config.json').write_text(json.dumps({'sources': []}), encoding='utf-8')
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

    def test_metric_mapping(self):
        self.assertEqual(self.r.infer({'question': '韩国 蜡笔小新 DAU 和留存'})['category'], 'kpi')
        self.assertEqual(self.r.infer({'question': '韩国 蜡笔小新 活动'})['category'], 'event')
        self.assertEqual(self.r.infer({'question':'韩国 蜡笔小新 收入，沿用 KPI 参考 SQL'})['category'],'payment')
        self.assertFalse(self.r.infer({'question':'韩国 蜡笔小新 收入和活跃'})['inferred'])

if __name__ == '__main__':
    unittest.main()
