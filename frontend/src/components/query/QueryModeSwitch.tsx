import type {KeyboardEvent} from 'react';
import {useStore, type Mode} from '../../stores/useStore';
import Icon from '../layout/Icon';

const modes = [
 {id:'nl', label:'智能问数', icon:'spark'},
 {id:'sql', label:'SQL 工作台', icon:'query'},
] as const;

export default function QueryModeSwitch(){
 const {mode,set}=useStore();
 function moveFocus(event: KeyboardEvent<HTMLDivElement>){
  const targetByKey: Partial<Record<string, Mode>> = {
   ArrowLeft: mode==='nl'?'sql':'nl',
   ArrowRight: mode==='nl'?'sql':'nl',
   Home: 'nl',
   End: 'sql',
  };
  const target=targetByKey[event.key];
  if(!target)return;
  event.preventDefault();
  set({mode:target});
  event.currentTarget.querySelector<HTMLButtonElement>(`#query-tab-${target}`)?.focus();
 }
 return <div className="mode-switch" role="tablist" aria-label="查询方式" onKeyDown={moveFocus}>
  {modes.map(({id,label,icon})=><button key={id} id={`query-tab-${id}`} role="tab" aria-controls="query-form"
   aria-selected={mode===id} tabIndex={mode===id?0:-1} className={mode===id?'selected':undefined}
   onClick={()=>set({mode:id})}><Icon name={icon} size={17}/>{label}</button>)}
 </div>
}
