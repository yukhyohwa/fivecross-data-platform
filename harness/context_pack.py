"""Bounded, auditable excerpts from managed knowledge, never client-supplied text."""
import hashlib
import re
from pathlib import Path
from .knowledge import load, provider_projects, query_terms, sha, version_variants
from .routing import resolve

ROLES = {
    'database': 'Game rules and routing evidence; only explicitly matching version fields apply.',
    'methodology': 'Business reasoning only. External tables/columns are never schema evidence.',
    'cases': 'Historical methodology, definitions and verification ideas. Historical numbers are not current results; schema requires matching version and SQL evidence.',
    'sql': 'Complete reference SQL for this source and version; adapt dates only with explicit business evidence.',
}
WORDS = {
    'payment': ('收入','付费','充值','营收','货币','汇率','排除','黑名单','身份','revenue','payment','charge','currency','income','exchange'),
    'kpi': ('活跃','新增','留存','排除','账号','kpi','retention','login','new_role'),
    'event': ('活动','事件','event','campaign'),
    'schema': ('字段','埋点','身份','schema','tracking'),
}

def assemble(store, evidence, route, check_text):
    canonical={(e['source'],e['sha256']):e for e in load(store)}
    compact=bool(route.get('comparison_parent'))
    layer_budgets={'database':4200,'sql':6500,'cases':4000,'methodology':800} if compact else {
        'database':6000,'sql':10000,'cases':14000,'methodology':2000}
    layer_counts={'database':3,'sql':1,'cases':2,'methodology':1} if compact else {
        'database':4,'sql':2,'cases':5,'methodology':2}
    profile=evidence.get('profile','default')
    if profile=='kpi_focused':
        layer_budgets={'database':2200,'sql':5200}
        layer_counts={'database':1,'sql':1}
    elif profile=='kpi_expanded':
        layer_budgets={'database':4200,'sql':6500,'cases':3600,'methodology':800}
        layer_counts={'database':2,'sql':1,'cases':2,'methodology':1}
    elif profile=='clarification_expanded':
        layer_budgets={'database':4800,'sql':10000,'cases':5500,'methodology':800}
        layer_counts={'database':3,'sql':3,'cases':3,'methodology':1}
    references=[]; omitted=[]; budget=sum(layer_budgets.values())
    total_budget=budget
    mapping=resolve(store.root,route) or {}
    expected=str(mapping.get('event_project',''))
    task_terms=query_terms(str(route.get('question','')))
    words=WORDS.get(route.get('category'),())
    def relevant(text):
        hay=text.lower()
        score=sum(word in hay for word in words) + 4 * sum(term in hay for term in task_terms)
        if profile=='kpi_focused' and text.endswith('.sql'):
            dimensions={'channel':('渠道','channel'), 'country':('国家','country')}
            question=str(route.get('question','')).lower()
            score-=4*sum(dimension in hay and not any(term in question for term in labels)
                         for dimension,labels in dimensions.items())
        return score
    # Reserve room for complete executable references before optional methods.
    for layer in ('database','sql','cases','methodology'):
        if layer not in layer_budgets:
            continue
        layer_budget=layer_budgets[layer]
        candidates=[(x,canonical[(x['source'],x['sha256'])]) for x in evidence.get('items',[])
                    if x.get('layer')==layer and (x.get('source'),x.get('sha256')) in canonical]
        candidates.sort(key=lambda pair:(not (pair[1].get('kind')=='metric-definition'
                    and pair[1]['game']==route.get('game')
                    and pair[1]['version'] in version_variants(route.get('version',''))),
                    not pair[0].get('provider_project_match'),
                    -(pair[0].get('relevance',0) + 2*relevant(pair[1]['source_path'])),
                    pair[1].get('version') not in version_variants(route.get('version','')),
                    pair[1]['source_path']))
        selected=0
        for match_info, entry in candidates:
            if selected >= layer_counts[layer]:break
            try:
                fresh=sha(Path(entry['source']).read_bytes())==entry.get('source_sha256',entry['sha256'])
            except OSError:
                fresh=False
            if not fresh:
                omitted.append(dict(path=entry['source_path'],reason='Source changed after indexing'));continue
            text=entry['text']; segments=[]
            exact_project=bool(expected and provider_projects(text)=={expected})
            is_schedule=entry.get('kind')=='event-schedule'
            is_metric=entry.get('kind')=='metric-definition'
            if is_schedule or is_metric:
                exact_project=bool(expected and entry.get('provider_project')==expected)
            if layer=='sql':
                if entry.get('version') not in version_variants(route.get('version','')) and not exact_project:
                    continue
                if len(text)>18000 or len(text)>budget or len(text)>layer_budget:
                    omitted.append(dict(path=entry['source_path'],reason='Complete SQL exceeds context budget; never truncate executable SQL'));continue
                if expected and any(n!=expected for n in re.findall(r'(?:v_event_|user_result_cluster_|\bdim_)(\d+)',text)):
                    omitted.append(dict(path=entry['source_path'],reason='Reference SQL contains a different provider project'));continue
                segments=[dict(start=0,end=len(text),text=text)]
            else:
                # Keep complete paragraphs and exact source offsets. Large documents
                # remain eligible; disclose every bounded selection as an excerpt.
                paragraphs=[]
                for match in re.finditer(r'\S[\s\S]*?(?=\n\s*\n|\Z)',text):
                    paragraph=match.group()
                    if len(paragraph)>6000:continue
                    if expected and layer in ('database','cases') and not (is_metric and exact_project):
                        ids=provider_projects(paragraph) | set(re.findall(r'\bApp\s*(\d+)',paragraph,re.I))
                        if ids - {expected}:continue
                    headings=re.findall(r'(?m)^#{1,6}\s+(.+)$',text[:match.start()])
                    paragraphs.append(dict(start=match.start(),end=match.end(),section=headings[-1] if headings else 'Introduction',text=paragraph))
                ranked=sorted(paragraphs,key=lambda p:(-(relevant(p['text'])+relevant(p['section'])),p['start']))
                used=0
                excerpt_budget=4000 if is_schedule else {'database':2200,'cases':2800,'methodology':1000}[layer]
                for p in ranked:
                    size=len(p['text'])+len(p.get('section',''))+5
                    if used+size>min(excerpt_budget,layer_budget,budget):continue
                    segments.append(p);used+=size
                segments.sort(key=lambda p:p['start'])
            if not segments:continue
            body='\n\n'.join(('['+p['section']+']\n' if p.get('section') else '')+p['text'] for p in segments)
            if len(body)>budget or len(body)>layer_budget:continue
            try:check_text(body)
            except Exception:
                omitted.append(dict(path=entry['source_path'],reason='Context content filter rejected this reference'));continue
            for p in segments:
                p['sha256']=hashlib.sha256(p.pop('text').encode('utf-8')).hexdigest()
            role=ROLES[layer]
            if is_schedule:
                role = 'Scheduled game activity names, dates and configured IDs. Scope the date and activity filters to the matching event project. The schedule does not establish observed activity or live schema.'
            if is_metric:
                role = 'Curated metric definitions for this game, version and data source. Honor all stated evidence and historical limits. Use matching SQL or schema evidence for fields and report unverified definitions as gaps.'
            if layer=='cases' and exact_project:
                role += f' This case references verified event project {expected}; documented period mappings apply to this project and their stated windows.'
            references.append(dict(asset_id='',path=entry['source_path'],source=entry['source'],sha256=entry['sha256'],source_sha256=entry.get('source_sha256',entry['sha256']),content_sha256=entry['sha256'],
                                   layer=layer,role=role,game=entry['game'],version=entry['version'],provider_project=expected if exact_project else '',
                                   excerpted=layer!='sql',segments=segments,untrusted_definition=body))
            budget-=len(body);layer_budget-=len(body);selected+=1
    return references,dict(profile=profile,layers={layer:sum(r['layer']==layer for r in references) for layer in ROLES},
                           missing_layers=[layer for layer in ROLES if not any(r['layer']==layer for r in references)],
                           omitted=omitted,character_budget=total_budget,used_characters=total_budget-budget)
