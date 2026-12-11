"""Bounded, auditable excerpts from managed knowledge, never client-supplied text."""
import hashlib
import re
from .knowledge import load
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
    references=[]; omitted=[]; budget=32000
    mapping=resolve(store.root,route) or {}
    expected=str(mapping.get('event_project',''))
    words=WORDS.get(route.get('category'),())
    def relevant(text):return sum(w in text.lower() for w in words)
    # Reserve room for complete executable references before optional methods.
    for layer in ('database','sql','cases','methodology'):
        layer_budget={'database':8000,'sql':12000,'cases':10000,'methodology':2000}[layer]
        candidates=[canonical[(x['source'],x['sha256'])] for x in evidence.get('items',[])
                    if x.get('layer')==layer and (x.get('source'),x.get('sha256')) in canonical]
        candidates.sort(key=lambda e:(e.get('version')!=route.get('version'),-relevant(e['source_path']+' '+e['text']),e['source_path']))
        selected=0
        for entry in candidates:
            if selected >= {'database':4,'methodology':2,'cases':3,'sql':2}[layer]:break
            text=entry['text']; segments=[]
            if layer=='sql':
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
                    if layer=='database' and expected:
                        ids=re.findall(r'(?:v_event_|user_result_cluster_|\bdim_|App\s*)(\d+)',paragraph,re.I)
                        if any(n!=expected for n in ids):continue
                    headings=re.findall(r'(?m)^#{1,6}\s+(.+)$',text[:match.start()])
                    paragraphs.append(dict(start=match.start(),end=match.end(),section=headings[-1] if headings else 'Introduction',text=paragraph))
                ranked=sorted(paragraphs,key=lambda p:(-relevant(p['text']),p['start']))
                used=0
                for p in ranked:
                    size=len(p['text'])+len(p.get('section',''))+5
                    if used+size>min({'database':2200,'cases':2800,'methodology':1000}[layer],layer_budget,budget):continue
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
            references.append(dict(asset_id='',path=entry['source_path'],source=entry['source'],sha256=entry['sha256'],source_sha256=entry.get('source_sha256',entry['sha256']),content_sha256=entry['sha256'],
                                   layer=layer,role=ROLES[layer],game=entry['game'],version=entry['version'],
                                   excerpted=layer!='sql',segments=segments,untrusted_definition=body))
            budget-=len(body);layer_budget-=len(body);selected+=1
    return references,dict(layers={layer:sum(r['layer']==layer for r in references) for layer in ROLES},
                           missing_layers=[layer for layer in ROLES if not any(r['layer']==layer for r in references)],
                           omitted=omitted,character_budget=32000,used_characters=32000-budget)
