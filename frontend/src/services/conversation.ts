import type {Msg} from '../stores/useStore';
import type {AnyRecord} from './api';

export function resultMessage(run:AnyRecord):Omit<Msg,'id'>{
 const details=[run.interpretation?.date_window,run.interpretation?.currency].filter(Boolean);
 const total=run.result?.total??run.row_count??0;
 return {
  kind:'result',
  text:[run.portfolio_status?.partial?`已取得部分项目结果，共 ${total} 行`:`查询完成，共 ${total} 行`,...details].join(' · '),
  data:{runId:run.query_run_id||run.id,result:run.result,analysis:run.analysis,analysisError:run.analysis_error},
 };
}

export function dialogueMessages(run:any):Msg[]{
 let dialogue=run.dialogue||[{role:'user',content:run.question||'请直接提出查询问题。'}];
 const legacy=run.error?.startsWith('AI clarification: ')?run.error.slice('AI clarification: '.length):'';
 if(legacy)dialogue=[...dialogue,{role:'assistant',content:legacy}];
 const messages:Msg[]=dialogue.map((t:any,i:number)=>({id:i+1,kind:t.role==='user'?'user':'assistant',text:t.content}));
 if((run.status||run.state)==='completed'&&run.query_run_id)messages.push({id:messages.length+1,...resultMessage(run)});
 if((run.status||run.state)==='failed'&&run.error&&!legacy)messages.push({id:messages.length+1,kind:'error',text:run.error});
 return messages;
}

export function runSelection(run:AnyRecord){
 const route=run.route||run;
 return {
  ...(run.route?{mode:'nl' as const,currentRunId:run.id,messages:dialogueMessages(run)}:{mode:'sql' as const}),
  selectedRun:run.route?(run.query_run_id||null):run.id,
  evidence:(run.used_references||[]).map((item:AnyRecord)=>({...item,source_path:item.path})),
  portfolioProjects:route.report?route.projects?.length??0:null,
  ...(!route.report?{source:route.source||'',region:route.region||'',project:route.project||'',game:route.game||'',
   version:route.version||'',category:route.category||'other',asset_id:route.asset_id||'',worksheet:route.worksheet||''}:{}),
  ...(run.sql?{sql:run.sql}:{}),
 };
}
