"""Isolated browser regression. Fixture LLM, real HTTP + local query worker."""
import json
import os
import shutil
import tempfile
import threading
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
from harness.core import Store
from harness.server import make_server

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'verification/conversation-20261207';OUT.mkdir(parents=True,exist_ok=True)
TEMP=ROOT/'.harness/test-tmp';TEMP.mkdir(parents=True,exist_ok=True)
def plan(sql='',clarification=''):
    return json.dumps(dict(sql=sql,clarification=clarification,assumptions='',date_window='2026-11-01 至 2026-11-30',currency='USD',grain_identity='',exclusions='',caveats=''))

with tempfile.TemporaryDirectory(dir=TEMP) as td:
    root=Path(td);(root/'backup').mkdir();(root/'backup/rows.csv').write_text('amount\n12\n',encoding='utf-8')
    (root/'config.json').write_text(json.dumps({'sources':[dict(id='backup',role='backup',root=str(root/'backup'))]}),encoding='utf-8')
    k=root/'.harness/knowledge';k.mkdir(parents=True);(k/'project-registry.json').write_text(json.dumps({'projects':[{'id':'crayon_shinchan'}]}),encoding='utf-8')
    shutil.copytree(ROOT/'frontend/dist',root/'frontend/dist')
    s=Store(root);s.scan();server=make_server(s,0);asset=s.assets(source='backup')['items'][0]['id']
    server.queries.sources=lambda:[dict(source='local',region='local',project='backup')]
    original_infer=server.ai.retrieval.infer
    def local_fixture_route(d):
        route=original_infer(d)
        if route.get('inferred'):route.update(source='local',region='local',project='backup',asset_id=asset)
        return route
    server.ai.retrieval.infer=local_fixture_route
    proposed='按2026年11月1日至11月30日、USD收入统计，可以吗？'
    captured=[]
    def chat(messages,config=None):
        captured.append(json.loads(messages[1]['content']))
        return plan(clarification=proposed) if len(captured)==1 else plan(sql='SELECT SUM(amount) AS income FROM input')
    server.ai.chat=chat
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    report=dict(ok=False,fixture_llm=True,fixture_data=True,real_http_and_worker=True)
    requests=[];errors=[]
    runtime=root/'runtime';runtime.mkdir()
    try:
        with patch.dict(os.environ,{'TEMP':str(runtime),'TMP':str(runtime)}),sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(ROOT/'.venv/browser/chrome-win64/chrome.exe'),headless=True)
            page=browser.new_page(viewport={'width':1440,'height':1100});page.on('pageerror',lambda e:errors.append(str(e)))
            page.on('request',lambda r:requests.append(r.post_data_json) if r.url.endswith('/api/ai/ask') else None)
            try:
                page.goto(f'http://127.0.0.1:{server.server_port}')
                page.locator('#nl-question').fill('韩国蜡笔小新 11月收入');page.locator('#chat-send').click()
                expect(page.locator('.message.assistant')).to_contain_text(proposed,timeout=20000)
                expect(page.locator('.message.error')).to_have_count(0);expect(page.locator('#chat-send')).to_be_enabled()
                first=server.store.records('run')[0];assert first['state']=='needs_clarification'
                page.get_by_role('button',name='知识库',exact=True).click();page.get_by_role('button',name='智能问数',exact=True).click()
                expect(page.locator('.message.assistant')).to_contain_text(proposed)
                page.reload();expect(page.locator('.message.assistant')).to_contain_text(proposed)
                page.locator('#nl-question').fill('确认');page.locator('#chat-send').click()
                expect(page.locator('.message.result')).to_contain_text('查询完成',timeout=20000)
                expect(page.locator('.run-result tbody tr')).to_have_count(1)
                expect(page.locator('.run-result tbody')).to_contain_text('12')
                expect(page.locator('.chat-stream .run-result')).to_be_visible()
                expect(page.locator('.query-side .run-result')).to_have_count(0)
                assert len(requests)==2 and requests[1]['current_run_id']==first['id'],requests
                assert captured[1]['dialogue'][-2:]==[dict(role='assistant',content=proposed),dict(role='user',content='确认')]
                assert captured[0]['calendar_context']['inferred_month']['year']==2026
                assert not errors,errors
                page.screenshot(path=str(OUT/'confirmation-flow.png'),full_page=True)
                report.update(ok=True,clarification_is_not_failure=True,workspace_switch_preserves_context=True,reload_preserves_context=True,confirmation_continues_query=True,model_receives_assistant_question=True,query_returns_fixture_result=True,javascript_errors=errors)
                legacy=dict(id='legacy-pending',question='韩国蜡笔小新11月收入',route=dict(game='crayon_shinchan',version='kr',category='payment',source='local',region='local',project='backup',asset_id=asset),state='failed',status='failed',error='AI clarification: '+proposed,created_at=datetime.now(timezone.utc).isoformat())
                s.save('run',legacy)
                fresh=browser.new_page(viewport={'width':1440,'height':1100})
                fresh.goto(f'http://127.0.0.1:{server.server_port}')
                expect(fresh.locator('.message.assistant')).to_contain_text(proposed)
                fresh.locator('#nl-question').fill('确认');fresh.locator('#chat-send').click()
                expect(fresh.locator('.message.result')).to_contain_text('查询完成',timeout=20000)
                fresh.locator('button').filter(has_text='清空消息流').click();fresh.reload()
                expect(fresh.locator('.message.assistant')).to_have_count(0)
                report.update(legacy_pending_run_migrated=True,explicit_clear_not_resurrected=True)
                fresh.close()
            finally:browser.close()
    finally:
        server.shutdown();server.server_close();thread.join()
        (OUT/'browser-acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False))
