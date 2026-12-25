import {useEffect,useRef,useState} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import {resultMessage,runFailureMessage,waitForRun} from '../../services/conversation';
import Icon from '../layout/Icon';
import {RunResult} from '../query/ResultPanel';

const examples = [
 {label:'活跃趋势', icon:'activity', question:'过去 7 天的每日活跃用户数是多少？'},
 {label:'收入同比', icon:'trend', question:'上个月的收入和去年同期相比变化了多少？'},
 {label:'留存分析', icon:'result', question:'过去 7 天新增用户的次日留存率是多少？'},
] as const;

export default function ConversationPanel(){
 const s=useStore();const [text,setText]=useState('');
 const [reconnecting,setReconnecting]=useState(false);
 const input=useRef<HTMLTextAreaElement>(null);
 const stream=useRef<HTMLDivElement>(null);
 const isNew=s.messages.length===1&&s.messages[0].id===1&&s.messages[0].kind==='system';
 const showSelected=s.selectedRun&&!s.messages.some(m=>m.data?.runId===s.selectedRun)?s.selectedRun:null;
 useEffect(()=>{
  const log=stream.current;
  if(!log)return;
  const response=log.querySelector<HTMLElement>('.message.result:last-of-type');
  log.scrollTop=!s.loading&&response?response.offsetTop-12:log.scrollHeight;
 },[s.messages,s.loading,showSelected]);
 const send=async()=>{
  const question=text.trim();if(!question||s.loading)return;
  s.add({kind:'user',text:question});setText('');s.set({loading:true,question});
  try{
   const started=await api.post('ai/ask',{mode:'nl',question,current_run_id:s.currentRunId});s.set({currentRunId:started.run_id});
   const r=started.route;
   s.set({comparisonTargets:r?.targets?.length??null});
   if(r?.inferred&&r.targets){
    s.add({kind:'evidence',text:`已识别 ${r.targets.length} 个查询目标，正在按各自的数据源和业务口径执行。`});
   }else if(r?.inferred){
    s.set({game:r.game,version:r.version,category:r.category,source:r.source,region:r.region,project:r.project,asset_id:r.asset_id||'',worksheet:r.worksheet||''});
    s.add({kind:'evidence',text:`已自动解析：${r.game} · ${r.version} · ${r.category} · ${r.source} · 项目 ${r.project}${r.worksheet?` · 工作表 ${r.worksheet}`:''}。正在检索并执行。`});
   }
   const run=await waitForRun(started.run_id,setReconnecting);
   if(!run||!['completed','failed','needs_clarification'].includes(run.status||run.state)){
    s.add({kind:'system',text:`查询仍在运行，可在历史记录查看进度。运行编号：${started.run_id}`});
    return;
   }
   s.set({evidence:(run.used_references||[]).map((r:any)=>({...r,source_path:r.path})),...(run.sql?{sql:run.sql}:{})});
   if((run.status||run.state)==='needs_clarification')s.add({kind:'assistant',text:run.clarification?.message||'请补充查询范围，我会接着继续。'});
   else if((run.status||run.state)==='failed')s.add(run.comparison_summary?resultMessage(run):{kind:'error',text:runFailureMessage(run)});
   else{s.set({selectedRun:run.query_run_id||run.id});s.add(resultMessage(run))}
   void api.runs().then(history=>s.set({runs:history.items||[]})).catch(()=>{});
  }catch(e:any){
   s.add({kind:'error',text:e instanceof TypeError?'工作台连接中断，未收到请求回执。可在「查询记录」确认是否已提交。':e.message})
  }finally{setReconnecting(false);s.set({loading:false})}
 };
 return <section className="panel chat-panel">
  <div className="section-title">
   <h2><Icon name="spark"/>问数助手</h2>
   <button className="quiet-button" disabled={s.loading} onClick={s.clear}>清空消息流</button>
  </div>
  {isNew&&!showSelected ? <div className="chat-welcome">
   <div className="assistant-mark"><Icon name="spark" size={27}/></div>
   <h3>今天想查什么数据？</h3>
   <p>我是小五。在问题里带上游戏、版本和时间范围，也可以继续追问或补充口径。</p>
   <div className="prompt-examples" aria-label="问题示例">
    {examples.map(example=><button key={example.label} type="button" disabled={s.loading}
     onClick={()=>{setText(example.question);input.current?.focus()}}>
     <Icon name={example.icon} size={16}/>{example.label}<Icon name="arrowRight" size={13}/>
    </button>)}
   </div>
  </div> : <div className="chat-stream" ref={stream} role="log" aria-label="问数对话">
   {s.messages.map(m=><article className={`message ${m.kind}`} key={m.id}>
    <b>{m.kind==='user'?'你':m.kind==='evidence'?'检索证据':'小五'}</b>
    <p>{m.text}</p>
    {m.kind==='result'&&m.data?.runId&&<RunResult key={m.data.runId} id={m.data.runId} sourceRunId={m.data.sourceRunId} inline
     initialData={m.data.result} analysis={m.data.analysis} analysisError={m.data.analysisError}/>}
   </article>)}
   {showSelected&&<article className="message result">
    <b>运行结果</b><RunResult key={showSelected} id={showSelected} inline/>
   </article>}
   {s.loading&&<p className="chat-progress" role="status"><span className="status-dot"/>{reconnecting?'连接中断，正在恢复查询状态…':'正在处理问题…'}</p>}
  </div>}
  <div className="composer">
   <textarea id="nl-question" ref={input} aria-label="输入问题" value={text} onChange={e=>setText(e.target.value)}
    onKeyDown={e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.nativeEvent.isComposing){e.preventDefault();send()}}}
    placeholder="例如：韩国蜡笔小新上个月的收入是多少？"/>
   <div className="composer-actions">
    <span className="composer-hint"><kbd>Ctrl / ⌘</kbd><kbd>Enter</kbd> 发送</span>
    <button id="chat-send" className="primary" onClick={send} disabled={s.loading}>
     {s.loading?'处理中…':'发送问题'}<Icon name="arrowUp" size={16}/>
    </button>
   </div>
  </div>
 </section>
}
