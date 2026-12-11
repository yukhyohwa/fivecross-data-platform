import {useEffect,useState} from 'react';
import {api} from '../../services/api';
const labels:Record<string,string>={database:'游戏知识库',methodology:'泛知识与方法论',cases:'分析案例',sql:'参考 SQL'};
export default function AssetCatalog(){
  const [data,setData]=useState<any>({items:[],total:0});
  const [q,setQ]=useState('');const [layer,setLayer]=useState('');
  const [game,setGame]=useState('');const [games,setGames]=useState<string[]>([]);
  const [mode,setMode]=useState<'folders'|'list'>('folders');
  const [offset,setOffset]=useState(0);const [error,setError]=useState('');
  const [preview,setPreview]=useState<any>(null);const limit=100;
  const load=async(next=0)=>{try{
    const params=new URLSearchParams({q,layer,game,limit:String(limit),offset:String(next)});
    const result=await api.get(`knowledge?${params}`);setData(result);setOffset(next);setError('');
  }catch(e:any){setError(e.message)}};
  useEffect(()=>{load(0)},[layer,game]);
  useEffect(()=>{api.retrieval().then(d=>setGames(d.projects||[])).catch(e=>setError(e.message))},[]);
  const open=async(id:string)=>{try{setPreview(await api.get(`knowledge/${id}`));setError('')}catch(e:any){setError(e.message)}};
  const folders=(data.items||[]).reduce((groups:any,a:any)=>{
    const key=`${labels[a.layer]} / ${a.game} / ${a.source_path.split('/').slice(0,-1).join('/')}`;
    (groups[key]??=[]).push(a);return groups;
  },{});
  const row=(a:any)=><div className="asset-row" key={a.id}><b>{labels[a.layer]}</b><button onClick={()=>open(a.id)}>{a.source_path}</button><small>{a.version}</small></div>;
  return <section className="catalog">
    <div className="section-title">统一资料库 <span>{data.total} 项 · 九个游戏 · 四类资料</span></div>
    <div className="toolbar catalog-toolbar">
      <input aria-label="搜索资料" value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')load(0)}} placeholder="搜索路径、业务口径或方法论"/>
      <select aria-label="资料分类" value={layer} onChange={e=>setLayer(e.target.value)}><option value="">全部分类</option>{Object.entries(labels).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select>
      <select aria-label="游戏范围" value={game} onChange={e=>setGame(e.target.value)}><option value="">全部游戏与通用资料</option>{games.map(g=><option key={g}>{g}</option>)}<option value="__shared__">跨游戏规则</option><option value="__generic__">通用方法论</option></select>
      <button onClick={()=>load(0)}>搜索</button>
      <button className={mode==='folders'?'active':''} onClick={()=>setMode('folders')}>文件夹模式</button>
      <button className={mode==='list'?'active':''} onClick={()=>setMode('list')}>List 模式</button>
    </div>
    {error&&<p role="alert">{error}</p>}
    {preview&&<article className="panel"><div className="toolbar"><b>{preview.source_path}</b><button onClick={()=>setPreview(null)}>关闭预览</button></div><p>{preview.historical_case?'历史案例：方法与口径供参考，历史数字不代表本次结果。':preview.reviewed?'业务整理稿，原文件只读保留；外部参数不作为当前游戏默认规则。':labels[preview.layer]}</p>{preview.stale&&<p role="alert">源文件已变化，请同步资料后再使用。</p>}<small>来源：{preview.source} · 正文 SHA-256：{preview.sha256}{preview.source_sha256&&<> · 原文件 SHA-256：{preview.source_sha256}</>}</small><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{preview.text}</pre></article>}
    {!data.items.length&&<p className="empty-state">没有匹配资料。请调整游戏、分类或搜索词。</p>}
    {mode==='folders'?<div className="folder-list">{Object.entries(folders).map(([folder,items]:any)=><details className="panel folder" key={folder}><summary>📁 {folder} <span>{items.length} 个文件</span></summary>{items.map(row)}</details>)}</div>:<div className="panel asset-list">{data.items.map(row)}</div>}
    <div className="toolbar"><button disabled={!offset} onClick={()=>load(Math.max(0,offset-limit))}>上一页</button><span>{data.total?offset+1:0}–{Math.min(offset+limit,data.total)} / {data.total}</span><button disabled={offset+limit>=data.total} onClick={()=>load(offset+limit)}>下一页</button></div>
  </section>
}
