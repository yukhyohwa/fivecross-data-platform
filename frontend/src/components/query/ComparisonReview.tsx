import {useState} from 'react';
import {api} from '../../services/api';
import {projectNameOf} from '../../services/projectNames';

type Check = {code:string; message:string; target?:{game:string; version:string; project:string}};
type Checks = {issues:Check[]; window?:string[]|null};
type ModelReview = {state:string; model:string; summary?:string; findings?:string[]; error?:string};

export default function ComparisonReview({id,checks,review}: {id:string; checks?:Checks; review?:ModelReview}) {
 const [local,setLocal]=useState<{checks:Checks;review?:ModelReview;model_available:boolean}|null>(null);
 const [open,setOpen]=useState(false);
 const [pending,setPending]=useState(false);
 const [error,setError]=useState('');
 const runReview=async(useModel:boolean)=>{
  setPending(true);
  setError('');
  try{setLocal(await api.post(`runs/${id}/review`,{use_model:useModel}))}
  catch(e:any){setError(e.message)}
  finally{setPending(false)}
 };
 const rules=local?.checks??checks;
 const model=local?.review??review;
 const toggle=()=>{
  setOpen(value=>!value);
  if(!open&&!local&&!pending)void runReview(false);
 };
 return <section className="analysis-card" aria-label="结果复核">
  <button type="button" className="quiet-button" aria-expanded={open} onClick={toggle}>结果复核{rules?.issues.length? ` · ${rules.issues.length} 项需核对`:''}</button>
  {open&&<>
   {rules?.window&&<p className="muted">目标窗口 {rules.window.join(' 至 ')}</p>}
   {rules&&<ul>{rules.issues.length?rules.issues.map((item,index)=><li key={index}>
    {item.target&&<b>{projectNameOf(item.target.game)} / {item.target.version} · </b>}{item.message}
   </li>):<li>现有结果未触发规则警告。</li>}</ul>}
   {error&&<p role="alert">{error}</p>}
   {model?.state==='reviewed'&&<div><b>模型复核 · {model.model}</b><p>{model.summary}</p>
    {!!model.findings?.length&&<ul>{model.findings.map((item,index)=><li key={index}>{item}</li>)}</ul>}
   </div>}
   {model?.state==='unavailable'&&<p role="status">模型复核未完成。{model.error}</p>}
   {local?.model_available?<button type="button" disabled={pending} onClick={()=>void runReview(true)}>{pending?'复核中…':'模型复核'}</button>
    :pending?<span role="status">检查中…</span>
    :local&&<small className="muted">可在「AI 配置」选择复核模型。</small>}
  </>}
 </section>;
}
