import {useEffect} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import {dialogueMessages} from '../../services/conversation';
export default function RunHistorySidebar(){
 const s=useStore();useEffect(()=>{api.runs().then(d=>s.set({runs:d.items||[]})).catch(e=>s.add({kind:'error',text:e.message}))},[]);
 const open=(r:any)=>s.set({...(r.route?{currentRunId:r.id,messages:dialogueMessages(r)}:{}),selectedRun:r.query_run_id||r.id,evidence:(r.used_references||[]).map((x:any)=>({...x,source_path:x.path})),source:r.source||r.route?.source||'',region:r.region||r.route?.region||'',project:r.project||r.route?.project||'',game:r.game||r.route?.game||'',version:r.version||r.route?.version||'',category:r.category||r.route?.category||'other',...(r.sql?{sql:r.sql}:{})});
 return <aside className="runs-sidebar"><div className="section-title">运行记录 <span>adhoc</span></div><div id="run-list">{s.runs.slice(0,30).map(r=><button className="run-item" data-run-id={r.id} key={r.id} disabled={s.loading} onClick={()=>open(r)}><b>{r.title||'Adhoc query'}</b><small>{r.source||r.route?.source||'—'} · 项目 {r.project||r.route?.project||'—'}</small><span>{r.state==='needs_clarification'?'等待补充':r.state}</span></button>)}{!s.runs.length&&<p className="muted">执行查询后在这里查看结果。</p>}</div></aside>
}
