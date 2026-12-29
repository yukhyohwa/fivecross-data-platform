"""Narrow connectors; no imports or runtime writes in the legacy client/platform.
ThinkingData China and overseas both use AE CLI argv execution. Only complete
CSV artifacts are accepted, never intercepted previews or browser UI state.
"""
import csv
import io
import json
import os
import re
from pathlib import Path
import time
import gzip
import shutil
import subprocess
from urllib.parse import urlsplit
from .core import Error
from .query import MAX_ROWS, MAX_BYTES

CLOUD_PREFIXES=('ALIYUN_','HOLO_','ALI_USER_','ALI_PASS_')
PREFIXES=(*CLOUD_PREFIXES,'THINKINGDATA_')
CLI_HOST_FIELDS={
    'global': ('THINKINGDATA_CLI_HOST', 'host'),
    'china': ('THINKINGDATA_CLI_HOST_CN', 'chinaHost'),
}

def cli_command(e):
    return e.get('THINKINGDATA_CLI_COMMAND') or 'ae-cli.cmd'

def credentials(root):
    from dotenv import dotenv_values
    cfg=json.loads((Path(root)/'config.json').read_text(encoding='utf-8'))
    values={}
    # Read only, never import external code or copy its sessions/configuration.
    for filename in cfg.get('query_credentials_readonly',[]):
        p=Path(filename)
        if p.is_file():values.update({k:v for k,v in dotenv_values(p,interpolate=False).items() if k.startswith(CLOUD_PREFIXES) and v})
    p=Path(root)/'.env'
    if p.is_file():values.update({k:v for k,v in dotenv_values(p,interpolate=False).items() if k.startswith(PREFIXES) and v})
    values.update({k:v for k,v in os.environ.items() if k.startswith(PREFIXES)})
    return values

def public_sources(root):
    e=credentials(root);out=[dict(source='local',region='local',project='backup',configured=True)]
    from .routing import mappings
    routes=mappings(Path(root))
    command=cli_command(e)
    executable=shutil.which(command) or Path(command).is_file()
    cli_available={region:bool(executable and cli_host(root,e,region)) for region in CLI_HOST_FIELDS}
    cli_project=e.get('THINKINGDATA_PROJECT_ID') or os.environ.get('THINKINGDATA_PROJECT_ID')
    if cli_project and cli_project.isdigit():
        out.append(dict(source='thinkingdata',adapter='cli',region='global',project=cli_project,configured=cli_available['global']))
    for route in routes:
        if route.get('source')=='thinkingdata' and route.get('region') in ('global','china'):
            region=route['region'];project=str(route['project'])
            item = next((s for s in out if s['source']=='thinkingdata' and s['region']==region and s['project']==project), None)
            if item is None:
                item = dict(source='thinkingdata',adapter='cli',region=region,project=project,configured=cli_available[region])
                out.append(item)
            if route.get('product_id'):
                item['display_name']='共享项目 19 · 按产品筛选'
            else:
                item.update({key: route[key] for key in ('game','version','project_name','display_name') if key in route})
    for region,suffix,ak in [('china','CN','CN'),('global','GLOBAL','OVERSEAS')]:
        project=e.get('ALIYUN_PROJECT_'+suffix,'')
        if project and not project.startswith('your_'):
            out.append(dict(source='odps',region=region,project=project,configured=bool(e.get('ALIYUN_AK_'+ak) and e.get('ALIYUN_SK_'+ak))))
        host=e.get('HOLO_HOST_'+suffix,'')
        if host and not host.startswith('your_'):
            out.append(dict(source='hologres',region=region,project=e.get('HOLO_DB_'+suffix,'online'),configured=bool(e.get('ALIYUN_AK_'+ak) and e.get('ALIYUN_SK_'+ak))))
    return out

def cli_host(root,e,region):
    """Read the platform host, with support for explicitly configured JSON."""
    if region not in CLI_HOST_FIELDS:
        raise Error('ThinkingData CLI region must be china or global')
    override, field=CLI_HOST_FIELDS[region]
    host=e.get(override)
    if not host and e.get('THINKINGDATA_CLI_CONFIG'):
        root=Path(root)
        config_path=root/e['THINKINGDATA_CLI_CONFIG']
        if not config_path.is_file():
            return None
        try:
            config=json.loads(config_path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError) as ex:
            raise Error('Cannot read the shared ThinkingData AE CLI configuration') from ex
        if not isinstance(config,dict):
            raise Error('Invalid shared ThinkingData AE CLI configuration')
        host=config.get(field)
    if not host:
        return None
    try:
        url=urlsplit(host) if isinstance(host,str) else None
        if url and url.scheme in ('http','https') and url.hostname and not url.username and not url.password:
            return host
    except ValueError:
        pass
    raise Error(f'Invalid ThinkingData CLI host for {region}')

def cli_status(root,region='global'):
    """Report configured CLI without exposing auth material or probing business data."""
    e=credentials(root); cmd=cli_command(e)
    found=shutil.which(cmd) or (cmd if Path(cmd).is_file() else '')
    from .routing import mappings
    project_configured=any(r.get('source')=='thinkingdata' and r.get('region')==region for r in mappings(Path(root)))
    if region=='global':
        project_configured=project_configured or bool(e.get('THINKINGDATA_PROJECT_ID'))
    return {'adapter':'cli','region':region,'host':cli_host(root,e,region),'command':cmd,'available':bool(found),'authenticated':None,'project_configured':project_configured,'note':'Authentication is owned by AE CLI; no token is returned'}

SQL_ERROR = re.compile(r"(?i)(cannot be resolved|mismatched|must be (a|an) |cannot be applied|not found|does not exist|type mismatch|unexpected parameters|expression .* must|line \d+:\d+|syntax error|ambiguous|invalid)")
SECRET_LIKE = re.compile(r"(?i)(https?://|bearer\s|token|secret|password|api[_-]?key|access[_-]?key|authorization|sk-[\w-]{8,})")


def remote_sql_reason(response):
    """Return a bounded, secret-free Trino parse/type error from the remote run, or ''.

    Only SQL-semantic failures qualify (column/type resolution etc.). Anything that
    looks like a URL or credential is dropped; text is capped at 240 characters.
    """
    meta = (response or {}).get('meta') or {}
    error = meta.get('error') or (response or {}).get('error') or {}
    if str(error.get('code', '')) != 'QUERY_FAILED':
        return ''
    message = ' '.join(str(error.get('message', '')).split())
    if not message or SECRET_LIKE.search(message) or not SQL_ERROR.search(message):
        return ''
    return message[:240]


def thinkingdata_cli_query(store,run,e):
    """Run AE CLI with argv only and capture every artifact under this Harness run."""
    project=str(run.get('project',''))
    if not project.isdigit() or int(project)<=0: raise Error('ThinkingData CLI requires an explicit positive project ID')
    region=run['region']
    host=cli_host(store.root,e,region)
    if not host:raise Error(f'ThinkingData CLI host for {region} is missing in the shared ae.config.json')
    command=cli_command(e)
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
    def call(args):
        try:p=subprocess.run([*base_cmd,*args],cwd=str(run_dir),capture_output=True,timeout=120)
        except (OSError,subprocess.TimeoutExpired) as ex: raise Error('ThinkingData CLI unavailable or timed out') from ex
        stdout=(p.stdout or b'').decode('utf-8','replace') if isinstance(p.stdout,(bytes,bytearray)) else (p.stdout or '')
        stderr=(p.stderr or b'').decode('utf-8','replace') if isinstance(p.stderr,(bytes,bytearray)) else (p.stderr or '')
        (run_dir/'cli.stdout').write_text(stdout[:20000],encoding='utf-8');(run_dir/'cli.stderr').write_text(stderr[:20000],encoding='utf-8')
        response=None
        # Some CLI paths emit the JSON envelope on stderr (stdout empty) and may
        # prefix banner lines or trail crash noise; parse the first JSON object.
        for blob in (stdout,stderr):
            text=(blob or '').strip();start=text.find('{')
            if start<0:continue
            try:
                obj,_=json.JSONDecoder().raw_decode(text[start:])
            except ValueError:continue
            if isinstance(obj,dict):response=obj;break
        if response is None:raise Error('ThinkingData CLI returned invalid JSON')
        if p.returncode or response.get('ok') is not True:
            error=response.get('error') or {}
            code=str(error.get('code','UNKNOWN'))
            # Expose only a bounded symbolic code; provider messages can contain secrets.
            code=code if code.replace('_','').isalnum() and len(code)<100 else 'UNKNOWN'
            if code=='AE_CLI_VERSION_SYNCED':
                raise Error('AE CLI and Skills have synced for this host. Submit the query again.')
            reason=remote_sql_reason(response)
            if reason:
                raise Error('ThinkingData CLI request failed ('+code+'): '+reason)
            raise Error('ThinkingData CLI request failed ('+code+'); inspect the Harness run receipt')
        return response
    auth=call(['auth','status','--host',host]);
    if auth.get('data',{}).get('authenticated') is not True:
        raise Error(f'ThinkingData CLI is not authenticated for {region}. Run: ae-cli auth login --host {host}')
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
        content=raw.decode('utf-8-sig').lstrip('\ufeff')
    except UnicodeDecodeError as ex:raise Error('ThinkingData CLI result is not valid UTF-8') from ex
    if content.strip()=='# empty: No data':
        raise Error('数数已执行 SQL，但当前条件没有返回数据行。')
    try:
        rows=list(csv.reader(io.StringIO(content)));columns=rows.pop(0)
    except Exception as ex:raise Error('ThinkingData CLI result is not valid CSV') from ex
    if len(rows)>MAX_ROWS:raise Error('ThinkingData CLI result row cap exceeded')
    return columns,rows,dict(engine='thinkingdata-cli',adapter='cli',region=region,host=host,run_id=rid,project_id=int(project),zone_offset=zone)

def local_query(store,run):
    import duckdb
    import pyarrow as pa
    import sqlite3
    from .query import Queries
    # Do not construct Queries here (would recover the active run as interrupted).
    q=object.__new__(Queries);q.store=store
    a,p=q.asset(run['asset_id'])
    worksheet=None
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
        elif p.suffix.lower()=='.xlsx':
            from .excel import read_excel
            arrow,worksheet=read_excel(p,run.get('worksheet',''))
            conn.register('loaded',arrow);conn.execute('CREATE TABLE input AS SELECT * FROM loaded');conn.unregister('loaded')
        else:
            # Only trusted, registered asset paths enter the reader. Materialize before disabling I/O.
            if p.suffix.lower()=='.parquet':conn.execute('CREATE TABLE input AS SELECT * FROM read_parquet(?)',[str(p)])
            else:conn.execute("CREATE TABLE input AS SELECT * FROM read_csv(?, header=true, delim=?, sample_size=20480)",[str(p),'\t' if p.suffix.lower()=='.tsv' else ','])
        conn.execute('SET enable_external_access=false')
        conn.execute('SET lock_configuration=true')
        cur=conn.execute(run['sql']);columns=[x[0] for x in cur.description]
        rows=cur.fetchmany(MAX_ROWS+1)
        metadata={'input_size':a['size'],'input_mtime_ns':a['mtime_ns'],'engine':'duckdb','column_types':[str(x[1]) for x in cur.description]}
        if worksheet:
            metadata['worksheet']=worksheet
        return columns,rows,metadata
    finally:conn.close()

def cloud_query(store,run):
    e=credentials(store.root);region=run['region'];suffix='CN' if region=='china' else 'GLOBAL';ak='CN' if region=='china' else 'OVERSEAS'
    if run['source']=='thinkingdata':
        if run.get('adapter')!='cli': raise Error('ThinkingData requires the configured AE CLI adapter')
        return thinkingdata_cli_query(store,run,e)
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
        try:
            conn=psycopg2.connect(host=e['HOLO_HOST_'+suffix],port=int(e.get('HOLO_PORT_'+suffix,'80')),dbname=run['project'],user=e.get('ALI_USER_'+suffix,key),password=e.get('ALI_PASS_'+suffix,secret),connect_timeout=10,sslmode='require',options='-c default_transaction_read_only=on -c statement_timeout=120000')
        except psycopg2.OperationalError as exc:
            if 'server does not support SSL' in str(exc):
                raise Error('Hologres 实例拒绝 TLS 连接，需要启用实例的 SSL 传输并使用对应连接地址。') from exc
            raise
        try:
            conn.set_session(readonly=True)
            with conn.cursor() as cur:
                cur.execute(run['sql']);columns=[x[0] for x in cur.description];rows=cur.fetchmany(MAX_ROWS+1)
            conn.rollback()
            return columns,rows,dict(engine='hologres')
        finally:conn.close()
    raise Error('Unsupported cloud engine')
