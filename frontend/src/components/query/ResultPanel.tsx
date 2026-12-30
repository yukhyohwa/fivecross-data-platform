import {useEffect,useState} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import type {AnyRecord} from '../../services/api';
import Icon from '../layout/Icon';
import {ExtractionForm} from '../workspaces/RecordsWorkspace';
import ComparisonReview from './ComparisonReview';
export default function ResultPanel(){
 const selectedRun=useStore(s=>s.selectedRun);
 return <section className="panel result-panel">
  <div className="section-title"><h2><Icon name="result"/>执行结果</h2></div>
  {selectedRun?<RunResult key={selectedRun} id={selectedRun}/>:<div className="result-placeholder">
   <Icon name="result" size={23}/>
   <p>暂无查询结果</p>
   <small>完成后可预览数据并下载 CSV</small>
  </div>}
 </section>
}
type RunResultProps={id:string; sourceRunId?:string; inline?:boolean; initialData?:AnyRecord; analysis?:AnyRecord; analysisError?:string};

export function RunResult({id,sourceRunId=id,initialData,analysis,analysisError}:RunResultProps){
 const [run,setRun]=useState<any>(null);const [data,setData]=useState<AnyRecord|null>(initialData??null);const [error,setError]=useState('');const [reviewer,setReviewer]=useState('');const [note,setNote]=useState('');
 const [saveOpen,setSaveOpen]=useState(false);const [saveMsg,setSaveMsg]=useState('');const [saveForm,setSaveForm]=useState({title:'',mode:'manual',time:'09:00',strategy:'ai'});
 const [analyzing,setAnalyzing]=useState(false);
 const [stopping,setStopping]=useState(false);
 const stop=async()=>{
  setStopping(true);setError('');
  try{setRun(await api.post(`runs/${id}/stop`,{}))}
  catch(e){setError(e instanceof Error?e.message:'停止查询失败')}
  finally{setStopping(false)}
 };
 const [extract,setExtract]=useState<'sql'|'method'|null>(null);
 const failedComparison=run?.comparison_summary?.completed===0;
 const hasResult=run?.state==='completed'&&!failedComparison;
 const analyze=async()=>{setAnalyzing(true);try{const a=await api.post(`runs/${id}/analyze`,{});setRun((r:any)=>({...r,analysis:a}))}catch(e:any){setError(e.message)}finally{setAnalyzing(false)}};
 const saveToBoard=async()=>{try{await api.post('dashboards',{run_id:id,title:saveForm.title||undefined,refresh:{mode:saveForm.mode,time:saveForm.time,strategy:saveForm.strategy}});setSaveMsg('已保存，可在「订阅看板」中查看和刷新。');setSaveOpen(false)}catch(e:any){setSaveMsg(e.message)}};
 useEffect(()=>{let active=true;let timer:ReturnType<typeof setTimeout>;const load=async()=>{try{const r=await api.run(id);if(!active)return;setRun(r);if(r.state==='completed'&&r.comparison_summary?.completed!==0){const d=await api.result(id);if(active)setData(d)}else if(['queued','running'].includes(r.state))timer=setTimeout(load,1000)}catch(e:any){if(active)setError(e.message)}};load();return()=>{active=false;clearTimeout(timer)}},[id]);
 const validate=async()=>{try{setRun(await api.post(`runs/${id}/validate`,{reviewer,note,confirmed:true}));setError('')}catch(e:any){setError(e.message)}};
 const interpretation=run?.analysis||analysis;
 const interpretationError=run?.analysis_error||analysisError;
 const validationForm=<div className="validation">
  <label>验证人<input value={reviewer} onChange={e=>setReviewer(e.target.value)}/></label>
  <label>核对依据 / 口径<textarea value={note} onChange={e=>setNote(e.target.value)}/></label>
  <button onClick={validate} disabled={!reviewer.trim()||!note.trim()}>用户确认此结果</button>
 </div>;
 return <div className="run-result">
  {error&&<p role="alert">{error}</p>}
  {saveMsg&&<p role="status" className="settings-message">{saveMsg}</p>}
  {run&&<div className="run-result-actions">
   <span className="badge">{failedComparison?'失败':run.state==='stopped'?'已停止':run.state} · {run.comparison_results?'跨游戏查询':run.portfolio?'海外月报':`项目 ${run.project}`}</span>
   {['queued','running'].includes(run.state)&&<button className="quiet-button" onClick={()=>void stop()} disabled={stopping}>{stopping?'正在停止…':'停止查询'}</button>}
   {hasResult&&<button className="quiet-button" onClick={()=>setSaveOpen(o=>!o)}>保存到订阅看板</button>}
   {hasResult&&!interpretation&&<button className="quiet-button" onClick={analyze} disabled={analyzing}>{analyzing?'解读中…':'分析解读'}</button>}
   {hasResult&&run.sql&&<button className="quiet-button" onClick={()=>setExtract('sql')}>提炼 SQL</button>}
   {hasResult&&!interpretation&&<button className="quiet-button" onClick={()=>setExtract('method')}>提炼分析方法</button>}
  </div>}
  {extract&&(extract==='sql'||!interpretation)&&<ExtractionForm key={extract} runId={sourceRunId} kind={extract} close={()=>setExtract(null)}/>}
  {saveOpen&&<div className="board-settings"><label>报表名称<input value={saveForm.title} onChange={e=>setSaveForm(f=>({...f,title:e.target.value}))} placeholder={run?.title||'订阅看板'}/></label><label>刷新方式<select value={saveForm.mode} onChange={e=>setSaveForm(f=>({...f,mode:e.target.value}))}><option value="manual">手动刷新</option><option value="daily">每天定时自动刷新</option></select></label>{saveForm.mode==='daily'&&<label>每天几点<input type="time" value={saveForm.time} onChange={e=>setSaveForm(f=>({...f,time:e.target.value}))}/></label>}<label>刷新逻辑<select value={saveForm.strategy} onChange={e=>setSaveForm(f=>({...f,strategy:e.target.value}))}><option value="ai">重问模型（日期窗口滚动）</option><option value="sql">重跑已保存 SQL（不耗模型）</option></select></label><div className="toolbar"><button className="primary" onClick={saveToBoard}>保存</button><button onClick={()=>setSaveOpen(false)}>取消</button></div></div>}
  {run?.error&&<p role="alert">{run.error}</p>}
  {run?.comparison_schema_mismatch&&<p className="muted">部分目标返回的字段不同。对比前请核对各目标的统计窗口、粒度和币种。</p>}
  {hasResult&&run.comparison_results&&<ComparisonReview key={id} id={id} checks={run.comparison_checks} review={run.model_review}/>}
  {run?.comparison_contract&&run.comparison_summary?.comparable!==undefined&&<p className="muted">
   主表只显示通过合并校验的目标。{run.comparison_contract.grain==='shared_shape'?'本次按字段结构和可识别的币种核对。':''}
  </p>}
  {run?.comparison_results&&<details className="muted" open={run.state==='failed'||undefined}><summary>各目标取数情况</summary>
   <ul>{run.comparison_results.map((item:AnyRecord,index:number)=><li key={item.run_id||index}>
    {item.route.game} / {item.route.version}{item.route.edition?` / ${item.route.edition.toUpperCase()}`:''} · {item.route.source}{item.route.project?` · 项目 ${item.route.project}`:''} · {item.report_status||item.message||(item.status==='completed'?'已取得':item.status)}
    {item.report_reason&&` · ${item.report_reason}`}{item.report_status&&item.message&&` · ${item.message}`}
    {item.status==='completed'&&item.query_run_id&&<> · <a href={`/api/runs/${item.query_run_id}/download`}>下载该目标 CSV</a></>}
    {item.original_query_run_id&&<> · <a href={`/api/runs/${item.original_query_run_id}/download`}>下载修订前 CSV</a></>}
   </li>)}</ul>
  </details>}
  {run?.portfolio&&run.receipt?.metadata&&<details className="muted"><summary>范围与指标口径</summary>
   <p>{run.receipt.metadata.scope}</p><p>{run.receipt.metadata.metric_policy}</p>
  </details>}
  {data&&!failedComparison&&<div className="run-result-data">
   <div className="run-result-actions muted">
    <span>{data.rows.length<data.total?`预览 ${data.rows.length} / ${data.total} 行`:`${data.total} 行`}</span>
    {data.download&&<a href={data.download}>下载 CSV</a>}
   </div>
   <div className="table-scroll" role="region" aria-label="查询结果表格" tabIndex={0}>
    <table><thead><tr>{data.columns.map((c:string,i:number)=><th scope="col" key={i}>{c}</th>)}</tr></thead>
     <tbody>{data.rows.map((row:string[],i:number)=><tr key={i}>{row.map((v,j)=><td key={j}>{v??'NULL'}</td>)}</tr>)}</tbody>
    </table>
   </div>
  </div>}
  {!run&&!data&&!error&&<p role="status" className="muted">正在读取结果…</p>}
  {interpretation?<ResultAnalysis analysis={interpretation} onExtract={run?.state==='completed'?()=>setExtract('method'):undefined}/>:interpretationError&&<p role="alert">分析解读失败：{interpretationError}</p>}
  {interpretation&&extract==='method'&&<ExtractionForm runId={sourceRunId} kind="method" close={()=>setExtract(null)}/>}
  {hasResult&&(!run.validation
   ?<details><summary>核对查询结果</summary>{validationForm}</details>
   :<p className="badge">用户已验证：{run.validation.reviewer}</p>)}
 </div>;
}

export function ResultAnalysis({analysis,onExtract}:{analysis:AnyRecord;onExtract?:()=>void}){
 return <section className="analysis-card" aria-label="分析解读">
  <div className="toolbar analysis-heading"><h3>分析解读</h3>{onExtract&&<button className="quiet-button" onClick={onExtract}>提炼分析方法</button>}</div>
  <p>{analysis.summary}</p>
  {analysis.composition?.length>0&&<div className="analysis-block"><strong>构成占比</strong><ul>{analysis.composition.map((c:any,i:number)=><li key={i}>{c.name}：{c.value}（{(Number(c.share)*100).toFixed(1)}%）</li>)}</ul></div>}
  {analysis.declines?.length>0&&<div className="analysis-block"><strong>明显下滑</strong><ul>{analysis.declines.map((d:any,i:number)=><li key={i}>{d.name}：{d.previous} → {d.current}（{d.change_pct}%）</li>)}</ul></div>}
  {analysis.findings?.length>0&&<div className="analysis-block"><strong>其他发现</strong><ul>{analysis.findings.map((f:any,i:number)=><li key={i}><b>{f.title}</b>：{f.detail}</li>)}</ul></div>}
  {analysis.caveats?.length>0&&<div className="analysis-block"><strong>口径与局限</strong><ul>{analysis.caveats.map((c:string,i:number)=><li key={i}>{c}</li>)}</ul></div>}
  <small className="muted">{analysis.disclosure}</small>
 </section>;
}
