"""No external writes, imports, execution or database connections."""
from __future__ import annotations
import hashlib
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import threading
import uuid
from datetime import datetime, timezone

MAX_TEXT = 512 * 1024
PREVIEW = 16384
QUALITY = ('game', 'version', 'engine', 'table', 'date', 'currency', 'exclusions', 'verification_evidence')
SKIP = {'node_modules','venv','env','__pycache__','cache','sessions','credentials','logs','site-packages'}
SECRET = re.compile(r'(credential|secret|password|session|cookie|token|private[_-]?key|access[_-]?key|\.env)', re.I)
TEXT = {'.sql':'sql','.md':'document','.txt':'document','.py':'script','.sh':'script','.json':'config','.yaml':'config','.yml':'config','.toml':'config'}
DATA = {'.csv','.tsv','.gz','.zip','.parquet','.xlsx','.xls','.db','.sqlite','.sqlite3','.jsonl','.ndjson'}

class Error(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

def now():
    return datetime.now(timezone.utc).isoformat()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def native_path(p):
    p=Path(p).absolute()
    if os.name=='nt' and not str(p).startswith('\\\\?\\'):
        return Path('\\\\?\\'+str(p))
    return p

def linked(p):
    s = native_path(p).lstat()
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s,'st_file_attributes',0) & 0x400)

def safe_path(root, rel, exists=True):
    root = native_path(root)
    p = root / rel
    if Path(rel).is_absolute() or '..' in Path(rel).parts:
        raise Error('Unsafe path',403)
    # Check ancestors as well as descendants: Windows junctions are not symlinks.
    for part in [root, *root.parents]:
        if part.exists() and linked(part):
            raise Error('Linked root is forbidden',403)
    cur = root
    for part in Path(rel).parts:
        cur = cur / part
        if cur.exists() and linked(cur):
            raise Error('Linked paths are forbidden',403)
    if not p.resolve().is_relative_to(root.resolve()):
        raise Error('Path escapes root',403)
    if exists and not p.is_file():
        raise Error('Source is unavailable; rescan',404)
    return p

def blocked(name):
    return name.startswith('.') or name.lower() in SKIP or bool(SECRET.search(name))

def safe_bytes(root, rel):
    p = safe_path(root,rel)
    if any(blocked(x) for x in Path(rel).parts) or p.suffix.lower() not in TEXT:
        raise Error('Metadata only',409)
    if p.stat().st_size > MAX_TEXT:
        raise Error('Text exceeds 512 KiB limit',409)
    with p.open('rb') as f:
        data = f.read(MAX_TEXT + 1)
    if len(data)>MAX_TEXT or b'\x00' in data:
        raise Error('Binary or oversized text',409)
    try:
        data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise Error('Preview requires UTF-8 text',409)
    # Avoid persisting common credential payloads, even in innocently named configs.
    if re.search(rb'(?i)(password|access_key_secret|api_key|authorization|private_key)\s*[\"\x27]?\s*[:=]\s*[\"\x27]?[^\s\"\x27,}]{4,}',data):
        raise Error('Sensitive content excluded',403)
    return data

class Store:
    def __init__(self, root=None, sources=None):
        self.root = Path(root or Path(__file__).resolve().parents[1]).absolute()
        self.sources = sources if sources is not None else json.loads((self.root/'config.json').read_text(encoding='utf-8'))['sources']
        self.lock = threading.RLock()
        self.local('.harness').mkdir(parents=True,exist_ok=True)
        self.dbpath = self.local('.harness/catalog.sqlite3')
        with self.db() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,source TEXT,path TEXT,name TEXT,kind TEXT,size INTEGER,mtime_ns INTEGER,sha256 TEXT,preview_available INTEGER,metadata_only INTEGER,text TEXT);
            CREATE INDEX IF NOT EXISTS assets_source ON assets(source);
            CREATE TABLE IF NOT EXISTS health(id TEXT PRIMARY KEY,body TEXT);
            CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,type TEXT,body TEXT);
            CREATE TABLE IF NOT EXISTS run_history(run_id TEXT PRIMARY KEY,starred INTEGER NOT NULL DEFAULT 0,
                hidden INTEGER NOT NULL DEFAULT 0);''')
    def local(self, rel):
        return safe_path(self.root,rel,False)
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.dbpath,timeout=30)
        db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()
    def source(self, sid):
        for s in self.sources:
            if s['id']==sid:return s
        raise Error('Unknown source',404)
    def public(self,row):
        d=dict(row); d.pop('text',None)
        d['preview_available']=bool(d['preview_available']); d['metadata_only']=bool(d['metadata_only'])
        return d
    def scan(self, source_ids=None):
        with self.lock, self.db() as db:
            old={r['id']:dict(r) for r in db.execute('SELECT * FROM assets')}
            selected={source['id'] for source in self.sources} if source_ids is None else set(source_ids)
            seen={aid for aid,asset in old.items() if source_ids is not None and asset['source'] not in selected}
            added=updated=0
            for source in self.sources:
                if source['id'] not in selected:
                    continue
                sid=source['id']; root=native_path(source['root']); count=0; errors=[]
                health=dict(source,status='ok',asset_count=0,last_scan=now(),error=None)
                try:
                    safe_path(root,'',False)
                    if not root.is_dir():raise FileNotFoundError('Configured root does not exist')
                    def walk_error(e): errors.append(str(e))
                    if source.get('role') == 'events' and source.get('games'):
                        from .tracking import documents

                        paths = [safe_path(root, item['path']) for item in documents(source)]
                        folders = ((path.parent, [], [path.name]) for path in paths)
                    elif 'files' in source:
                        paths = [safe_path(root, rel) for rel in dict.fromkeys(source['files'])]
                        folders = ((path.parent, [], [path.name]) for path in paths)
                    else:
                        folders = os.walk(root,followlinks=False,onerror=walk_error)
                    for folder, dirs, files in folders:
                        dirs[:]=[d for d in dirs if not blocked(d) and not linked(Path(folder)/d)]
                        for name in files:
                            if blocked(name):continue
                            p=Path(folder)/name
                            try:
                                if linked(p) or not p.is_file():continue
                                rel=p.relative_to(root).as_posix(); safe_path(root,rel)
                                st=p.stat(); aid=digest((sid+'\0'+rel).encode()); seen.add(aid); count+=1
                                previous=old.get(aid)
                                if previous and previous['size']==st.st_size and previous['mtime_ns']==st.st_mtime_ns:continue
                                kind=TEXT.get(p.suffix.lower(),'data' if p.suffix.lower() in DATA else 'other')
                                content=''; sha=None; available=False
                                # Backup game dictionaries may contain row examples: metadata only for games/.
                                may_read=kind in TEXT.values() and not (source.get('role')=='backup' and rel.startswith('games/'))
                                if may_read:
                                    try:
                                        raw=safe_bytes(root,rel); content=raw.decode('utf-8-sig'); sha=digest(raw); available=True
                                    except Error:pass
                                db.execute('INSERT OR REPLACE INTO assets VALUES(?,?,?,?,?,?,?,?,?,?,?)',(aid,sid,rel,name,kind,st.st_size,st.st_mtime_ns,sha,int(available),int(not available),content))
                                if previous:updated+=1
                                else:added+=1
                            except (OSError,Error) as e:errors.append(str(e))
                    if errors:
                        health.update(status='partial',error='; '.join(errors[:3]))
                        seen.update(aid for aid,a in old.items() if a['source']==sid)
                except (OSError,Error) as e:health.update(status='missing' if not root.exists() else 'blocked',error=str(e))
                health['asset_count']=count
                db.execute('INSERT OR REPLACE INTO health VALUES(?,?)',(sid,json.dumps(health,ensure_ascii=False)))
            stale=set(old)-seen
            for aid in stale:db.execute('DELETE FROM assets WHERE id=?',(aid,))
        return dict(total_assets=len(seen),added=added,updated=updated,removed=len(stale),sources=self.health())
    def health(self):
        with self.db() as db:existing={r['id']:json.loads(r['body']) for r in db.execute('SELECT * FROM health')}
        return [existing.get(s['id'],dict(s,status='unscanned',asset_count=0,last_scan=None,error=None)) for s in self.sources]
    def assets(self,q='',source='',kind='',limit=50,offset=0):
        try:limit=max(1,min(200,int(limit)));offset=max(0,int(offset))
        except (ValueError,TypeError):raise Error('Invalid pagination')
        if len(q)>500:raise Error('Search too long')
        terms=[];args=[]
        for key,val in [('source',source),('kind',kind)]:
            if val:terms.append(key+'=?');args.append(val)
        if q:terms.append('(instr(lower(path),lower(?))>0 OR instr(lower(text),lower(?))>0)');args.extend([q,q])
        where=' WHERE '+' AND '.join(terms) if terms else ''
        with self.db() as db:
            total=db.execute('SELECT count(*) FROM assets'+where,args).fetchone()[0]
            items=[self.public(r) for r in db.execute('SELECT * FROM assets'+where+' ORDER BY source,path LIMIT ? OFFSET ?',args+[limit,offset])]
        return dict(items=items,total=total,limit=limit,offset=offset)
    def asset(self,aid):
        with self.db() as db:r=db.execute('SELECT * FROM assets WHERE id=?',(aid,)).fetchone()
        if not r:raise Error('Asset not found',404)
        return dict(r)
    def detail(self,aid):
        a=self.asset(aid); out=self.public(a); text='';reason='Metadata only';truncated=False
        if a['preview_available']:
            try:
                raw=safe_bytes(self.source(a['source'])['root'],a['path'])
                if digest(raw)!=a['sha256']:raise Error('Source changed; rescan before preview',409)
                full=raw.decode('utf-8-sig');text=full[:PREVIEW];truncated=len(full)>PREVIEW;reason=None
            except (Error,OSError) as e:reason=str(e)
        links=[]
        with self.db() as db:
            if a['sha256']:
                links=[dict(asset_id=r['id'],type='exact-content',evidence='Identical SHA256; not proof of execution') for r in db.execute('SELECT id FROM assets WHERE sha256=? AND id<>? LIMIT 100',(a['sha256'],aid))]
            # Only explicit full repository-relative path references; no basename guessing.
            for r in db.execute('SELECT id,source,path FROM assets WHERE id<>?',(aid,)):
                root_name=Path(self.source(r['source'])['root']).name
                if root_name+'/'+r['path'] in a['text'].replace('\\','/'):
                    links.append(dict(asset_id=r['id'],type='explicit-reference',evidence=root_name+'/'+r['path']))
                    if len(links)>=100:break
        out.update(preview=text,preview_truncated=truncated,preview_reason=reason,links=links,promotions=[p for p in self.records('promotion') if aid in p['asset_ids']],tasks=[t for t in self.records('task') if aid in t['asset_ids']])
        return out
    def stats(self):
        with self.db() as db:
            by_source=dict(db.execute('SELECT source,count(*) FROM assets GROUP BY source').fetchall());by_kind=dict(db.execute('SELECT kind,count(*) FROM assets GROUP BY kind').fetchall())
        ps=self.records('promotion')
        return dict(assets=sum(by_source.values()),sources=self.health(),total_assets=sum(by_source.values()),by_source=by_source,by_kind=by_kind,promotions={s:sum(p['state']==s for p in ps) for s in ['draft','approved','rejected']},tasks=len(self.records('task')),runs=len(self.records('run')),last_scan=max((s['last_scan'] or '' for s in self.health()),default='') or None)
    def records(self,typ):
        with self.db() as db:return [json.loads(r[0]) for r in db.execute('SELECT body FROM records WHERE type=? ORDER BY rowid DESC',(typ,))]
    def run_history(self):
        with self.db() as db:
            rows=db.execute("""SELECT records.body,run_history.starred
                FROM records LEFT JOIN run_history ON records.id=run_history.run_id
                WHERE records.type='run' ORDER BY records.rowid DESC""")
            items = []
            for row in rows:
                run = json.loads(row['body'])
                run.pop('external_context', None)
                run.update(starred=bool(row['starred']))
                items.append(run)
            return items
    def star_run(self,rid,starred):
        if not isinstance(starred,bool):raise Error('星标状态无效。')
        with self.lock, self.db() as db:
            if not db.execute("SELECT 1 FROM records WHERE id=? AND type='run'", (rid,)).fetchone():
                raise Error('Record not found',404)
            db.execute("""INSERT INTO run_history(run_id,starred) VALUES(?,?)
                ON CONFLICT(run_id) DO UPDATE SET starred=excluded.starred,
                    hidden=CASE WHEN excluded.starred THEN 0 ELSE run_history.hidden END""",(rid,starred))
        return dict(id=rid,starred=starred)
    def clear_run_history(self, active=()):
        with self.lock, self.db() as db:
            db.execute('PRAGMA secure_delete=ON')
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute("SELECT id,type,body FROM records WHERE type IN ('run','run_evidence')").fetchall()
            runs = {row['id']: json.loads(row['body']) for row in rows}
            history = {row['id'] for row in rows if row['type'] == 'run'}
            starred = {row['run_id'] for row in db.execute(
                'SELECT run_id FROM run_history WHERE starred=1')}
            in_progress = set(active) | {rid for rid, run in runs.items()
                                        if (run.get('state') or run.get('status')) in ('queued', 'running')}
            keep_history = history & (starred | in_progress)
            needed = set(keep_history)
            for row in db.execute("SELECT type,body FROM records WHERE type IN ('dashboard','promotion','method_case')"):
                item = json.loads(row['body'])
                if row['type'] == 'dashboard':
                    needed.update(rid for rid in (item.get('last_run_id'),
                                  (item.get('adjustment') or {}).get('run_id')) if rid in runs)
                else:
                    needed.update(item[key] for key in ('run_id', 'executed_run_id') if item.get(key) in runs)

            # Keep source results used by a retained object, without keeping their history entries.
            pending = list(needed)
            while pending:
                run = runs[pending.pop()]
                related = [run.get('query_run_id')]
                active_run = run['id'] in in_progress
                if active_run:
                    related.extend(run.get(key) for key in ('parent_run_id', 'schema_probe_run_id', 'resource_probe_run_id'))
                for child in run.get('comparison_results', []):
                    related.extend(child.get(key) for key in ('query_run_id', 'original_query_run_id'))
                    if active_run:
                        related.append(child.get('run_id'))
                for rid in related:
                    if rid in runs and rid not in needed:
                        needed.add(rid)
                        pending.append(rid)

            evidence = sorted((needed & history) - keep_history)
            db.executemany("UPDATE records SET type='run_evidence' WHERE id=?", [(rid,) for rid in evidence])
            db.executemany('DELETE FROM run_history WHERE run_id=?', [(rid,) for rid in evidence])

            deleted, failures = [], 0
            for rid in sorted(runs.keys() - needed):
                rel = f'workspace/adhoc/runs/{rid}'
                if not re.fullmatch(r'[0-9a-f]{32}', rid) or runs[rid].get('path') != rel:
                    failures += 1
                    continue
                try:
                    directory = self.local(rel)
                    if directory.exists():
                        shutil.rmtree(directory)
                except (Error, OSError):
                    failures += 1
                    continue
                db.execute("DELETE FROM records WHERE type IN ('run','run_evidence') AND id=?", (rid,))
                db.execute('DELETE FROM run_history WHERE run_id=?', (rid,))
                deleted.append(rid)
            return dict(deleted=len(deleted), deleted_ids=deleted, evidence_ids=evidence,
                        retained_starred=len(keep_history & starred), failed=failures)
    def record(self,rid,typ):
        with self.db() as db:
            r=db.execute("SELECT body FROM records WHERE id=? AND (type=? OR (?='run' AND type='run_evidence'))",
                         (rid,typ,typ)).fetchone()
        if not r:raise Error('Record not found',404)
        return json.loads(r[0])
    def save(self,typ,obj):
        if typ=='promotion':
            obj['status']=obj['state']
            obj['metadata']={{'table':'tables','date':'date_scope','verification_evidence':'verification'}.get(k,k):v for k,v in obj['quality'].items()}
        with self.db() as db:
            db.execute("""INSERT INTO records VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET
                body=excluded.body,
                type=CASE WHEN records.type='run_evidence' AND excluded.type='run' THEN records.type ELSE excluded.type END
                """,(obj['id'],typ,json.dumps(obj,ensure_ascii=False)))
        return obj
    def text_field(self,d,key,required=True):
        value=d.get(key,'')
        if not isinstance(value,str) or len(value)>16000 or (required and not value.strip()):raise Error('Invalid '+key)
        return value.strip()
    def normalize(self,d):
        d=dict(d)
        if 'metadata' in d and 'quality' not in d:
            m=d['metadata']
            if not isinstance(m,dict):raise Error('metadata must be an object')
            d['quality']={k:m.get({'table':'tables','date':'date_scope','verification_evidence':'verification'}.get(k,k),'') for k in QUALITY}
        if 'status' in d and 'state' not in d:d['state']=d['status']
        if 'note' in d and 'review_note' not in d:d['review_note']=d['note']
        return d
    def quality(self,d):
        if not isinstance(d,dict):raise Error('quality must be an object')
        return {k:self.text_field(d,k,False) for k in QUALITY}
    def ids(self,d):
        ids=d.get('asset_ids',[])
        if not isinstance(ids,list) or len(ids)>30 or any(not isinstance(i,str) for i in ids):raise Error('asset_ids must contain at most 30 IDs')
        return list(dict.fromkeys(ids))
    def promote(self,d):
        d=self.normalize(d)
        if d.get('target')=='cases':raise Error('Cases require a completed user-validated run; use the run method promotion endpoint',409)
        with self.lock:
            target=d.get('target');title=self.text_field(d,'title');quality=self.quality(d.get('quality',{}));ids=self.ids(d)
            if target not in ['sql-library','cases'] or not ids:raise Error('Choose target and at least one source asset')
            snapshots=[]
            for aid in ids:
                a=self.asset(aid)
                if a['source']!='adhoc' or not a['preview_available'] or (target=='sql-library' and a['kind']!='sql'):raise Error('Promotion requires eligible adhoc text (SQL for sql-library)')
                raw=safe_bytes(self.source(a['source'])['root'],a['path'])
                if digest(raw)!=a['sha256']:raise Error('Source changed; rescan first',409)
                snapshots.append((a,raw))
            rid=uuid.uuid4().hex;rel='workspace/promotions/'+rid+'/candidate';dest=self.local(rel);dest.mkdir(parents=True)
            provenance=[]
            for a,raw in snapshots:
                filename=a['id'][:12]+'_'+a['name'];self.local(rel+'/'+filename).write_bytes(raw)
                provenance.append(dict(asset_id=a['id'],source=a['source'],source_root=self.source(a['source'])['root'],source_path=a['path'],sha256=digest(raw),size=len(raw),file=filename))
            obj=dict(id=rid,title=title,target=target,state='draft',quality=quality,notes=self.text_field(d,'notes',False),asset_ids=ids,created_at=now(),updated_at=now(),review_note='',exports=[],candidate_path=rel,provenance=provenance)
            obj['target_path']=self.text_field(d,'target_path',False)
            self.local(rel+'/provenance.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding='utf-8')
            return self.save('promotion',obj)
    def review(self,rid,d):
        d=self.normalize(d)
        with self.lock:
            p=self.record(rid,'promotion');state=d.get('state')
            if state not in ['draft','approved','rejected']:raise Error('Invalid review state')
            if p.get('curation'):
                if p['state'] == state and state != 'draft':
                    if state == 'approved':
                        self.promotion_files(p)
                    return p
                if p['state'] != 'draft' or state == 'draft':
                    raise Error('这份候选已完成审查。修改内容后可重新提交。',409)
                if state == 'approved':
                    self.promotion_files(p)
            q=self.quality(d.get('quality',p['quality']));note=self.text_field(d,'review_note',False)
            if state=='approved' and (not all(q.values()) or not note):raise Error('Approval requires all quality fields and review_note')
            if p.get('curation') and 'review_checks' in d:
                checks = d['review_checks']
                if not isinstance(checks, list) or any(not isinstance(check,str) for check in checks):
                    raise Error('审核项格式无效。')
                required = {'scope','definitions','reuse'}
                if state == 'approved' and set(checks) != required:
                    raise Error('请完成来源范围、业务口径和复用条件三项核对。')
                if state == 'rejected' and not note:
                    raise Error('请填写退回原因。')
                p['review_checks'] = checks if state=='approved' else []
            p.update(state=state,quality=q,review_note=note,updated_at=now())
            return self.save('promotion',p)
    def promotion_files(self,p):
        files=[]
        for entry in p['provenance']:
            raw=safe_bytes(self.root,p['candidate_path']+'/'+entry['file'])
            if digest(raw)!=entry['sha256']:raise Error('Candidate changed after staging; create a new candidate',409)
            files.append((entry,raw))
        return files
    def promotion_detail(self,rid):
        p=self.record(rid,'promotion')
        files=self.promotion_files(p)
        detail={**p,'files':[dict(name=entry['file'],text=raw.decode('utf-8-sig')) for entry,raw in files]}
        if p.get('curation') and p['state']=='approved':
            entry, _=files[0]
            path=str(self.local(p['candidate_path']+'/'+entry['file']))
            detail['knowledge']=dict(id=digest((path+'\0'+entry['sha256']).encode()),
                                     game=p['route']['game'] or '__shared__')
        return detail
    def export(self,rid):
        with self.lock:
            p=self.record(rid,'promotion')
            if p['target']=='cases':raise Error('Legacy case export disabled; use a validated run method case',409)
            if p['state']!='approved':raise Error('Only approved candidates can be exported',409)
            raw_files=self.promotion_files(p)
            rel='workspace/promotions/'+rid+'/exports/'+uuid.uuid4().hex;dest=self.local(rel);dest.mkdir(parents=True)
            for entry,raw in raw_files:self.local(rel+'/'+entry['file']).write_bytes(raw)
            readme='# '+p['title']+'\n\nApproved local candidate; NOT installed to external repositories.\n\nTarget: '+p['target']+'\n\n'+'\n'.join('- '+k+': '+v for k,v in p['quality'].items())+'\n\nReview: '+p['review_note']+'\n\nEvidence is reviewer-supplied, not automatic execution certification.\n'
            self.local(rel+'/README.md').write_bytes(readme.encode('utf-8'))
            manifest=dict(promotion_id=rid,created_at=now(),target=p['target'],quality=p['quality'],review_note=p['review_note'],provenance=p['provenance'],files=[dict(path=e['file'],sha256=e['sha256'],size=e['size']) for e,_ in raw_files]+[dict(path='README.md',sha256=digest(readme.encode()),size=len(readme.encode()))])
            self.local(rel+'/manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
            # Independently read back each exported file before success.
            for entry in manifest['files']:
                if digest(self.local(rel+'/'+entry['path']).read_bytes())!=entry['sha256']:raise Error('Export verification failed',500)
            p['exports'].append(dict(path=rel,created_at=manifest['created_at']));p['updated_at']=now();self.save('promotion',p)
            return dict(path=rel,manifest=manifest,promotion=p)
    def task(self,d):
        with self.lock:
            title=self.text_field(d,'title');question=self.text_field(d,'question');scope=self.text_field(d,'scope');ids=self.ids(d);quality=self.quality(d.get('quality',{}))
            refs=[self.public(self.asset(i)) for i in ids];rid=uuid.uuid4().hex;rel='workspace/adhoc/'+rid
            obj=dict(id=rid,title=title,question=question,scope=scope,asset_ids=ids,quality=quality,path=rel,created_at=now(),references=refs)
            self.local(rel).mkdir(parents=True)
            self.local(rel+'/task.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
            self.local(rel+'/README.md').write_text('# '+title+'\n\n## Question\n'+question+'\n\n## Scope\n'+scope+'\n\nManaged local adhoc task. No SQL or scripts executed. See task.json for provenance.\n',encoding='utf-8')
            return self.save('task',obj)
