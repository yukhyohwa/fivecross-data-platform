import type {Msg} from '../stores/useStore';
import {api,type AnyRecord} from './api';

const terminalStates=new Set(['completed','failed','needs_clarification']);

export async function waitForRun(id:string,onReconnect:(reconnecting:boolean)=>void){
 const deadline=Date.now()+3650000;
 let disconnectedAt:number|null=null;
 let latest:AnyRecord|null=null;
 do{
  try{
   const run:AnyRecord=await api.run(id);
   latest=run;
   if(disconnectedAt!==null)onReconnect(false);
   disconnectedAt=null;
   if(terminalStates.has(run.status||run.state))return run;
  }catch(error){
   if(!(error instanceof TypeError))throw error;
   if(disconnectedAt===null){
    disconnectedAt=Date.now();
    onReconnect(true);
   }
   if(Date.now()-disconnectedAt>=30000)break;
  }
  await new Promise(resolve=>setTimeout(resolve,1000));
 }while(Date.now()<deadline);
 if(disconnectedAt!==null)throw new Error(`暂时无法连接工作台，可在「查询记录」查看运行进度。运行编号 ${id}`);
 return latest;
}

export function runFailureMessage(run:AnyRecord){
 if(run.error_code==='run_interrupted'||run.error==='Harness restarted; submit a fresh run'){
  return '这次查询在工作台重启时中断了。';
 }
 return `查询在 ${run.stage||'执行'} 阶段失败：${run.error||'未知错误'}`;
}

export function resultMessage(run:AnyRecord):Omit<Msg,'id'>{
 const details=[run.interpretation?.date_window,run.interpretation?.currency].filter(Boolean);
 const total=run.result?.total??run.row_count??0;
 return {
  kind:'result',
  text:[run.comparison_summary
    ? `${run.comparison_summary.completed} / ${run.comparison_summary.total} 个目标取得结果`
    : `查询完成，共 ${total} 行`,...details].join(' · '),
  data:{runId:run.query_run_id||run.id,sourceRunId:run.id,result:run.result,analysis:run.analysis,analysisError:run.analysis_error},
 };
}

export function dialogueMessages(run:any):Msg[]{
 let dialogue=run.dialogue||[{role:'user',content:run.question||'请直接提出查询问题。'}];
 const legacy=run.error?.startsWith('AI clarification: ')?run.error.slice('AI clarification: '.length):'';
 if(legacy)dialogue=[...dialogue,{role:'assistant',content:legacy}];
 const messages:Msg[]=dialogue.map((t:any,i:number)=>({id:i+1,kind:t.role==='user'?'user':'assistant',text:t.content}));
 if(run.comparison_summary||((run.status||run.state)==='completed'&&run.query_run_id))messages.push({id:messages.length+1,...resultMessage(run)});
 if((run.status||run.state)==='failed'&&run.error&&!legacy&&!run.comparison_summary)messages.push({id:messages.length+1,kind:'error',text:runFailureMessage(run)});
 return messages;
}

export function runSelection(run:AnyRecord){
 const route=run.route||run;
 return {
  ...(run.route?{mode:'nl' as const,currentRunId:run.id,messages:dialogueMessages(run)}:{mode:'sql' as const}),
  selectedRun:run.route?(run.query_run_id||(run.comparison_results&&run.state==='completed'?run.id:null)):run.id,
  evidence:(run.used_references||[]).map((item:AnyRecord)=>({...item,source_path:item.path})),
  comparisonTargets:route.targets?.length??null,
  ...(!route.targets?{source:route.source||'',region:route.region||'',project:route.project||'',game:route.game||'',
   version:route.version||'',category:route.category||'other',asset_id:route.asset_id||'',worksheet:route.worksheet||''}:{}),
  ...(run.sql?{sql:run.sql}:{}),
 };
}
