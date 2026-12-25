import {useEffect,useState} from 'react';
import {api} from '../../services/api';
import SkillsPanel from './SkillsPanel';

export default function AISettings(){
 const [d,setD]=useState<any>({});
 const [base,setBase]=useState('');
 const [model,setModel]=useState('');
 const [reviewModel,setReviewModel]=useState('');
 const [key,setKey]=useState('');
 const [message,setMessage]=useState('');
 const [saving,setSaving]=useState(false);
 const [testing,setTesting]=useState(false);
 const [models,setModels]=useState<string[]>([]);
 const [modelsError,setModelsError]=useState('');
 const [customModel,setCustomModel]=useState(false);
 const [customReview,setCustomReview]=useState(false);
 const [modelRevision,refreshModels]=useState(0);
 const savedBase=(d.base_url||'').trim().replace(/\/+$/,'');
 const isSavedBase=!!savedBase&&base.trim().replace(/\/+$/,'')===savedBase;
 useEffect(()=>{
  api.settings().then(r=>{setD(r);setBase(r.base_url||'');setModel(r.model||'');setReviewModel(r.review_model||'')}).catch(e=>setMessage(e.message));
 },[]);
 useEffect(()=>{
  if(!isSavedBase)return;
  let active=true;
  setModels([]);setModelsError('');
  api.get('ai/models').then(r=>{if(active){setModels(r.items||[]);setModelsError(r.error||'')}})
   .catch(e=>{if(active)setModelsError(e.message)});
  return ()=>{active=false};
 },[isSavedBase,savedBase,d.key_present,modelRevision]);

 const save=async()=>{
  setSaving(true);setMessage('');
  try{
   const r=await api.post('ai/settings',{base_url:base,model,review_model:reviewModel.trim(),api_key:key});
   setD(r);setKey('');refreshModels(n=>n+1);setMessage('已保存。密钥仅本机加密保存，不会回显。');
  }catch(e:any){setMessage(e.message)}finally{setSaving(false)}
 };
 const test=async()=>{
  setTesting(true);setMessage('');
  try{
   const r=await api.post('ai/test',{});
   setD((prev:any)=>({...prev,connection:r}));
   setMessage(r.state==='connected'?'连接测试成功。':'连接测试失败：'+(r.error||'未知错误'));
  }catch(e:any){setMessage(e.message)}finally{setTesting(false)}
 };
 const connection=d.connection||{state:'not_tested'};
 const options=isSavedBase?[...new Set<string>([...models,...(d.models||[])])].sort():[];
 const showCustom=!options.length||customModel||!options.includes(model);
 const sameModel=!!reviewModel.trim()&&reviewModel.trim().toLowerCase()===model.trim().toLowerCase();
 const reviewOptions=options.filter(option=>option.toLowerCase()!==model.trim().toLowerCase());
 const showCustomReview=customReview||!!reviewModel&&!reviewOptions.includes(reviewModel);
 return <section className="workspace-page settings-page">
  <div className="section-title"><h1>AI 配置</h1><span>本机加密保存 · 不回显密钥</span></div>
  <article className="panel settings-card">
   <div className="settings-status">
    <span className={`badge ${connection.state==='connected'?'ok':''}`}>连接状态：{connection.state==='connected'?'已连通':connection.state==='failed'?'失败':'未测试'}</span>
    {d.key_source==='environment'&&<span className="muted">当前使用环境变量密钥；输入新密钥可改为本机加密保存。</span>}
    {d.key_source==='saved'&&<span className="muted">当前使用本机保存的密钥。</span>}
   </div>
   <div className="form-grid settings-form">
     <label>OpenAI-compatible HTTPS Base URL
     <input id="ai-base" value={base} onChange={e=>setBase(e.target.value)} placeholder="https://example.com/v1"/>
    </label>
    <label>API Key
     <input id="ai-key" type="password" autoComplete="off" value={key} onChange={e=>setKey(e.target.value)} placeholder={d.key_present?'输入新密钥以替换':'输入 API Key'}/>
    </label>
    <div className="model-field">
     {options.length>0&&<label>主模型
      <select id="ai-model-select" value={showCustom?'$custom':model} onChange={e=>{
       const choice=e.target.value;
       setCustomModel(choice==='$custom');
       if(choice!=='$custom')setModel(choice);
      }}>
       {options.map(option=><option key={option} value={option}>{option}</option>)}
       <option value="$custom">手动输入模型名称</option>
      </select>
     </label>}
     {showCustom&&<label>{options.length?'自定义主模型名称':'主模型'}
      <input id="ai-model" value={model} onChange={e=>setModel(e.target.value)} placeholder="model-name"/>
     </label>}
    </div>
    <div className="model-field">
     <label>复核模型
      <select value={showCustomReview?'$custom':reviewModel} onChange={e=>{
       const choice=e.target.value;
       setCustomReview(choice==='$custom');
       if(choice!=='$custom')setReviewModel(choice);
      }}>
       <option value="">不启用</option>
       {reviewOptions.map(option=><option key={option} value={option}>{option}</option>)}
       <option value="$custom">手动输入模型名称</option>
      </select>
     </label>
     {showCustomReview&&<label>自定义复核模型名称<input value={reviewModel} onChange={e=>setReviewModel(e.target.value)} placeholder="review-model-name"/></label>}
     <small className="muted">共用当前 API 连接。只在手动点「模型复核」时调用。</small>
    </div>
   </div>
   <p className="muted">留空密钥表示保留当前密钥；更换 Base URL 时通常需要重新输入密钥。密钥不会返回给前端展示。</p>
    {isSavedBase&&modelsError&&<p className="muted">模型列表：{modelsError}（可以手填模型名）。</p>}
   <div className="toolbar">
    <button className="primary" onClick={save} disabled={saving||sameModel||!base.trim()||!model.trim()}>{saving?'保存中…':'保存配置'}</button>
    <button onClick={test} disabled={testing||!d.configured}>{testing?'测试中…':'测试连接'}</button>
   </div>
   {sameModel&&<p role="alert">复核模型请选择与主模型不同的模型。</p>}
   {message&&<p role="status" className="settings-message">{message}</p>}
   {d.provenance&&<p className="muted">来源：{d.provenance}</p>}
  </article>
  <SkillsPanel/>
 </section>
}
