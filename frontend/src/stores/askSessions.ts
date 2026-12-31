import {create} from 'zustand';
import {createJSONStorage, persist} from 'zustand/middleware';
import {api, type AnyRecord} from '../services/api';
import {dialogueMessages, executionSteps, resultMessage, runFailureMessage, runSelection, stoppedMessage, waitForRun, type LiveRunProgress} from '../services/conversation';
import {useStore, type Msg} from './useStore';

type AskContext = {game?:string; version?:string; category?:string; source?:string; project?:string; targetCount?:number};
type Session = {
  id:string; title:string; updatedAt:number; draft:string; messages:Msg[];
  runIds:string[]; lastRunId:string|null; pendingRunId:string|null; awaitingReceipt:boolean;
  busy:boolean; reconnecting:boolean; state:string; context:AskContext; evidence:AnyRecord[]; focusRunId?:string;
  progress?:LiveRunProgress;
};
type AskState = {
  sessions:Session[]; activeId:string; initialized:boolean;
  create:()=>void; activate:(id:string)=>void; remove:(id:string)=>void; patch:(id:string, data:Partial<Session>)=>void;
  append:(id:string,message:Omit<Msg,'id'>)=>void; clear:(id:string)=>void;
};

const defaultTitle='新会话';
const makeSession = (id=crypto.randomUUID()):Session => ({
  id,title:defaultTitle,updatedAt:Date.now(),draft:'',messages:[],runIds:[],lastRunId:null,
  pendingRunId:null,awaitingReceipt:false,busy:false,reconnecting:false,state:'',context:{},evidence:[],
});
const initial = makeSession();
const watching = new Set<string>();
const sessionStoreKey='fivecross-ask-sessions';

function compactMessages(messages:Msg[]):Msg[]{
  return messages.map(({data,...message})=>({
    ...message,
    ...(data?{data:{runId:data.runId,sourceRunId:data.sourceRunId}}:{}),
  }));
}

export const useAskSessions = create<AskState>()(persist(set=>({
  sessions:[initial],activeId:initial.id,initialized:false,
  create:()=>set(state=>{
    const session=makeSession();
    return {sessions:[session,...state.sessions],activeId:session.id,initialized:true};
  }),
  activate:id=>set(state=>state.sessions.some(s=>s.id===id)?{activeId:id}:{}),
  remove:id=>set(state=>{
    const session=state.sessions.find(s=>s.id===id);
    if(!session||session.busy||session.pendingRunId||session.awaitingReceipt)return state;
    const sessions=state.sessions.filter(s=>s.id!==id);
    const next=sessions.reduce<Session|undefined>((latest,item)=>!latest||item.updatedAt>latest.updatedAt?item:latest,undefined);
    return {sessions,activeId:state.activeId===id?(next?.id??''):state.activeId,initialized:true};
  }),
  patch:(id,data)=>set(state=>({sessions:state.sessions.map(s=>s.id===id?{...s,...data}:s)})),
  append:(id,message)=>set(state=>({sessions:state.sessions.map(s=>s.id===id
    ?{...s,messages:[...s.messages,{...message,id:Date.now()+Math.random()}]}:s)})),
  clear:id=>set(state=>{
    if(state.sessions.find(s=>s.id===id)?.busy)return {};
    const blank=makeSession();
    return {sessions:state.sessions.map(s=>s.id===id?blank:s),activeId:state.activeId===id?blank.id:state.activeId};
  }),
}),{
  name:sessionStoreKey,
  storage:createJSONStorage(()=>({
    getItem:key=>{try{return localStorage.getItem(key)}catch{return null}},
    setItem:(key,value)=>{try{localStorage.setItem(key,value)}catch{/* Keep the in-memory session usable when browser storage is unavailable. */}},
    removeItem:key=>localStorage.removeItem(key),
  })),
  partialize:state=>({
    activeId:state.activeId,initialized:state.initialized,
    sessions:state.sessions.map(session=>({...session,messages:compactMessages(session.messages),busy:false,reconnecting:false,focusRunId:undefined,progress:undefined})),
  }),
}));

export const useActiveAsk = () => useAskSessions(s=>s.sessions.find(session=>session.id===s.activeId));
const find=(id:string)=>useAskSessions.getState().sessions.find(s=>s.id===id);
const titleOf=(text:string)=>text.replace(/^NL:\s*/,'').replace(/\s+/g,' ').trim().slice(0,48)||defaultTitle;
const stateOf=(run:AnyRecord)=>run.status||run.state;
const isPending=(run:AnyRecord)=>['queued','running'].includes(stateOf(run));
const contextOf=(route:AnyRecord={}):AskContext=>route.targets?{targetCount:route.targets.length}
  :{game:route.game,version:route.version,category:route.category,source:route.source,project:route.project};
const evidenceOf=(run:AnyRecord)=>(run.used_references||[]).map(({id,layer,path,version_basis}:AnyRecord)=>({
  id,layer,source_path:path,version_basis,
}));

function attachRun(id:string,run:AnyRecord){
  const session=find(id);
  if(!session)return;
  useAskSessions.getState().patch(id,{
    lastRunId:run.run_id||run.id,pendingRunId:run.run_id||run.id,awaitingReceipt:false,
    runIds:[...new Set([...session.runIds,run.run_id||run.id])],context:contextOf(run.route),
    state:stateOf(run)||'queued',progress:undefined,
  });
}

async function watchRun(id:string,runId:string){
  const key=`${id}:${runId}`;
  if(watching.has(key)||!find(id))return;
  watching.add(key);
  const {patch,append}=useAskSessions.getState();
  patch(id,{busy:true});
  try{
    const run=await waitForRun(runId,reconnecting=>patch(id,{reconnecting}),progress=>patch(id,{progress}));
    if(find(id)?.pendingRunId!==runId)return;
    if(!run||isPending(run)){
      patch(id,{state:'paused'});
      return;
    }
    const state=stateOf(run);
    patch(id,{state,context:contextOf(run.route),evidence:evidenceOf(run),pendingRunId:null,progress:undefined,updatedAt:Date.now()});
    if(state==='stopped')append(id,stoppedMessage(run));
    else if(state==='needs_clarification')append(id,{kind:'assistant',text:run.clarification?.message||'请补充查询范围，我会接着继续。',data:{sourceRunId:run.id,steps:executionSteps(run)}});
    else if(state==='failed'&&!run.comparison_summary)append(id,{kind:'error',text:runFailureMessage(run),data:{sourceRunId:run.id,steps:executionSteps(run),sql:run.sql}});
    else if(!find(id)?.messages.some(m=>m.data?.sourceRunId===run.id))append(id,resultMessage(run));
    void api.runs().then(history=>useStore.getState().set({runs:history.items||[]})).catch(()=>{});
  }catch(e:any){
    if(find(id)?.pendingRunId!==runId)return;
    patch(id,{state:'paused'});
    append(id,{kind:'error',text:e.message});
  }finally{
    watching.delete(key);
    patch(id,{busy:false,reconnecting:false});
  }
}

export const resumeAsk=(session:Session)=>session.pendingRunId?watchRun(session.id,session.pendingRunId):undefined;

export function forgetClearedRuns(ids:string[],evidenceIds:string[]){
  const deleted=new Set(ids);
  const removed=new Set([...ids,...evidenceIds]);
  const wasDeleted=(id?:string|null)=>!!id&&deleted.has(id);
  const wasRemoved=(id?:string|null)=>!!id&&removed.has(id);
  useAskSessions.setState(state=>({sessions:state.sessions.map(session=>({
    ...session,
    runIds:session.runIds.filter(id=>!removed.has(id)),
    ...(wasRemoved(session.lastRunId)?{lastRunId:null,context:{},evidence:[]}:{}),
    ...(wasRemoved(session.focusRunId)?{focusRunId:undefined}:{}),
    ...(wasRemoved(session.pendingRunId)?{pendingRunId:null,state:'',busy:false,reconnecting:false,progress:undefined}:{}),
    messages:session.messages.map(message=>{
      if(!wasDeleted(message.data?.runId)&&!wasRemoved(message.data?.sourceRunId))return message;
      return message.kind==='result'
        ?{id:message.id,kind:'assistant',text:'此查询已从历史清空。'}
        :{id:message.id,kind:message.kind,text:message.text};
    }),
  }))}));
  const store=useStore.getState();
  store.set({
    ...(wasRemoved(store.currentRunId)?{currentRunId:null}:{}),
    ...(wasRemoved(store.selectedRun)?{selectedRun:null}:{}),
  });
}

export async function sendAsk(id:string){
  const session=find(id);
  const question=session?.draft.trim();
  if(!session||!question||session.busy||session.pendingRunId||session.awaitingReceipt)return;
  const {patch,append}=useAskSessions.getState();
  patch(id,{title:session.title===defaultTitle?titleOf(question):session.title,draft:'',updatedAt:Date.now(),
    busy:true,awaitingReceipt:true,state:'queued',focusRunId:undefined,evidence:[]});
  append(id,{kind:'user',text:question});
  try{
    const started=await api.post('ai/ask',{mode:'nl',question,current_run_id:session.lastRunId,conversation_id:id});
    if(!find(id))return;
    attachRun(id,started);
    const route=started.route;
    if(route?.inferred&&route.targets)append(id,{kind:'evidence',text:`已识别 ${route.targets.length} 个查询目标，正在按各自的数据源和业务口径执行。`});
    else if(route?.inferred)append(id,{kind:'evidence',text:`已自动解析：${route.game} · ${route.version} · ${route.category} · ${route.source} · 项目 ${route.project}${route.worksheet?` · 工作表 ${route.worksheet}`:''}。正在检索并执行。`});
    await watchRun(id,started.run_id);
  }catch(e:any){
    patch(id,{awaitingReceipt:false,busy:false,state:'failed'});
    append(id,{kind:'error',text:e instanceof TypeError?'工作台连接中断，未收到请求回执。可在「查询记录」确认是否已提交。':e.message});
  }
}

export function openRecordedRun(run:AnyRecord){
  if(!run.route){
    useStore.getState().set({workspace:'query',...runSelection(run)});
    return;
  }
  const store=useAskSessions.getState();
  const existing=store.sessions.find(s=>s.runIds.includes(run.id)||s.id===run.conversation_id);
  if(existing&&existing.runIds.includes(run.id)){
    store.activate(existing.id);
    store.patch(existing.id,{focusRunId:run.id});
  }else{
    const base=existing||makeSession(run.conversation_id||undefined);
    const session={...base,title:existing?.title||titleOf(run.dialogue?.find((line:AnyRecord)=>line.role==='user')?.content||run.question||run.title||''),
      messages:existing?.messages.length?existing.messages:dialogueMessages(run),runIds:[...base.runIds,run.id],lastRunId:run.id,
      context:contextOf(run.route),evidence:evidenceOf(run),state:stateOf(run),pendingRunId:isPending(run)?run.id:null,
      awaitingReceipt:false,updatedAt:Date.now()};
    useAskSessions.setState(state=>({
      activeId:session.id,initialized:true,
      sessions:[session,...state.sessions.filter(s=>s.id!==session.id)],
    }));
    if(session.pendingRunId)void resumeAsk(session);
  }
  useStore.getState().set({workspace:'query',mode:'nl'});
}

export function restoreAskSessions(runs:AnyRecord[],legacyId:string|null,hadLegacyContext:boolean){
  const store=useAskSessions.getState();
  const latest=runs[0];
  if(!store.initialized&&store.sessions.every(s=>!s.messages.length&&!s.draft)){
    const migrate=runs.find(run=>run.id===legacyId)
      ||(!hadLegacyContext&&latest?.route&&(stateOf(latest)==='needs_clarification'||latest.error?.startsWith('AI clarification: '))
        &&Date.now()-Date.parse(latest.created_at)>=0&&Date.now()-Date.parse(latest.created_at)<86400000?latest:null);
    if(migrate?.route)openRecordedRun(migrate);
  }
  useAskSessions.setState({initialized:true});
  for(const session of useAskSessions.getState().sessions){
    if(session.awaitingReceipt&&!session.busy){
      const receipt=runs.find(run=>run.conversation_id===session.id&&!session.runIds.includes(run.id));
      if(receipt){attachRun(session.id,receipt);void watchRun(session.id,receipt.id)}
      else{
        store.patch(session.id,{awaitingReceipt:false,state:'failed'});
        store.append(session.id,{kind:'error',text:'未找到这次提交的回执，可以重新发送问题。'});
      }
    }else if(session.pendingRunId)void resumeAsk(session);
  }
}
