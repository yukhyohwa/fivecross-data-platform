import {useEffect, useRef, useState} from 'react';
import {api, type AnyRecord} from '../../services/api';
import {useStore, type CurationKind as Kind} from '../../stores/useStore';
import {openRecordedRun} from '../../stores/askSessions';
import {projectNameOf} from '../../services/projectNames';
import Icon from '../layout/Icon';
import {openSqlTrial} from '../../services/sqlTrial';

const kindLabels = {sql:'SQL', method:'分析方法'};
const reviewLabels:Record<string,string> = {draft:'待审核', approved:'已入库', rejected:'已退回'};
const kinds:Kind[] = ['sql','method'];
const candidateKind=(item:AnyRecord):Kind=>item.curation==='method'||item.target==='cases'||item.method?'method':'sql';
const runLabels:Record<string,string>={completed:'已完成',queued:'排队中',running:'运行中',needs_clarification:'待补充',failed:'失败',stopped:'已停止'};
const reviewChecks=[
  ['scope','来源查询、游戏版本和统计窗口已核对'],
  ['definitions','粒度、指标口径、币种及排除条件已核对'],
  ['reuse','复用时需调整的日期、参数和适用限制已说明'],
] as const;
const displayDate=(value?:string)=>value ? new Date(value).toLocaleString('zh-CN',{hour12:false}) : '';
const scopeOf=(item:AnyRecord)=>[item.game&&projectNameOf(item.game),item.version,item.source,item.project&&`项目 ${item.project}`].filter(Boolean).join(' · ');

export function TaskWorkspace(){
  const [items,setItems]=useState<AnyRecord[]>([]);
  const [promotions,setPromotions]=useState<AnyRecord[]>([]);
  const [search,setSearch]=useState('');
  const [status,setStatus]=useState('');
  const [historyView,setHistoryView]=useState<'recent'|'starred'|'hidden'>('recent');
  const [confirmClear,setConfirmClear]=useState(false);
  const [mutating,setMutating]=useState(false);
  const [message,setMessage]=useState('');
  const [error,setError]=useState('');
  const [editing,setEditing]=useState<{id:string;kind:Kind}|null>(null);
  const set=useStore(s=>s.set);
  const load=()=>{setError('');return Promise.all([api.runs(),api.get('promotions')]).then(([runs,candidates])=>{
    setItems(runs.items||[]);set({runs:runs.items||[]});setPromotions((candidates.items||[]).filter((item:AnyRecord)=>item.curation));
  }).catch(e=>setError(e.message))};
  useEffect(()=>{void load()},[]);
  const byRun=new Map<string,AnyRecord[]>();
  for(const candidate of promotions){
    for(const id of new Set<string>([candidate.run_id,candidate.executed_run_id].filter(Boolean))){
      byRun.set(id,[...(byRun.get(id)||[]),candidate]);
    }
  }
  const hidden=items.filter(run=>run.history_hidden);
  const starred=items.filter(run=>run.starred);
  const selectedHistory=historyView==='hidden'?hidden:historyView==='starred'?starred:items.filter(run=>!run.history_hidden);
  const canClear=items.some(run=>!run.history_hidden&&!run.starred&&['completed','failed'].includes(run.state||run.status));
  const visible=selectedHistory.filter(run=>(!status||status===(run.status||run.state))&&
    [run.title,run.question,run.id,scopeOf(run.route||run)].filter(Boolean).join(' ').toLowerCase().includes(search.trim().toLowerCase()));
  const changeHistory=async(path:string,data:AnyRecord,success:(response:AnyRecord)=>string)=>{
    setMutating(true);setError('');setMessage('');
    try{
      const result=await api.post(path,data);
      await load();
      setMessage(success(result));
    }catch(e:any){setError(e.message)}
    finally{setMutating(false);setConfirmClear(false)}
  };
  const clearHistory=async()=>{
    setEditing(null);
    await changeHistory('runs/history/clear',{},result=>`已从列表隐藏 ${result.hidden} 条查询记录。`);
  };
  return <section className="workspace-page">
    <div className="section-title"><h1>查询记录</h1><span>{visible.length} / {selectedHistory.length} 条运行记录</span></div>
    <div className="toolbar curation-filters">
      <input aria-label="搜索查询记录" placeholder="搜索问题、游戏或运行编号" value={search} onChange={e=>setSearch(e.target.value)}/>
      <select aria-label="查询状态" value={status} onChange={e=>setStatus(e.target.value)}><option value="">全部状态</option>
        {Object.entries(runLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select>
      <select aria-label="记录范围" value={historyView} onChange={e=>{setHistoryView(e.target.value as typeof historyView);setEditing(null);setConfirmClear(false)}}>
        <option value="recent">查询记录</option><option value="starred">已收藏 · {starred.length}</option>
        <option value="hidden">已隐藏 · {hidden.length}</option>
      </select>
      <button onClick={load}>刷新进度</button>
      {historyView==='hidden'
        ? <button disabled={mutating||!hidden.length}
          onClick={()=>void changeHistory('runs/history/restore',{},result=>`已恢复 ${result.restored} 条查询记录。`)}>恢复全部</button>
        : <button disabled={mutating||!canClear} onClick={()=>setConfirmClear(value=>!value)} aria-expanded={confirmClear}>清空未收藏记录</button>}
    </div>
    {confirmClear&&<section className="panel history-clear" aria-label="确认清空记录">
      <p>将已结束且未收藏的记录从列表隐藏。可以在「已隐藏」中恢复。</p>
      <div className="toolbar"><button disabled={mutating} className="primary" onClick={()=>void clearHistory()}>确认清空</button>
        <button onClick={()=>setConfirmClear(false)} disabled={mutating}>取消</button></div>
    </section>}
    {error&&<p role="alert">{error}</p>}
    {message&&<p role="status">{message}</p>}
    {visible.map(run=>{
      const complete=(run.status||run.state)==='completed';
      const linked=byRun.get(run.id)||[];
      const state=run.status||run.state;
      const title=run.title||run.question||'查询运行';
      const starAction=run.starred?'取消收藏':'收藏';
      return <article className="panel record-card" key={run.id}>
        <div className="record-heading"><b>{title}</b>
          <button type="button" className="history-star quiet-button" aria-pressed={!!run.starred} aria-label={`${starAction} ${title}`} title={starAction}
            disabled={mutating} onClick={()=>void changeHistory(`runs/${run.id}/star`,{starred:!run.starred},result=>result.starred?'已收藏。':'已取消收藏。')}>
            <Icon name="star" size={18}/>
          </button>
        </div>
        <span>{[runLabels[state]||state,run.route?.targets&&`跨项目 · ${run.route.targets.length} 个目标`,displayDate(run.created_at)].filter(Boolean).join(' · ')}</span>
        {run.question&&run.title&&run.title!==run.question&&<p className="record-query">{run.question}</p>}
        <p>{run.error||scopeOf(run.route||run)}</p>
        <div className="toolbar">
          <button onClick={()=>openRecordedRun(run)}>查看运行与结果</button>
          {complete&&(run.sql||run.query_run_id)&&<button onClick={()=>setEditing({id:run.id,kind:'sql'})}>提炼 SQL</button>}
          {complete&&<button onClick={()=>setEditing({id:run.id,kind:'method'})}>提炼分析方法</button>}
        </div>
        {linked.length>0&&<div className="toolbar curation-links">{linked.map(item=><button key={item.id} title={item.title}
          onClick={()=>set({workspace:'promotions',curationKind:candidateKind(item),reviewFocus:item.id})}>
          {kindLabels[candidateKind(item)]} · {reviewLabels[item.state]}{item.revision>1?` · 第 ${item.revision} 版`:''}
        </button>)}</div>}
        {editing&&editing.id===run.id&&<ExtractionForm key={editing.kind} runId={run.id} kind={editing.kind}
          close={()=>setEditing(null)}/>}
      </article>;
    })}
    {!visible.length&&<p className="empty-state">{search||status?'没有匹配的查询记录。':historyView==='starred'?'尚未收藏查询。':historyView==='hidden'?'没有已隐藏的查询记录。':'尚无查询记录。'}</p>}
  </section>;
}

type RevisionInput={id:string; title:string; text:string; note?:string};

export function ExtractionForm({runId,kind,close,revision,onSubmitted}:{runId:string;kind:Kind;close:()=>void;revision?:RevisionInput;onSubmitted?:()=>Promise<void>}){
  const form=useRef<HTMLFormElement>(null);
  const [draft,setDraft]=useState<AnyRecord|null>(null);
  const [error,setError]=useState('');
  const [saving,setSaving]=useState(false);
  const [checking,setChecking]=useState(false);
  const [preflight,setPreflight]=useState<AnyRecord|null>(null);
  const set=useStore(s=>s.set);
  useEffect(()=>{
    let active=true;
    form.current?.scrollIntoView({block:'start'});
    api.get(`runs/${runId}/extract?kind=${kind}`).then(d=>{
      if(active)setDraft(revision?{...d,title:revision.title,text:revision.text}:d);
    })
      .catch(e=>{if(active)setError(e.message)});
    return ()=>{active=false};
  },[runId,kind,revision?.id]);
  const updateDraft=(patch:AnyRecord)=>{
    setPreflight(null);setError('');setDraft(current=>current?{...current,...patch}:null);
  };
  const check=async()=>{
    if(!draft||saving||checking)return;
    setChecking(true);setError('');setPreflight(null);
    try{setPreflight(await api.post(`runs/${runId}/extract`,{kind,title:draft.title,text:draft.text,check_only:true}))}
    catch(e:any){setError(e.message)}
    finally{setChecking(false)}
  };
  const submit=async()=>{
    if(!draft||saving||checking)return;
    setSaving(true);setError('');
    try {
      const saved=await api.post(`runs/${runId}/extract`,{kind,title:draft.title,text:draft.text,revision_of:revision?.id});
      if(onSubmitted)await onSubmitted();
      set({workspace:'promotions',curationKind:kind,reviewFocus:saved.id});
    } catch(e:any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };
  return <form ref={form} className="board-settings curation-form" onSubmit={e=>{e.preventDefault();void submit()}}>
    <h3>{revision?'修改后重新提交':kind==='sql'?'提炼 SQL':'提炼分析方法'}</h3>
    {error&&<p role="alert">{error}</p>}
    {revision?.note&&<p><b>上次退回意见</b> {revision.note}</p>}
    {!draft&&!error&&<p role="status">正在读取查询记录…</p>}
    {draft&&<>
      <ExtractionEvidence draft={draft}/>
      <label>名称<input value={draft.title} maxLength={180} disabled={saving||checking} onChange={e=>updateDraft({title:e.target.value})}/></label>
      <label>{kind==='sql'?'SQL 正文':'分析方法正文'}<textarea rows={12} className={kind==='sql'?'curation-code':''}
        value={draft.text} disabled={saving||checking} onChange={e=>updateDraft({text:e.target.value})}/></label>
    </>}
    {preflight&&<div role="status" className="settings-message">
      {kind==='sql'?'已通过只读及数据范围检查。':'已通过标题及正文检查。'}
      {preflight.sql_changed&&' 提交稿与来源 SQL 不同，仍需验证修改后的业务结果。'}
      {!!preflight.evidence?.tables?.length&&<p>提交稿取数表：{preflight.evidence.tables.join(' · ')}</p>}
    </div>}
    <p className="muted">提交后进入「知识沉淀 → {kindLabels[kind]}」，审核通过后可在「知识库 → {kind==='sql'?'参考 SQL':'分析方法'}」查看。</p>
    <div className="toolbar">
      <button className="primary" disabled={saving||checking||!draft?.title.trim()||!draft?.text.trim()}>提交审核</button>
      <button type="button" onClick={check} disabled={saving||checking||!draft?.title.trim()||!draft?.text.trim()}>{checking?'检查中…':'检查提交稿'}</button>
      <button type="button" onClick={close} disabled={saving||checking}>取消</button>
    </div>
  </form>;
}

function ExtractionEvidence({draft,expanded=false}:{draft:AnyRecord;expanded?:boolean}){
  const evidence=draft.evidence||{};
  const fields=[
    ['数据范围',scopeOf(draft.route||{})],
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
  return <details className="curation-evidence" open={expanded||undefined}>
    <summary>来源与取数依据</summary>
    <dl>{fields.map(([label,value])=><div key={label}><dt>{label}</dt>
      <dd>{Array.isArray(value)?value.join(' · '):String(value)}</dd></div>)}</dl>
    {evidence.analysis?.summary&&<p><b>本次解读（供核对）</b> {evidence.analysis.summary}</p>}
    {!!evidence.analysis?.caveats?.length&&<ul>{evidence.analysis.caveats.map((item:string,index:number)=><li key={index}>{item}</li>)}</ul>}
    {!!evidence.comparison_issues?.length&&<ul>{evidence.comparison_issues.map((issue:AnyRecord,index:number)=><li key={index}>
      {issue.target&&`${scopeOf(issue.target)} · `}{issue.message}
    </li>)}</ul>}
  </details>;
}

export function PromotionWorkspace(){
  const [items,setItems]=useState<AnyRecord[]>([]);
  const [legacyCases,setLegacyCases]=useState<AnyRecord[]>([]);
  const [error,setError]=useState('');
  const [status,setStatus]=useState('');
  const [search,setSearch]=useState('');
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
    setStatus('');setSearch('');
    setSelected(item.id);set({curationKind:candidateKind(item),reviewFocus:null});
  },[focus,items,set]);
  const candidates=items.filter(item=>item.curation);
  const counts=Object.fromEntries(kinds.map(category=>[
    category,candidates.filter(item=>candidateKind(item)===category&&item.state==='draft').length,
  ]));
  const visible=candidates.filter(item=>candidateKind(item)===kind&&(!status||item.state===status)&&
    [item.title,item.run_id,scopeOf(item.route||{})].filter(Boolean).join(' ').toLowerCase().includes(search.trim().toLowerCase()));
  const successors=new Map(candidates.filter(item=>item.revision_of).map(item=>[item.revision_of,item.id]));
  const previous=[...items.filter(item=>!item.curation),...legacyCases].filter(item=>candidateKind(item)===kind);
  return <section className="workspace-page">
    <div className="section-title"><h1>知识沉淀</h1></div>
    <div className="toolbar curation-filters" role="group" aria-label="沉淀分类">
      {kinds.map(category=><button key={category} aria-pressed={kind===category} className={kind===category?'active':''}
        onClick={()=>{set({curationKind:category});setSelected(null);setStatus('')}}>
        {kindLabels[category]} <small>{counts[category]} 项待审核</small>
      </button>)}
      {kind==='method'&&<button onClick={()=>set({workspace:'assets',knowledgeFocus:{layer:'reviewed-method'}})}>查看已入库分析方法</button>}
    </div>
    <div className="toolbar curation-filters">
      <input aria-label="搜索沉淀记录" placeholder="搜索名称、游戏或来源编号" value={search} onChange={e=>setSearch(e.target.value)}/>
      <select aria-label="审核状态" value={status} onChange={e=>setStatus(e.target.value)}><option value="">全部状态</option>
        {Object.entries(reviewLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}
      </select>
    </div>
    {error&&<p role="alert">{error}</p>}
    {visible.map(item=><article className="panel record-card" key={item.id}>
      <b>{item.title}</b><span>{[reviewLabels[item.state],scopeOf(item.route||{}),`第 ${item.revision||1} 版`,displayDate(item.updated_at)].filter(Boolean).join(' · ')}</span>
      <button onClick={()=>setSelected(selected===item.id?null:item.id)} aria-expanded={selected===item.id}>
        {selected===item.id?'收起候选':item.state==='draft'?'查看并审核':'查看审核记录'}
      </button>
      {selected===item.id&&<ReviewCandidate key={item.id} id={item.id} nextRevision={successors.get(item.id)} reload={load}/>}
    </article>)}
    {!visible.length&&<p className="empty-state">{status||search?'没有符合筛选条件的记录。':`查询记录中提炼的${kindLabels[kind]}会在这里等待审核。`}</p>}
    {previous.length>0&&<details className="panel"><summary>历史候选 · {previous.length} 项</summary>
      {previous.map(item=><details key={item.id}><summary>{item.title||item.id} · {item.state||'本地方法候选'}</summary>
        {(item.path||item.candidate_path)&&<small>{item.path||item.candidate_path}</small>}
        {item.method&&Object.entries(item.method).map(([key,value])=><p key={key}>{String(value)}</p>)}
      </details>)}
    </details>}
  </section>;
}

function ReviewCandidate({id,nextRevision,reload}:{id:string;nextRevision?:string;reload:()=>Promise<void>}){
  const [item,setItem]=useState<AnyRecord|null>(null);
  const [note,setNote]=useState('');
  const [checked,setChecked]=useState<string[]>([]);
  const [revising,setRevising]=useState(false);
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
      await api.post(`promotions/${id}/review`,{state,review_note:note,review_checks:state==='approved'?checked:[]});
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
      openRecordedRun(run);
    }catch(e:any){setError(e.message)}
  };
  const file=item?.files?.[0];
  return <div className="board-settings curation-form">
    {error&&<p role="alert">{error}</p>}
    {!item&&!error&&<p role="status">正在读取候选正文…</p>}
    {item&&<>
      <div className="toolbar">
        <button onClick={openSource} disabled={busy}>查看来源查询</button>
        {item.revision_of&&<button onClick={()=>set({reviewFocus:item.revision_of})}>查看上一版与退回意见</button>}
      </div>
      <ExtractionEvidence draft={{route:item.route,date_window:item.quality?.date,currency:item.quality?.currency,evidence:item.evidence}} expanded/>
      {item.sql_changed&&<p className="settings-message">提交稿改动了 SQL。来源查询的结果仅用于核对原稿。</p>}
      {!!item.candidate_evidence?.tables?.length&&<p><b>提交稿取数表</b> {item.candidate_evidence.tables.join(' · ')}</p>}
      {file&&<details open><summary>{item.curation==='sql'?'SQL 正文':'分析方法正文'}</summary>
        <pre className="curation-preview">{file.text}</pre>
      </details>}
      {item.state==='draft'?<>
        <fieldset className="curation-checklist">
          <legend>入库核对</legend>
          {reviewChecks.map(([check,label])=><label key={check}><input type="checkbox" checked={checked.includes(check)}
            onChange={e=>{const selected=e.target.checked;setChecked(previous=>selected?[...previous,check]:previous.filter(key=>key!==check))}}/>{label}</label>)}
        </fieldset>
        <label>审核意见<textarea rows={3} value={note} placeholder="记录核对依据，或说明退回后需要修改的内容" onChange={e=>setNote(e.target.value)}/></label>
        <div className="toolbar">
          <button className="primary" disabled={busy||!note.trim()||checked.length!==reviewChecks.length} onClick={()=>review('approved')}>通过并入库</button>
          <button disabled={busy||!note.trim()} onClick={()=>review('rejected')}>退回</button>
        </div>
      </>:<>
        {item.review_note&&<p><b>{item.state==='rejected'?'退回意见':'审核意见'}</b> {item.review_note}</p>}
        {!!item.review_checks?.length&&<ul>{reviewChecks.filter(([check])=>item.review_checks.includes(check)).map(([check,label])=><li key={check}>{label}</li>)}</ul>}
        {item.knowledge&&<button onClick={()=>set({workspace:'assets',knowledgeFocus:{...item.knowledge,layer:item.curation==='method'?'reviewed-method':'sql'}})}>在知识库查看</button>}
        {item.knowledge&&item.curation==='sql'&&<button disabled={busy} onClick={()=>{
          setBusy(true);void openSqlTrial(item.id).catch(e=>setError(e.message)).finally(()=>setBusy(false));
        }}>带入 SQL 工作台试跑</button>}
        {!!item.trials?.length&&<ul>{item.trials.map((trial:AnyRecord)=><li key={trial.id}>
          <button type="button" onClick={()=>void api.run(trial.id).then(openRecordedRun).catch(e=>setError(e.message))}>
            {displayDate(trial.finished_at||trial.created_at)} · {trial.knowledge_trial?.sql_changed?'修改 SQL 后试跑':'原 SQL 试跑'} · {runLabels[trial.state]||trial.state}
          </button>
        </li>)}</ul>}
        {item.state==='rejected'&&nextRevision&&<button onClick={()=>set({reviewFocus:nextRevision})}>查看后续版本</button>}
        {item.state==='rejected'&&!nextRevision&&file&&!revising&&<button onClick={()=>setRevising(true)}>修改后重新提交</button>}
      </>}
      {item.state==='rejected'&&file&&revising&&<ExtractionForm runId={item.run_id}
        kind={candidateKind(item)} close={()=>setRevising(false)} onSubmitted={reload}
        revision={{id:item.id,title:item.title,text:item.curation==='method'?file.text.replace(/^# [^\n]+\r?\n\r?\n/,''):file.text,note:item.review_note}}/>}
    </>}
  </div>;
}
