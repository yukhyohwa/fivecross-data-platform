import {useEffect} from 'react';
import {useStore} from '../stores/useStore';
import {api} from '../services/api';
import Layout from '../components/layout/Layout';
import {dialogueMessages} from '../services/conversation';
function restoreRun(run:any,id:string){
 const state=useStore.getState();if(state.currentRunId!==id||state.messages.length>1)return;
 const route=run.route||{};
 state.set({messages:dialogueMessages(run),game:route.game||'',version:route.version||'',category:route.category||'kpi',source:route.source||'',region:route.region||'',project:route.project||'',selectedRun:run.query_run_id||null});
}
export default function App(){
 const set=useStore(s=>s.set);
 useEffect(()=>{
  const id=useStore.getState().currentRunId;
  const hadSavedContext=sessionStorage.getItem('fivecross-harness-current-query')!==null;
  api.runs().then(r=>{
   set({runs:r.items||[]});
   // One-time migration from the old component-only conversation: restore only
   // the latest recent pending question, never resurrect an explicitly cleared chat.
   const latest=r.items?.[0];const state=useStore.getState();
   if(!id&&!hadSavedContext&&!state.currentRunId&&state.messages.length===1&&state.messages[0].text.startsWith('直接说想查')&&latest?.route&&
      (latest.state==='needs_clarification'||latest.error?.startsWith('AI clarification: '))&&
      Date.now()-Date.parse(latest.created_at)>=0&&Date.now()-Date.parse(latest.created_at)<86400000){
    set({currentRunId:latest.id});restoreRun(latest,latest.id);
   }
  }).catch(e=>set({messages:[{id:2,kind:'error',text:e.message}]}));
  if(id)api.run(id).then(run=>restoreRun(run,id)).catch(()=>{if(useStore.getState().currentRunId===id)set({currentRunId:null})});
 },[set]);return <Layout/>
}
