"""Narrow connectors; no imports or runtime writes in the legacy client/platform.
TA IDE selectors and ODPS/Hologres connection conventions were inspected in the
legacy client. Only complete CSV downloads are accepted, never intercepted previews.
"""
import csv
import io
import json
import os
from pathlib import Path
import time
import zipfile
import gzip
import shutil
import subprocess
import uuid
import re
import hashlib
from urllib.parse import urlsplit,parse_qs
from .core import Error
from .query import MAX_ROWS, MAX_BYTES

PREFIXES=('ALIYUN_','HOLO_','ALI_USER_','ALI_PASS_','TA_','THINKINGDATA_')
def browser_path(path):
    """Chromium download directories reject Windows device-path prefixes."""
    value=str(path)
    if value.startswith('\\\\?\\UNC\\'):return '\\\\'+value[8:]
    return value[4:] if value.startswith('\\\\?\\') else value

def credentials(root):
    from dotenv import dotenv_values
    cfg=json.loads((Path(root)/'config.json').read_text(encoding='utf-8'))
    values={}
    # Read only, never import external code or copy its sessions/configuration.
    for filename in cfg.get('query_credentials_readonly',[]):
        p=Path(filename)
        if p.is_file():values.update({k:v for k,v in dotenv_values(p,interpolate=False).items() if k.startswith(PREFIXES) and v})
    p=Path(root)/'.env'
    if p.is_file():values.update({k:v for k,v in dotenv_values(p,interpolate=False).items() if k.startswith(PREFIXES) and v})
    values.update({k:v for k,v in os.environ.items() if k.startswith(PREFIXES)})
    return values

def public_sources(root):
    e=credentials(root);out=[dict(source='local',region='local',project='backup',configured=True)]
    cli_project=e.get('THINKINGDATA_PROJECT_ID') or os.environ.get('THINKINGDATA_PROJECT_ID')
    if cli_project and cli_project.isdigit():
        out.append(dict(source='thinkingdata',adapter='cli',region='global',project=cli_project,configured=bool(cli_status(root)['available'])))
    from .routing import mappings
    for route in mappings(Path(root)):
        if route.get('source')=='thinkingdata' and route.get('region')=='global':
            project=str(route['project'])
            if not any(s['source']=='thinkingdata' and s['region']=='global' and s['project']==project for s in out):
                out.append(dict(source='thinkingdata',adapter='cli',region='global',project=project,configured=bool(cli_status(root)['available'])))
    for region,suffix,ak in [('china','CN','CN'),('global','GLOBAL','OVERSEAS')]:
        project=e.get('ALIYUN_PROJECT_'+suffix,'')
        if project and not project.startswith('your_'):
            out.append(dict(source='odps',region=region,project=project,configured=bool(e.get('ALIYUN_AK_'+ak) and e.get('ALIYUN_SK_'+ak))))
        host=e.get('HOLO_HOST_'+suffix,'')
        if host and not host.startswith('your_'):
            out.append(dict(source='hologres',region=region,project=e.get('HOLO_DB_'+suffix,'online'),configured=bool(e.get('ALIYUN_AK_'+ak) and e.get('ALIYUN_SK_'+ak))))
        # China TA remains the data-client-compatible browser route. Overseas TA
        # is intentionally never silently routed through the legacy browser.
        url=e.get('TA_SQL_URL_'+suffix,'') or e.get('TA_URL_'+suffix,'')
        if region=='china' and url and 'your-' not in url:
            # Keep the configured IDE project segment; the TA account may redirect
            # project IDs, so route-to-event mapping must be verified from the loaded UI.
            project=url.rsplit('/',1)[-1]
            if project.isdigit() and int(project)>0:
                out.append(dict(source='thinkingdata',adapter='browser',region=region,project=project,configured=bool(e.get('TA_USER_'+suffix) and e.get('TA_PASS_'+suffix))))
            for route in mappings(Path(root)):
                if route.get('source')=='thinkingdata' and route.get('region')=='china' and str(route['project'])!=project:
                    out.append(dict(source='thinkingdata',adapter='browser',region='china',project=str(route['project']),configured=bool(e.get('TA_USER_CN') and e.get('TA_PASS_CN'))))
    return out

def cli_status(root):
    """Report configured CLI without exposing auth material or probing business data."""
    e=credentials(root); cmd=e.get('THINKINGDATA_CLI_COMMAND') or os.environ.get('THINKINGDATA_CLI_COMMAND','ae-cli.cmd')
    found=shutil.which(cmd) or (cmd if Path(cmd).is_file() else '')
    return {'adapter':'cli','command':cmd,'available':bool(found),'authenticated':None,'project_configured':bool(e.get('THINKINGDATA_PROJECT_ID') or os.environ.get('THINKINGDATA_PROJECT_ID')),'note':'Authentication is owned by AE CLI; no token is returned'}

def thinkingdata_cli_query(store,run,e):
    """Run AE CLI with argv only and capture every artifact under this Harness run."""
    project=str(run.get('project',''))
    if not project.isdigit() or int(project)<=0: raise Error('ThinkingData CLI requires an explicit positive project ID')
    command=e.get('THINKINGDATA_CLI_COMMAND') or os.environ.get('THINKINGDATA_CLI_COMMAND','ae-cli.cmd')
    # Match thinkingdata-cli: invoke the installed AE entry JS with Node, not
    # the npm .cmd shim. This preserves the secure-store auth context.
    if command.lower() in ('ae-cli.cmd','ae-cli'):
        node=shutil.which('node') or 'node'
        entry=str(Path(os.environ.get('APPDATA',str(Path.home()/'AppData/Roaming')))/'npm/node_modules/@thinkingai/ae-cli/bin/ae-cli.js')
        if not Path(entry).is_file():raise Error('ThinkingData AE CLI entry was not found')
        base_cmd=[node,entry]
    else:
        entry=shutil.which(command) or command
        base_cmd=[entry]
    run_dir=store.local(run['path']+'/cli');run_dir.mkdir(parents=True,exist_ok=True)
    sqlfile=run_dir/'query.sql';sqlfile.write_text(run['sql'],encoding='utf-8')
    request={'project_id':int(project),'model_type':'sql','definition':{'sql':run['sql']},'format':'csv'}
    zone=(run.get('provider_route') or {}).get('zone_offset')
    if zone is not None:request['zone_offset']=zone
    (run_dir/'request.json').write_text(json.dumps(request,ensure_ascii=False,indent=2),encoding='utf-8')
    config_path=store.root.parent/'thinkingdata-cli/ae.config.json'
    cli_config=json.loads(config_path.read_text(encoding='utf-8-sig')) if config_path.is_file() else {}
    host=e.get('THINKINGDATA_CLI_HOST') or cli_config.get('host')
    if not host:raise Error('ThinkingData CLI host missing; configure the verified host')
    def call(args):
        try:p=subprocess.run([*base_cmd,*args],cwd=str(run_dir),capture_output=True,timeout=120)
        except (OSError,subprocess.TimeoutExpired) as ex: raise Error('ThinkingData CLI unavailable or timed out') from ex
        stdout=(p.stdout or b'').decode('utf-8','replace') if isinstance(p.stdout,(bytes,bytearray)) else (p.stdout or '')
        stderr=(p.stderr or b'').decode('utf-8','replace') if isinstance(p.stderr,(bytes,bytearray)) else (p.stderr or '')
        (run_dir/'cli.stdout').write_text(stdout[:20000],encoding='utf-8');(run_dir/'cli.stderr').write_text(stderr[:20000],encoding='utf-8')
        try:response=json.loads(stdout)
        except ValueError:raise Error('ThinkingData CLI returned invalid JSON')
        if p.returncode or response.get('ok') is not True:
            error=response.get('error') or {}
            code=str(error.get('code','UNKNOWN'))
            # Expose only a bounded symbolic code; provider messages can contain secrets.
            code=code if code.replace('_','').isalnum() and len(code)<100 else 'UNKNOWN'
            raise Error('ThinkingData CLI request failed ('+code+'); inspect the Harness run receipt')
        return response
    auth=call(['auth','status','--host',host]);
    if auth.get('data',{}).get('authenticated') is not True: raise Error('ThinkingData CLI is not authenticated')
    submitted=call(['capability','run','analysis.adhoc.export','--domain','analysis','--input','@'+str(run_dir/'request.json'),'--host',host])
    (run_dir/'submission.json').write_text(json.dumps(submitted,ensure_ascii=False,indent=2),encoding='utf-8')
    data=submitted.get('data',{});rid=data.get('run_id');artifact=data.get('artifact_id')
    if not rid or not artifact:raise Error('ThinkingData CLI did not return a job ID')
    job={'host':host,'project_id':int(project),'run_id':rid,'artifact_id':artifact};(run_dir/'job.json').write_text(json.dumps(job,indent=2),encoding='utf-8')
    artifact_path=run_dir/'result.download'
    wait=call(['analysis','run','wait','--run-id',rid,'--host',host,'--wait-timeout-seconds','120','--output',str(artifact_path)])
    (run_dir/'download.json').write_text(json.dumps(wait,ensure_ascii=False,indent=2),encoding='utf-8')
    if not artifact_path.is_file() or artifact_path.stat().st_size>MAX_BYTES:raise Error('ThinkingData CLI result missing or exceeds cap')
    raw=artifact_path.read_bytes()
    if raw[:2]==b'\x1f\x8b':
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as zipped:raw=zipped.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise Error('ThinkingData CLI result exceeds cap')
    try:
        rows=list(csv.reader(io.StringIO(raw.decode('utf-8-sig').lstrip('\ufeff'))));columns=rows.pop(0)
    except Exception as ex:raise Error('ThinkingData CLI result is not valid CSV') from ex
    if len(rows)>MAX_ROWS:raise Error('ThinkingData CLI result row cap exceeded')
    return columns,rows,dict(engine='thinkingdata-cli',adapter='cli',run_id=rid,project_id=int(project),zone_offset=zone)

def local_query(store,run):
    import duckdb
    import pyarrow as pa
    import sqlite3
    from .query import Queries
    # Do not construct Queries here (would recover the active run as interrupted).
    q=object.__new__(Queries);q.store=store
    a,p=q.asset(run['asset_id'])
    conn=duckdb.connect(':memory:',config={'memory_limit':'512MB','threads':'2','enable_external_access':'true','autoinstall_known_extensions':'false','autoload_known_extensions':'false'})
    conn.execute("SET temp_directory = ''")
    try:
        if p.suffix.lower() in ('.sqlite','.sqlite3','.db'):
            normal=Path(str(p)[4:]) if str(p).startswith('\\\\?\\') else p
            db=sqlite3.connect(normal.as_uri()+'?mode=ro&immutable=1',uri=True)
            try:
                names=[x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
                table=run.get('sqlite_table')
                if not table and len(names)==1:table=names[0]
                if table not in names:raise Error('SQLite requires an exact sqlite_table selection')
                cur=db.execute('SELECT * FROM "'+table.replace('"','""')+'" LIMIT 1000001')
                rows=cur.fetchall()
                if len(rows)>1000000:raise Error('SQLite input exceeds one million rows')
                columns=[x[0] for x in cur.description]
                arrow=pa.Table.from_pylist([dict(zip(columns,row)) for row in rows]) if rows else pa.table({c:pa.array([],type=pa.string()) for c in columns})
                conn.register('loaded',arrow);conn.execute('CREATE TABLE input AS SELECT * FROM loaded');conn.unregister('loaded')
            finally:db.close()
        else:
            # Only trusted, registered asset paths enter the reader. Materialize before disabling I/O.
            if p.suffix.lower()=='.parquet':conn.execute('CREATE TABLE input AS SELECT * FROM read_parquet(?)',[str(p)])
            else:conn.execute("CREATE TABLE input AS SELECT * FROM read_csv(?, header=true, delim=?, sample_size=20480)",[str(p),'\t' if p.suffix.lower()=='.tsv' else ','])
        conn.execute('SET enable_external_access=false')
        conn.execute('SET lock_configuration=true')
        cur=conn.execute(run['sql']);columns=[x[0] for x in cur.description]
        rows=cur.fetchmany(MAX_ROWS+1)
        return columns,rows,{'input_size':a['size'],'input_mtime_ns':a['mtime_ns'],'engine':'duckdb','column_types':[str(x[1]) for x in cur.description]}
    finally:conn.close()

def cloud_query(store,run):
    e=credentials(store.root);region=run['region'];suffix='CN' if region=='china' else 'GLOBAL';ak='CN' if region=='china' else 'OVERSEAS'
    if run['source']=='thinkingdata':
        if region=='global':
            if run.get('adapter')!='cli': raise Error('Overseas ThinkingData requires the configured thinkingdata-cli adapter')
            return thinkingdata_cli_query(store,run,e)
        return ta_query(store,run,e,suffix)
    key=e.get('ALIYUN_AK_'+ak);secret=e.get('ALIYUN_SK_'+ak)
    if not key or not secret:raise Error('Cloud credentials missing; configure environment or harness .env')
    if run['source']=='odps':
        from odps import ODPS, options
        options.connect_timeout=10;options.read_timeout=20;options.retry_times=1
        endpoint='https://service.odps.aliyun.com/api' if region=='china' else 'https://service.ap-northeast-1.maxcompute.aliyun.com/api'
        client=ODPS(key,secret,run['project'],endpoint=endpoint)
        instance=client.run_sql(run['sql'],hints={'odps.sql.type.system.odps2':'true'})
        start=time.monotonic()
        while not instance.is_terminated():
            if time.monotonic()-start>120:
                instance.stop();raise Error('ODPS query timed out; cancellation requested')
            time.sleep(1)
        if not instance.is_successful():raise Error('ODPS query failed; check SQL and provider permissions')
        with instance.open_reader(tunnel=True,limit=False) as reader:
            columns=[c.name for c in reader.schema.columns];rows=[]
            for row in reader:
                rows.append(list(row.values))
                if len(rows)>MAX_ROWS:break
        return columns,rows,dict(engine='odps',instance_id=instance.id)
    if run['source']=='hologres':
        import psycopg2
        conn=psycopg2.connect(host=e['HOLO_HOST_'+suffix],port=int(e.get('HOLO_PORT_'+suffix,'80')),dbname=run['project'],user=e.get('ALI_USER_'+suffix,key),password=e.get('ALI_PASS_'+suffix,secret),connect_timeout=10,sslmode='require',options='-c default_transaction_read_only=on -c statement_timeout=120000')
        try:
            conn.set_session(readonly=True)
            with conn.cursor() as cur:
                cur.execute(run['sql']);columns=[x[0] for x in cur.description];rows=cur.fetchmany(MAX_ROWS+1)
            conn.rollback()
            return columns,rows,dict(engine='hologres')
        finally:conn.close()
    raise Error('Unsupported cloud engine')

def _ta_login(page,user,password):
    user_input=page.wait_for_selector('input[placeholder*="Account"], input[placeholder*="Username"], input[placeholder*="账号"], input[id="username"], input[type="text"]',timeout=15000)
    pass_input=page.wait_for_selector('input[placeholder*="Password"], input[placeholder*="密码"], input[id="password"], input[type="password"]',timeout=15000)
    user_input.fill('');user_input.type(user,delay=30);pass_input.fill('');pass_input.type(password,delay=30)
    try:
        remember=page.query_selector('label:has-text("7"), label:has-text("免登录"), label:has-text("自动登录"), label:has-text("Remember")')
        if remember:remember.click()
    except Exception:pass
    btn=page.query_selector('button:has-text("登录"), .ant-btn-primary, button[type="submit"]')
    if btn:btn.click()
    else:pass_input.press('Enter')
    page.wait_for_timeout(5000)

def ta_query(store,run,e,suffix):
    from playwright.sync_api import sync_playwright
    user=e.get('TA_USER_'+suffix);password=e.get('TA_PASS_'+suffix);url=e.get('TA_SQL_URL_'+suffix)
    if not user or not password or not url:raise Error('ThinkingData credentials or IDE route missing')
    if run.get('project','').isdigit():url=url.replace('#/tga/ide/-1','#/tga/ide/'+str(run['project']))
    dest=store.local(run['path']+'/ta-download.csv')
    diagnostic={'stage':'navigation','request_shapes':[]}
    with sync_playwright() as pw:
        # Harness-owned browser binary, fresh context; no external session/profile.
        executable=store.root/'.venv/browser/chrome-win64/chrome.exe'
        if not executable.is_file():raise Error('Install a Chromium testing binary under .venv/browser/chrome-win64 before using ThinkingData')
        # Match fivecross-data-client: persistent Harness-owned session, headed SPA, full viewport.
        session=store.local('.harness/ta-session-'+suffix.lower());session.mkdir(parents=True,exist_ok=True)
        browser=pw.chromium.launch_persistent_context(browser_path(session),executable_path=str(executable),headless=False,slow_mo=100,viewport={'width':1920,'height':1080},user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',permissions=['clipboard-read','clipboard-write'],args=['--disable-blink-features=AutomationControlled','--window-size=1920,1080','--window-position=-10000,-10000'],downloads_path=browser_path(dest.parent),accept_downloads=True)
        try:
            ctx=browser
            page=ctx.new_page();page.set_default_timeout(30000)
            identity={}
            def observe_identity(response):
                if '/ta/auth/manage/projectconfig' not in response.url or response.status!=200:return
                try:
                    payload=response.json();data=payload.get('data',payload)
                    if isinstance(data,dict):identity.update(project=str(data.get('projectId','')),name=data.get('projectName',''))
                except Exception:pass
            page.on('response',observe_identity)
            submission={'verified':False}
            history_proofs={}
            def observe_history(response):
                if response.status!=200 or 'taIde' not in response.url:return
                try:
                    if 'History' in response.url:diagnostic['history_response_seen']=True
                    for proof in ta_history_records(response.json(),run['sql']):
                        project=proof.get('project') or parse_qs(urlsplit(response.url).query).get('projectId',[''])[0]
                        if str(project)!=str(run['project']):continue
                        history_proofs[proof['sql_id']]=dict(proof,project=str(project),path=urlsplit(response.url).path)
                except Exception:pass
            ctx.on('response',observe_history)
            def observe_request(request):
                # Inspect in memory only. Never retain request bodies, headers or
                # credentials. A textarea readback alone is not execution proof.
                endpoint=urlsplit(request.url)
                if endpoint.path.endswith(('.js','.css','.png','.svg','.woff','.woff2')) or 'jscache' in endpoint.path:return
                raw=request.post_data or ''
                def contains(value,depth=0):
                    if depth>6:return False
                    if isinstance(value,str):
                        if value.strip().rstrip(';')==run['sql'].strip().rstrip(';'):return True
                        try:return contains(json.loads(value),depth+1)
                        except (ValueError,TypeError):return False
                    if isinstance(value,dict):return any(contains(v,depth+1) for v in value.values())
                    if isinstance(value,list):return any(contains(v,depth+1) for v in value)
                    return False
                if request.method=='GET':payload=parse_qs(urlsplit(request.url).query)
                else:
                    try:payload=json.loads(raw)
                    except (ValueError,TypeError):payload=parse_qs(raw)
                matched=contains(payload)
                if len(diagnostic['request_shapes'])<30:
                    diagnostic['request_shapes'].append(dict(method=request.method,path=endpoint.path,keys=list(payload)[:30] if isinstance(payload,dict) else [],bytes=len(raw),matches_sql=matched))
                if matched:
                    submission['verified']=True
                    diagnostic['verified_request_path']=endpoint.path
            # SQL requests may originate in the application's worker, which is
            # visible to the browser context but not the Page request stream.
            ctx.on('request',observe_request)
            page.goto(url,timeout=90000)
            try:page.wait_for_load_state('networkidle',timeout=30000)
            except Exception:pass
            try:page.wait_for_selector('.monaco-editor, .CodeMirror, .ace_editor, textarea, div[class*="content___"], .tant-monaco-editor, input[type="password"]',timeout=30000)
            except Exception:pass
            if 'login' in page.url.lower() or page.locator('input[type="password"]').count():
                _ta_login(page,user,password)
                page.goto(url,timeout=90000)
                try:page.wait_for_load_state('networkidle',timeout=20000)
                except Exception:pass
            try:page.wait_for_selector('.monaco-editor, .CodeMirror, .ace_editor, textarea, div[class*="content___"], .tant-monaco-editor',timeout=30000)
            except Exception:raise Error('ThinkingData login/editor readiness timed out; interactive authentication may be required')
            mapped=run.get('provider_route') or {}
            if mapped:
                expected=str(mapped['project'])
                if identity.get('project')!=expected:
                    selector=page.locator('.tant-select-selector-label').first
                    selector.click();page.get_by_text(mapped['project_name'],exact=True).last.click()
                    deadline=time.monotonic()+30
                    while identity.get('project')!=expected and time.monotonic()<deadline:page.wait_for_timeout(500)
                page_text=page.locator('body').inner_text()
                if identity.get('project')!=expected or 'ta.v_event_'+str(mapped['event_project']) not in page_text:
                    raise Error('ThinkingData loaded project/configuration differs from the registered route; not executed')
            injected=page.evaluate('''(sql)=>{
                const same=(v)=>typeof v==='string' && v===sql;
                if(window.monaco?.editor?.getModels?.().length){const m=window.monaco.editor.getModels()[0];m.setValue(sql);return same(m.getValue());}
                const cm=document.querySelector('.CodeMirror')?.CodeMirror;
                if(cm){cm.getDoc().setValue(sql);return same(cm.getValue());}
                const ace=document.querySelector('.ace_editor');
                if(ace&&window.ace){const ed=window.ace.edit(ace);ed.setValue(sql,-1);return same(ed.getValue());}
                const ta=[...document.querySelectorAll('textarea')].find(x=>x.offsetParent!==null);
                if(ta){const setter=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set;setter.call(ta,sql);ta.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:sql}));return same(ta.value);}
                return false;
            }''',run['sql'])
            ok=bool(injected)
            if not ok:
                selectors=['.monaco-editor','.CodeMirror','.ace_editor','textarea','div[class*="content___"]','.tant-monaco-editor']
                editor=None
                for sel in selectors:
                    for i in range(page.locator(sel).count()):
                        candidate=page.locator(sel).nth(i)
                        if candidate.is_visible():editor=candidate;break
                    if editor:break
                if editor is None:raise Error('ThinkingData SQL editor is not visible; not executed')
                editor.click(force=True);page.keyboard.press('Control+A');page.keyboard.press('Backspace');page.wait_for_timeout(500);page.keyboard.insert_text(run['sql']);page.wait_for_timeout(1000)
                observed=page.evaluate('''()=>{
                    const m=window.monaco?.editor?.getModels?.();if(m?.length)return m[0].getValue();
                    const cm=document.querySelector('.CodeMirror')?.CodeMirror;if(cm)return cm.getValue();
                    const ace=document.querySelector('.ace_editor');if(ace&&window.ace)return window.ace.edit(ace).getValue();
                    const ta=[...document.querySelectorAll('textarea')].find(x=>x.offsetParent!==null);return ta?.value||'';
                }''')
                ok=observed==run['sql']
            if not ok:raise Error('ThinkingData SQL injection could not be verified; not executed')
            before_ids=ta_sql_ids(page.locator('body').inner_text())
            diagnostic.update(stage='submission',previous_sql_ids=sorted(before_ids),loaded_project=identity.copy())
            page.locator('button:has-text("Calculate"), button:has-text("计算"), .ant-btn:has-text("计算")').first.click()
            start=time.monotonic();download_btn=None;history_checked=False
            fresh_id=None
            while time.monotonic()-start<180:
                body=page.locator('body').inner_text()
                if any(x in body for x in ['SQLException','Parse exception','mismatched input','cannot be resolved']):raise Error('ThinkingData returned a SQL error; provider payload suppressed')
                new_ids=ta_sql_ids(body)-before_ids
                diagnostic.update(stage='fresh_result',new_sql_ids=sorted(new_ids),request_sql_verified=submission['verified'])
                store.local(run['path']+'/ta-progress.json').write_text(json.dumps(diagnostic,indent=2),encoding='utf-8')
                if len(new_ids)==1 and not history_checked:
                    # A server history record binds the exact submitted SQL and
                    # unique new SQL_ID even when the UI transport is opaque.
                    history_checked=True
                    page.get_by_text('查询历史',exact=True).click()
                    history_deadline=time.monotonic()+15
                    while next(iter(new_ids)) not in history_proofs and time.monotonic()<history_deadline:page.wait_for_timeout(500)
                    page.get_by_text('查询结果',exact=True).click();page.wait_for_timeout(500)
                history_verified=len(new_ids)==1 and next(iter(new_ids)) in history_proofs
                diagnostic['server_history_sql_verified']=history_verified
                if not history_verified or len(new_ids)!=1:
                    page.wait_for_timeout(1000);continue
                fresh_id=next(iter(new_ids))
                for sel in ['button:has-text("Download All")','button:has-text("全量下载")','.ant-btn:has-text("全量下载")','span:has-text("全量下载")','.anticon-download','.anticon-export','.ide-download-btn']:
                    candidate=page.locator(sel).first
                    if candidate.count() and candidate.is_visible():download_btn=candidate;break
                if download_btn:
                    text=''
                    try:text=download_btn.inner_text()
                    except Exception:pass
                    if '下载' not in text and 'Download' not in text:
                        download_btn.click(force=True);page.wait_for_timeout(1000)
                        menu=page.locator('li:has-text("全量下载"), span:has-text("全量下载"), button:has-text("全量下载")').first
                        if menu.count() and menu.is_visible():download_btn=menu
                    diagnostic['stage']='await_download'
                    with page.expect_download(timeout=120000) as info:download_btn.click(force=True)
                    diagnostic['stage']='save_download'
                    info.value.save_as(browser_path(dest))
                    evidence=dict(sql_id=fresh_id,previous_sql_ids=sorted(before_ids),submitted_sql_sha256=hashlib.sha256(run['sql'].encode('utf-8')).hexdigest(),request_sql_verified=submission['verified'],server_history_sql_verified=history_verified,history_proof=history_proofs.get(fresh_id),loaded_project=identity.copy())
                    store.local(run['path']+'/ta-execution.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
                    break
                area=page.locator('.ant-tabs-tabpane-active, .ide-results-area').first
                text=area.inner_text() if area.count() else ''
                if any(x in text for x in ['SQLException','Parse exception','mismatched input','cannot be resolved']):raise Error('ThinkingData returned a SQL error; inspect the Harness run artifact')
                page.wait_for_timeout(3000)
            if not dest.is_file():raise Error('ThinkingData fresh SQL request / new SQL_ID / full download could not be linked; old results rejected')
        except Exception as ex:
            diagnostic['error_class']=type(ex).__name__
            message=str(ex)
            diagnostic['browser_operation']=next((x for x in ('Download.save_as','Download.failure','Locator.click','Page.expect_download') if x in message),'unknown')
            diagnostic['browser_failure_kind']=next((x for x in ('canceled','net::ERR_ABORTED','ENOENT','EBUSY','EPERM','Target page, context or browser has been closed','Timeout') if x in message),'unknown')
            store.local(run['path']+'/ta-diagnostic.json').write_text(json.dumps(diagnostic,indent=2),encoding='utf-8')
            try:page.screenshot(path=str(store.local(run['path']+'/ta-debug.png')),full_page=True)
            except Exception:pass
            try:store.local(run['path']+'/ta-debug.txt').write_text('error_class='+type(ex).__name__+'\nProvider message, URL and page text suppressed.',encoding='utf-8')
            except Exception:pass
            raise
        finally:browser.close()
    if dest.stat().st_size>MAX_BYTES:raise Error('ThinkingData download exceeds 32 MiB')
    data=dest.read_bytes()
    if zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            files=[i for i in z.infolist() if i.filename.lower().endswith('.csv')]
            if len(files)!=1 or files[0].file_size>MAX_BYTES:raise Error('Unsupported or oversized TA archive')
            data=z.read(files[0])
    try:
        reader=csv.reader(io.StringIO(data.decode('utf-8-sig').lstrip('\ufeff')));columns=next(reader);rows=[]
        for row in reader:
            rows.append(row)
            if len(rows)>MAX_ROWS:raise Error('ThinkingData row cap reached; narrow or partition query. Exact-million exports are incomplete.')
    except (UnicodeError,StopIteration):raise Error('ThinkingData did not return a parseable CSV')
    expected_rows=(evidence.get('history_proof') or {}).get('row_count')
    if isinstance(expected_rows,int) and len(rows)!=expected_rows:raise Error('ThinkingData CSV differs from the matched SQL_ID history row count')
    return columns,rows,dict(engine='thinkingdata',capture='fresh full download',provider_cap=1000000,execution=evidence)

def ta_sql_ids(text):
    return set(re.findall(r'SQL[_\s]*ID\s*[:：]\s*([A-Za-z0-9_]+)',text,re.I))

def ta_history_records(payload,sql):
    """Find SQL + query ID in one record, never combine unrelated history rows."""
    out=[]
    def strings(value,depth=0):
        if depth>4:return []
        if isinstance(value,str):
            try:decoded=json.loads(value)
            except (ValueError,TypeError):return [value]
            return [value]+(strings(decoded,depth+1) if isinstance(decoded,dict) else [])
        if isinstance(value,dict):return [s for v in value.values() for s in strings(v,depth+1)]
        return []  # do not merge arrays of different records
    def visit(value):
        if isinstance(value,dict):
            values=strings(value)
            ids={s for s in values if re.fullmatch(r'\d{8}_\d{6}_\d+_[A-Za-z0-9]+',s)}
            if len(ids)==1 and any(s.strip().rstrip(';')==sql.strip().rstrip(';') for s in values):
                out.append(dict(sql_id=next(iter(ids)),sql_sha256=hashlib.sha256(sql.encode()).hexdigest(),project=str(value.get('projectId','')),row_count=value.get('rowTotal')))
            for v in value.values():visit(v)
        elif isinstance(value,list):
            for v in value:visit(v)
    visit(payload)
    return out
