import {useCallback, useEffect, useState} from 'react';
import {api} from '../../services/api';
import Icon from '../layout/Icon';
import {ResultAnalysis} from '../query/ResultPanel';
import ComparisonReview from '../query/ComparisonReview';
import Chart, {visibleColumns, type BoardViz} from './Chart';
import SqlAdjustment from './SqlAdjustment';

export type Widget = {id: string; title: string; question: string; sql?: string; portfolio?: boolean; comparison?: boolean; size?:'medium'|'large'; pinned?:boolean; viz: BoardViz; refresh: {mode: string; time: string; strategy: string}; next_run_at: string | null; last_run_at?: string; last_run_id?: string};
type LayoutChange={size?:Widget['size']; pinned?:boolean; move?:'earlier'|'later'};
const VIZ_LABEL: Record<string, string> = {line: '折线', bar: '柱状', pie: '饼图', table: '表格'};
const hasSavedSql = (widget: Widget) => !!widget.sql && !widget.comparison && !widget.portfolio;

export default function Dashboard() {
  const [items, setItems] = useState<Widget[]>([]);
  const [error, setError] = useState('');
  const [layoutBusy,setLayoutBusy]=useState(false);
  const load = useCallback(() => api.get('dashboards').then(d => setItems(d.items || [])).catch(e => setError(e.message)), []);
  useEffect(() => {load()}, [load]);
  const refreshAll = async () => {
    setError('');
    const failures:string[]=[];
    for (const w of items.filter(hasSavedSql)) {
      try {await api.post(`dashboards/${w.id}/refresh`, {})}
      catch(error){failures.push(`${w.title} · ${error instanceof Error?error.message:'数据刷新失败'}`)}
    }
    if(failures.length)setError(failures.join('；'));
    void load();
  };
  const updateLayout=async(id:string,change:LayoutChange)=>{
    setLayoutBusy(true);setError('');
    try{const response=await api.post(`dashboards/${id}/layout`,change);setItems(response.items||[])}
    catch(error){setError(error instanceof Error?error.message:'看板布局保存失败')}
    finally{setLayoutBusy(false)}
  };
  return <section className="workspace-page dashboard-page">
    <div className="section-title"><h1>订阅看板</h1><span>{items.length} 份报表</span><button onClick={refreshAll} disabled={!items.some(hasSavedSql)}><Icon name="sync" size={15}/>刷新全部数据</button></div>
    {error && <p role="alert">{error}</p>}
    {!items.length && <p className="empty-state">查询完成后，点击结果中的「保存到订阅看板」。</p>}
    <div className="board-grid">{items.map((w,index) => <WidgetCard key={w.id} w={w} onChanged={load}
      layoutBusy={layoutBusy} onLayout={change=>void updateLayout(w.id,change)}
      canMoveEarlier={index>0&&!!items[index-1].pinned===!!w.pinned}
      canMoveLater={index+1<items.length&&!!items[index+1].pinned===!!w.pinned}/>)}</div>
  </section>;
}

function WidgetCard({w,onChanged,onLayout,layoutBusy,canMoveEarlier,canMoveLater}:{
  w:Widget;onChanged:()=>void;onLayout:(change:LayoutChange)=>void;layoutBusy:boolean;canMoveEarlier:boolean;canMoveLater:boolean
}) {
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [tick, setTick] = useState(0);
  const [open, setOpen] = useState(false);
  const [draftQuestion, setDraftQuestion] = useState<string|null>(null);
  const [sqlEdit,setSqlEdit] = useState<{saved:string;sql:string;baseRunId:string}|null>(null);
  const [analysisRun, setAnalysisRun] = useState<string|null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState<{id:string;message:string}|null>(null);
  const [form, setForm] = useState({title:w.title,viz:w.viz,mode:w.refresh.mode,time:w.refresh.time});
  useEffect(() => {
    let active = true; let timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      try {
        const r = await api.get(`dashboards/${w.id}/result`);
        if (!active) return;
        setResult(r); setError('');
        if (r.analysis_pending || r.adjustment?.state==='queued' || ['queued', 'running'].includes(r.state)) timer = setTimeout(loop, 2500);
      } catch (e: any) {if (active) setError(e.message)}
    };
    loop();
    return () => {active = false; clearTimeout(timer)};
  }, [w.id, w.last_run_id, tick]);
  const question = result?.question ?? w.question;
  const savedSql = result?.sql ?? w.sql;
  const sqlBaseRunId = result?.sql_base_run_id ?? w.last_run_id;
  const canRefreshData = hasSavedSql({...w,sql:savedSql});
  const canEditSql = !!savedSql && !!sqlBaseRunId && canRefreshData;
  const viz: BoardViz = result?.viz || w.viz;
  const columns: string[] = result?.columns || [];
  const adjusting = result?.adjustment?.state==='queued';
  const refreshing = ['queued', 'running'].includes(result?.state);
  const analysisVisible = result?.state==='completed' && result.run_id===analysisRun;
  const analyze = async (regenerate=false) => {
    const id=result?.run_id;
    if(!id||analyzing||result.state!=='completed'||!result.total||result.analysis_pending)return;
    if(result.analysis&&!regenerate){setAnalysisRun(analysisVisible?null:id);return}
    setAnalyzing(true);setAnalysisError(null);setAnalysisRun(id);
    try{
      const analysis=await api.post(`runs/${id}/analyze`,{question:question||w.title});
      setResult((current:any)=>current?.run_id===id?{...current,analysis}:current);
    }catch(e:any){
      setAnalysisError({id,message:e.message});
    }finally{setAnalyzing(false)}
  };
  const refresh = async () => {setBusy(true); try {await api.post(`dashboards/${w.id}/refresh`, {}); setTick(t => t + 1)} catch (e: any) {setError(e.message)} finally {setBusy(false)}};
  const adjust = async () => {
    const revised = draftQuestion?.trim();
    if (!revised || revised===question || busy || adjusting || refreshing) return;
    setBusy(true);
    setError('');
    try {
      await api.post(`dashboards/${w.id}/adjust`, {question:revised});
      setDraftQuestion(null);
      setTick(t => t + 1);
    } catch (e: any) {setError(e.message)} finally {setBusy(false)}
  };
  const adjustSql = async (sql:string) => {
    if (!sqlEdit || !sql || sql===sqlEdit.saved.trim() || busy || adjusting || refreshing) return;
    setBusy(true);setError('');
    try {
      await api.post(`dashboards/${w.id}/adjust`, {sql,base_run_id:sqlEdit.baseRunId});
      setSqlEdit(null);
      const adjustment={kind:'sql',state:'queued'};
      setResult((current:any)=>current?{...current,adjustment}:current);
      setTick(t=>t+1);
    } catch (e:any) {setError(e.message)} finally {setBusy(false)}
  };
  const toggleSql = () => {
    if (sqlEdit) {setSqlEdit(null);return}
    if (!canEditSql) return;
    setOpen(false);setDraftQuestion(null);
    setSqlEdit({saved:savedSql,sql:result?.adjustment?.sql||savedSql,baseRunId:sqlBaseRunId});
  };
  const toggleSettings = () => {
    setForm({title:w.title,viz:{...viz,columns:visibleColumns(viz,columns)},mode:w.refresh.mode,time:w.refresh.time});
    setDraftQuestion(null);
    setSqlEdit(null);
    setOpen(o => !o);
  };
  const changeViz = (changes: Partial<BoardViz>) => setForm(f => ({...f,viz:{...f.viz,...changes}}));
  const selectType = (type: string) => {
    const x = columns.includes(form.viz.x) ? form.viz.x : columns[0] || '';
    const metrics = form.viz.y.filter(c => c!==x && c!==form.viz.group && columns.includes(c));
    changeViz({type,x,y:type==='pie'?metrics.slice(0,1):metrics});
  };
  const draftViz = form.viz;
  const isTable = draftViz.type==='table';
  const isPie = draftViz.type==='pie';
  const selectedFields = draftViz.columns ?? columns;
  const canSave = isTable ? (!columns.length || selectedFields.length>0)
    : columns.includes(draftViz.x)&&draftViz.y.length>0&&draftViz.y.every(c=>columns.includes(c));
  const save = async () => {
    setBusy(true);
    try {
      const next: BoardViz = {type:draftViz.type,x:isTable?'':draftViz.x,y:isTable?[]:draftViz.y};
      if (isTable && selectedFields.length && selectedFields.length!==columns.length) next.columns = selectedFields;
      if (!isTable && !isPie) {
        next.group = draftViz.group;
        next.y_label = draftViz.y_label;
      }
      const widget = await api.post(`dashboards/${w.id}/update`, {title:form.title,viz:next,refresh:{mode:form.mode,time:form.time}});
      setResult((previous:any) => previous ? {...previous,viz:widget.viz} : previous);
      setOpen(false); onChanged();
    } catch (e: any) {setError(e.message)} finally {setBusy(false)}
  };
  const remove = async () => {if (!confirm(`移除报表「${w.title}」？`)) return; await api.post(`dashboards/${w.id}/delete`, {}); onChanged();};
  const toggleMetric = (c: string) => changeViz({y:draftViz.y.includes(c)?draftViz.y.filter(x=>x!==c):[...draftViz.y,c]});
  return <article className={`panel board-card${w.size==='large'?' board-card-large':''}`}>
    <div className="board-head">
      <b>{w.title}</b>
      <span className="badge">{VIZ_LABEL[viz.type] || viz.type}</span>
      {w.pinned&&<span className="badge">已置顶</span>}
      <span className="board-actions">
        {canRefreshData&&<button onClick={refresh} disabled={busy||adjusting||refreshing} aria-label={`刷新数据 ${w.title}`}><Icon name="sync" size={14}/>{refreshing ? '刷新中' : '刷新数据'}</button>}
        <button onClick={toggleSettings} disabled={!result||busy||adjusting||refreshing} aria-label={`设置 ${w.title}`} aria-expanded={open}>设置</button>
        <button onClick={remove} aria-label={`删除 ${w.title}`}>删除</button>
      </span>
    </div>
    <div className="board-layout" aria-label={`${w.title}的布局`}>
      <select aria-label={`${w.title}的看板大小`} value={w.size||'medium'} disabled={layoutBusy}
        onChange={event=>onLayout({size:event.target.value==='large'?'large':'medium'})}>
        <option value="medium">中</option><option value="large">大</option>
      </select>
      <button className="quiet-button" disabled={layoutBusy||!canMoveEarlier} onClick={()=>onLayout({move:'earlier'})}>前移</button>
      <button className="quiet-button" disabled={layoutBusy||!canMoveLater} onClick={()=>onLayout({move:'later'})}>后移</button>
      <button className="quiet-button" disabled={layoutBusy} onClick={()=>onLayout({pinned:!w.pinned})}>{w.pinned?'取消置顶':'置顶'}</button>
    </div>
    <p className="board-meta">
      {canRefreshData ? (w.refresh.mode === 'daily' ? `每天 ${w.refresh.time} 执行已保存 SQL` : '手动执行已保存 SQL') : '可通过 AI 调整查询重新取数'}
      {result?.finished_at && <> · 更新于 {String(result.finished_at).slice(0, 16).replace('T', ' ')}</>}
    </p>
    {error && <p role="alert">{error}</p>}
    {adjusting && <p role="status" className="board-meta">{result.adjustment.kind==='sql'?'正在运行改过的 SQL':'正在按新问题取数'}，当前报表仍可查看。</p>}
    {result?.adjustment?.state==='failed' && <p role="alert">调整失败。{result.adjustment.error}</p>}
    {result?.state === 'completed'
      ? <>
        <Chart viz={viz} columns={columns} rows={result.rows || []}/>
      </>
      : <p className="muted board-state">{result && !refreshing ? result.error || '暂无结果' : result ? '刷新中…' : '加载中…'}</p>}
    <div className="toolbar">
      {result?.state==='completed'&&<button type="button" onClick={()=>void analyze()} disabled={analyzing||result.analysis_pending||!result.total} aria-expanded={!!(analysisVisible&&result.analysis)}>
        <Icon name="spark" size={15}/>{analyzing||result.analysis_pending?'解读中…':analysisVisible&&result.analysis?'收起分析解读':'分析解读'}
      </button>}
      {analysisVisible&&result.analysis&&<button type="button" onClick={()=>void analyze(true)} disabled={analyzing}>重新分析</button>}
      {question&&<button type="button" disabled={!result||busy||adjusting||refreshing} aria-expanded={draftQuestion!==null}
        onClick={() => {setOpen(false);setSqlEdit(null);setDraftQuestion(current => current===null ? result?.adjustment?.question || question : null)}}>AI 调整查询</button>}
      {canEditSql&&<button type="button" disabled={busy||adjusting||refreshing}
        aria-expanded={sqlEdit!==null} onClick={toggleSql}><Icon name="spark" size={15}/>AI 调整 SQL</button>}
    </div>
    {analysisVisible&&result.analysis&&<ResultAnalysis analysis={result.analysis}/>}
    {analysisVisible&&analysisError?.id===result.run_id&&<p role="alert">{analysisError?.message}</p>}
    {w.comparison&&result?.state==='completed'&&<ComparisonReview key={result.run_id} id={result.run_id}/>}
    {sqlEdit&&<SqlAdjustment saved={sqlEdit.saved} initial={sqlEdit.sql} busy={busy||adjusting||refreshing}
      onSuggest={(sql,instruction)=>api.post(`dashboards/${w.id}/suggest-sql`,{sql,instruction,base_run_id:sqlEdit.baseRunId})}
      onSubmit={sql=>void adjustSql(sql)} onCancel={()=>setSqlEdit(null)}/>}
    {draftQuestion!==null&&<form className="board-settings" onSubmit={e => {e.preventDefault();void adjust()}}>
      <label>查询问题<textarea rows={4} maxLength={16000} value={draftQuestion} onChange={e => setDraftQuestion(e.target.value)} disabled={busy}/></label>
      <p className="board-meta">可修改月份或指标，沿用当前数据范围。取数成功后更新这张看板及后续刷新使用的问题。</p>
      <div className="toolbar"><button className="primary" disabled={busy||adjusting||refreshing||!draftQuestion.trim()||draftQuestion.trim()===question}>重新取数</button><button type="button" onClick={() => setDraftQuestion(null)} disabled={busy}>取消</button></div>
    </form>}
    {open && <div className="board-settings">
      <label>标题<input value={form.title} onChange={e => setForm(f => ({...f, title: e.target.value}))}/></label>
      <label>可视化<select value={draftViz.type} onChange={e => selectType(e.target.value)}>{Object.entries(VIZ_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      {isTable ? columns.length>0&&<fieldset className="board-y">
        <legend>显示字段</legend>
        {columns.map(c => <label key={c}><input type="checkbox" checked={selectedFields.includes(c)}
          onChange={() => changeViz({columns:selectedFields.includes(c)?selectedFields.filter(field=>field!==c):[...selectedFields,c]})}/>{c}</label>)}
        <button type="button" onClick={() => changeViz({columns})}>全选</button>
      </fieldset> : <>
        <label>{isPie?'分类':'横轴'}<select value={draftViz.x} onChange={e => {
          const x=e.target.value;
          changeViz({x,y:draftViz.y.filter(c=>c!==x),group:draftViz.group===x?'':draftViz.group});
        }}><option value="">选择字段</option>{columns.map(c => <option key={c}>{c}</option>)}</select></label>
        {isPie ? <label>指标<select value={draftViz.y[0]||''} onChange={e=>changeViz({y:e.target.value?[e.target.value]:[]})}>
          <option value="">选择字段</option>{columns.filter(c=>c!==draftViz.x).map(c=><option key={c}>{c}</option>)}
        </select></label> : <>
          <label>纵轴标题<input value={draftViz.y_label||''} maxLength={60} placeholder={draftViz.y.length===1?draftViz.y[0]:'指标值'} onChange={e=>changeViz({y_label:e.target.value})}/></label>
          <fieldset className="board-y"><legend>指标（最多 4 个）</legend>{columns.filter(c=>c!==draftViz.x&&c!==draftViz.group).map(c=>
            <label key={c}><input type="checkbox" checked={draftViz.y.includes(c)} disabled={!draftViz.y.includes(c)&&draftViz.y.length>=4}
              onChange={()=>toggleMetric(c)}/>{c}</label>)}</fieldset>
          <label>分组<select value={draftViz.group||''} onChange={e=>changeViz({group:e.target.value})}><option value="">不分组</option>
            {columns.filter(c=>c!==draftViz.x&&!draftViz.y.includes(c)).map(c=><option key={c}>{c}</option>)}
          </select></label>
        </>}
      </>}
      {canRefreshData&&<label>数据刷新方式<select value={form.mode} onChange={e => setForm(f => ({...f, mode: e.target.value}))}><option value="manual">手动刷新</option><option value="daily">每天定时自动刷新</option></select></label>}
      {canRefreshData&&form.mode === 'daily' && <label>每天几点<input type="time" value={form.time} onChange={e => setForm(f => ({...f, time: e.target.value}))}/></label>}
      <div className="toolbar"><button className="primary" onClick={save} disabled={busy||adjusting||refreshing||!canSave}>保存设置</button><button onClick={() => setOpen(false)}>取消</button></div>
    </div>}
  </article>;
}
