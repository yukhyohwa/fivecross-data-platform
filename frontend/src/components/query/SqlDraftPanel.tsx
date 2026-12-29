import {useState} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import Icon from '../layout/Icon';

export default function SqlDraftPanel(){
 const {mode,sql,set,source,region,project,asset_id,worksheet,sqlite_table,game,version,category,trialSql,add}=useStore();
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 async function execute(){
  setBusy(true);
  setError('');
  try{
   const run=await api.post('runs',{title:trialSql?`试跑：${trialSql.title}`:'Adhoc query',source,region,project,asset_id,worksheet,sqlite_table,
    sql,game,version,category,trial_review_id:trialSql?.reviewId,execution_confirmed:true});
   set({selectedRun:run.id});
  }catch(cause){
   const message=cause instanceof Error?cause.message:'提交查询失败';
   setError(message);
   add({kind:'error',text:message});
  }finally{
   setBusy(false);
  }
 }
 if(mode!=='sql')return null;
 return <section className="panel sql-panel">
  <div className="section-title"><h2><Icon name="query"/>SQL 编辑器</h2></div>
  {trialSql&&<div className="toolbar">
   <span className="badge">知识库试跑 · {trialSql.title} · 第 {trialSql.revision} 版</span>
   <button type="button" className="quiet-button" disabled={busy} onClick={()=>set({trialSql:null})}>解除试跑关联</button>
  </div>}
  <div className="sql-editor-frame">
   <div className="sql-editor-bar"><Icon name="query" size={15}/>SQL <span>SELECT</span></div>
   <textarea id="sql-editor" aria-label="SQL 编辑器" value={sql} onChange={e=>set({sql:e.target.value})} spellCheck={false}/>
  </div>
  <div className="sql-actions">
   <span className="muted">只读校验通过后直接执行 · 最多 100,000 行 / 32 MiB / 180 秒</span>
   <button id="execute-query" className="primary" onClick={execute} disabled={busy}>
     {busy?'提交中…':trialSql?'执行试跑':'执行 SQL'}<Icon name="arrowRight" size={16}/>
   </button>
  </div>
  {error&&<p role="alert">{error}</p>}
 </section>
}
