import {useEffect} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import {runSelection} from '../../services/conversation';
import Icon from '../layout/Icon';
export default function RunHistorySidebar(){
 const s=useStore();useEffect(()=>{api.runs().then(d=>s.set({runs:d.items||[]})).catch(e=>s.add({kind:'error',text:e.message}))},[]);
 const open=(r:any)=>s.set(runSelection(r));
 return <section className="runs-sidebar"><div className="section-title"><h2><Icon name="tasks"/>运行记录</h2>{s.runs.length>0&&<span>最近 {Math.min(s.runs.length,30)} 条</span>}</div><div id="run-list">{s.runs.slice(0,30).map(r=><button className="run-item" data-run-id={r.id} key={r.id} disabled={s.loading} onClick={()=>open(r)}><b>{r.title||'Adhoc query'}</b><small>{r.source||r.route?.source||'—'} · 项目 {r.project||r.route?.project||'—'}</small><span>{r.state==='needs_clarification'?'等待补充':r.state}</span></button>)}{!s.runs.length&&<p className="muted">执行查询后在这里查看结果。</p>}</div></section>
}
