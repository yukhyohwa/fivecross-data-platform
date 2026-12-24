import {useState} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import Icon from '../layout/Icon';

export default function SqlDraftPanel(){
 const {mode,sql,set,source,region,project,asset_id,worksheet,game,version,category,add}=useStore();
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 async function execute(){
  if(!confirm('确认执行当前编辑器中的 SQL？'))return;
  setBusy(true);
  setError('');
  try{
   const run=await api.post('runs',{title:'Adhoc query',source,region,project,asset_id,worksheet,sql,game,version,category,execution_confirmed:true});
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
  <div className="sql-editor-frame">
   <div className="sql-editor-bar"><Icon name="query" size={15}/>SQL <span>SELECT</span></div>
   <textarea id="sql-editor" aria-label="SQL 编辑器" value={sql} onChange={e=>set({sql:e.target.value})} spellCheck={false}/>
  </div>
  <div className="sql-actions">
   <span className="muted">执行前需确认 · 最多 100,000 行 / 32 MiB / 180 秒</span>
   <button id="execute-query" className="primary" onClick={execute} disabled={busy}>
    {busy?'提交中…':'执行 SQL'}<Icon name="arrowRight" size={16}/>
   </button>
  </div>
  {error&&<p role="alert">{error}</p>}
 </section>
}
