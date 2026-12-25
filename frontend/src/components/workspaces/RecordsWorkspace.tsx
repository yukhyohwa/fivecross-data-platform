import {useEffect, useRef, useState} from 'react';
import {api, type AnyRecord} from '../../services/api';
import {useStore, type CurationKind as Kind} from '../../stores/useStore';
import {runSelection} from '../../services/conversation';

const kindLabels = {sql:'SQL', method:'分析方法'};
const reviewLabels:Record<string,string> = {draft:'待审核', approved:'已入库', rejected:'已退回'};
const kinds:Kind[] = ['sql','method'];
const candidateKind=(item:AnyRecord):Kind=>item.curation==='method'||item.target==='cases'||item.method?'method':'sql';

export function TaskWorkspace(){
  const [items,setItems]=useState<AnyRecord[]>([]);
  const [error,setError]=useState('');
  const [editing,setEditing]=useState<{id:string;kind:Kind}|null>(null);
  const set=useStore(s=>s.set);
  const load=()=>api.runs().then(d=>setItems(d.items||[])).catch(e=>setError(e.message));
  useEffect(()=>{void load()},[]);
  return <section className="workspace-page">
    <div className="section-title"><h1>查询记录</h1><span>{items.length} 条运行记录</span></div>
    <button onClick={load}>刷新进度</button>
    {error&&<p role="alert">{error}</p>}
    {items.map(run=>{
      const complete=(run.status||run.state)==='completed';
      return <article className="panel record-card" key={run.id}>
        <b>{run.title}</b><span>{run.status||run.state} · {run.stage||'SQL 执行'}</span>
        <p>{run.error||[run.source||run.route?.source,run.project||run.route?.project].filter(Boolean).join(' · ')}</p>
        <div className="toolbar">
          <button onClick={()=>set({workspace:'query',...runSelection(run)})}>查看运行与结果</button>
          {complete&&(run.sql||run.query_run_id)&&<button onClick={()=>setEditing({id:run.id,kind:'sql'})}>提炼 SQL</button>}
          {complete&&<button onClick={()=>setEditing({id:run.id,kind:'method'})}>提炼分析方法</button>}
        </div>
        {editing&&editing.id===run.id&&<ExtractionForm key={editing.kind} runId={run.id} kind={editing.kind}
          close={()=>setEditing(null)}/>}
      </article>;
    })}
    {!items.length&&<p className="empty-state">尚无查询记录。</p>}
  </section>;
}

export function ExtractionForm({runId,kind,close}:{runId:string;kind:Kind;close:()=>void}){
  const form=useRef<HTMLFormElement>(null);
  const [draft,setDraft]=useState<AnyRecord|null>(null);
  const [error,setError]=useState('');
  const [saving,setSaving]=useState(false);
  const set=useStore(s=>s.set);
  useEffect(()=>{
    let active=true;
    form.current?.scrollIntoView({block:'start'});
    api.get(`runs/${runId}/extract?kind=${kind}`).then(d=>{if(active)setDraft(d)})
      .catch(e=>{if(active)setError(e.message)});
    return ()=>{active=false};
  },[runId,kind]);
  const submit=async()=>{
    if(!draft||saving)return;
    setSaving(true);setError('');
    try {
      const saved=await api.post(`runs/${runId}/extract`,{kind,title:draft.title,text:draft.text});
      set({workspace:'promotions',curationKind:kind,reviewFocus:saved.id});
    } catch(e:any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };
  return <form ref={form} className="board-settings curation-form" onSubmit={e=>{e.preventDefault();void submit()}}>
    <h3>{kind==='sql'?'提炼 SQL':'提炼分析方法'}</h3>
    {error&&<p role="alert">{error}</p>}
    {!draft&&!error&&<p role="status">正在读取查询记录…</p>}
    {draft&&<>
      <ExtractionEvidence draft={draft}/>
      <label>名称<input value={draft.title} maxLength={180} onChange={e=>setDraft({...draft,title:e.target.value})}/></label>
      <label>{kind==='sql'?'SQL 正文':'分析方法正文'}<textarea rows={12} className={kind==='sql'?'curation-code':''}
        value={draft.text} onChange={e=>setDraft({...draft,text:e.target.value})}/></label>
    </>}
    <p className="muted">提交后进入「知识沉淀 → {kindLabels[kind]}」，审核通过后可在「知识库 → {kind==='sql'?'参考 SQL':'分析方法'}」查看。</p>
    <div className="toolbar">
      <button className="primary" disabled={saving||!draft?.title.trim()||!draft?.text.trim()}>提交审核</button>
      <button type="button" onClick={close} disabled={saving}>取消</button>
    </div>
  </form>;
}

function ExtractionEvidence({draft}:{draft:AnyRecord}){
  const evidence=draft.evidence||{};
  const fields=[
    ['数据范围',Object.values(draft.route).filter(Boolean)],
    ['统计窗口',draft.date_window],
    ['币种',draft.currency],
    ['本地文件',evidence.file],
    ['工作表',evidence.worksheet],
    ['取数表',evidence.tables],
    ['结果列',evidence.columns],
    ['分组',evidence.dimensions],
    ['聚合与去重',evidence.aggregates],
    ['筛选字段',evidence.filters],
    ['关联字段',evidence.join_fields],
    ['跨游戏目标',evidence.targets],
    ['结果行数',evidence.row_count],
    ['人工核对',evidence.validation],
  ].filter(([,value])=>Array.isArray(value)?value.length:value!==undefined&&value!==null&&value!=='');
  return <details className="curation-evidence">
    <summary>提炼依据</summary>
    <dl>{fields.map(([label,value])=><div key={label}><dt>{label}</dt>
      <dd>{Array.isArray(value)?value.join(' · '):String(value)}</dd></div>)}</dl>
    {evidence.analysis?.summary&&<p><b>本次解读（供核对）</b> {evidence.analysis.summary}</p>}
    {!!evidence.analysis?.caveats?.length&&<ul>{evidence.analysis.caveats.map((item:string,index:number)=><li key={index}>{item}</li>)}</ul>}
  </details>;
}

export function PromotionWorkspace(){
  const [items,setItems]=useState<AnyRecord[]>([]);
  const [legacyCases,setLegacyCases]=useState<AnyRecord[]>([]);
  const [error,setError]=useState('');
  const kind=useStore(s=>s.curationKind);
  const focus=useStore(s=>s.reviewFocus);
  const [selected,setSelected]=useState<string|null>(focus);
  const set=useStore(s=>s.set);
  const load=()=>Promise.all([api.get('promotions'),api.get('method-cases')]).then(([promotions,cases])=>{
    setItems(promotions.items||[]);setLegacyCases(cases.items||[]);
  }).catch(e=>setError(e.message));
  useEffect(()=>{void load()},[]);
  useEffect(()=>{
    const item=items.find(candidate=>candidate.id===focus);
    if(!item)return;
    setSelected(item.id);set({curationKind:candidateKind(item),reviewFocus:null});
  },[focus,items,set]);
  const candidates=items.filter(item=>item.curation);
  const counts=Object.fromEntries(kinds.map(category=>[
    category,candidates.filter(item=>candidateKind(item)===category&&item.state==='draft').length,
  ]));
  const visible=candidates.filter(item=>candidateKind(item)===kind);
  const previous=[...items.filter(item=>!item.curation),...legacyCases].filter(item=>candidateKind(item)===kind);
  return <section className="workspace-page">
    <div className="section-title"><h1>知识沉淀</h1></div>
    <div className="toolbar curation-filters" role="group" aria-label="沉淀分类">
      {kinds.map(category=><button key={category} aria-pressed={kind===category} className={kind===category?'active':''}
        onClick={()=>{set({curationKind:category});setSelected(null)}}>
        {kindLabels[category]} <small>{counts[category]} 项待审核</small>
      </button>)}
      {kind==='method'&&<button onClick={()=>set({workspace:'assets',knowledgeFocus:{layer:'reviewed-method'}})}>查看已入库分析方法</button>}
    </div>
    {error&&<p role="alert">{error}</p>}
    {visible.map(item=><article className="panel record-card" key={item.id}>
      <b>{item.title}</b><span>{reviewLabels[item.state]}</span>
      <button onClick={()=>setSelected(selected===item.id?null:item.id)} aria-expanded={selected===item.id}>
        {selected===item.id?'收起候选':item.state==='draft'?'查看并审核':'查看审核记录'}
      </button>
      {selected===item.id&&<ReviewCandidate key={item.id} id={item.id} reload={load}/>}
    </article>)}
    {!visible.length&&<p className="empty-state">查询记录中提炼的{kindLabels[kind]}会在这里等待审核。</p>}
    {previous.length>0&&<details className="panel"><summary>历史候选 · {previous.length} 项</summary>
      {previous.map(item=><details key={item.id}><summary>{item.title||item.id} · {item.state||'本地方法候选'}</summary>
        {(item.path||item.candidate_path)&&<small>{item.path||item.candidate_path}</small>}
        {item.method&&Object.entries(item.method).map(([key,value])=><p key={key}>{String(value)}</p>)}
      </details>)}
    </details>}
  </section>;
}

function ReviewCandidate({id,reload}:{id:string;reload:()=>Promise<void>}){
  const [item,setItem]=useState<AnyRecord|null>(null);
  const [note,setNote]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const set=useStore(s=>s.set);
  useEffect(()=>{
    let active=true;
    api.get(`promotions/${id}`).then(d=>{if(active)setItem(d)}).catch(e=>{if(active)setError(e.message)});
    return ()=>{active=false};
  },[id]);
  const review=async(state:'approved'|'rejected')=>{
    setBusy(true);setError('');
    try {
      await api.post(`promotions/${id}/review`,{state,review_note:note});
      setItem(await api.get(`promotions/${id}`));
      await reload();
    } catch(e:any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  const openSource=async()=>{
    if(!item)return;
    try{
      const run=await api.run(item.run_id);
      set({workspace:'query',...runSelection(run)});
    }catch(e:any){setError(e.message)}
  };
  return <div className="board-settings curation-form">
    {error&&<p role="alert">{error}</p>}
    {!item&&!error&&<p role="status">正在读取候选正文…</p>}
    {item&&<>
      <p className="muted">{Object.values(item.route||{}).filter(Boolean).join(' · ')}</p>
      <div className="toolbar"><button onClick={openSource} disabled={busy}>查看来源查询</button></div>
      {(item.files||[]).map((file:AnyRecord)=><pre className="curation-preview" key={file.name}>{file.text}</pre>)}
      {item.state==='draft'?<>
        <label>审核意见<textarea rows={3} value={note} onChange={e=>setNote(e.target.value)}/></label>
        <div className="toolbar">
          <button className="primary" disabled={busy||!note.trim()} onClick={()=>review('approved')}>通过并入库</button>
          <button disabled={busy} onClick={()=>review('rejected')}>退回</button>
        </div>
      </>:<>
        {item.review_note&&<p>{item.review_note}</p>}
        {item.knowledge&&<button onClick={()=>set({workspace:'assets',knowledgeFocus:{...item.knowledge,layer:item.curation==='method'?'reviewed-method':'sql'}})}>在知识库查看</button>}
      </>}
    </>}
  </div>;
}
