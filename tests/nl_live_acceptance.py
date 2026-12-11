"""Live provider + browser acceptance. Never replaces failed AI with fake SQL."""
import json,os,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
runtime=ROOT/'.harness/ui-runtime';runtime.mkdir(parents=True,exist_ok=True)
os.environ.update(TMP=str(runtime),TEMP=str(runtime),TMPDIR=str(runtime))
from harness.server import make_server
from harness.core import Store
import requests
from playwright.sync_api import sync_playwright
s=Store();server=make_server(s,0);threading.Thread(target=server.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(server.server_port)
def post(path,d):
    r=requests.post(base+'/api/'+path,json=d,timeout=210)
    return dict(status=r.status_code,body=r.json())
def wait(rid):
    for _ in range(200):
        r=requests.get(base+'/api/runs/'+rid).json()
        if r['state'] not in ('queued','running'):return r
        time.sleep(1)
    raise RuntimeError('run timeout')
report={'live':True,'base':base,'chat':post('ai/test',{}),'attempts':[]}
asset=s.assets(source='aliyun-backup',kind='data',q='europe/odps_independent_count.csv')['items'][0]
route=dict(source='local',region='local',project='backup',asset_id=asset['id'],sqlite_table='',game='slam_dunk',version='gl',category='other',reference_ids=[])
for question in ('Return the constant integer 1 as connectivity_test. No business metric, dates, currency, identity or exclusions apply.','Count every physical row in the selected input file as backup_rows. No filters, no deduplication, all dates, currency not applicable. This is a technical file count, not user count.'):
    ctx=post('ai/context',dict(route,question=question));item=dict(question=question,context=ctx)
    if ctx['status']==200:
        generated=post('ai/generate',dict(context_id=ctx['body']['id'],context_confirmed=True));item['generation']=generated
        if generated['status']==200 and generated['body']['plan']['sql']:
            draft=generated['body'];r=post('runs',dict(route,title='Live NL acceptance',sql=draft['plan']['sql'],draft_id=draft['id'],execution_confirmed=True));item['submission']=r
            if r['status']==202:
                item['run']=wait(r['body']['id']);item['result']=requests.get(base+'/api/runs/'+r['body']['id']+'/result').json()
    report['attempts'].append(item)
# The React/Vite UI has its own acceptance script in browser_acceptance.py.
report['browser']={'delegated_to':'tests/browser_acceptance.py'}
server.shutdown();server.server_close()
(ROOT/'verification/nl-live-acceptance.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(chat=report['chat'],attempts=[dict(generation=x.get('generation'),run_id=x.get('run',{}).get('id'),context_id=x['context']['body'].get('id')) for x in report['attempts']],browser=report['browser']),ensure_ascii=False))
