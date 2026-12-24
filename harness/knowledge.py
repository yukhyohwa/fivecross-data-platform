"""Managed four-layer knowledge index. External trees are read-only inputs."""
from __future__ import annotations
import hashlib, json, re
from pathlib import Path
from .core import Error, now, safe_bytes

BASE = Path('C:/Users/5xgames/Desktop/github')

def sha(data): return hashlib.sha256(data).hexdigest()
def _read(p): return p.read_bytes()
def _game(path):
    parts=path.as_posix().split('/')
    return parts[1] if len(parts)>1 and parts[0]=='games' else (parts[0] if parts else 'unknown')
def _version(path):
    s=path.as_posix().lower()
    for v in ('gl','tc','kr','cn','tw','jp','sg','global','overseas'):
        if re.search(r'(^|[_/.-])'+re.escape(v)+r'([_/.-]|$)',s): return v
    return 'unversioned'

def version_variants(v):
    """TW/TC are the same Traditional-Chinese market under different directory tokens."""
    if v == 'tw':
        return {'tw', 'tc'}
    if v == 'tc':
        return {'tc', 'tw'}
    return {v}


def sanitize_method(text):
    """Retain architecture-independent business reasoning only."""
    text=re.sub(r'```[\s\S]*?```','',text)
    # Remove SQL statement lines, not prose containing English words such as
    # "with" or "from". Preserve surrounding business meaning of inline examples.
    text=re.sub(r'(?im)^\s*(?:SELECT\s+|WITH\s+\w+\s+AS\s*\(|INSERT\s+INTO\s+|UPDATE\s+\w+\s+SET\s+|DELETE\s+FROM\s+|CREATE\s+TABLE\s+|ALTER\s+TABLE\s+|DROP\s+TABLE\s+|FROM\s+\w+|(?:LEFT\s+|INNER\s+)?JOIN\s+|WHERE\s+|GROUP\s+BY\s+|ORDER\s+BY\s+).*$', '', text)
    text=re.sub(r'(?im)^\s*(表名|字段名|table|column|schema|from|join|where|sql)\s*[:：].*$','',text)
    text=re.sub(r'(?<![\w])(?:ta\.)?(?:v_event_\d+|[a-z][a-z0-9]*(?:_[a-z0-9]+){1,})(?![\w])','（外部示例标识）',text,flags=re.I)
    text=re.sub(r'\b(?:[A-Za-z_][A-Za-z0-9]*\.)+[A-Za-z_][A-Za-z0-9]*\b','',text)
    text=re.sub(r'\n{3,}','\n\n',text)
    return text.strip()

def _entry(layer, source, rel, data, **meta):
    return dict(layer=layer,source=source,source_path=rel,sha256=sha(data),bytes=len(data),text=data.decode('utf-8-sig',errors='replace'),**meta)

def build(store):
    root=store.local('.harness/knowledge'); root.mkdir(parents=True,exist_ok=True)
    for layer in ('database','methodology','cases','sql'):
        store.local('.harness/knowledge/'+layer).mkdir(parents=True,exist_ok=True)
    entries=[]; sources=[]
    config_path=store.root/'config.json'
    config=json.loads(config_path.read_text(encoding='utf-8')) if config_path.is_file() else {}
    scope=config.get('knowledge_scope',{})
    curation_path=config.get('methodology_curation')
    curation={}
    if curation_path:
        curation={e['filename']:e for e in json.loads(store.local(curation_path).read_text(encoding='utf-8')).get('entries',[])}
    allowed=set(scope.get('games',[]))
    sql=BASE/'fivecross-sql-lib'
    if not allowed:
        allowed={p.parent.name for p in sql.glob('games/*/GAME_LOGIC_RULES.md')}
    def permitted(rel):return _game(Path(rel)) in allowed
    def add(layer,p,rel,content=None,**meta):
        raw=_read(p) if content is None else content.encode('utf-8')
        relp=Path(rel); game=meta.pop('game',_game(relp)); version=meta.pop('version',_version(relp))
        fname=sha(raw)[:16]+'_'+p.name
        dest=store.local('.harness/knowledge/'+layer+'/'+game+'/'+fname); dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(raw)
        entries.append(_entry(layer,str(p),rel,raw,game=game,version=version,stored_path=str(dest).replace('\\\\?\\\\','').replace(str(store.root)+'\\\\','').replace('\\\\','/'),**meta))
    cli=BASE/'thinkingdata-cli'; sql=BASE/'fivecross-sql-lib'
    # Game knowledge: SQL-library routing docs, root README/data-source map,
    # and direct per-game README/rules. These are business/database evidence,
    # not executable SQL.
    for p in [sql/'README.md',sql/'DATA_SOURCES.md']:
        if p.is_file(): add('database',p,p.relative_to(sql).as_posix(),kind='game-knowledge-readme',knowledge_category='game_knowledge',game='__shared__',version='unversioned')
    for p in sql.glob('games/**/README.md'):
        if permitted(p.relative_to(sql)):add('database',p,p.relative_to(sql).as_posix(),kind='game-knowledge-readme',knowledge_category='game_knowledge',game=_game(p.relative_to(sql)))
    for p in sql.glob('games/**/GAME_LOGIC_RULES.md'):
        rel=p.relative_to(sql)
        if rel.as_posix()=='games/GAME_LOGIC_RULES.md':
            add('database',p,rel.as_posix(),kind='game-logic',knowledge_category='game_knowledge',game='__shared__')
        elif permitted(rel):add('database',p,rel.as_posix(),kind='game-logic',knowledge_category='game_knowledge',game=_game(rel))
    # Method docs from the generic knowledge source, sanitized before persistence.
    method_roots=[BASE/'fivecross-data-platform/knowledge/docs']
    for base in method_roots:
        if base.is_dir():
            for p in base.glob('*.md'):
                # This folder contains both generic business notes and exported
                # case snapshots. Only generic notes belong in methodology;
                # cases are indexed separately from fivecross-analysis-cases.
                if p.name.startswith('fivecross_'):
                    continue
                reviewed=curation.get(p.name)
                if curation_path and not reviewed:continue
                if reviewed and reviewed['source_sha256']!=sha(_read(p)):raise Error('Methodology source changed; review its business summary before sync: '+p.name,409)
                text=reviewed['text'] if reviewed else sanitize_method(p.read_text(encoding='utf-8-sig'))
                if text: add('methodology',p,str(p.relative_to(BASE)).replace('\\','/'),text,kind='business-method',knowledge_category='general_knowledge',game='__generic__',version='unversioned',architecture_agnostic=True,source_sha256=sha(_read(p)),reviewed=bool(reviewed))
    # Reference collections use an explicit document list and their own browse group.
    for collection in config.get('knowledge_collections', []):
        base = store.root / collection['root']
        if not base.is_dir():
            continue
        for rel in collection['documents']:
            if Path(rel).suffix.lower() != '.md':
                raise Error('Knowledge collections accept Markdown documents only')
            text = safe_bytes(base, rel).decode('utf-8')
            add('methodology', base / rel, Path(rel).as_posix(), text,
                kind='reference-document', knowledge_category='general_knowledge',
                game=collection['id'], version='unversioned', collection_label=collection['label'])
    # Cases are strictly README.md; outputs and SQL are intentionally not traversed.
    cases=BASE/'fivecross-analysis-cases'
    if cases.is_dir():
        # Only case documentation is eligible. Exclude generated/tool/vendor trees;
        # their README files are package docs, not FiveCross analysis cases.
        blocked_parts={'node_modules','.git','.venv','__pycache__','dist','build','output','outputs','data','artifacts','verification','backups','backup','results','tmp','temp'}
        for p in cases.glob('**/README.md'):
            rel=p.relative_to(cases)
            if any(part.lower() in blocked_parts for part in rel.parts[:-1]):
                continue
            # A case README must live below a registered game root, not directly
            # at the repository root. The first path segment is the project key.
            if len(rel.parts)<2 or rel.parts[0] not in allowed:
                continue
            add('cases',p,rel.as_posix(),kind='case',knowledge_category='cases',game=rel.parts[0],version=_version(rel))
            # Only SQL explicitly cited by a case README is reference material.
            # Never traverse case outputs/data or import scripts as definitions.
            for link in re.findall(r'\]\(([^)\s]+\.sql)\)',p.read_text(encoding='utf-8-sig')):
                candidate=(p.parent/link).resolve()
                if not candidate.is_relative_to(p.parent.resolve()) or not candidate.is_file():continue
                sql_rel=candidate.relative_to(cases)
                if any(part.lower() in blocked_parts for part in sql_rel.parts[:-1]):continue
                add('sql',candidate,sql_rel.as_posix(),kind='case-linked-sql',knowledge_category='sql',game=rel.parts[0],version=_version(sql_rel),dialect='trino' if 'ta.v_event_' in candidate.read_text(encoding='utf-8-sig') else 'unknown',case_readme=rel.as_posix())
    # Executable SQL is exact content and grouped by game/version/source (dialect directory).
    if sql.is_dir():
        for p in sql.glob('games/**/*.sql'):
            rel=p.relative_to(sql)
            if permitted(rel):add('sql',p,rel.as_posix(),kind='executable-sql',knowledge_category='sql',game=_game(rel),version=_version(rel),dialect=rel.parts[2] if len(rel.parts)>2 else 'unknown')
    # Project entities are registered from the SQL library's explicit games root,
    # never from README names, arbitrary directories, or methodology documents.
    registry={'schema':2,'scope':scope,'projects':[{'id':g,'name':g,'source':'fivecross-sql-lib','registered_by':'README / game rules scope','versions':sorted({e['version'] for e in entries if e['game']==g and e['version']!='unversioned'})} for g in sorted(allowed)]}
    manifest={'schema':1,'built_at':now(),'entries':[{k:v for k,v in e.items() if k!='text'} for e in entries], 'counts':{l:sum(e['layer']==l for e in entries) for l in ('database','methodology','cases','sql')},'sources':sorted({e['source'] for e in entries})}
    (root/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (root/'entries.json').write_text(json.dumps(entries,ensure_ascii=False),encoding='utf-8')
    (root/'project-registry.json').write_text(json.dumps(registry,ensure_ascii=False,indent=2),encoding='utf-8')
    return {'counts':manifest['counts'],'total':len(entries),'manifest':'.harness/knowledge/manifest.json','stale':False}

def load(store):
    p=store.local('.harness/knowledge/entries.json')
    if not p.is_file(): return []
    return json.loads(p.read_text(encoding='utf-8'))

def projects(store):
    """Project-first overview: one card per game with per-layer counts."""
    agg={}
    for e in load(store):
        g=e.get('game','unknown')
        a=agg.setdefault(g,dict(game=g,total=0,by_layer={l:0 for l in ('database','methodology','cases','sql')}))
        if e.get('collection_label'):
            a['label'] = e['collection_label']
        a['total']+=1
        if e.get('layer') in a['by_layer']:a['by_layer'][e['layer']]+=1
    items=[agg[g] for g in sorted(agg,key=lambda g:(g.startswith('__'),g))]
    return dict(items=items,total=sum(a['total'] for a in items))

def browse(store,q='',layer='',game='',limit=100,offset=0):
    try:limit=max(1,min(200,int(limit)));offset=max(0,int(offset))
    except (ValueError,TypeError):raise Error('Invalid pagination')
    if len(q)>500:raise Error('Search too long')
    selected=[]
    for e in load(store):
        if layer and e['layer']!=layer or game and e['game']!=game:continue
        if q and q.lower() not in (e.get('collection_label','')+' '+e['source_path']+' '+e['text']).lower():continue
        selected.append({**{k:v for k,v in e.items() if k not in ('text','stored_path')},'id':sha((e['source']+'\0'+e['sha256']).encode())})
    selected.sort(key=lambda e:(e['layer'],e['game'],e['source_path']))
    return dict(items=selected[offset:offset+limit],total=len(selected),limit=limit,offset=offset)

def detail(store,entry_id):
    for e in load(store):
        if sha((e['source']+'\0'+e['sha256']).encode())==entry_id:
            current=Path(e['source'])
            stale=not current.is_file() or sha(current.read_bytes())!=e.get('source_sha256',e['sha256'])
            return {**{k:v for k,v in e.items() if k!='stored_path'},'stale':stale,'historical_case':e['layer']=='cases'}
    raise Error('Knowledge entry not found',404)

def status(store):
    p=store.local('.harness/knowledge/manifest.json')
    if not p.is_file(): return {'ready':False,'stale':True,'counts':{}}
    m=json.loads(p.read_text(encoding='utf-8')); stale=any(not Path(e['source']).is_file() or sha(_read(Path(e['source'])))!=e.get('source_sha256',e['sha256']) for e in m.get('entries',[]))
    return {'ready':True,'stale':stale,'counts':m.get('counts',{}),'built_at':m.get('built_at')}

def search(store, game, version, category='', keywords='', source=''):
    terms=[x for x in str(keywords).lower().split() if x]
    out=[]
    for e in load(store):
        if e.get('game') not in (game,'__generic__','__shared__') or (version and e.get('version') not in version_variants(version)|{'unversioned'}): continue
        hay=(e.get('source_path','')+' '+e.get('text','')).lower()
        if e['layer']=='sql':
            dialect=e.get('dialect','')
            if source and dialect not in {'thinkingdata':{'trino'},'odps':{'maxcomputer','maxcompute'},'hologres':{'hologres'},'local':set()}.get(source,set()):continue
            # Executable examples need an explicit matching version; broad game
            # rules may explain mappings, unversioned SQL must not supply schema.
            if e.get('version') not in version_variants(version):continue
        if e['layer']=='methodology' and category:
            words={'payment':('收入','付费','充值','营收','revenue','payment','ltv','买量','roi'),'kpi':('留存','活跃','kpi','dau','retention'),'event':('活动','event','campaign'),'schema':('埋点','schema','字段')}.get(category,())
            if words and not any(w in hay for w in words):continue
        if terms and not any(t in hay for t in terms): continue
        x={k:v for k,v in e.items() if k!='text'}; x['preview']=e.get('text','')[:12000]; x['preview_truncated']=len(e.get('text',''))>12000; out.append(x)
    order={'database':0,'methodology':1,'cases':2,'sql':3}; return sorted(out,key=lambda x:(order[x['layer']],x['source_path']))
