import {useEffect,useRef,useState} from 'react';
import {resumeAsk, sendAsk, useActiveAsk, useAskSessions} from '../../stores/askSessions';
import Icon from '../layout/Icon';
import {RunResult} from '../query/ResultPanel';
import ForecastResult from '../query/ForecastResult';
import {api} from '../../services/api';

const examples = [
 {label:'活跃趋势', icon:'activity', question:'过去 7 天的每日活跃用户数是多少？'},
 {label:'收入同比', icon:'trend', question:'上个月的收入和去年同期相比变化了多少？'},
 {label:'留存分析', icon:'result', question:'过去 7 天新增用户的次日留存率是多少？'},
] as const;

export default function ConversationPanel(){
 const session=useActiveAsk();
 return session?<ActiveConversation session={session}/>:<section className="panel chat-panel">
  <div className="section-title"><h2><Icon name="spark"/>问数助手</h2></div>
  <div className="chat-welcome"><p>点击右侧「新建会话」开始问数。</p></div>
 </section>;
}

function ActiveConversation({session}:{session:NonNullable<ReturnType<typeof useActiveAsk>>}){
 const patch=useAskSessions(s=>s.patch);
 const clear=useAskSessions(s=>s.clear);
 const input=useRef<HTMLTextAreaElement>(null);
 const stream=useRef<HTMLDivElement>(null);
 const isNew=!session.messages.length;
 const locked=session.busy||!!session.pendingRunId||session.awaitingReceipt;
 const progress=session.progress;
 const [model,setModel]=useState<string|null>(null);
 useEffect(()=>{
  let active=true;
  api.settings()
   .then(settings=>{if(active)setModel(settings.model?.trim()||'未配置')})
   .catch(()=>{if(active)setModel('暂不可用')});
  return ()=>{active=false};
 },[]);
 const [stopping,setStopping]=useState(false);
 const [stopError,setStopError]=useState('');
 async function stop(){
  if(!session.pendingRunId)return;
  setStopping(true);setStopError('');
  try{
   await api.post(`runs/${session.pendingRunId}/stop`,{});
   void resumeAsk(session);
  }catch(error){
   setStopError(error instanceof Error?error.message:'停止查询失败');
  }finally{setStopping(false)}
 }
 useEffect(()=>{
  const log=stream.current;
  if(!log)return;
  if(session.focusRunId){
   const target=Array.from(log.querySelectorAll<HTMLElement>('[data-message-run]')).find(item=>item.dataset.messageRun===session.focusRunId);
   if(target){log.scrollTop=target.offsetTop-12;return}
  }
  const response=log.querySelector<HTMLElement>('.message.result:last-of-type');
  log.scrollTop=!session.busy&&response?response.offsetTop-12:log.scrollHeight;
 },[session.id,session.messages,session.busy,session.focusRunId]);
 const send=()=>void sendAsk(session.id);
 return <section className="panel chat-panel">
  <div className="section-title">
   <h2><Icon name="spark"/>问数助手</h2>
   <button className="quiet-button" disabled={locked||isNew} onClick={()=>clear(session.id)}>清空消息流</button>
  </div>
  {isNew ? <div className="chat-welcome">
   <div className="assistant-mark"><Icon name="spark" size={27}/></div>
   <h3>今天想查什么数据？</h3>
   <p>我是小五。在问题里带上游戏、版本和时间范围，也可以继续追问或补充口径。</p>
   <div className="prompt-examples" aria-label="问题示例">
    {examples.map(example=><button key={example.label} type="button" disabled={locked}
     onClick={()=>{patch(session.id,{draft:example.question});input.current?.focus()}}>
     <Icon name={example.icon} size={16}/>{example.label}<Icon name="arrowRight" size={13}/>
    </button>)}
   </div>
  </div> : <div className="chat-stream" ref={stream} role="log" aria-label="问数对话">
   {session.messages.map(m=><article className={`message ${m.kind}`} key={m.id} data-message-run={m.data?.sourceRunId}>
    <b>{m.kind==='user'?'你':m.kind==='evidence'?'检索证据':'小五'}</b>
    <p>{m.text}</p>
    <ExecutionSteps steps={m.data?.steps} sql={m.data?.sql}/>
    {m.data?.retryQuestion&&<button className="quiet-button" disabled={locked}
      onClick={()=>{patch(session.id,{draft:m.data!.retryQuestion});input.current?.focus()}}>重新编辑问题</button>}
    {m.data?.forecast&&<ForecastResult forecast={m.data.forecast} download={m.data.result?.download}/>}
    {m.kind==='result'&&m.data?.runId&&!m.data?.forecast&&<RunResult key={m.data.runId} id={m.data.runId} sourceRunId={m.data.sourceRunId} inline
     initialData={m.data.result} analysis={m.data.analysis} analysisError={m.data.analysisError}/>}
   </article>)}
   {(session.busy||(session.pendingRunId&&progress))&&<div className="chat-run-progress">
    <p className="chat-progress" role="status"><span className="status-dot"/>
     {session.reconnecting?'连接中断，正在恢复查询状态…':!session.busy?'进度暂未刷新':progress?.status||'正在提交问题…'}
     {!!progress?.total&&<span>已处理 {progress.finished} / {progress.total} · {progress.succeeded} 个取得结果</span>}
    </p>
    <ExecutionSteps steps={progress?.steps}/>
    {!!progress?.targets.length&&<details>
     <summary>各项目进度</summary>
     <ul>{progress.targets.map((target,index)=><li key={index}><b>{target.label}</b> · {target.detail}</li>)}</ul>
    </details>}
   </div>}
   {session.pendingRunId&&!session.busy&&<button className="quiet-button" onClick={()=>void resumeAsk(session)}>恢复查询进度</button>}
   {session.pendingRunId&&<button className="quiet-button" disabled={stopping} onClick={()=>void stop()}>{stopping?'正在停止…':'停止查询'}</button>}
   {stopError&&<p role="alert">{stopError}</p>}
  </div>}
  <div className="composer">
   <textarea id="nl-question" ref={input} aria-label="输入问题" value={session.draft} onChange={e=>patch(session.id,{draft:e.target.value})}
    onKeyDown={e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&!e.nativeEvent.isComposing){e.preventDefault();send()}}}
    placeholder="例如：韩国蜡笔小新上个月的收入是多少？"/>
   <div className="composer-actions">
    <div className="composer-meta">
     <span className="composer-hint"><kbd>Ctrl / ⌘</kbd><kbd>Enter</kbd> 发送</span>
     <span className="composer-model">{model===null?'正在读取模型…':`当前模型 ${model}`}</span>
    </div>
    <button id="chat-send" className="primary" onClick={send} disabled={locked}>
     {session.busy?'处理中…':'发送问题'}<Icon name="arrowUp" size={16}/>
    </button>
   </div>
  </div>
 </section>
}

function ExecutionSteps({steps,sql}:{steps?:string[];sql?:string}){
 if(!steps?.length&&!sql)return null;
 return <details className="muted">
  <summary>执行过程</summary>
  {!!steps?.length&&<ol>{steps.map((step,index)=><li key={index}>{step}</li>)}</ol>}
  {sql&&<details><summary>生成的 SQL</summary><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{sql}</pre></details>}
 </details>;
}
