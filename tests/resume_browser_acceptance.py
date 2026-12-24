"""Live browser acceptance: one real KR revenue query plus managed-library UI."""
import json,time,hashlib
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright,expect
from harness.core import Store
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'verification/resume-20261205';URL='http://127.0.0.1:8770'
OUT.mkdir(parents=True,exist_ok=True)
report={'ok':False};errors=[]
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=str(ROOT/'.venv/browser/chrome-win64/chrome.exe'),headless=True)
 page=browser.new_page(viewport={'width':1600,'height':1100});page.on('pageerror',lambda e:errors.append(str(e)))
 try:
  page.goto(URL);expect(page.get_by_role('heading',name='智能问数')).to_be_visible()
  page.locator('#nl-question').fill('韩国蜡笔小新2026年11月26日至11月27日每天收入，按韩国时间、美元统计。')
  with page.expect_response(lambda r:r.url.endswith('/api/ai/ask') and r.request.method=='POST') as submission:
   page.locator('#chat-send').click()
  started=submission.value.json();report['nl_run_id']=started['run_id'];print('submitted',started['run_id'],flush=True)
  expect(page.locator('.message.result, .message.error').last).to_be_visible(timeout=240000)
  if page.locator('.message.error').count():raise RuntimeError(page.locator('.message.error').last.inner_text())
  expect(page.locator('.message.result')).to_be_visible()
  expect(page.locator('.run-result tbody tr')).to_have_count(2,timeout=15000)
  expect(page.locator('#chat-send')).to_be_enabled()
  run=requests.get(URL+'/api/runs/'+started['run_id']).json();report['query_run_id']=run['query_run_id']
  query=requests.get(URL+'/api/runs/'+run['query_run_id']).json()
  assert query['project']=='24' and query['game']=='crayon_shinchan' and query['version']=='kr'
  assert query['receipt']['metadata']['project_id']==24 and query['receipt']['metadata']['zone_offset']==9
  request=json.loads((ROOT/query['path']/'cli/request.json').read_text(encoding='utf-8'))
  assert request['project_id']==24 and request['zone_offset']==9 and request['definition']['sql']==query['sql']
  assert all(run['context_audit']['layers'].values()),run['context_audit']
  report['context_layers']=run['context_audit']['layers']
  store=Store();draft=store.record(run['draft_id'],'ai_draft');ctx=store.record(run['context_id'],'ai_context')
  messages=[dict(role='system',content=ctx['system']),dict(role='user',content=json.dumps(ctx['context'],ensure_ascii=False))]
  assert draft['context']==ctx['context']
  if draft.get('request_messages_sha256'):assert draft['request_messages_sha256']==hashlib.sha256(json.dumps(messages,ensure_ascii=False).encode()).hexdigest()
  report['request_hash_persisted']=bool(draft.get('request_messages_sha256'))
  report['provider_request_context_verified']=True
  with page.expect_download() as info:page.get_by_role('link',name='下载 CSV',exact=True).click()
  dest=OUT/'browser-result.csv';info.value.save_as(str(dest));assert dest.read_bytes()==(ROOT/query['path']/'result.csv').read_bytes()
  report['download_matches_verified_result']=True
  page.screenshot(path=str(OUT/'query-result.png'),full_page=True)
  page.get_by_role('button',name='知识库',exact=True).click()
  page.get_by_role('button',name='蜡笔小新').click()
  page.get_by_role('button',name='蜡笔小新',exact=False).click()
  page.get_by_label('资料分类').select_option('cases')
  page.get_by_role('button',name='列表',exact=True).click()
  expect(page.locator('.asset-list .asset-row').first).to_be_visible()
  assert page.get_by_text('阿里云备份',exact=True).count()==0
  expect(page.locator('.asset-list .asset-row button').first).to_contain_text('README.md')
  page.locator('.asset-list .asset-row button').first.click()
  expect(page.get_by_text('历史案例：方法与口径供参考，历史数字不代表本次结果。',exact=True)).to_be_visible()
  expect(page.locator('pre')).to_be_visible()
  report['cases_readme_preview']=True
  page.get_by_role('button',name='关闭预览',exact=True).click()
  page.get_by_role('button',name='文件夹',exact=True).click()
  page.locator('.folder summary').first.click();expect(page.locator('.folder[open] .asset-row').first).to_be_visible()
  report['folder_and_list_modes']=True
  page.screenshot(path=str(OUT/'cases-library.png'),full_page=True)
  assert not errors,errors
  report.update(ok=True,javascript_errors=errors,project=24,zone_offset=9,result_rows=query['row_count'])
 except Exception as e:
  report.update(error_class=type(e).__name__,error=str(e)[:2000],javascript_errors=errors)
  page.screenshot(path=str(OUT/'browser-failure.png'),full_page=True)
  raise
 finally:
  (OUT/('browser-acceptance-'+report.get('nl_run_id','unknown')+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');(OUT/'browser-acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False),flush=True);browser.close()
