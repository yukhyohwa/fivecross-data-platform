"""Query lifecycle. External repositories are inputs, never runtime directories."""
from __future__ import annotations
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import uuid
from .routing import validate_identity, validate_tables
from .core import Error, now, safe_path, blocked

METHOD_FIELDS = ('objective','approach','grain_identity','source_routing','parameters_windows','transformations','exclusions_currency','verification','caveats','rerun_instructions')
MAX_ROWS = 100000
MAX_BYTES = 32 * 1024 * 1024
TIMEOUT = 180
FUNCTIONS = set('COUNT SUM AVG MIN MAX COUNT_IF EXISTS COALESCE NULLIF CAST TRY_CAST ROUND ABS FLOOR CEIL CEILING LOWER UPPER LENGTH CHAR_LENGTH TRIM LTRIM RTRIM SUBSTRING CONCAT CONCAT_WS REPLACE SPLIT_PART DATE DATE_TRUNC DATE_ADD DATE_SUB DATEDIFF DATE_DIFF EXTRACT STRFTIME STRPTIME TRY_STRPTIME ROW_NUMBER RANK DENSE_RANK LAG LEAD FIRST_VALUE LAST_VALUE IF CASE IFNULL ISNULL ARRAY_AGG ARRAY_LENGTH CARDINALITY APPROX_DISTINCT STDDEV STDDEV_SAMP VARIANCE POWER SQRT MOD GREATEST LEAST CURRENT_DATE CURRENT_TIMESTAMP CURRENT_TIMEZONE TIMESTAMP_TO_STR TIME_TO_STR'.split())

def validate_sql(sql, source):
    import sqlglot
    from sqlglot import exp
    if not isinstance(sql,str) or not sql.strip() or len(sql)>60000:
        raise Error('SQL must contain 1–60000 characters')
    dialect={'local':'duckdb','thinkingdata':'trino','odps':'hive','hologres':'postgres'}.get(source)
    if dialect is None:raise Error('Unknown query source')
    try:trees=sqlglot.parse(sql,read=dialect)
    except Exception:raise Error('SQL parse failed; expand library macros before running')
    if len(trees)!=1 or not isinstance(trees[0],(exp.Select,exp.Union,exp.Intersect,exp.Except)):
        raise Error('Exactly one read-only SELECT is required')
    tree=trees[0]
    forbidden={'Insert','Update','Delete','Merge','Create','Drop','Alter','Command','Copy','Attach','Detach','Pragma','Into','Lock','Transaction','Commit','Rollback','Execute','Grant','Revoke','Use','Set','LoadData','Export','Install','Load','Dot'}
    for node in tree.walk():
        if type(node).__name__ in forbidden:raise Error('SQL operation is not permitted')
        if isinstance(node,exp.Func):
            name=node.name.upper() if isinstance(node,exp.Anonymous) else node.sql_name().upper()
            if name in {'AND','OR','NOT','IN','LIKE','IS','BETWEEN','CASE','WHEN','ELSE'}:continue
            if name not in FUNCTIONS:raise Error('Function is not in the read-only allowlist: '+name)
    ctes={x.alias_or_name.lower() for x in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this,exp.Identifier):raise Error('Table functions and file paths are forbidden')
        if source=='local' and (table.catalog or table.db or table.name.lower() not in ctes|{'input'}):
            raise Error('Local SQL can reference only the selected asset as input')
    return sql

class Queries:
    def __init__(self,store):
        self.store=store
        self.lock=threading.RLock()
        self.active=set()
        # Old running jobs cannot be trusted after process restart.
        for r in store.records('run'):
            if r.get('state') in ('queued','running'):
                r.update(state='failed',status='failed',error='Harness restarted; submit a fresh run',finished_at=now())
                self.save(r)
    def save(self,r):
        self.store.local(r['path']+'/run.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
        return self.store.save('run',r)
    def get(self,rid):return self.store.record(rid,'run')
    def sources(self):
        from .connectors import public_sources
        return public_sources(self.store.root)
    def asset(self,aid):
        a=self.store.asset(aid);s=self.store.source(a['source'])
        if s.get('role')!='backup' or any(blocked(p) for p in Path(a['path']).parts):raise Error('Select a registered backup data asset')
        if not a['path'].lower().endswith(('.csv','.csv.gz','.tsv','.parquet','.sqlite','.sqlite3','.db')):raise Error('Unsupported backup format')
        p=safe_path(s['root'],a['path']);st=p.stat()
        if st.st_size!=a['size'] or st.st_mtime_ns!=a['mtime_ns']:raise Error('Backup changed; rescan before querying',409)
        if st.st_size>128*1024*1024:raise Error('Interactive backup input limit is 128 MiB; choose a smaller partition')
        return a,p
    def submit(self,d):
        source=d.get('source');sql=validate_sql(d.get('sql'),source)
        mapping=validate_identity(self.store.root,d)
        validate_tables(sql,d,mapping)
        ai_metadata=self.ai.execution_metadata(d) if d.get('draft_id') else None
        region=d.get('region','');project=d.get('project','');aid=d.get('asset_id','')
        if source=='local':
            a,p=self.asset(aid);region='local';project='backup';provenance={k:a[k] for k in ('id','source','path','size','mtime_ns')}
        else:
            choices=self.sources()
            if not any(s['source']==source and s['region']==region and s['project']==project for s in choices):raise Error('Choose an explicitly configured source, region and project')
            provenance=None
        adapter=next((s.get('adapter') for s in self.sources() if s['source']==source and s.get('region')==region and s.get('project')==project),None)
        table=d.get('sqlite_table','')
        if not isinstance(table,str) or len(table)>200:raise Error('Invalid SQLite table')
        title=self.store.text_field(d,'title',False) or 'Adhoc query'
        with self.lock:
            if len(self.active)>=2:raise Error('Two queries already running; wait for completion',429)
            rid=uuid.uuid4().hex;rel='workspace/adhoc/runs/'+rid
            self.store.local(rel).mkdir(parents=True)
            r=dict(id=rid,path=rel,title=title,source=source,adapter=adapter,region=region,project=project,asset_id=aid,sqlite_table=table,sql=sql,provenance=provenance,state='queued',created_at=now(),validation=None)
            r.update({k:d.get(k,'') for k in ('game','version','category')})
            r['provider_route']=mapping
            r['auto']=bool(d.get('auto'))
            r['ai']=ai_metadata
            self.store.local(rel+'/query.sql').write_text(sql,encoding='utf-8')
            self.save(r);self.active.add(rid)
            threading.Thread(target=self.execute,args=(rid,),daemon=True).start()
            return r
    def execute(self,rid):
        r=self.get(rid)
        try:
            r.update(state='running',started_at=now());self.save(r)
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUNBUFFERED='1',HARNESS_ROOT=str(self.store.root),PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            runtime=self.store.local('.harness/runtime');runtime.mkdir(parents=True,exist_ok=True)
            # Preserve the OS identity/credential-store location. Only temporary
            # files belong in the Harness runtime; remapping APPDATA loses CLI auth.
            env.update(TMP=str(runtime),TEMP=str(runtime),TMPDIR=str(runtime))
            proc=subprocess.Popen([sys.executable,'-B','-m','harness.worker',rid],cwd=self.store.root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            timeout=3600 if r.get('source')=='thinkingdata' else TIMEOUT
            try:proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                if os.name=='nt':subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                else:proc.kill()
                proc.wait();raise
            receipt=self.store.local(r['path']+'/receipt.json')
            if proc.returncode or not receipt.is_file():raise Error('Worker failed; no verified fresh result')
            data=json.loads(receipt.read_text(encoding='utf-8'))
            if not data.get('ok'):raise Error(data.get('error','Query failed'))
            result=self.store.local(r['path']+'/result.csv')
            if result.stat().st_size>MAX_BYTES:raise Error('Result exceeds size limit')
            raw=result.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=data['sha256']:raise Error('Result checksum mismatch')
            with result.open(encoding='utf-8-sig',newline='') as f:
                reader=csv.reader(f);headers=next(reader);count=sum(1 for _ in reader)
            if count!=data['row_count'] or count>MAX_ROWS:raise Error('Result row count mismatch or cap exceeded')
            r.update(state='completed',row_count=count,columns=headers,sha256=data['sha256'],bytes=len(raw),finished_at=now(),receipt=data)
        except subprocess.TimeoutExpired:r.update(state='failed',error=f'Execution exceeded {timeout} seconds; local worker stopped. Cloud job may require provider cancellation.',finished_at=now())
        except Error as e:r.update(state='failed',error=str(e),finished_at=now())
        except Exception:r.update(state='failed',error='Execution or artifact verification failed',finished_at=now())
        finally:
            self.save(r)
            with self.lock:self.active.discard(rid)
    def result(self,rid):
        r=self.get(rid)
        if r['state']!='completed':raise Error('No completed result',409)
        p=self.store.local(r['path']+'/result.csv')
        if hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:raise Error('Result changed after completion',409)
        return r,p
    def preview(self,rid):
        r,p=self.result(rid)
        with p.open(encoding='utf-8-sig',newline='') as f:
            reader=csv.reader(f);columns=next(reader);rows=[]
            for _,row in zip(range(100),reader):rows.append(row)
        return dict(columns=columns,rows=rows,total=r['row_count'],preview_limit=100,download='/api/runs/'+rid+'/download')
    def validate(self,rid,d):
        with self.lock:
            r,p=self.result(rid)
            if d.get('confirmed') is not True:raise Error('Explicit user confirmation is required')
            reviewer=self.store.text_field(d,'reviewer');note=self.store.text_field(d,'note')
            r['validation']=dict(reviewer=reviewer,note=note,at=now(),result_sha256=r['sha256'],meaning='User attestation, not automatic business verification')
            return self.save(r)
    def promote(self,rid,d):
        with self.lock:
            r,p=self.result(rid)
            if not r.get('validation') or r['validation']['result_sha256']!=r['sha256']:raise Error('User validation of this result is required before method promotion',409)
            method={k:self.store.text_field(d,k) for k in METHOD_FIELDS}
            title=self.store.text_field(d,'title');cid=uuid.uuid4().hex;rel='workspace/cases/'+cid
            self.store.local(rel).mkdir(parents=True)
            # Deliberately omit SQL, raw rows, current conclusions, credential config and source files.
            text='# '+title+'\n\nReusable methodology; local candidate only. Not installed in external Cases.\n\n'+''.join('## '+k.replace('_',' ').title()+'\n'+v+'\n\n' for k,v in method.items())
            text+='## Evidence boundary\nValidated run reference: '+rid+'. Current results remain in adhoc and are not bundled. Review these instructions for personal identifiers before installation.\n'
            self.store.local(rel+'/README.md').write_text(text,encoding='utf-8')
            obj=dict(id=cid,path=rel,run_id=rid,created_at=now(),method=method,title=title,installed=False)
            self.store.local(rel+'/manifest.json').write_text(json.dumps(dict(id=cid,run_id=rid,files=['README.md'],includes_results=False,installed=False),indent=2),encoding='utf-8')
            return self.store.save('method_case',obj)
