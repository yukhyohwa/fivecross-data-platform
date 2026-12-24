from datetime import date
from unittest import TestCase
from unittest.mock import patch

from harness import portfolio
from harness.core import Error
from harness.query import validate_sql
from harness.routing import validate_tables


QUESTION = (
    '查询数数 海外 目前线上 所有项目当月 的 收入，加权日均au，加权日均 nu，'
    '参考 SQL Library 和 Cases，黑子改用 uuid，没有小新新加坡了，新增小新韩国，收入算美元'
)


class PortfolioTests(TestCase):
    def test_scope_and_project_sql(self):
        route = portfolio.infer(QUESTION)
        self.assertTrue(route['inferred'])
        self.assertIn(24, route['projects'])
        self.assertNotIn(13, route['projects'])
        self.assertIsNone(portfolio.infer('查数数海外小新韩国当月收入'))
        start, end = portfolio.window(QUESTION, date(2026, 12, 24))
        self.assertEqual((start, end), (date(2026, 12, 1), date(2026, 12, 24)))
        for target in portfolio.TARGETS:
            with self.subTest(project=target.project, product=target.product):
                sql = portfolio.daily_sql(target, start, end)
                validate_sql(sql, 'thinkingdata', portfolio=True)
                validate_tables(sql, route | {'auto': True}, {'event_project': target.project})
                if target.project == 18:
                    self.assertIn("IS DISTINCT FROM 'shin-sg-obt'", sql)
                if target.project in (9, 10, 12):
                    self.assertIn('v."uuid"', sql)
                if target.project == 19:
                    self.assertIn(f"END) = '{target.product}'", sql)
        self.assertEqual(len([t for t in portfolio.TARGETS if t.project == 19]), 4)

    def test_weighted_aggregate_and_partial_coverage(self):
        targets = portfolio.TARGETS[:3]
        run = dict(path='test', source='thinkingdata', region='global',
                   portfolio={'start': '2026-12-01', 'end_exclusive': '2026-12-03'})
        def query(store, child):
            if child['project'] == '5':
                return portfolio.DAILY, [['2026-12-01', '10', '2', '1.25', '0', '0'],
                                         ['2026-12-02', '20', '4', '2.00', '0', '0']], {}
            if child['project'] == '9':
                return portfolio.DAILY, [['2026-12-01', '60', '12', '3.75', '0', '0']], {}
            raise Error('模拟项目取数失败')
        with patch.object(portfolio, 'TARGETS', targets):
            _, rows, receipt = portfolio.collect(None, run, query)
        self.assertTrue(receipt['partial'])
        self.assertEqual(rows[-1][:8], ['已取数项目合计', '', '', 3, 1, '7.00', '30.00', '6.00'])
        self.assertIn('取数失败', rows[2][-1])
