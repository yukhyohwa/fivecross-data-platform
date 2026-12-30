import type {Msg} from '../stores/useStore';
import {api,type AnyRecord} from './api';
import {projectNameOf} from './projectNames';

const terminalStates=new Set(['completed','failed','needs_clarification','stopped']);

const stageLabels:Record<string,string>={
 queued:'等待执行',retrieval:'正在检索知识库',ai_generation:'正在生成 SQL',connection:'正在准备数据连接',execution:'正在执行查询',
 ai_repair:'正在修正 SQL',comparison_alignment:'正在统一取数口径',schema_discovery:'正在核对数据源字段类型',verification:'正在校验结果',analysis:'正在分析结果',forecast:'正在校验 cohort 并计算预测',
};
const targetStates:Record<string,string>={completed:'已取得结果',failed:'失败',needs_clarification:'待补充',skipped:'未发起',stopped:'已停止'};
const targetLabel=(route:AnyRecord={})=>[route.game&&projectNameOf(route.game),route.version?.toUpperCase(),route.project&&`项目 ${route.project}`].filter(Boolean).join(' · ');
const runStageLabel=(run?:AnyRecord)=>run?.stage==='ai_generation'&&run.generation_retry_active
 ?'响应超时，正在重新生成 SQL':stageLabels[run?.stage||''];

export type LiveRunProgress={status:string; total:number; finished:number; succeeded:number; targets:{label:string; detail:string}[]; steps:string[]};

export function executionSteps(run:AnyRecord){
 const references=(run.used_references||[]) as AnyRecord[];
 const inferred=targetLabel(run.route);
 const terminal=terminalStates.has(run.status||run.state);
 const stage=runStageLabel(run);
 const started=Date.parse(run.stage_started_at||'');
 const elapsed=!terminal&&Number.isFinite(started)?Math.max(0,Math.floor((Date.now()-started)/1000)):null;
 return [
  inferred&&`已识别范围 · ${inferred}`,
  !inferred&&run.route?.targets?.length&&`已识别 ${run.route.targets.length} 个目标 · ${run.route.targets.map(targetLabel).filter(Boolean).join('、')}`,
  references.length>0&&`已选用 ${references.length} 份资料 · ${references.map(ref=>ref.path).join('、')}`,
  run.generation_retry&&`首次生成超时，已发起一次重试 · ${run.generation_retry.model_diagnostics?.message||'等待响应头超时'}`,
  run.comparison_alignment&&`已发起一次合并修订 · ${run.comparison_alignment.targets} 个目标重新取数`,
  run.query_run_id&&'SQL 已通过校验并进入执行队列',
  run.interpretation?.assumptions&&`取数口径 · ${run.interpretation.assumptions}`,
  terminal?(run.comparison_summary
    ? `取得结果 ${run.comparison_summary.completed} / ${run.comparison_summary.total} 个目标`
    :run.state==='completed'?`查询完成 · ${run.result?.total??run.row_count??0} 行`:run.state==='stopped'?'执行已停止':null)
    :stage&&`${stage}${elapsed===null?'':` · ${elapsed} 秒`}`,
 ].filter(Boolean) as string[];
}

function liveRunProgress(run:AnyRecord,child?:AnyRecord):LiveRunProgress{
 const results:AnyRecord[]=run.comparison_results||[];
 const active=results.find(item=>item.status==='running'||item.status==='queued');
 const finished=results.filter(item=>terminalStates.has(item.status)||item.status==='skipped');
 const total=run.route?.targets?.length||0;
 const phase=runStageLabel(active?child:run)||(active?'正在处理项目':'正在处理问题');
 const status=active?`${phase} · ${targetLabel(active.route)}`:total&&finished.length===total?'正在汇总各项目结果':phase;
 return {
  status,total,finished:finished.length,succeeded:finished.filter(item=>item.status==='completed').length,steps:executionSteps(child||run),
  targets:((run.route?.targets||[]) as AnyRecord[]).map((route,index)=>{
   const item=results[index];
   return {label:targetLabel(item?.route||route),
    detail:item?[targetStates[item.status]||phase,item.message?.replace('AI network Timeout; no fallback','模型请求超时')].filter(Boolean).join(' · '):'等待执行'};
  }),
 };
}

export async function waitForRun(id:string,onReconnect:(reconnecting:boolean)=>void,onProgress:(progress:LiveRunProgress)=>void){
 const deadline=Date.now()+3650000;
 let disconnectedAt:number|null=null;
 let latest:AnyRecord|null=null;
 let childId:string|undefined, child:AnyRecord|undefined, lastChildCheck=0, lastProgress='';
 do{
  try{
   const run:AnyRecord=await api.run(id);
   latest=run;
   if(disconnectedAt!==null)onReconnect(false);
   disconnectedAt=null;
   if(terminalStates.has(run.status||run.state))return run;
   const activeChild=run.comparison_results?.find((item:AnyRecord)=>item.status==='running')?.run_id;
   if(activeChild!==childId){
    childId=activeChild;
    child=undefined;
    lastChildCheck=0;
   }
   if(childId&&Date.now()-lastChildCheck>=5000){
    lastChildCheck=Date.now();
    try{
     const response=await fetch(`/api/runs/${encodeURIComponent(childId)}`,{signal:AbortSignal.timeout(3000)});
     if(response.ok)child=await response.json();
    }catch{/* The parent receipt is sufficient to keep showing progress. */}
   }
   const progress=liveRunProgress(run,child);
   const signature=JSON.stringify(progress);
   if(signature!==lastProgress){lastProgress=signature;onProgress(progress)}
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
 return `查询在 ${run.stage||'执行'} 阶段失败：${run.model_diagnostics?.message||run.error||'未知错误'}`;
}

export function resultMessage(run:AnyRecord):Omit<Msg,'id'>{
 const details=[run.interpretation?.date_window,run.interpretation?.currency].filter(Boolean);
 const total=run.result?.total??run.row_count??0;
 return {
  kind:'result',
  text:[run.comparison_summary
    ? run.comparison_summary.comparable===undefined
      ? `${run.comparison_summary.completed} / ${run.comparison_summary.total} 个目标取得结果`
      : `${run.comparison_summary.completed} / ${run.comparison_summary.total} 个目标取得结果，${run.comparison_summary.comparable} 个通过合并校验`
    : run.forecast ? 'LTV 计算完成' : `查询完成，共 ${total} 行`,run.comparison_summary?.skipped&&`${run.comparison_summary.skipped} 个目标未发起`,...details].filter(Boolean).join(' · '),
  data:{runId:run.query_run_id||run.id,sourceRunId:run.id,result:run.result,forecast:run.forecast,analysis:run.analysis,analysisError:run.analysis_error,steps:executionSteps(run),sql:run.sql},
 };
}

export function stoppedMessage(run:AnyRecord):Omit<Msg,'id'>{
 return {kind:run.comparison_results?'result':'assistant',text:run.error||'已停止查询。',
  data:{sourceRunId:run.id,runId:run.comparison_results?run.id:undefined,steps:executionSteps(run),sql:run.sql,retryQuestion:run.question}};
}

export function dialogueMessages(run:any):Msg[]{
 let dialogue=run.dialogue||[{role:'user',content:run.question||'请直接提出查询问题。'}];
 const legacy=run.error?.startsWith('AI clarification: ')?run.error.slice('AI clarification: '.length):'';
 if(legacy)dialogue=[...dialogue,{role:'assistant',content:legacy}];
 const messages:Msg[]=dialogue.map((t:any,i:number)=>({id:i+1,kind:t.role==='user'?'user':'assistant',text:t.content}));
 if(run.comparison_summary||((run.status||run.state)==='completed'&&run.query_run_id))messages.push({id:messages.length+1,...resultMessage(run)});
 if((run.status||run.state)==='failed'&&run.error&&!legacy&&!run.comparison_summary)messages.push({id:messages.length+1,kind:'error',text:runFailureMessage(run)});
 if((run.status||run.state)==='stopped')messages.push({id:messages.length+1,...stoppedMessage(run)});
 return messages;
}

export function runSelection(run:AnyRecord){
 const route=run.route||run;
 return {
  ...(run.route?{mode:'nl' as const,currentRunId:run.id,messages:dialogueMessages(run)}:{mode:'sql' as const,trialSql:null,sqlite_table:run.sqlite_table||''}),
  selectedRun:run.route?(run.query_run_id||(run.comparison_results&&run.state==='completed'?run.id:null)):run.id,
  evidence:(run.used_references||[]).map((item:AnyRecord)=>({...item,source_path:item.path})),
  comparisonTargets:route.targets?.length??null,
  ...(!route.targets?{source:route.source||'',region:route.region||'',project:route.project||'',game:route.game||'',
   version:route.version||'',category:route.category||'other',asset_id:route.asset_id||'',worksheet:route.worksheet||''}:{}),
  ...(run.sql?{sql:run.sql}:{}),
 };
}
