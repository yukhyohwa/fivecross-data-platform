"""Query lifecycle. External repositories are inputs, never runtime directories."""
from __future__ import annotations
import csv
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import signal
import sys
import threading
import uuid
from datetime import date
from .routing import validate_identity, validate_tables
from .core import Error, now, safe_path, blocked

METHOD_FIELDS = ('objective','approach','grain_identity','source_routing','parameters_windows','transformations','exclusions_currency','verification','caveats','rerun_instructions')
MAX_ROWS = 100000
MAX_BYTES = 32 * 1024 * 1024
TIMEOUT = 180
BACKUP_SUFFIXES=('.csv','.csv.gz','.tsv','.parquet','.sqlite','.sqlite3','.db','.xlsx')
FUNCTIONS = set('COUNT SUM AVG MIN MAX COUNT_IF EXISTS COALESCE NULLIF CAST TRY_CAST ROUND ABS FLOOR CEIL CEILING LOWER UPPER LENGTH CHAR_LENGTH TRIM LTRIM RTRIM SUBSTRING CONCAT CONCAT_WS REPLACE SPLIT_PART DATE DATE_TRUNC DATE_ADD DATE_SUB DATEDIFF DATE_DIFF EXTRACT STRFTIME STRPTIME TRY_STRPTIME ROW_NUMBER RANK DENSE_RANK LAG LEAD FIRST_VALUE LAST_VALUE IF CASE IFNULL ISNULL ARRAY_AGG ARRAY_LENGTH CARDINALITY APPROX_DISTINCT STDDEV STDDEV_SAMP VARIANCE POWER SQRT MOD GREATEST LEAST CURRENT_DATE CURRENT_TIMESTAMP CURRENT_TIMEZONE TIMESTAMP_TO_STR TIME_TO_STR'.split())
COMPARISON_ALIASES = {
    'avg_daily_dau': 'avg_dau', 'daily_avg_dau': 'avg_dau',
    'avg_daily_nuu': 'avg_nuu', 'daily_avg_nuu': 'avg_nuu',
    **{f'{currency}_revenue': f'revenue_{currency}' for currency in ('usd', 'cny', 'jpy', 'krw', 'twd')},
}

def _calendar_date(node):
    from sqlglot import exp

    if isinstance(node, exp.Cast) and node.is_type('DATE'):
        value = node.this
    elif isinstance(node, exp.Date) and not (node.args.get('zone') or node.expressions):
        value = node.this
    else:
        return None
    if not isinstance(value, exp.Literal) or not value.is_string:
        return None
    if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value.this):
        return None
    try:
        return date.fromisoformat(value.this)
    except ValueError:
        return None

def _validate_calendar_series(node):
    from sqlglot import exp

    start = _calendar_date(node.args.get('start'))
    end = _calendar_date(node.args.get('end'))
    step = node.args.get('step')
    if (node.args.get('is_end_exclusive') or not start or not end
            or not 1 <= (end - start).days + 1 <= MAX_ROWS
            or not isinstance(step, exp.Interval) or not isinstance(step.this, exp.Literal)
            or step.this.this != '1' or not isinstance(step.args.get('unit'), exp.Var)
            or step.args['unit'].name.upper() != 'DAY'):
        raise Error("本地 GENERATE_SERIES 需要有效的固定起止日期和 INTERVAL '1 day'，最多生成 "
                    f"{MAX_ROWS} 天。")

def validate_sql(sql, source, *, repair_local_dates=False):
    import sqlglot
    from sqlglot import exp
    if not isinstance(sql,str) or not sql.strip() or len(sql)>60000:
        raise Error('SQL must contain 1–60000 characters')
    if re.search(r'\$\{[^}]*\}',sql):
        raise Error('SQL contains parameter macros (${...}); the executor does not expand them. Use explicit date literals for the disclosed window')
    dialect={'local':'duckdb','thinkingdata':'trino','odps':'hive','hologres':'postgres'}.get(source)
    if dialect is None:raise Error('Unknown query source')
    try:trees=sqlglot.parse(sql,read=dialect)
    except Exception:raise Error('SQL parse failed; expand library macros before running')
    if len(trees)!=1 or not isinstance(trees[0],(exp.Select,exp.Union,exp.Intersect,exp.Except)):
        raise Error('Exactly one read-only SELECT is required')
    tree=trees[0]
    forbidden={'Insert','Update','Delete','Merge','Create','Drop','Alter','Command','Copy','Attach','Detach','Pragma','Into','Lock','Transaction','Commit','Rollback','Execute','Grant','Revoke','Use','Set','LoadData','Export','Install','Load','Dot'}
    for node in tree.walk():
        if (source=='thinkingdata' and isinstance(node,exp.Dot)
                and isinstance(node.this,exp.Identifier) and isinstance(node.expression,exp.Identifier)):
            enclosing_lambda=node.find_ancestor(exp.Lambda)
            if enclosing_lambda and any(arg.name==node.this.name for arg in enclosing_lambda.expressions):
                continue
        if type(node).__name__ in forbidden:raise Error('SQL operation is not permitted')
        if isinstance(node,exp.Func):
            if source=='thinkingdata' and isinstance(node,exp.GenerateSeries):
                start,end,step=(node.args.get(key) for key in ('start','end','step'))
                if (isinstance(start,exp.Literal) and start.is_int and start.this=='0'
                        and isinstance(end,exp.Literal) and end.is_int and 0<=int(end.this)<365
                        and (step is None or isinstance(step,exp.Literal) and step.is_int and step.this=='1')):
                    continue
                raise Error('数数 SEQUENCE 只允许生成 D0–D364 范围内的固定日龄序列。')
            if source == 'local':
                if isinstance(node, exp.GenerateSeries):
                    _validate_calendar_series(node)
                    continue
                # Unnest only a calendar that is independently validated during this walk.
                if isinstance(node, exp.Explode) and isinstance(node.this, exp.GenerateSeries) and not node.expressions:
                    continue
                if isinstance(node, exp.Unnest) and len(node.expressions) == 1 and isinstance(node.expressions[0], exp.GenerateSeries):
                    continue
            name=node.name.upper() if isinstance(node,exp.Anonymous) else node.sql_name().upper()
            if name in {'AND','OR','NOT','IN','LIKE','IS','BETWEEN','CASE','WHEN','ELSE'}:continue
            if name not in FUNCTIONS and not (source == 'thinkingdata'
                                               and name in {'JSON_EXTRACT_SCALAR', 'REGEXP_EXTRACT', 'TRY', 'ANY_VALUE', 'ARBITRARY', 'IS_FINITE',
                                                            'REDUCE', 'FILTER', 'ANY_MATCH', 'ARRAY_ANY', 'UNNEST', 'ARRAY', 'TYPEOF', 'TYPE_OF',
                                                            'JSON_PARSE', 'PARSE_JSON', 'ELEMENT_AT', 'REGEXP_LIKE'}):
                raise Error('Function is not in the read-only allowlist: '+name)
    ctes={x.alias_or_name.lower() for x in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this,exp.Identifier):
            if source == 'local' and isinstance(table.this, exp.GenerateSeries) and not (table.catalog or table.db):
                continue
            raise Error('Table functions and file paths are forbidden')
        if source=='local' and (table.catalog or table.db or table.name.lower() not in ctes|{'input'}):
            raise Error('Local SQL can reference only the selected asset as input')
    if source=='local':
        import duckdb

        if repair_local_dates:
            # SQLGlot parses DATE(value, '+1 day') as a time-zone expression.
            # Translate only literal day modifiers before serializing to DuckDB.
            changed=False
            for node in reversed(list(tree.find_all(exp.Date))):
                modifier=node.args.get('zone')
                if modifier is None and not node.args.get('expressions'):
                    continue
                if not isinstance(modifier,exp.Literal) or not modifier.is_string:
                    return validate_sql(sql,source)
                match=re.fullmatch(r'([+-])\s*(\d+)\s+days?',modifier.this.strip(),re.I)
                if not match or node.args.get('expressions'):
                    return validate_sql(sql,source)
                operator=exp.Add if match[1]=='+' else exp.Sub
                node.replace(operator(this=exp.cast(node.this.copy(),'DATE'),expression=exp.Literal.number(match[2])))
                changed=True
            if changed:
                return validate_sql(tree.sql(dialect='duckdb'),source)
        try:
            with duckdb.connect(':memory:',config={'enable_external_access':'false'}) as conn:
                statements=conn.extract_statements(sql)
        except duckdb.ParserException as ex:
            if 'Wrong number of arguments provided to DATE function' in str(ex):
                raise Error("本地 DuckDB 的 DATE() 只接受一个参数。加一天请用 CAST(日期 AS DATE) + 1。") from ex
            raise Error('本地 DuckDB 无法解析这条 SQL。请检查日期写法、函数和括号。') from ex
        if len(statements)!=1 or statements[0].type!=duckdb.StatementType.SELECT:
            raise Error('本地 DuckDB 只允许执行一条只读 SELECT。')
    return sql

class Queries:
    def __init__(self,store):
        self.store=store
        self.lock=threading.RLock()
        self.active=set()
        self.processes={}

    def stop(self,rid):
        with self.lock:
            run=self.get(rid)
            if run['state'] not in ('queued','running'):
                return run
            cloud_pending=False
            if run.get('query_run_id'):
                cloud_pending=bool(self.stop(run['query_run_id']).get('remote_may_be_running'))
            if run.get('schema_probe_run_id'):
                cloud_pending |= bool(self.stop(run['schema_probe_run_id']).get('remote_may_be_running'))
            for item in run.get('comparison_results',[]):
                if item.get('status') not in ('queued','running') or not item.get('run_id'):
                    continue
                child=self.stop(item['run_id'])
                cloud_pending |= bool(child.get('remote_may_be_running'))
                item.update(status=child['state'],query_run_id=child.get('query_run_id'),
                            message=child.get('error'))
            proc=self.processes.get(rid)
            if proc is not None and proc.poll() is None:
                cloud_pending |= run.get('source')!='local'
                self._kill_worker(proc)
            message='已停止等待，远端查询可能仍在运行。' if cloud_pending else '已停止查询。'
            run.update(state='stopped',status='stopped',error=message,finished_at=now(),
                       remote_may_be_running=cloud_pending)
            self.save(run)
            return run

    @staticmethod
    def _kill_worker(proc):
        if os.name=='nt':
            result=subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if result.returncode and proc.poll() is None:
                proc.kill()
        elif proc.poll() is None:
            try:os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:pass

    def recover_interrupted_runs(self):
        # Old running jobs cannot be trusted after process restart.
        for r in self.store.records('run'):
            if r.get('state') in ('queued','running'):
                r.update(state='failed',status='failed',error_code='run_interrupted',
                         error='Harness restarted; submit a fresh run',finished_at=now())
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
        if not a['path'].lower().endswith(BACKUP_SUFFIXES):raise Error('Unsupported backup format')
        p=safe_path(s['root'],a['path']);st=p.stat()
        if st.st_size!=a['size'] or st.st_mtime_ns!=a['mtime_ns']:raise Error('Backup changed; rescan before querying',409)
        if st.st_size>128*1024*1024:raise Error('Interactive backup input limit is 128 MiB; choose a smaller partition')
        return a,p
    def worksheets(self,aid):
        from .excel import excel_sheets
        _,path=self.asset(aid)
        if path.suffix.lower()!='.xlsx':raise Error('只能为 Excel 工作簿读取工作表。')
        return excel_sheets(path)
    def external_context(self, value):
        if not isinstance(value, dict) or value.keys() - {'task_id', 'question', 'scope', 'references'}:
            raise Error('Invalid external_context')
        task_id = self.store.text_field(value, 'task_id')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', task_id):
            raise Error('Invalid external_context task_id')
        context = dict(task_id=task_id, question=self.store.text_field(value, 'question'))
        if 'scope' in value:
            context['scope'] = self.store.text_field(value, 'scope', False)
        references = value.get('references', [])
        if not isinstance(references, list) or len(references) > 30:
            raise Error('Invalid external_context references')
        context['references'] = []
        for reference in references:
            if not isinstance(reference, dict) or reference.keys() - {'path', 'sha256'}:
                raise Error('Invalid external_context reference')
            path = self.store.text_field(reference, 'path')
            if len(path) > 1024:
                raise Error('Invalid external_context reference path')
            entry = dict(path=path)
            if 'sha256' in reference:
                checksum = self.store.text_field(reference, 'sha256')
                if not re.fullmatch(r'[A-Fa-f0-9]{64}', checksum):
                    raise Error('Invalid external_context reference sha256')
                entry['sha256'] = checksum.lower()
            context['references'].append(entry)
        return context

    def submit(self,d):
        source=d.get('source');sql=validate_sql(d.get('sql'),source)
        trial=None
        if d.get('trial_review_id'):
            from .curation import sql_trial
            template=sql_trial(self.store,self.store.text_field(d,'trial_review_id'))
            if any((d.get(key) or '')!=value for key,value in template['route'].items()):
                raise Error('试跑须沿用入库 SQL 的连接、项目和数据范围。更换范围前请解除试跑关联。',409)
            trial=dict(review_id=template['review_id'],revision=template['revision'],
                       sha256=template['sha256'],sql_changed=sql.strip()!=template['sql'].strip())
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
        worksheet=d.get('worksheet','')
        if not isinstance(worksheet,str) or len(worksheet)>31:raise Error('无效的 Excel 工作表名称。')
        if source=='local' and p.suffix.lower()=='.xlsx':
            from .excel import select_excel_sheet
            worksheet=select_excel_sheet(self.worksheets(aid),worksheet)
        title=self.store.text_field(d,'title',False) or 'Adhoc query'
        r=dict(title=title,source=source,adapter=adapter,region=region,project=project,asset_id=aid,sqlite_table=table,sql=sql,provenance=provenance,state='queued',created_at=now(),validation=None)
        if worksheet:
            r['worksheet']=worksheet
        r.update({k:d.get(k,'') for k in ('game','version','category')})
        r.update(provider_route=mapping,auto=bool(d.get('auto')),ai=ai_metadata)
        if trial:
            r['knowledge_trial']=trial
        if 'external_context' in d:
            r['external_context'] = self.external_context(d['external_context'])
        return self._enqueue(r)
    def _enqueue(self,r):
        with self.lock:
            if len(self.active)>=2:raise Error('Two queries already running; wait for completion',429)
            rid=uuid.uuid4().hex;rel='workspace/adhoc/runs/'+rid
            self.store.local(rel).mkdir(parents=True)
            r.update(id=rid,path=rel)
            if 'sql' in r:
                self.store.local(rel+'/query.sql').write_text(r['sql'],encoding='utf-8')
            self.save(r);self.active.add(rid)
            threading.Thread(target=self.execute,args=(rid,),daemon=True).start()
            return r
    def execute(self,rid):
        r=self.get(rid)
        try:
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONUNBUFFERED='1',HARNESS_ROOT=str(self.store.root),PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            runtime=self.store.local('.harness/runtime');runtime.mkdir(parents=True,exist_ok=True)
            # Preserve the OS identity/credential-store location. Only temporary
            # files belong in the Harness runtime; remapping APPDATA loses CLI auth.
            env.update(TMP=str(runtime),TEMP=str(runtime),TMPDIR=str(runtime))
            with self.lock:
                if self.get(rid)['state']=='stopped':
                    return
                r.update(state='running',started_at=now());self.save(r)
                proc=subprocess.Popen([sys.executable,'-B','-m','harness.worker',rid],cwd=self.store.root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=os.name!='nt')
                self.processes[rid]=proc
            timeout=3600 if r.get('source')=='thinkingdata' else TIMEOUT
            try:proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self._kill_worker(proc)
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
            with self.lock:
                if self.get(rid)['state']!='stopped':
                    self.save(r)
                self.active.discard(rid)
                self.processes.pop(rid,None)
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
    def combine_comparison(self, run, results, projected=None, shared_aliases=None):
        """Attach a CSV to the ordinary run, preserving the child result columns and provenance."""
        import io

        headers = ['游戏', '地区／版本', '数据源', '执行项目', '状态']
        columns = []
        sources = []
        schemas = set()
        aliases = {**COMPARISON_ALIASES, **(shared_aliases or {})}
        for child in results:
            if projected is not None:
                fieldnames=list(projected[child['query_run_id']])
                columns.extend(field for field in fieldnames if field not in columns)
                sources.append(None)
                continue
            if child.get('query_run_id') and child['status'] == 'completed':
                _, path = self.result(child['query_run_id'])
                with path.open(encoding='utf-8-sig', newline='') as stream:
                    fieldnames = next(csv.reader(stream))
                if len(set(fieldnames)) != len(fieldnames):
                    raise Error('子查询返回重复列名，请在子查询结果中查看各列')
                names = [aliases.get(field.lower(), field) for field in fieldnames]
                if len(set(names)) != len(names):
                    names = fieldnames
                schemas.add(frozenset(names))
                columns.extend(field for field in names if field not in columns)
                sources.append((path, dict(zip(fieldnames, names))))
            else:
                sources.append(None)
        output_columns = headers + [f'结果 · {column}' if column in headers else column for column in columns]
        if len(output_columns) != len(set(output_columns)):
            raise Error('子查询使用了冲突的列名，请在子查询结果中查看各列')
        buffer = io.StringIO(newline='')
        writer = csv.writer(buffer)
        writer.writerow(output_columns)
        count = 0
        for child, source in zip(results, sources):
            route = child['route']
            prefix = [route.get(key, '') for key in ('game','version','source','project')]
            if route.get('edition'):
                prefix[1] = f"{prefix[1]} / {route['edition'].upper()}"
            if projected is not None:
                row=projected[child['query_run_id']]
                writer.writerow([*prefix, '可比较', *(row.get(field, '') for field in columns)])
                count += 1
                continue
            if source:
                path, aliases = source
                with path.open(encoding='utf-8-sig', newline='') as stream:
                    found = False
                    for row in csv.DictReader(stream):
                        found = True
                        values = {label: row.get(field, '') for field, label in aliases.items()}
                        writer.writerow([*prefix, '已取得', *(values.get(field, '') for field in columns)])
                        count += 1
                        if count > MAX_ROWS or buffer.tell() > MAX_BYTES:
                            raise Error('跨游戏结果超过导出上限，请直接查看各子查询结果')
                if found:
                    continue
            message = child.get('message') or '查询成功，结果为空'
            writer.writerow([*prefix, message, *[''] * len(columns)])
            count += 1
        raw = buffer.getvalue().encode('utf-8-sig')
        if len(raw) > MAX_BYTES:
            raise Error('跨游戏结果超过导出上限，请直接查看各子查询结果')
        self.store.local(run['path']+'/result.csv').write_bytes(raw)
        return dict(row_count=count, columns=output_columns, sha256=hashlib.sha256(raw).hexdigest(),
                    bytes=len(raw), finished_at=now(), validation=None, project='跨游戏',
                    comparison_schema_mismatch=len(schemas)>1)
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
