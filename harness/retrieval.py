"""Discover knowledge broadly and narrow it with any supplied query scope."""
import re
import json
from pathlib import Path
from .core import Error

CATEGORIES={'kpi':('kpi','retention','active','dau','留存','活跃'),'event':('event','activity','campaign','活动'),'payment':('pay','recharge','revenue','付费','充值','收入'),'schema':('schema','tracking','埋点','字段'),'other':()}

# NL routing is deliberately registry/allow-list based.  Region words never
# become projects on their own; they only qualify a registered alias.
PROJECT_ALIASES={'crayon_shinchan':('crayon_shinchan','crayon shinchan','shinchan','蜡笔小新','蠟筆小新','小新'),
                 'kochikame':('kochikame','乌龙派出所','烏龍派出所','乌龙','烏龍'),
                 'bleach':('bleach','死神','境界'),
                 'captain_tsubasa':('captain_tsubasa','captain tsubasa','足球小将','队长小翼','足小'),
                 'slam_dunk':('slam_dunk','slam dunk','灌篮高手','灌篮'),
                 'jump_assemble':('jump_assemble','jump assemble','jump','漫画群星','漫畫群星'),
                 'kurokos_basketball':('kurokos_basketball','黑子的篮球','黑子的籃球','黑篮','黑籃','黑子'),
                 'new_three_kingdoms':('new_three_kingdoms','新三国','新三国志','新三國志'),
                 'saint_seiya2':('saint_seiya2','圣斗士星矢2','圣斗士星矢 2','聖鬥士星矢2'),
                 'saint_seiya3':('saint_seiya3','星矢3','星矢 3'),
                 'street_rivals':('street_rivals','街头篮球','街頭籃球','街篮','全明星街球派对','全明星街球派對')}
REGION_VERSIONS={'韩国':'kr','韓國':'kr','韩服':'kr','韓服':'kr','korea':'kr','kr':'kr','台湾':'tw','台灣':'tw','臺灣':'tw','台服':'tw','繁体':'tw','繁體':'tw','繁中':'tw','taiwan':'tw','tw':'tw','tc':'tw','中国':'cn','中國':'cn','国服':'cn','國服':'cn','简体':'cn','簡體':'cn','简中':'cn','china':'cn','cn':'cn','日本':'jp','日服':'jp','japan':'jp','jp':'jp'}
ACTIVE_TERMS=('dau','mau','au','活跃','活躍','日活','周活','月活')
REGION_VERSIONS.update({'全球服':'gl','全球':'gl','gl':'gl','东南亚':'sea','東南亞':'sea','sea':'sea','新加坡':'sg','sg':'sg'})
METRIC_CATEGORIES={'payment':('收入','营收','營收','充值','付费','付費','付款','revenue','payment','recharge'),'event':('活动','活動','事件','campaign','event','gacha','卡池','抽卡','参与率','參與率','跃之星','躍之星'),'kpi':('kpi','留存','指标','指標','retention','新增','日新','nu','dnu','nuu',*ACTIVE_TERMS),'schema':('埋点','埋點','字段','schema')}
# Pre-launch / historical windows live in the read-only backup, not the live provider.
HISTORY_WORDS=('上线前','开服前','公测前','内测','上市前','历史数据','歷史資料','备份')
PROJECT_HINT = re.compile(r'(?:(?:数数|數數|ta)\s*)?(?:项目|項目|\bproject|游戏\s*id|遊戲\s*id)\s*(?:id|编号|編號)?\s*[:：#=]?\s*(\d+|g\d{8})(?![a-z0-9]|\s*[年月日]|[-/]\d)', re.I)


def project_of(path):
    parts=path.replace('\\','/').split('/')
    if parts[0]=='games' and len(parts)>2:return parts[1]
    return parts[0] if len(parts)>1 else None

def tokens(path):return set(re.split(r'[^a-z0-9\u4e00-\u9fff]+',path.lower()))


def region_hint(question):
    if re.search(r'海外|國際服|国际服|\bglobal\b',question,re.I):
        return 'global'
    if re.search(r'(?:数数|數數|thinkingdata)\s*(?:中国|中國|国内|china)|(?:中国|中國|国内)\s*(?:数数|數數|thinkingdata)',question,re.I):
        return 'china'
    return ''


def mentions(question, term):
    if not term.isascii():
        return term in question
    return re.search(r'(?<![a-z0-9_])'+re.escape(term.lower())+r'(?![a-z0-9_])',question) is not None


def focused_kpi_request(question, category):
    question=question.lower()
    return (category in ('kpi','payment')
            and not any(mentions(question,term) for term in METRIC_CATEGORIES['event'])
            and (category=='kpi' or re.search(r'本月|上月|当月|月度|分日|每日|每天|\d+\s*月|\bavg_(?:daily_)?(?:dau|nuu?)\b',question)
                 or any(mentions(question,term) for term in METRIC_CATEGORIES['kpi'])))


class Retrieval:
    def __init__(self,store):self.store=store
    def projects(self):
        from .knowledge import load
        registry=self.store.local('.harness/knowledge/project-registry.json')
        tracked_games = {game for source in self.store.sources if source.get('role')=='events'
                         for game in source.get('games',{}).values()}
        if registry.is_file():
            try:return sorted(tracked_games | {x['id'] for x in json.loads(registry.read_text(encoding='utf-8')).get('projects',[]) if x.get('id')})
            except (ValueError,KeyError):raise Error('Project registry is invalid; run knowledge sync',409)
        with self.store.db() as db:
            paths=[r[0] for r in db.execute("SELECT path FROM assets WHERE source IN ('sql-library','cases')")]
        return sorted(tracked_games | {p.split('/')[1] for p in paths if p.startswith('games/') and len(p.split('/'))>2} | {e.get('game') for e in load(self.store) if e.get('game')} | {s['game'] for s in self.store.sources if s.get('role')=='events' and s.get('game')})
    def status(self):
        from .knowledge import status as knowledge_status
        base=self.store.root.parent
        roots=[]
        for n in ('thinkingdata-events-validation','fivecross-events-tracking','shinchan-events-tracking'):
            configured=any(s.get('role')=='events' and Path(s['root'])==base/n for s in self.store.sources)
            roots.append(dict(name=n,exists=(base/n).is_dir(),configured=configured,status='Configured read-only' if configured else 'Not configured; available' if (base/n).is_dir() else 'Not configured; directory absent'))
        return dict(projects=self.projects(),categories=list(CATEGORIES),events_roots=roots,knowledge=knowledge_status(self.store),layers=['database','methodology','cases','sql'],optional_config='Harness config.json sources may register role=events with project directory layout, or explicit game for a single-project root. Version remains an exact path token. No external directories created')
    def detect(self,question):
        q=question.lower()
        games=[p for p in self.projects() if any(mentions(q,a) for a in PROJECT_ALIASES.get(p,(p,)))]
        if '星矢' in q and not set(games)&{'saint_seiya2','saint_seiya3'} and 'saint_seiya2' in self.projects():
            games.append('saint_seiya2')
        versions=sorted({v for term,v in REGION_VERSIONS.items() if mentions(q,term)})
        categories=[c for c,terms in METRIC_CATEGORIES.items() if any(mentions(q,t) for t in terms)]
        # A reference to KPI SQL alone does not turn a revenue request into a second metric.
        if len(categories)>1 and 'kpi' in categories and not any(mentions(q,t) for t in (*ACTIVE_TERMS,'留存','retention')):
            categories.remove('kpi')
        ids = PROJECT_HINT.findall(q)
        return {'game':games,'version':versions,'category':categories,'project':ids[-1:]}

    def infer(self,d):
        q=str(d.get('question','')).strip()
        from .comparison import infer as infer_targets, sources
        detected=self.detect(q)
        targets = infer_targets(self, q, detected, d)
        if targets is not None:
            if not targets:
                return dict(inferred=False, clarification={'message':'请逐组指定游戏和地区或版本，例如小新韩国、小新繁体、灌篮中国。'})
            if len(targets) > 32:
                raise Error('一次最多处理 32 个游戏与版本组合')
            category = d.get('category') or next((c for c in ('payment','kpi','event','schema') if c in detected['category']), 'other')
            routes = []
            for target in targets:
                route = self.infer(dict(target, question=q, category=category, _comparison_target=True))
                routes.append({**target, **route})
            if len(routes) == 1:
                return routes[0]
            return dict(inferred=True, targets=routes)
        def candidates(field, values):
            explicit=str(d.get(field,'')).strip()
            return [explicit] if explicit else sorted(set(values))
        games=candidates('game',detected['game'])
        versions=candidates('version',detected['version'])
        explicit_version=str(d.get('version','')).strip().lower()
        if explicit_version: versions=[REGION_VERSIONS.get(explicit_version,explicit_version)]
        categories=candidates('category',detected['category'])
        activity_metric = any(mentions(q,t) for t in ('gacha','卡池','抽卡','参与率','參與率','限时刊物','限時刊物'))
        category = d.get('category') or ('event' if activity_metric else next(
            (item for item in ('payment','kpi','event','schema') if item in categories),'other'))
        named_sources = sources(q)
        source=str(d.get('source','')).strip() or (named_sources[0] if len(named_sources)==1 else '')
        project = str(d.get('project') or ('' if d.get('_comparison_target') else next(iter(detected['project']),'')))
        explicit_region = d.get('region') or region_hint(q)
        from .routing import mappings
        if source != 'local' and (games or project) and (project or not any(word in q for word in HISTORY_WORDS)):
            game_routes = [entry for entry in mappings(self.store.root) if not games or entry['game'] in games]
            routes = [entry for entry in game_routes
                      if (not versions or entry['version'] in versions)
                      and (not source or entry['source']==source)
                      and (not explicit_region or entry['region']==explicit_region)
                      and (not project or project==str(entry['project']))]
            if len(routes)==1:
                route = routes[0]
                return {**{key:route[key] for key in ('game','version','source','region','project')},
                        'inferred':True,'category':category,
                        'adapter':'cli' if route['source']=='thinkingdata' else None}
            if project:
                partial = {'project':project,'category':category}
                if len(games)==1:partial['game']=games[0]
                if len(versions)==1:partial['version']=versions[0]
                if source:partial['source']=source
                message = f'项目 {project} 的已登记连接和当前条件未唯一匹配。请确认该项目的数据源或区服。'
                return dict(inferred=False,partial_route=partial,clarification={'message':message})
            if len(games)==len(versions)==1 and game_routes and not any(entry['version']==versions[0] for entry in game_routes):
                available='、'.join(sorted({entry['version'].upper() for entry in game_routes}))
                message=f'该游戏没有已登记的 {versions[0].upper()} 版本。可查询版本为 {available}，请确认是否改用该范围。'
                return dict(inferred=False,partial_route=dict(game=games[0],category=category),clarification={'message':message})
        if source: sources=[source]
        else:
            # Jump CN is a China ThinkingData TA route (event4), not ODPS.
            if versions and versions[0]=='cn' and any(p=='jump_assemble' for p in games):
                sources=['thinkingdata']
            else:
                sources=['thinkingdata' if versions and versions[0] in ('kr','tw','jp') else 'odps' if versions and versions[0]=='cn' else 'thinkingdata']
        source=sources[0]
        region=explicit_region or ('china' if versions and versions[0]=='cn' else 'global')
        if source=='local':
            region='local'
        history_terms = tuple(word for word in HISTORY_WORDS if word!='内测') if d.get('edition') else HISTORY_WORDS
        if not d.get('source') and not named_sources and any(w in q for w in history_terms):
            source='local'; region='local'
        missing=[]
        if len(games)!=1: missing.append({'field':'game','candidates':games,'reason':'问题未唯一匹配已注册项目'})
        if len(versions)!=1: missing.append({'field':'version','candidates':versions,'reason':'未唯一识别地区/版本'})
        if missing:
            prompts={'game':'实际取数要用哪个游戏或项目号？','version':'实际取数要用哪个地区或版本？'}
            partial={k:values[0] for k,values in [('game',games),('version',versions)] if len(values)==1}
            partial['category']=category
            return {'clarification':{'fields':missing,'message':' '.join(prompts[x['field']] for x in missing)},'partial_route':partial,'inferred':False}
        game,version=games[0],versions[0]
        if source=='local':
            return {'inferred':True,'game':game,'version':version,'category':category,'source':'local','region':'local','project':'backup','adapter':None,'evidence':{'aliases':list(PROJECT_ALIASES.get(game,(game,))),'region_version':version,'metric':category,'source_rule':'历史/上线前窗口 → 只读历史备份（local/backup），需匹配游戏+版本的数据文件'}}
        configured=[s for s in self.store.sources if s.get('id')==source or s.get('source')==source]
        route_project=next((s.get('project') for s in configured if s.get('region',region)==region and s.get('game',game)==game),game)
        # ThinkingData CLI project IDs are not the game registry IDs. Keep the
        # verified overseas mapping from `thinkingdata-cli project info list`.
        from .routing import resolve
        mapped=resolve(self.store.root,dict(game=game,version=version,source=source,region=region))
        if mapped:route_project=str(mapped['project'])
        return {'inferred':True,'game':game,'version':version,'category':category,'source':source,'region':region,'project':route_project,'adapter':'cli' if source=='thinkingdata' else None,'evidence':{'aliases':list(PROJECT_ALIASES.get(game,(game,))),'region_version':version,'metric':category,'source_rule':'Jump 中国 → ThinkingData CLI event4；其他韩国/台湾/日本等海外版本 → ThinkingData CLI；其他中国版本 → configured ODPS'}}
    def search(self,d,*,profile='default'):
        inferred=None
        question=str(d.get('question',''))
        if d.get('mode')=='nl' and question and not all(d.get(k) for k in ('game','version','category','source')):
            inferred=self.infer(d)
            detected=self.detect(question)
            if (d.get('project') or detected['project']) and inferred.get('inferred') and not inferred.get('targets'):
                scope={k:inferred[k] for k in ('game','version','category','source','region','project')}
            else:
                scope={k:detected[k][0] for k in ('game','version','project') if len(detected[k])==1}
                scope['category']=inferred.get('category') or inferred.get('partial_route',{}).get('category')
                scope['region']=region_hint(question)
            d={**{k:value for k,value in scope.items() if value},**{k:value for k,value in d.items() if value!=''}}
        from .comparison import sources
        engines=sources(question)
        source=d.get('source') or (engines[0] if len(engines)==1 else '')
        game=d.get('game','');version=d.get('version','').strip().lower();category=d.get('category','') or 'other'
        if (game and game not in self.projects()) or len(version)>50 or category not in CATEGORIES:
            raise Error('无效的游戏、地区或检索分类')
        terms=CATEGORIES[category];query=d.get('keywords','').strip().lower()
        from .knowledge import search as knowledge_search, status as knowledge_status, version_variants
        from .routing import resolve
        ks=knowledge_status(self.store)
        mapping=resolve(self.store.root,{**d,'source':source}) or {}
        requested_project=str(d.get('project',''))
        project=str(mapping.get('event_project') or (requested_project
                    if requested_project.isdigit() and source in ('thinkingdata','') else ''))
        if ks['ready']:
            items=knowledge_search(self.store,game,version,category,query,source,project,question,profile=profile)
            # Database rules are always first; methodology is deliberately sanitized.
            # Preserve candidates from every layer even when one layer has many hits.
            selected=[]
            for layer in ('database','methodology','cases','sql'):
                selected.extend([x for x in items if x['layer']==layer][:15])
            return dict(game=game,version=version,category=category,source=d.get('source',''),region=d.get('region',''),project=d.get('project',''),adapter=(inferred or {}).get('adapter'),inferred=inferred,tier='four-layer managed knowledge',profile=profile,layers=['database','methodology','cases','sql'],fallback_reason=None,unconfirmed=['Knowledge is evidence; validate mappings against live schema','SQL remains editable and must be user-reviewed'],items=selected,total=len(items),knowledge=ks)
        if profile=='kpi_focused':
            return dict(game=game,version=version,category=category,source=source,region=d.get('region',''),
                        project=requested_project,profile=profile,items=[],total=0,knowledge=ks)
        with self.store.db() as db:
            rows=[dict(r) for r in db.execute("SELECT id,source,path,kind,sha256,preview_available FROM assets WHERE kind IN ('sql','document') AND preview_available=1")]
        scoped=[]
        for a in rows:
            source=self.store.source(a['source'])
            assigned_game=source.get('game') if source.get('role')=='events' else None
            parts = a['path'].split('/')
            if source.get('role') == 'events' and len(parts)>2 and parts[0]=='game':
                assigned_game=source.get('games',{}).get(parts[1],assigned_game)
            if game and (assigned_game or project_of(a['path']))!=game:continue
            path=a['path'].lower();pt=tokens(path)
            parts=path.split('/')
            if set(parts)&{'outputs','output','results','result','reports','merged_reports','raw','temp_queries','verification','screenshots'}:continue
            if a['kind']=='document' and not path.endswith('.md'):continue
            known_versions={'gl','tc','kr','cn','tw','jp'}
            if version in known_versions and (pt & known_versions)-version_variants(version):continue
            # Unversioned README is a discovery aid, not field evidence. Never send it implicitly.
            if version and not (pt & version_variants(version)):continue
            if terms and not any(t in path for t in terms) and not (path.endswith('/readme.md') and parts[-2]==version and len(parts)==(4 if parts[0]=='games' else 3)):continue
            if query and query not in path:continue
            a.update(game=game,version=version,category=category,version_evidence='Exact path token; semantics need user verification',confirmed=False)
            scoped.append(a)
        primary=[a for a in scoped if a['source'] in ('sql-library','cases')]
        roles={s['id']:s.get('role') for s in self.store.sources}
        fallback=[a for a in scoped if roles.get(a['source']) in ('adhoc','events')]
        selected=primary if primary else fallback
        selected.sort(key=lambda a:(not a['path'].lower().endswith('readme.md'),a['source']!='cases',a['path']))
        return dict(game=game,version=version,category=category,source=d.get('source',''),region=d.get('region',''),project=d.get('project',''),adapter=(inferred or {}).get('adapter'),inferred=inferred,tier='project knowledge / mature cases' if primary else 'project adhoc / event definitions',fallback_reason=None if primary else 'No matching project AND version AND category paths in SQL Library/Cases; no cross-project or cross-version fallback',unconfirmed=['Path tokens do not prove field semantics or live schema','Unversioned and other-version material excluded; add an explicit project/version mapping before use'],items=selected[:60],total=len(selected))
    def approve(self,d,ids):
        evidence=self.search(d);allowed={a.get('id') for a in evidence['items'] if a.get('id')}
        if any(aid not in allowed for aid in ids):raise Error('Reference outside project/version/category tier; retrieve again',409)
        return evidence
