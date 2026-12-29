import {useEffect} from 'react';
import {useStore} from '../stores/useStore';
import {api} from '../services/api';
import Layout from '../components/layout/Layout';
import {restoreAskSessions} from '../stores/askSessions';
export default function App(){
 const set=useStore(s=>s.set);
 useEffect(()=>{
  const id=useStore.getState().currentRunId;
  const hadSavedContext=sessionStorage.getItem('fivecross-harness-current-query')!==null;
  api.runs().then(r=>{
   set({runs:r.items||[]});
   restoreAskSessions(r.items||[],id,hadSavedContext);
  }).catch(()=>restoreAskSessions([],id,hadSavedContext));
 },[set]);return <Layout/>
}
