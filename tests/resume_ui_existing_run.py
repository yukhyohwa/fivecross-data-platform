import json,hashlib
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright,expect
root=Path.cwd();out=root/'verification/resume-20261205';url='http://127.0.0.1:8770';rid='17fa0ebeafbd4cee8c7ae1f74f33c901'
nl=requests.get(url+'/api/runs/'+rid).json();assert nl['status']=='completed',nl
query=requests.get(url+'/api/runs/'+nl['query_run_id']).json();assert query['project']=='24' and query['receipt']['metadata']['zone_offset']==9
assert all(nl['context_audit']['layers'].values()),nl['context_audit']
out.mkdir(parents=True,exist_ok=True)
(out/'final-nl-run.json').write_text(json.dumps(nl,ensure_ascii=False,indent=2),encoding='utf-8')
report={'ok':False,'reused_existing_nl_run':rid,'query_run_id':query['id'],'context_audit':nl['context_audit']};errors=[]
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=str(root/'.venv/browser/chrome-win64/chrome.exe'),headless=True)
 page=browser.new_page(viewport={'width':1600,'height':1100});page.on('pageerror',lambda e:errors.append(str(e)))
 try:
  page.goto(url);page.locator('[data-run-id="'+rid+'"]').click()
  expect(page.locator('.run-result tbody tr')).to_have_count(2)
  expect(page.locator('.inferred-context')).to_contain_text('thinkingdata')
  expect(page.locator('.evidence-list')).to_contain_text('方法论')
  with page.expect_download() as info:page.get_by_role('link',name='下载 CSV',exact=True).click()
  target=out/'final-browser-result.csv';info.value.save_as(str(target));assert target.read_bytes()==(root/query['path']/'result.csv').read_bytes()
  page.screenshot(path=str(out/'final-query-result.png'),full_page=True)
  page.get_by_role('button',name='知识库',exact=True).click()
  page.get_by_role('button',name='通用方法论').click();page.get_by_label('资料分类').select_option('methodology');page.get_by_role('button',name='List 模式',exact=True).click()
  expect(page.locator('.asset-list .asset-row')).to_have_count(8)
  page.locator('.asset-list .asset-row button').first.click();expect(page.locator('pre')).to_contain_text('外部业务方法参考');page.screenshot(path=str(out/'final-methodology-library.png'),full_page=True)
  page.get_by_role('button',name='关闭预览',exact=True).click();page.get_by_role('button',name='全部项目').click()
  page.get_by_role('button',name='蜡笔小新').click();page.get_by_label('资料分类').select_option('cases')
  expect(page.locator('.asset-list .asset-row').first).to_be_visible();page.locator('.asset-list .asset-row button').first.click();expect(page.locator('pre')).to_be_visible()
  page.get_by_role('button',name='关闭预览',exact=True).click()
  page.get_by_role('button',name='查询记录',exact=True).click();expect(page.get_by_role('button',name='查看运行与结果').first).to_be_visible()
  page.get_by_role('button',name='清空消息流',exact=True).click()
  expect(page.locator('.message.assistant')).to_have_count(0)
  expect(page.locator('#chat-send')).to_be_enabled()
  page.get_by_role('button',name='SQL 工作台',exact=True).click();expect(page.locator('#sql-editor')).to_be_visible()
  report['clear_and_mode_switch']=True
  assert not errors,errors
  report.update(ok=True,csv_matches_worker=True,result_auto_visible=True,managed_cases_preview=True,curated_methodology_count=8,query_workspace_populated=True,javascript_errors=errors)
 finally:
  (out/'final-ui-acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False),flush=True);browser.close()
