"""Managed four-layer knowledge index. External trees are read-only inputs."""
from __future__ import annotations
import hashlib, json, os, re, tempfile
from pathlib import Path
from .core import Error, now, safe_bytes, safe_path

BASE = Path('C:/Users/5xgames/Desktop/github')
DATA_SOURCES = {
    'odps': '阿里云 MaxCompute',
    'hologres': '阿里云 Hologres',
    'thinkingdata': '数数 Trino',
    'local': '本地备份',
    'mixed': '跨数据源',
}
ENGINE_MARKERS = {
    'odps': r'\b(?:maxcompute[r]?|odps)\b',
    'hologres': r'\b(?:hologres|holo)\b',
    'thinkingdata': r'\b(?:trino|thinkingdata|v_event_\d+)\b|数数',
    'local': r'\b(?:duckdb|sqlite|local)\b|本地备份',
}
METRIC_ENGINES = {'trino':'thinkingdata', 'maxcompute':'odps', 'hologres':'hologres', 'local':'local'}


def data_source(entry):
    if entry.get('data_source'):
        return entry['data_source']
    path = entry['source_path'].lower()
    dialect = entry.get('dialect', '').lower()
    found = {source for source, marker in ENGINE_MARKERS.items() if re.search(marker, path)}
    if re.search(r'(?:^|[^a-z0-9])mixed(?:[^a-z0-9]|$)', path):
        return 'mixed'
    if len(found) > 1:
        return 'mixed'
    if found:
        return found.pop()
    if entry['layer'] in ('cases', 'sql'):
        found = {source for source, marker in ENGINE_MARKERS.items()
                 if re.search(marker, entry.get('text', ''), re.I)}
        if len(found) > 1:
            return 'mixed'
        if found:
            return found.pop()
    return next((source for source, marker in ENGINE_MARKERS.items() if re.fullmatch(marker, dialect)), '')

def sha(data): return hashlib.sha256(data).hexdigest()
def _read(p): return p.read_bytes()
def _game(path):
    parts=path.as_posix().split('/')
    return parts[1] if len(parts)>1 and parts[0]=='games' else (parts[0] if parts else 'unknown')
def _version(path):
    s=path.as_posix().lower()
    for v in ('gl','tc','kr','cn','tw','jp','sg','sea','global','overseas'):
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

def _publish_json(path, value):
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def source_root(store, role, default):
    return next((store.root / source['root'] for source in store.sources if source.get('role') == role), default)


def build(store, source_signature=None):
    root=store.local('.harness/knowledge'); root.mkdir(parents=True,exist_ok=True)
    for layer in ('database','methodology','cases','sql'):
        store.local('.harness/knowledge/'+layer).mkdir(parents=True,exist_ok=True)
    entries=[]; sources=[]
    config_path=store.root/'config.json'
    config=json.loads(config_path.read_text(encoding='utf-8')) if config_path.is_file() else {}
    scope=config.get('knowledge_scope',{})
    allowed=set(scope.get('games',[]))
    sql=source_root(store,'sql-library',BASE/'fivecross-sql-lib')
    if not allowed:
        allowed={p.parent.name for p in sql.glob('games/*/GAME_LOGIC_RULES.md')}
    def permitted(rel):return _game(Path(rel)) in allowed
    def add(layer,p,rel,content=None,**meta):
        file_stat=p.stat()
        meta.update(source_mtime_ns=file_stat.st_mtime_ns,source_size=file_stat.st_size)
        raw=_read(p) if content is None else content.encode('utf-8')
        relp=Path(rel); game=meta.pop('game',_game(relp)); version=meta.pop('version',_version(relp))
        fname=sha(raw)[:16]+'_'+p.name
        dest=store.local('.harness/knowledge/'+layer+'/'+game+'/'+fname); dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(raw)
        entries.append(_entry(layer,str(p),rel,raw,game=game,version=version,stored_path=str(dest).replace('\\\\?\\\\','').replace(str(store.root)+'\\\\','').replace('\\\\','/'),**meta))
    # Game knowledge: SQL-library routing docs, root README/data-source map,
    # and direct per-game README/rules. These are business/database evidence,
    # not executable SQL.
    for p in [sql/'README.md',sql/'DATA_SOURCES.md']:
        if not p.is_file():continue
        raw=_read(p); text=raw.decode('utf-8-sig')
        if '内容统一维护在 [根 README' in text:continue
        text=text.split('<!-- metric-index -->',1)[0].rstrip()
        add('database',p,p.relative_to(sql).as_posix(),text,source_sha256=sha(raw),kind='game-knowledge-readme',knowledge_category='game_knowledge',game='__shared__',version='unversioned')
    def add_metric(p, rel, raw, content, game, version, engine):
        title=next((line.strip('*') for line in content.splitlines() if line.startswith('**指标口径')),None)
        title=title or content.splitlines()[0].removeprefix('# ')
        project=re.search(r'(?m)^- 适用范围：数数[^\n]*项目 (\d+)\b',content)
        add('database',p,rel,content,kind='metric-definition',knowledge_category='metrics',
            title=title,game=game,version=version,data_source=METRIC_ENGINES[engine],
            provider_project=project[1] if project else '',source_sha256=sha(raw))
    for p in sql.glob('games/**/README.md'):
        rel = p.relative_to(sql)
        if len(rel.parts) == 6 and rel.parts[2] == 'metrics' and rel.parts[4] in METRIC_ENGINES:
            # Metric cards are curated separately from the executable SQL game allowlist.
            game, version, engine = rel.parts[1], rel.parts[3], rel.parts[4]
            if not re.fullmatch(r'[a-z0-9_]+', game) or not re.fullmatch(r'[a-z0-9_]+', version):
                continue
            raw = _read(p)
            content = raw.decode('utf-8-sig')
            if content and '内容统一维护在 [游戏数据逻辑规则]' not in content:
                add_metric(p,rel.as_posix(),raw,content,game,version,engine)
        elif permitted(rel):
            add('database',p,rel.as_posix(),kind='game-knowledge-readme',knowledge_category='game_knowledge',game=_game(rel))
    for p in sql.glob('games/**/GAME_LOGIC_RULES.md'):
        rel=p.relative_to(sql)
        raw=_read(p); text=raw.decode('utf-8-sig')
        if '内容统一维护在 [根 README' in text:continue
        cards=list(re.finditer(r'<!-- metric:([a-z0-9_]+):([a-z0-9_]+) -->\s*(.*?)\s*<!-- /metric -->',text,re.S))
        for card in cards:
            version,engine,content=card.groups()
            if engine in METRIC_ENGINES:
                add_metric(p,rel.as_posix()+f'#指标口径-{version}-{engine}',raw,content,_game(rel),version,engine)
        if rel.as_posix()=='games/GAME_LOGIC_RULES.md':
            add('database',p,rel.as_posix(),kind='game-logic',knowledge_category='game_knowledge',game='__shared__')
        elif permitted(rel):
            add('database',p,rel.as_posix(),text.split('<!-- metric:',1)[0].rstrip(),source_sha256=sha(raw),
                kind='game-logic',knowledge_category='game_knowledge',game=_game(rel))
    for p in store.root.glob('knowledge/games/*/*/*.md'):
        rel = p.relative_to(store.root)
        game, version = rel.parts[2:4]
        if game in allowed:
            add('database', p, rel.as_posix(), kind='game-logic', knowledge_category='game_knowledge',
                game=game, version=version)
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
                text=sanitize_method(p.read_text(encoding='utf-8-sig'))
                if text: add('methodology',p,str(p.relative_to(BASE)).replace('\\','/'),text,kind='business-method',knowledge_category='general_knowledge',game='__generic__',version='unversioned',architecture_agnostic=True,source_sha256=sha(_read(p)))
    # Reference collections use an explicit document list and their own browse group.
    for collection in config.get('knowledge_collections', []):
        source = store.source(collection['source']) if collection.get('source') else {}
        base = store.root / (source.get('root') or collection['root'])
        if not base.is_dir():
            continue
        documents = set(collection['documents'])
        if collection.get('discover_markdown'):
            documents.update(p.name for p in base.glob('*.md') if not p.name.startswith('.') and not p.is_symlink())
        for rel in sorted(documents):
            if Path(rel).suffix.lower() != '.md':
                raise Error('Knowledge collections accept Markdown documents only')
            if not safe_path(base,rel,False).is_file():
                continue
            text = safe_bytes(base, rel).decode('utf-8')
            metric_overview = collection['id'] == '__metric_library__'
            metadata={}
            if metric_overview and '<!-- metric-index -->' in text:
                metadata['source_sha256']=sha(safe_bytes(base,rel))
                text=text.split('<!-- metric-index -->',1)[1].split('<!-- /metric-index -->',1)[0].strip()
            add('methodology', base / rel, Path(rel).as_posix(), text,
                kind='metric-library' if metric_overview else 'reference-document',
                knowledge_category='metrics' if metric_overview else 'general_knowledge',
                **({'title':'指标库 · 通用定义与索引'} if metric_overview else {}),
                game=collection['id'], version='unversioned', collection_label=collection['label'],
                related_projects=source.get('related_projects', []),**metadata)
    for schedule in config.get('event_schedules', []):
        from .event_schedule import render

        base = store.root / (store.source(schedule['source'])['root'] if schedule.get('source') else schedule['root'])
        if not base.is_dir():
            continue
        rel = schedule['path']
        if not safe_path(base,rel,False).is_file():
            continue
        raw = safe_bytes(base,rel)
        text, table = render(raw,schedule)
        add('database', base / rel, Path(rel).as_posix(), text,
            kind='event-schedule', knowledge_category='event-schedule', title=schedule['title'],
            game=schedule['game'], version=schedule['version'], data_source=schedule['data_source'],
            provider_project=str(schedule['provider_project']), source_sha256=sha(raw), table=table)
    from .tracking import documents, workbook_bytes, workbook_preview

    tracking_games = {}
    for source in store.sources:
        if source.get('role') != 'events' or not source.get('games'):
            continue
        base = Path(source['root'])
        for document in documents(source):
            relative = document['path']
            path = base / relative
            game = document['game']
            tracking_games[game] = source['id']
            meta = dict(game=game, kind='tracking-document', knowledge_category='tracking',
                        data_source='thinkingdata', registered_source=source['id'],
                        tracking_artifact=document['artifact'], version=document['version'])
            if path.suffix.lower() == '.xlsx':
                raw = workbook_bytes(base, relative)
                preview, sheets = workbook_preview(safe_path(base, relative), document['sheets'])
                add('database', path, relative, preview, **meta, file_type='xlsx',
                    source_sha256=sha(raw), sheets=sheets, title=f'验收工作簿 · {path.name}')
            else:
                raw = safe_bytes(base, relative)
                content = raw.decode('utf-8-sig')
                heading = re.search(r'^#[ \t]+([^\r\n]+)', content, re.M)
                title = heading[1].strip() if heading else path.stem
                if document['artifact'] == 'project-readme':
                    title = '项目说明 · README.md'
                add('database', path, relative, content, **meta, source_sha256=sha(raw),
                    title=title)
    # Cases are strictly README.md; outputs and SQL are intentionally not traversed.
    cases=source_root(store,'cases',BASE/'fivecross-analysis-cases')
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
    for relative, engine in (
        ('platforms/kpi_overview_v1/README.md', 'mixed'),
        ('platforms/kpi_overview_v2/all_games_monthly_kpi.sql', 'thinkingdata'),
    ):
        path = cases / relative
        if path.is_file():
            add('cases', path, relative, kind='case', game='__shared__', data_source=engine)
    backup = next((s for s in store.sources if s.get('role') == 'backup'), None)
    if backup:
        backup_root = Path(backup['root'])
        for relative in ('README.md', 'docs/BACKUP_RUNBOOK.md'):
            if (backup_root / relative).is_file():
                raw = safe_bytes(backup_root, relative)
                add('database', backup_root / relative, relative, raw.decode('utf-8'),
                    kind='backup-reference', game='__local_backup__', data_source='local',
                    collection_label='本地备份参考')
    registry = {'schema':2,'scope':scope,'projects':[]}
    for game in sorted(allowed | tracking_games.keys()):
        versions = {entry['version'] for entry in entries if entry['game']==game and entry['version']!='unversioned'}
        registry['projects'].append(dict(id=game, name=game,
            source='fivecross-sql-lib' if game in allowed else tracking_games[game],
            registered_by='README / game rules scope' if game in allowed else 'Configured tracking game mapping',
            versions=sorted(versions)))
    manifest={'schema':1,'built_at':now(),'entries':[{k:v for k,v in e.items() if k not in ('text','table')} for e in entries], 'counts':{l:sum(e['layer']==l for e in entries) for l in ('database','methodology','cases','sql')},'sources':sorted({e['source'] for e in entries})}
    if source_signature:
        manifest['source_signature'] = source_signature
    _publish_json(root/'project-registry.json',registry)
    _publish_json(root/'entries.json',entries)
    _publish_json(root/'manifest.json',manifest)
    return {'counts':manifest['counts'],'total':len(entries),'manifest':'.harness/knowledge/manifest.json','stale':False}

def load(store):
    from .curation import published

    p=store.local('.harness/knowledge/entries.json')
    entries=json.loads(p.read_text(encoding='utf-8')) if p.is_file() else []
    return [*entries, *published(store)]

def projects(store):
    """Project-first overview: one card per game with per-layer counts."""
    agg={}
    counts = dict.fromkeys(DATA_SOURCES, 0)
    for e in load(store):
        engine = data_source(e)
        if engine in counts:
            counts[engine] += 1
        g=e.get('game','unknown')
        a=agg.setdefault(g,dict(game=g,total=0,by_layer={l:0 for l in ('event-schedule','metrics','database','methodology','cases','sql','tracking')}))
        if e.get('collection_label'):
            a['label'] = e['collection_label']
        if e.get('related_projects'):
            a['related_projects'] = e['related_projects']
        a['total']+=1
        category = e.get('knowledge_category')
        if category not in ('tracking','event-schedule','metrics'):
            category = e['layer']
        if category in a['by_layer']:a['by_layer'][category]+=1
    items=[agg[g] for g in sorted(agg,key=lambda g:(g.startswith('__'),g))]
    return dict(items=items,total=sum(a['total'] for a in items),
                data_sources=[dict(id=key,label=label,total=counts[key]) for key,label in DATA_SOURCES.items()])


def external_sources(store):
    from .retrieval import PROJECT_ALIASES, project_of

    knowledge = load(store)
    entries = [entry for entry in knowledge if not entry.get('game', '__unknown__').startswith('__')]
    games = sorted(set(PROJECT_ALIASES) | {entry['game'] for entry in entries}, key=len, reverse=True)
    metadata = {source['id']: source for source in store.sources}
    items = []
    for source in store.health():
        config = metadata[source['id']]
        root = store.root / config['root']
        projects = set(config.get('related_projects', [])) | set(config.get('games', {}).values())
        if config.get('role') in ('sql-library', 'cases', 'event-schedule'):
            projects.update(entry['game'] for entry in entries if Path(entry['source']).is_relative_to(root))
        if config.get('role') == 'backup':
            with store.db() as db:
                rows = db.execute("SELECT path FROM assets WHERE source=? AND kind='data' AND path GLOB 'games/*/*'",
                                  (source['id'],))
                folders = {project_of(row[0]).lower() for row in rows}
            for folder in folders:
                game = next((game for game in games if folder == game or folder.startswith(game+'_')), None)
                if game:
                    projects.add(game)
        items.append({**source, 'related_projects': sorted(projects)})
    published = [entry for entry in knowledge if entry.get('review_id')]
    items.append(dict(id='published-knowledge', label='知识沉淀', role='published-knowledge',
                      root=(store.root/'workspace/promotions').as_posix(), status='published', asset_count=len(published),
                      related_projects=sorted({entry['game'] for entry in published if not entry['game'].startswith('__')})))
    return dict(items=items, total=len(items))

def browse(store,q='',layer='',game='',limit=100,offset=0,engine=''):
    try:limit=max(1,min(200,int(limit)));offset=max(0,int(offset))
    except (ValueError,TypeError):raise Error('Invalid pagination')
    if len(q)>500:raise Error('Search too long')
    selected=[]
    for e in load(store):
        if game and e['game'] != game:
            continue
        if layer == 'reviewed':
            if not e.get('review_id'):
                continue
        elif layer == 'reviewed-method':
            if e.get('kind') != layer:
                continue
        elif layer in ('tracking','event-schedule','metrics'):
            if e.get('knowledge_category') != layer:
                continue
        elif layer and e['layer'] != layer:
            continue
        source = data_source(e)
        if engine and engine != source:
            continue
        if q and q.lower() not in (e.get('collection_label','')+' '+e.get('title','')+' '+e['source_path']+' '+e['text']).lower():continue
        selected.append({**{k:v for k,v in e.items() if k not in ('text','stored_path','table')},
                         'data_source':source,'id':sha((e['source']+'\0'+e['sha256']).encode())})
    selected.sort(key=lambda e:(e.get('kind')!='metric-library',bool(game and e.get('kind') not in ('event-schedule','metric-definition')),e['layer'],e['game'],e['source_path']))
    return dict(items=selected[offset:offset+limit],total=len(selected),limit=limit,offset=offset)

def _lookup(store,entry_id):
    for e in load(store):
        if sha((e['source']+'\0'+e['sha256']).encode())==entry_id:
            return e
    raise Error('Knowledge entry not found',404)

def detail(store,entry_id):
    e = _lookup(store,entry_id)
    artifact = {}
    if e.get('file_type') == 'xlsx':
        artifact['download'] = f'/api/knowledge/{entry_id}/download'
        try:
            _verified_workbook(store, e)
            stale = False
        except (Error, OSError):
            stale = True
    else:
        current = Path(e['source'])
        stale = not current.is_file() or sha(current.read_bytes())!=e.get('source_sha256',e['sha256'])
    return {**{k:v for k,v in e.items() if k!='stored_path'}, **artifact,
            'stale':stale,'historical_case':e['layer']=='cases'}

def _verified_workbook(store, e):
    from .tracking import workbook_bytes

    if e.get('kind') != 'tracking-document' or e.get('file_type') != 'xlsx':
        raise Error('Knowledge workbook not found',404)
    source = store.source(e['registered_source'])
    raw = workbook_bytes(source['root'], e['source_path'])
    if sha(raw) != e['source_sha256']:
        raise Error('埋点工作簿已更新，请同步知识库',409)
    return raw

def download_workbook(store,entry_id):
    e = _lookup(store,entry_id)
    return Path(e['source_path']).name, _verified_workbook(store, e)

def status(store):
    from .curation import published

    p=store.local('.harness/knowledge/manifest.json')
    ready=p.is_file()
    m=json.loads(p.read_text(encoding='utf-8')) if ready else {}
    def changed(entry):
        path = Path(entry['source'])
        try:
            if 'source_mtime_ns' in entry:
                stat = path.stat()
                return (stat.st_mtime_ns,stat.st_size)!=(entry['source_mtime_ns'],entry['source_size'])
            return sha(_read(path))!=entry.get('source_sha256',entry['sha256'])
        except OSError:
            return True
    stale=any(changed(entry) for entry in m.get('entries',[]))
    counts=m.get('counts',{}).copy()
    for entry in published(store):
        counts[entry['layer']]=counts.get(entry['layer'],0)+1
        ready=True
    return {'ready':ready,'stale':stale or not ready,'counts':counts,'built_at':m.get('built_at')}

PROJECT_TABLE = re.compile(r'\b(?:v_event_|v_user_|user_result_cluster_|dim_)(\d+)(?!\d)', re.I)


def provider_projects(text):
    return set(PROJECT_TABLE.findall(text))


def query_terms(question):
    words = set(re.findall(r'[a-z][a-z_0-9]{2,}', question.lower()[:1600]))
    words.difference_update({'case','sql','app','project','data','time','show','jump','which','what','and','with'})
    for chunk in re.findall(r'[\u4e00-\u9fff]{2,}', question[:1600]):
        words.update(chunk[i:i+2] for i in range(len(chunk)-1))
    words.difference_update({'数据','請問','请问','这个','那个','是否','的话','参考','显示','本周','的是'})
    if re.search(r'\bs\s*[-_ ]?(?:类|類|级|級|class|grade)',question,re.I):
        words.update(('s_class','s-grade','s级','s級','s类','s類'))
    if re.search(r'[点點]券|道具消耗|资源消耗|資源消耗',question):
        words.update(('stamps','consumption','spend','a_rst','resource_change','点券','點券','消耗','扣减'))
    return sorted(words)[:128]


KPI_REFERENCE = re.compile(
    r'(^|[_ /.-])(?:kpi|dau|mau|nuu|dnu|active|activity|retention|ltv|registration|rev|revenue)(?=$|[_ /.-])'
    r'|活[跃躍]|日活|新增|留存|收入|营收|營收|经营|經營', re.I)
KPI_SPECIALTY = re.compile(r'gacha|guide|tutorial|wallet|campaign|audit|卡池|抽卡|引导|引導|礼包|錢包', re.I)


def search(store, game='', version='', category='', keywords='', source='', project='', question='', *, profile='default'):
    terms=[x for x in str(keywords).lower().split() if x]
    signals=query_terms(question)
    out=[]
    for e in load(store):
        if game and e.get('game') not in (game,'__generic__','__shared__'):
            continue
        if version and e.get('version') not in version_variants(version)|{'unversioned'}:
            continue
        is_metric = e.get('kind') == 'metric-definition'
        if profile == 'kpi_focused':
            if e.get('game') != game or (not is_metric and e['layer']!='sql'):
                continue
            if e['layer']=='sql' and e.get('case_readme'):
                continue
        if profile in ('kpi_focused','kpi_expanded') and e['layer'] in ('cases','sql'):
            path=Path(e['source_path'])
            label=e.get('title','')+' '+(path.parent.name if e['layer']=='cases' else path.stem)
            if not KPI_REFERENCE.search(label) or KPI_SPECIALTY.search(label):
                continue
        engine = data_source(e)
        if source and e['layer'] in ('cases','sql') and engine and engine not in (source,'mixed'):
            continue
        body = e.get('text','')
        projects = provider_projects(body) if e['layer'] in ('cases','sql') else set()
        if is_metric:
            if source and engine != source:
                continue
            projects = {e['provider_project']} if e.get('provider_project') else set()
        if e.get('kind') == 'event-schedule':
            if source and engine != source:
                continue
            if question and not re.search(r'日程|日历|日曆|活动|活動|开池|開池|卡池|抽卡|限时|限時|复刻|復刻|gacha|schedule',question,re.I):
                continue
            projects = {e['provider_project']}
        if project and projects and project not in projects:
            continue
        if e.get('kind') == 'tracking-document':
            if (e.get('tracking_artifact') != 'project-readme' or (source and source != 'thinkingdata')
                    or category not in ('schema','event','')):
                continue
        hay=(e.get('title','')+' '+e.get('source_path','')+' '+e.get('text','')).lower()
        if e['layer']=='sql':
            dialect=e.get('dialect','')
            if source and dialect not in {'thinkingdata':{'trino'},'odps':{'maxcomputer','maxcompute'},'hologres':{'hologres','holo'},'local':{'duckdb'}}.get(source,set()):continue
            # Executable examples need an explicit matching version; broad game
            # rules may explain mappings, unversioned SQL must not supply schema.
            if (version and e.get('version') not in version_variants(version)
                    and (project == '19' or not (project and projects=={project}))):
                continue
        if e['layer']=='methodology' and category:
            words={'payment':('收入','付费','充值','营收','revenue','payment','ltv','买量','roi'),'kpi':('留存','活跃','kpi','dau','retention'),'event':('活动','event','campaign'),'schema':('埋点','schema','字段')}.get(category,())
            if words and not any(w in hay for w in words) and not (profile=='kpi_expanded' and KPI_REFERENCE.search(hay)):continue
        if terms and not any(t in hay for t in terms): continue
        label=(e.get('title','')+' '+e['source_path']).lower()
        relevance=sum(5 if term in label else int(term in hay) for term in signals)
        if set(signals).intersection(('s_class','s-grade')) and re.search(r'\bs[-_ ](?:class|grade)|s[级級类類]',label):
            relevance+=24
        if not (game or version or source or project or terms) and signals and not relevance:
            continue
        x={k:v for k,v in e.items() if k not in ('text','table')}
        x.update(preview=body[:12000], preview_truncated=len(body)>12000, relevance=relevance,
                 provider_project_match=bool(project and projects=={project}))
        out.append(x)
    order={'database':0,'methodology':1,'cases':2,'sql':3}
    return sorted(out,key=lambda x:(order[x['layer']],not (game and version and x.get('kind')=='metric-definition'),
                                   not x['provider_project_match'],-x['relevance'],x['source_path']))
