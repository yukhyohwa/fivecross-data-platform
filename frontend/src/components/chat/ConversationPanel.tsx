import {useState} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
export default function ConversationPanel(){
 const s=useStore();const [text,setText]=useState('');
 const send=async()=>{
  const question=text.trim();if(!question||s.loading)return;
  s.add({kind:'user',text:question});setText('');s.set({loading:true,question});
  try{
   const started=await api.post('ai/ask',{mode:'nl',question,current_run_id:s.currentRunId});s.set({currentRunId:started.run_id});
   if(started.route?.inferred){const r=started.route;s.set({game:r.game,version:r.version,category:r.category,source:r.source,region:r.region,project:r.project});s.add({kind:'evidence',text:`已自动解析：${r.game} · ${r.version} · ${r.category} · ${r.source} · 项目 ${r.project}。正在检索并执行。`})}
   let run=await api.run(started.run_id);const deadline=Date.now()+3650000;
   while(!['completed','failed','needs_clarification'].includes(run.status||run.state)&&Date.now()<deadline){await new Promise(resolve=>setTimeout(resolve,1000));run=await api.run(started.run_id)}
   s.set({evidence:(run.used_references||[]).map((r:any)=>({...r,source_path:r.path})),...(run.sql?{sql:run.sql}:{})});
   if((run.status||run.state)==='needs_clarification')s.add({kind:'assistant',text:run.clarification?.message||'请补充查询范围，我会接着继续。'});
   else if((run.status||run.state)==='failed')s.add({kind:'error',text:`查询在 ${run.stage||'执行'} 阶段失败：${run.error||'未知错误'}`});
   else if((run.status||run.state)!=='completed')s.add({kind:'system',text:`查询仍在运行，可在历史记录查看进度。运行编号：${started.run_id}`});
   else{s.set({selectedRun:run.query_run_id||run.id});s.add({kind:'result',text:`查询完成：${run.result?.total??run.row_count??0} 行。${[run.interpretation?.date_window,run.interpretation?.currency].filter(Boolean).join('；')}。结果见下方表格，可下载 CSV。`})}
   const history=await api.runs();s.set({runs:history.items||[]});
  }catch(e:any){s.add({kind:'error',text:e.message})}finally{s.set({loading:false})}
 };
 return <section className="panel chat-panel"><div className="section-title">对话流 <span>支持自然语言追问</span></div><div className="chat-stream" aria-live="polite">{s.messages.map(m=><article className={`message ${m.kind}`} key={m.id}><b>{m.kind==='user'?'你':m.kind==='evidence'?'检索证据':'Harness'}</b><p>{m.text}</p></article>)}</div><textarea id="nl-question" value={text} onChange={e=>setText(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();send()}}} placeholder="输入问题，或补充日期、口径继续追问"/><div className="toolbar"><button id="chat-send" className="primary" onClick={send} disabled={s.loading}>{s.loading?'处理中…':'发送问题 / 追问'}</button><button disabled={s.loading} onClick={()=>{s.clear()}}>清空消息流</button></div></section>
}
