"""Real NL orchestration with fixture LLM replies and local worker execution."""
import json
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from harness.core import Store
from harness.query import Queries
from harness.ai import AI
from harness.conversation import calendar_context

ROOT=Path(__file__).resolve().parents[1]

class ConversationTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'.harness/test-tmp';base.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=base);self.root=Path(self.tmp.name)
        (self.root/'backup').mkdir();(self.root/'backup/rows.csv').write_text('amount\n12\n',encoding='utf-8')
        (self.root/'config.json').write_text(json.dumps({'sources':[dict(id='backup',role='backup',root=str(self.root/'backup'))]}),encoding='utf-8')
        k=self.root/'.harness/knowledge';k.mkdir(parents=True)
        (k/'project-registry.json').write_text(json.dumps({'projects':[{'id':'crayon_shinchan'}]}),encoding='utf-8')
        self.s=Store(self.root);self.s.scan();self.q=Queries(self.s);self.a=AI(self.s,self.q);self.q.ai=self.a
        self.request=dict(question='韩国蜡笔小新11月收入',game='crayon_shinchan',version='kr',category='payment',source='local',region='local',project='backup',asset_id=self.s.assets(source='backup')['items'][0]['id'])
    def tearDown(self):self.tmp.cleanup()
    def plan(self,sql='',clarification=''):
        return json.dumps(dict(sql=sql,clarification=clarification,assumptions='',date_window='',currency='',grain_identity='',exclusions='',caveats=''))
    def finish(self,start):
        deadline=time.monotonic()+25
        while time.monotonic()<deadline:
            r=self.s.record(start['run_id'],'run')
            if r['state'] in ('completed','failed','needs_clarification'):return r
            time.sleep(.05)
        self.fail('pipeline did not reach a terminal state')

    def test_confirm_receives_assistant_question_and_executes_without_restatement(self):
        proposed='按2026年11月1日至30日、USD收入统计，可以吗？'
        with patch.object(self.a,'chat',side_effect=[self.plan(clarification=proposed),self.plan('SELECT SUM(amount) AS income FROM input')]) as chat:
            first=self.finish(self.a.auto_query(self.request))
            self.assertEqual(first['state'],'needs_clarification');self.assertNotIn('error',first)
            self.assertTrue(first['draft_id']);self.assertEqual(first['dialogue'][-1]['content'],proposed)
            second=self.finish(self.a.auto_query({'question':'确认','current_run_id':first['id']}))
        self.assertEqual(second['state'],'completed',second)
        self.assertEqual(second['result']['rows'],[['12']])
        sent=json.loads(chat.call_args_list[1].args[0][1]['content'])
        self.assertEqual([t['role'] for t in sent['dialogue']],['user','assistant','user'])
        self.assertEqual(sent['dialogue'][-2]['content'],proposed)
        self.assertEqual(sent['dialogue'][-1]['content'],'确认')
        self.assertEqual(second['route']['asset_id'],self.request['asset_id'])

    def test_routing_clarification_remembers_original_game_and_metric(self):
        with patch('harness.ai.threading.Thread') as thread:
            first=self.finish(self.a.auto_query({'question':'蜡笔小新11月收入'}))
            thread.assert_not_called()
            self.assertEqual(first['state'],'needs_clarification')
            self.assertNotIn('字段',first['clarification']['message'])
            follow=self.a.auto_query({'question':'韩国','current_run_id':first['id']})
        self.assertTrue(follow['route']['inferred'])
        self.assertEqual((follow['route']['game'],follow['route']['version'],follow['route']['category']),('crayon_shinchan','kr','payment'))

    def test_new_scoped_question_does_not_reuse_historical_comparison(self):
        previous='韩国蜡笔小新历次活动收入对比'
        self.s.save('run',dict(id='prior-comparison',question=previous,status='completed',state='completed',
                              route={**self.request},dialogue=[dict(role='user',content=previous)]))
        question='韩国蜡笔小新本周限时 Gacha 参与分析，活动日程表有排期'
        with patch('harness.ai.threading.Thread'):
            started=self.a.auto_query({'question':question,'current_run_id':'prior-comparison'})
        run=self.s.record(started['run_id'],'run')
        self.assertEqual(run['question'],question)
        self.assertEqual(run['dialogue'],[dict(role='user',content=question)])
        self.assertEqual(run['route']['category'],'event')

    def test_legacy_failed_clarification_can_be_resumed(self):
        prior=dict(id='legacy',question=self.request['question'],route=self.request,status='failed',state='failed',error='AI clarification: 确认2026年11月和USD吗？')
        self.s.save('run',prior)
        with patch('harness.ai.threading.Thread'):
            started=self.a.auto_query({'question':'按这个来','current_run_id':'legacy'})
        run=self.s.record(started['run_id'],'run')
        self.assertEqual(run['dialogue'][-2]['content'],'确认2026年11月和USD吗？')
        self.assertEqual(run['parent_run_id'],'legacy')
        self.assertEqual(run['route']['version'],'kr')

    def test_partial_answers_are_preserved_across_two_clarifications(self):
        with patch.object(self.a,'chat',side_effect=[self.plan(clarification='哪一年？币种用USD还是人民币？'),self.plan(clarification='币种用USD还是人民币？'),self.plan('SELECT SUM(amount) AS income FROM input')]) as chat:
            first=self.finish(self.a.auto_query(self.request))
            second=self.finish(self.a.auto_query({'question':'2025年','current_run_id':first['id']}))
            self.assertEqual(second['state'],'needs_clarification')
            third=self.finish(self.a.auto_query({'question':'人民币','current_run_id':second['id']}))
        self.assertEqual(third['state'],'completed',third)
        sent=json.loads(chat.call_args.args[0][1]['content'])
        self.assertIn(dict(role='user',content='2025年'),sent['dialogue'])
        self.assertEqual(sent['dialogue'][-1]['content'],'人民币')

    def test_calendar_is_explicit_and_respects_year_overrides(self):
        clock=date(2026,12,7)
        month=calendar_context('韩国蜡笔小新11月收入',clock)['inferred_month']
        self.assertEqual((month['start'],month['end']),('2026-11-01','2026-11-30'))
        self.assertEqual(calendar_context('11月收入',date(2026,1,7))['inferred_month']['year'],2025)
        self.assertNotIn('inferred_month',calendar_context('2025年11月收入',clock))
        self.assertNotIn('inferred_month',calendar_context('去年11月收入',clock))
        self.assertTrue(calendar_context('12月收入',clock)['inferred_month']['in_progress'])

if __name__=='__main__':unittest.main()
