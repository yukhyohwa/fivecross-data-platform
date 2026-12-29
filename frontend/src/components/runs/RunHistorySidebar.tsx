import {useEffect} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import {openRecordedRun, useActiveAsk} from '../../stores/askSessions';
import Icon from '../layout/Icon';
export default function RunHistorySidebar({sessionOnly=false}:{sessionOnly?:boolean}){
 const runList=useStore(s=>s.runs);
 const session=useActiveAsk();
 const runIds=session?.runIds??[];
 const lastRunId=session?.lastRunId;
 useEffect(()=>{
  if(!sessionOnly)void api.runs().then(d=>useStore.getState().set({runs:d.items||[]})).catch(()=>{});
 },[sessionOnly]);
 const runs=runList.filter(run=>sessionOnly?runIds.includes(run.id):!run.route&&!run.history_hidden).slice(0,30);
 return <section className="runs-sidebar">
  <div className="section-title"><h2><Icon name="tasks"/>{sessionOnly?'本会话运行':'运行记录'}</h2>{runs.length>0&&<span>{runs.length} 条</span>}</div>
  <div id="run-list">{runs.map(run=><button className="run-item" data-run-id={run.id} key={run.id}
   onClick={()=>openRecordedRun(run)} disabled={sessionOnly&&lastRunId===run.id}>
   <b>{run.title||'查询记录'}</b><small>{run.source||run.route?.source||'—'} · 项目 {run.project||run.route?.project||'—'}</small>
   <span>{run.state==='needs_clarification'?'等待补充':run.state==='stopped'?'已停止':run.state}</span>
  </button>)}
  {!runs.length&&<p className="muted">本页暂无运行结果。</p>}</div>
 </section>;
}
