import {create} from 'zustand';
import {persist,createJSONStorage} from 'zustand/middleware';
import type {AnyRecord} from '../services/api';
export type Mode='nl'|'sql';
export type CurationKind='sql'|'method';
export type Msg={id:number;kind:'system'|'user'|'evidence'|'assistant'|'error'|'result';text:string;data?:AnyRecord};
type State={currentRunId:string|null;comparisonTargets:number|null;queryKey:number;mode:Mode;workspace:string;curationKind:CurationKind;reviewFocus:string|null;knowledgeView:'projects'|'sources';knowledgeRevision:string;knowledgeFocus:{game?:string;id?:string;layer?:string}|null;game:string;version:string;category:string;source:string;region:string;project:string;asset_id:string;worksheet:string;sqlite_table:string;trialSql:{reviewId:string;title:string;revision:number}|null;question:string;sql:string;messages:Msg[];evidence:AnyRecord[];runs:AnyRecord[];selectedRun:string|null;loading:boolean;set:(p:Partial<State>)=>void;add:(m:Omit<Msg,'id'>)=>void;clear:()=>void};
export const useStore=create<State>()(persist((set)=>({
 currentRunId:null,comparisonTargets:null,queryKey:0,mode:'nl',workspace:'query',curationKind:'sql',reviewFocus:null,knowledgeView:'projects',knowledgeRevision:'',knowledgeFocus:null,game:'',version:'',category:'kpi',source:'',region:'',project:'',asset_id:'',worksheet:'',sqlite_table:'',trialSql:null,question:'',sql:'SELECT * FROM input LIMIT 100',
 messages:[{id:1,kind:'system',text:'直接说想查什么；补充、修改和确认会接着上一轮继续。'}],evidence:[],runs:[],selectedRun:null,loading:false,
 set:(p)=>set(p),add:(m)=>set(s=>({messages:[...s.messages,{...m,id:Date.now()+Math.random()}]})),
 clear:()=>set({currentRunId:null,comparisonTargets:null,selectedRun:null,messages:[{id:1,kind:'system',text:'已开始新的对话，可以直接提出问题。'}],evidence:[]})
}),{name:'fivecross-harness-current-query',storage:createJSONStorage(()=>sessionStorage),partialize:s=>({currentRunId:s.currentRunId,curationKind:s.curationKind})}));
