import type {Msg} from '../stores/useStore';
export function dialogueMessages(run:any):Msg[]{
 let dialogue=run.dialogue||[{role:'user',content:run.question||'请直接提出查询问题。'}];
 const legacy=run.error?.startsWith('AI clarification: ')?run.error.slice('AI clarification: '.length):'';
 if(legacy)dialogue=[...dialogue,{role:'assistant',content:legacy}];
 return dialogue.map((t:any,i:number)=>({id:i+1,kind:t.role==='user'?'user':'assistant',text:t.content}));
}
