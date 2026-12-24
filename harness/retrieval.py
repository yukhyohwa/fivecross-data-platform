"""Project-first, version-gated metadata retrieval; never global similarity search."""
import re
import json
from pathlib import Path
from .core import Error

CATEGORIES={'kpi':('kpi','retention','active','dau','留存','活跃'),'event':('event','activity','campaign','活动'),'payment':('pay','recharge','revenue','付费','充值','收入'),'schema':('schema','tracking','埋点','字段'),'other':()}

# NL routing is deliberately registry/allow-list based.  Region words never
# become projects on their own; they only qualify a registered alias.
PROJECT_ALIASES={'crayon_shinchan':('crayon_shinchan','crayon shinchan','shinchan','蜡笔小新','蠟筆小新','小新'),
                 'captain_tsubasa':('captain_tsubasa','captain tsubasa','足球小将'),
                 'slam_dunk':('slam_dunk','slam dunk','灌篮高手','灌篮'),
                 'jump_assemble':('jump_assemble','jump assemble','jump','漫画群星','漫畫群星'),
                 'kurokos_basketball':('kurokos_basketball','黑子的篮球','黑子的籃球','黑篮','黑籃'),
                 'new_three_kingdoms':('new_three_kingdoms','新三国','新三国志','新三國志'),
                 'saint_seiya2':('saint_seiya2','圣斗士星矢2','圣斗士星矢 2','聖鬥士星矢2'),
                 'saint_seiya3':('saint_seiya3','圣斗士星矢3','圣斗士星矢 3','聖鬥士星矢3'),
                 'street_rivals':('street_rivals','全明星街球派对','全明星街球派對')}
REGION_VERSIONS={'韩国':'kr','韓國':'kr','韩服':'kr','韓服':'kr','korea':'kr','kr':'kr','台湾':'tw','台灣':'tw','臺灣':'tw','台服':'tw','繁体':'tw','繁體':'tw','繁中':'tw','taiwan':'tw','tw':'tw','tc':'tw','中国':'cn','中國':'cn','国服':'cn','國服':'cn','简体':'cn','簡體':'cn','简中':'cn','china':'cn','cn':'cn','日本':'jp','日服':'jp','japan':'jp','jp':'jp'}
ACTIVE_TERMS=('dau','mau','活跃','活躍','日活','周活','月活')
METRIC_CATEGORIES={'payment':('收入','营收','營收','充值','付费','付費','付款','revenue','payment','recharge'),'event':('活动','活動','事件','campaign','event'),'kpi':('kpi','留存','指标','指標','retention',*ACTIVE_TERMS),'schema':('埋点','埋點','字段','schema')}
# Pre-launch / historical windows live in the read-only backup, not the live provider.
HISTORY_WORDS=('上线前','开服前','公测前','内测','上市前','历史','备份')

def project_of(path):
    parts=path.replace('\\','/').split('/')
    if parts[0]=='games' and len(parts)>2:return parts[1]
    return parts[0] if len(parts)>1 else None

def tokens(path):return set(re.split(r'[^a-z0-9\u4e00-\u9fff]+',path.lower()))


def mentions(question, term):
    if not term.isascii():
        return term in question
    return re.search(r'(?<![a-z0-9_])'+re.escape(term.lower())+r'(?![a-z0-9_])',question) is not None


class Retrieval:
    def __init__(self,store):self.store=store
    def projects(self):
        from .knowledge import load
        registry=self.store.local('.harness/knowledge/project-registry.json')
        if registry.is_file():
            try:return sorted(x['id'] for x in json.loads(registry.read_text(encoding='utf-8')).get('projects',[]) if x.get('id'))
            except (ValueError,KeyError):raise Error('Project registry is invalid; run knowledge sync',409)
        with self.store.db() as db:
            paths=[r[0] for r in db.execute("SELECT path FROM assets WHERE source IN ('sql-library','cases')")]
        return sorted({p.split('/')[1] for p in paths if p.startswith('games/') and len(p.split('/'))>2} | {e.get('game') for e in load(self.store) if e.get('game')} | {s['game'] for s in self.store.sources if s.get('role')=='events' and s.get('game')})
    def status(self):
        from .knowledge import status as knowledge_status
        base=self.store.root.parent
        roots=[]
        for n in ('fivecross-events-tracking','shinchan-events-tracking'):
            configured=any(s.get('role')=='events' and Path(s['root'])==base/n for s in self.store.sources)
            roots.append(dict(name=n,exists=(base/n).is_dir(),configured=configured,status='Configured read-only' if configured else 'Not configured; available' if (base/n).is_dir() else 'Not configured; directory absent'))
        return dict(projects=self.projects(),categories=list(CATEGORIES),events_roots=roots,knowledge=knowledge_status(self.store),layers=['database','methodology','cases','sql'],optional_config='Harness config.json sources may register role=events with project directory layout, or explicit game for a single-project root. Version remains an exact path token. No external directories created')
    def detect(self,question):
        q=question.lower()
        games=[p for p in self.projects() if any(mentions(q,a) for a in PROJECT_ALIASES.get(p,(p,)))]
        versions=sorted({v for term,v in REGION_VERSIONS.items() if mentions(q,term)})
        categories=[c for c,terms in METRIC_CATEGORIES.items() if any(mentions(q,t) for t in terms)]
        # A reference to KPI SQL alone does not turn a revenue request into a second metric.
        if len(categories)>1 and 'kpi' in categories and not any(mentions(q,t) for t in (*ACTIVE_TERMS,'留存','retention')):
            categories.remove('kpi')
        return {'game':games,'version':versions,'category':categories}

    def infer(self,d):
        q=str(d.get('question','')).strip()
        from .portfolio import infer as infer_portfolio
        portfolio = infer_portfolio(q)
        if portfolio:
            return portfolio
        detected=self.detect(q)
        def candidates(field, values):
            explicit=str(d.get(field,'')).strip()
            return [explicit] if explicit else sorted(set(values))
        games=candidates('game',detected['game'])
        versions=candidates('version',detected['version'])
        explicit_version=str(d.get('version','')).strip().lower()
        if explicit_version: versions=[REGION_VERSIONS.get(explicit_version,explicit_version)]
        categories=candidates('category',detected['category'])
        source=str(d.get('source','')).strip()
        if source: sources=[source]
        else:
            # Jump CN is a China ThinkingData TA route (event4), not ODPS.
            if versions and versions[0]=='cn' and any(p=='jump_assemble' for p in games):
                sources=['thinkingdata']
            else:
                sources=['thinkingdata' if versions and versions[0] in ('kr','tw','jp') else 'odps' if versions and versions[0]=='cn' else 'thinkingdata']
        source=sources[0]
        if source=='thinkingdata' and versions and versions[0]=='cn':
            region=str(d.get('region','')).strip() or 'china'
        else:
            region=str(d.get('region','')).strip() or ('global' if source=='thinkingdata' else 'china')
        if any(w in q for w in HISTORY_WORDS):
            source='local'; region='local'
        missing=[]
        if len(games)!=1: missing.append({'field':'game','candidates':games,'reason':'问题未唯一匹配已注册项目'})
        if len(versions)!=1: missing.append({'field':'version','candidates':versions,'reason':'未唯一识别地区/版本'})
        if len(categories)!=1: missing.append({'field':'category','candidates':categories,'reason':'未唯一识别业务指标'})
        if missing:
            prompts={'game':'你想查哪个游戏？','version':'查哪个地区或版本，例如韩国、台湾或中国大陆？','category':'你想看收入、活跃、留存，还是其他指标？'}
            partial={k:values[0] for k,values in [('game',games),('version',versions),('category',categories)] if len(values)==1}
            return {'clarification':{'fields':missing,'message':' '.join(prompts[x['field']] for x in missing)},'partial_route':partial,'inferred':False}
        game,version,category=games[0],versions[0],categories[0]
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
    def search(self,d):
        inferred=None
        if d.get('mode')=='nl' and d.get('question') and (not d.get('game') or not d.get('version') or not d.get('category') or not d.get('source')):
            inferred=self.infer(d)
            if not inferred.get('inferred'): return inferred
            d={**d,**{k:inferred[k] for k in ('game','version','category','source','region','project')}}
        game=d.get('game','');version=d.get('version','').strip().lower();category=d.get('category','')
        if game not in self.projects() or not version or len(version)>50 or category not in CATEGORIES:raise Error('Clarification required: select exact game project, version and business category',409)
        terms=CATEGORIES[category];query=d.get('keywords','').strip().lower()
        from .knowledge import search as knowledge_search, status as knowledge_status, version_variants
        ks=knowledge_status(self.store)
        if ks['ready'] and not ks['stale']:
            items=knowledge_search(self.store,game,version,category,query,d.get('source',''))
            if category=='kpi' and any(mentions(str(d.get('question','')).lower(),w) for w in ACTIVE_TERMS):
                items.sort(key=lambda item:not any(word in item['source_path'].lower()
                                                   for word in ('dau','daily_active','活跃','活躍')))
            # Database rules are always first; methodology is deliberately sanitized.
            # Preserve candidates from every layer even when one layer has many hits.
            selected=[]
            for layer in ('database','methodology','cases','sql'):
                selected.extend([x for x in items if x['layer']==layer][:15])
            return dict(game=game,version=version,category=category,source=d.get('source',''),region=d.get('region',''),project=d.get('project',''),adapter=(inferred or {}).get('adapter'),inferred=inferred,tier='four-layer managed knowledge',layers=['database','methodology','cases','sql'],fallback_reason=None,unconfirmed=['Knowledge is evidence; validate mappings against live schema','SQL remains editable and must be user-reviewed'],items=selected,total=len(items),knowledge=ks)
        with self.store.db() as db:
            rows=[dict(r) for r in db.execute("SELECT id,source,path,kind,sha256,preview_available FROM assets WHERE kind IN ('sql','document') AND preview_available=1")]
        scoped=[]
        for a in rows:
            source=self.store.source(a['source'])
            assigned_game=source.get('game') if source.get('role')=='events' else None
            if (assigned_game or project_of(a['path']))!=game:continue
            path=a['path'].lower();pt=tokens(path)
            parts=path.split('/')
            if set(parts)&{'outputs','output','results','result','reports','merged_reports','raw','temp_queries','verification','screenshots'}:continue
            if a['kind']=='document' and not path.endswith('.md'):continue
            known_versions={'gl','tc','kr','cn','tw','jp'}
            if version in known_versions and (pt & known_versions)-version_variants(version):continue
            # Unversioned README is a discovery aid, not field evidence. Never send it implicitly.
            if not (pt & version_variants(version)):continue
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
