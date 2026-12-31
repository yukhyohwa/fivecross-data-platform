"""Loopback-only HTTP API. No arbitrary file serving or execution."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs, quote
from .core import Store, Error
from .query import Queries

MAX_BODY=128*1024

class Handler(BaseHTTPRequestHandler):
    server_version='DataHarness/0.1'
    def log_message(self,fmt,*args):
        pass
    def send_json(self,obj,status=200):
        data=json.dumps(obj,ensure_ascii=False).encode('utf-8')
        try:
            self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,OSError):
            # A browser may cancel a fetch while a worker is returning an error.
            # The client disconnect must not terminate the ThreadingHTTPServer.
            return
    def host_check(self):
        port=self.server.server_port
        allowed={f'localhost:{port}',f'127.0.0.1:{port}'}
        if self.headers.get('Host','') not in allowed:raise Error('Host rejected',403)
        origin=self.headers.get('Origin')
        if origin and origin not in {'http://'+h for h in allowed}:raise Error('Cross-origin request rejected',403)
        if self.headers.get('Sec-Fetch-Site','')=='cross-site':raise Error('Cross-site request rejected',403)
    def do_GET(self):
        try:
            self.host_check();url=urlsplit(self.path);path=url.path;s=self.server.store
            if path=='/api/ai/retrieval':out=self.server.ai.retrieval.status()
            elif path=='/api/knowledge':
                from .knowledge import browse
                params={k:v[-1] for k,v in parse_qs(url.query).items() if k in {'q','layer','game','limit','offset','engine'}};out=browse(s,**params)
            elif path=='/api/knowledge/projects':
                from .knowledge import projects as knowledge_projects
                out=knowledge_projects(s)
            elif path=='/api/knowledge/status':
                out=self.server.knowledge_sync.status()
            elif path.startswith('/api/knowledge/') and len(path.split('/'))==5 and path.endswith('/download'):
                from .knowledge import download_workbook
                name, data = download_workbook(s, path.split('/')[3])
                self.send_response(200)
                self.send_header('Content-Type','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
                self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(name, safe=''))
                self.send_header('Content-Length',str(len(data)))
                self.send_header('Cache-Control','no-store')
                self.send_header('X-Content-Type-Options','nosniff')
                self.end_headers()
                self.wfile.write(data)
                return
            elif path.startswith('/api/knowledge/') and len(path.split('/'))==4:
                from .knowledge import detail
                out=detail(s,path.split('/')[-1])
            elif path=='/api/health/thinkingdata-cli':
                from .connectors import cli_status
                region=parse_qs(url.query).get('region',['global'])[-1]
                out=cli_status(s.root,region)
            elif path=='/api/ai/settings':out=self.server.ai.public()
            elif path=='/api/ai/models':out=self.server.ai.model_options(parse_qs(url.query).get('base_url',[''])[-1])
            elif path=='/api/skills':out=self.server.ai.skills.list()
            elif path.startswith('/api/skills/') and len(path.split('/'))==4:out=self.server.ai.skills.detail(path.split('/')[-1])
            elif path=='/api/dashboards':out=self.server.dashboards.list()
            elif len(path.split('/'))==5 and path.startswith('/api/dashboards/') and path.endswith('/result'):out=self.server.dashboards.result(path.split('/')[3])
            elif path=='/api/query-sources':out=dict(items=self.server.queries.sources())
            elif path=='/api/runs':out=dict(items=s.run_history())
            elif path=='/api/method-cases':out=dict(items=s.records('method_case'))
            elif path.startswith('/api/runs/'):
                parts=path.strip('/').split('/');q=self.server.queries
                if len(parts)==3:
                    out=q.get(parts[2])
                    if parse_qs(url.query).get('include') != ['external_context']:
                        out.pop('external_context', None)
                elif len(parts)==4 and parts[3]=='result':out=q.preview(parts[2])
                elif len(parts)==4 and parts[3]=='extract':
                    from .curation import draft
                    out=draft(q,parts[2],parse_qs(url.query).get('kind',[''])[-1])
                elif len(parts)==4 and parts[3]=='download':
                    r,p=q.result(parts[2]);data=p.read_bytes()
                    self.send_response(200);self.send_header('Content-Type','text/csv; charset=utf-8');self.send_header('Content-Disposition','attachment; filename="'+r['id']+'.csv"');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data);return
                else:raise Error('Route not found',404)
            elif path=='/api/stats':out=s.stats()
            elif path=='/api/sources':
                from .knowledge import external_sources
                out=external_sources(s)
            elif path=='/api/assets':
                params={k:v[-1] for k,v in parse_qs(url.query).items() if k in {'q','source','kind','limit','offset'}};out=s.assets(**params)
            elif path.startswith('/api/assets/') and len(path.split('/'))==5 and path.endswith('/worksheets'):
                out=dict(items=self.server.queries.worksheets(path.split('/')[-2]))
            elif path.startswith('/api/assets/') and len(path.split('/'))==4:out=s.detail(path.split('/')[-1])
            elif path in ['/api/promotions','/api/tasks']:
                items=s.records('promotion' if path.endswith('promotions') else 'task');out=dict(items=items,total=len(items))
            elif path.startswith('/api/promotions/') and len(path.split('/'))==4:
                out=s.promotion_detail(path.split('/')[-1])
                if out.get('curation')=='sql' and out['state']=='approved':
                    out['trials']=[{key:run.get(key) for key in ('id','state','created_at','finished_at','knowledge_trial')}
                                   for run in s.records('run') if (run.get('knowledge_trial') or {}).get('review_id')==out['id']][:10]
                if out.get('curation') and 'evidence' not in out:
                    from .curation import draft
                    try:out['evidence']=draft(self.server.queries,out['run_id'],out['curation'])['evidence']
                    except (Error,OSError):pass
            elif path.startswith('/api/promotions/') and len(path.split('/'))==5 and path.endswith('/sql-trial'):
                from .curation import sql_trial
                out=sql_trial(s,path.split('/')[3])
            elif not path.startswith('/api/'):
                # Prefer the Harness-local Vite build. Never serve arbitrary paths.
                rel=path.lstrip('/')
                dist=s.local('frontend/dist')
                p=(dist/rel) if rel and '..' not in rel.split('/') else dist/'index.html'
                if not p.is_file():
                    p=dist/'index.html'
                if not p.is_file():raise Error('React frontend is not built; run `cd frontend && npm run build`',404)
                data=p.read_bytes();ext=p.suffix.lower();ctype={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.json':'application/json; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.ico':'image/x-icon','.webp':'image/webp'}.get(ext,'application/octet-stream');self.send_response(200);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(data);return
            else:raise Error('Route not found',404)
            self.send_json(out)
        except Error as e:self.send_json(dict(error=str(e)),e.status)
        except Exception:self.send_json(dict(error='Internal error'),500)
    def do_POST(self):
        body_consumed=False
        try:
            self.host_check()
            if self.headers.get('Transfer-Encoding'):raise Error('Transfer-Encoding unsupported',400)
            if self.headers.get('Content-Type','').split(';')[0].strip()!='application/json':raise Error('application/json required',400)
            try:length=int(self.headers.get('Content-Length','0'))
            except ValueError:raise Error('Invalid Content-Length')
            if length<0:raise Error('Invalid Content-Length')
            if length>MAX_BODY:
                # Drain only a bounded prefix so Windows does not reset a modest
                # oversized request before the client can read its 413 response.
                self.connection.settimeout(1)
                try:self.rfile.read(min(length,MAX_BODY+1))
                except (OSError,TimeoutError):pass
                raise Error('Body exceeds 128 KiB',413)
            self.connection.settimeout(10)
            raw=self.rfile.read(length);body_consumed=True
            try:d=json.loads(raw or b'{}')
            except (ValueError,UnicodeError):raise Error('Invalid JSON')
            if not isinstance(d,dict):raise Error('JSON object required')
            parts=urlsplit(self.path).path.strip('/').split('/');s=self.server.store;status=200
            if parts==['api','ai','retrieve']:out=self.server.ai.retrieval.search(d)
            elif parts==['api','ai','settings']:out=self.server.ai.settings(d)
            elif parts==['api','skills']:out=self.server.ai.skills.select(d.get('selected'))
            elif parts==['api','skills','import']:out=self.server.ai.skills.import_markdown(d.get('id'),d.get('text'));status=201
            elif parts==['api','ai','import-platform']:out=self.server.ai.import_platform()
            elif parts==['api','ai','test']:out=self.server.ai.test()
            elif parts==['api','ai','context']:out=self.server.ai.context(d)
            elif parts==['api','ai','generate']:out=self.server.ai.generate(d)
            elif parts in (['api','ai','ask'],['api','ai','auto-query']):out=self.server.ai.auto_query(d);status=202
            elif parts==['api','dashboards']:
                with self.server.dashboards.lock:
                    out=self.server.dashboards.create(d);status=201
            elif len(parts)==4 and parts[:2]==['api','dashboards'] and parts[3]=='refresh':out=self.server.dashboards.refresh(parts[2])
            elif len(parts)==4 and parts[:2]==['api','dashboards'] and parts[3]=='adjust':out=self.server.dashboards.adjust(parts[2],d)
            elif len(parts)==4 and parts[:2]==['api','dashboards'] and parts[3]=='suggest-sql':out=self.server.dashboards.suggest_sql(parts[2],d)
            elif len(parts)==4 and parts[:2]==['api','dashboards'] and parts[3]=='update':out=self.server.dashboards.update(parts[2],d)
            elif len(parts)==4 and parts[:2]==['api','dashboards'] and parts[3]=='layout':out=self.server.dashboards.layout(parts[2],d)
            elif len(parts)==4 and parts[:2]==['api','dashboards'] and parts[3]=='delete':out=self.server.dashboards.delete(parts[2])
            elif parts==['api','runs']:out=self.server.queries.submit(d);status=202
            elif len(parts)==4 and parts[:2]==['api','runs'] and parts[3]=='stop':out=self.server.queries.stop(parts[2])
            elif parts==['api','runs','history','purge']:
                if d.get('permanent') is not True:
                    raise Error('请确认永久删除查询记录。',409)
                with self.server.dashboards.lock, self.server.queries.lock:
                    out=s.clear_run_history(self.server.queries.active)
            elif len(parts)==4 and parts[:2]==['api','runs'] and parts[3]=='star':out=s.star_run(parts[2],d.get('starred'))
            elif len(parts)==4 and parts[:2]==['api','runs'] and parts[3]=='analyze':out=self.server.ai.analyze(parts[2],d.get('question',''))
            elif len(parts)==4 and parts[:2]==['api','runs'] and parts[3]=='review':out=self.server.ai.review_comparison(parts[2],d.get('use_model') is True)
            elif len(parts)==4 and parts[:2]==['api','runs'] and parts[3]=='validate':out=self.server.queries.validate(parts[2],d)
            elif len(parts)==4 and parts[:2]==['api','runs'] and parts[3]=='promote':out=self.server.queries.promote(parts[2],d);status=201
            elif len(parts)==4 and parts[:2]==['api','runs'] and parts[3]=='extract':
                from .curation import preflight,stage
                if d.get('check_only') is True:out=preflight(self.server.queries,parts[2],d)
                else:out=stage(self.server.queries,parts[2],d);status=201
            elif parts==['api','scan']:out=s.scan()
            elif parts==['api','knowledge','sync']:
                out=self.server.knowledge_sync.check(force=True)
                if out['state']=='failed':status=409
            elif parts==['api','promotions']:out=s.promote(d);status=201
            elif parts==['api','tasks']:out=s.task(d);status=201
            elif len(parts)==4 and parts[:2]==['api','promotions'] and parts[3]=='review':
                out=s.review(parts[2],d)
                if out.get('curation') and out['state']=='approved':self.server.knowledge_sync.mark_reviewed()
            elif len(parts)==4 and parts[:2]==['api','promotions'] and parts[3]=='export':out=s.export(parts[2])
            else:raise Error('Route not found',404)
            if isinstance(out, dict) and 'external_context' in out:
                out = {key: value for key, value in out.items() if key != 'external_context'}
            self.send_json(out,status)
        except Error as e:
            if not body_consumed and not self.headers.get('Transfer-Encoding'):
                # Closing with an unread small body can reset Windows sockets,
                # losing the intended 403/400 response. Drain, never parse, it.
                try:
                    remaining=int(self.headers.get('Content-Length','0'))
                    if 0<remaining<=MAX_BODY:
                        self.connection.settimeout(.5);self.rfile.read(remaining)
                except (ValueError,OSError,TimeoutError):pass
            diagnostics=getattr(e,'diagnostics',None)
            self.send_json(dict(error=diagnostics['message'],model_diagnostics=diagnostics)
                           if diagnostics else dict(error=str(e)),e.status)
        except (OSError,ValueError,TypeError):self.send_json(dict(error='Invalid request or unavailable local file'),400)
        except Exception:self.send_json(dict(error='Internal error'),500)
    def do_OPTIONS(self):self.send_json(dict(error='CORS is not enabled'),403)

def make_server(store=None,port=8770,*,auto_knowledge=False):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.daemon_threads=True;server.store=store or Store();server.queries=Queries(server.store)
    server.queries.recover_interrupted_runs()
    from .ai import AI
    server.ai=AI(server.store,server.queries);server.queries.ai=server.ai
    from .dashboards import Dashboards,start_scheduler
    server.dashboards=Dashboards(server.store,server.queries,server.ai)
    server.scheduler=start_scheduler(server.dashboards)
    from .knowledge_sync import KnowledgeSync
    server.knowledge_sync=KnowledgeSync(server.store)
    if auto_knowledge:
        server.knowledge_sync.start()
    return server
