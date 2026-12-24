import {useEffect,useRef,useState} from 'react';
import {api} from '../../services/api';
import Icon from '../layout/Icon';
const labels:Record<string,string>={database:'游戏知识库',methodology:'泛知识与方法论',cases:'分析案例',sql:'参考 SQL'};
const gameNames:Record<string,string>={captain_tsubasa:'足球小将',crayon_shinchan:'蜡笔小新',jump_assemble:'漫画群星大集结',kurokos_basketball:'黑子的篮球',new_three_kingdoms:'新三国',saint_seiya2:'圣斗士星矢2',saint_seiya3:'圣斗士星矢3',slam_dunk:'灌篮高手',street_rivals:'街头篮球',__shared__:'跨游戏规则',__generic__:'通用方法论',
  __tracking_validation__:'埋点检验',
};
const nameOf=(g:string)=>gameNames[g]||g;
const illustratedGames = new Set([
  'captain_tsubasa', 'crayon_shinchan', 'jump_assemble', 'kurokos_basketball',
  'new_three_kingdoms', 'saint_seiya2', 'saint_seiya3', 'slam_dunk', 'street_rivals',
]);
function Avatar({g}:{g:string}){
  return <span className="project-avatar" aria-hidden="true">
    {illustratedGames.has(g)
      ? <img src={`/project-icons/${g}.webp`} alt="" width={48} height={48} decoding="async"/>
      : <Icon name={g==='__tracking_validation__'?'context':'assets'} size={21}/>}
  </span>;
}
export default function AssetCatalog(){
  const [projects,setProjects]=useState<any[]>([]);
  const [projectSearch,setProjectSearch]=useState('');
  const [loadingProjects,setLoadingProjects]=useState(true);
  const [game,setGame]=useState('');
  const [data,setData]=useState<any>({items:[],total:0});
  const [q,setQ]=useState('');const [layer,setLayer]=useState('');
  const [mode,setMode]=useState<'folders'|'list'>('list');
  const [offset,setOffset]=useState(0);const [error,setError]=useState('');
  const [loading,setLoading]=useState(false);
  const [preview,setPreview]=useState<any>(null);const limit=100;
  const request=useRef(0);
  const previewRequest=useRef(0);
  useEffect(()=>{
    let active=true;
    api.get('knowledge/projects').then(d=>{if(active)setProjects(d.items||[])}).catch(e=>{if(active)setError(e.message)})
      .finally(()=>{if(active)setLoadingProjects(false)});
    return()=>{active=false};
  },[]);
  const load=async(next=0,g=game,l=layer,query=q)=>{
    const requestId=++request.current;
    ++previewRequest.current;
    setPreview(null);setLoading(true);setError('');
    try{
      const params=new URLSearchParams({q:query,layer:l,game:g,limit:String(limit),offset:String(next)});
      const result=await api.get(`knowledge?${params}`);
      if(requestId===request.current){setData(result);setOffset(next)}
    }catch(e:any){if(requestId===request.current)setError(e.message)}
    finally{if(requestId===request.current)setLoading(false)}
  };
  const openProject=(g:string)=>{setGame(g);setLayer('');setQ('');setMode('list');load(0,g,'','')};
  const back=()=>{++request.current;++previewRequest.current;setGame('');setData({items:[],total:0});setPreview(null);setError('');setLoading(false)};
  const open=async(id:string)=>{
    const requestId=++previewRequest.current;
    try{const item=await api.get(`knowledge/${id}`);if(requestId===previewRequest.current){setPreview(item);setError('')}}
    catch(e:any){if(requestId===previewRequest.current)setError(e.message)}
  };
  const folders=(data.items||[]).reduce((groups:any,a:any)=>{
    const key=`${labels[a.layer]} / ${a.source_path.split('/').slice(0,-1).join('/')}`;
    (groups[key]??=[]).push(a);return groups;
  },{});
  const row=(a:any)=><div className="asset-row" key={a.id}><b>{labels[a.layer]}</b><button onClick={()=>open(a.id)}>{a.source_path}</button><small>{a.version}</small></div>;
  const projectName=(p:any)=>p.label||nameOf(p.game);
  const matching=projects.filter(p=>`${p.game} ${projectName(p)}`.toLowerCase().includes(projectSearch.trim().toLowerCase()));
  const projectCards=(items:any[])=><div className="source-grid">{items.map(p=><button className="panel source-card project-card" key={p.game} onClick={()=>openProject(p.game)}>
    <Avatar g={p.game}/>
    <span className="project-body">
      <strong>{projectName(p)}</strong>
      <small>{Object.entries(p.by_layer).filter(([,n])=>n).map(([l,n])=>`${labels[l]} ${n}`).join(' · ')||'暂无资料'}</small>
    </span>
    <Icon name="chevron" size={15}/>
  </button>)}</div>;
  const shared=matching.filter(p=>p.game.startsWith('__'));
  if(!game)return <section className="catalog">
    <div className="section-title"><h1>知识库</h1><span>{projects.reduce((n,p)=>n+p.total,0)} 项资料</span></div>
    {projects.length>0&&<input className="project-search" aria-label="搜索项目" value={projectSearch} onChange={e=>setProjectSearch(e.target.value)} placeholder="搜索游戏或资料库名称"/>}
    {error&&<p role="alert">{error}</p>}
    {loadingProjects?<p role="status" className="muted">正在读取项目…</p>:
     !error&&!matching.length?<p className="empty-state">{projectSearch?'没有匹配项目。':'尚未同步知识。请先点击「更新索引」。'}</p>:
      <>{projectCards(matching.filter(p=>!p.game.startsWith('__')))}
        {shared.length>0&&<><h2 className="catalog-section-heading">通用资料</h2>{projectCards(shared)}</>}</>}
  </section>;
  return <section className="catalog">
    <div className="section-title"><Avatar g={game}/><h1>{projectName(projects.find(p=>p.game===game)||{game})}</h1><span>{data.total} 项资料</span><button onClick={back}>← 全部项目</button></div>
    <div className="toolbar catalog-toolbar">
      <input aria-label="搜索资料" value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')load(0)}} placeholder="搜索路径、业务口径或方法论"/>
      <select aria-label="资料分类" value={layer} onChange={e=>{setLayer(e.target.value);load(0,game,e.target.value)}}><option value="">全部分类</option>{Object.entries(labels).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select>
      <button onClick={()=>load(0)}>搜索</button>
      <button aria-pressed={mode==='list'} className={mode==='list'?'active':''} onClick={()=>setMode('list')}>列表</button>
      <button aria-pressed={mode==='folders'} className={mode==='folders'?'active':''} onClick={()=>setMode('folders')}>文件夹</button>
    </div>
    {error&&<p role="alert">{error}</p>}
    {preview&&<article className="panel"><div className="toolbar"><b>{preview.source_path}</b><button onClick={()=>setPreview(null)}>关闭预览</button></div><p>{preview.historical_case?'历史案例：方法与口径供参考，历史数字不代表本次结果。':preview.reviewed?'业务整理稿，原文件只读保留；外部参数不作为当前游戏默认规则。':labels[preview.layer]}</p>{preview.stale&&<p role="alert">源文件已变化，请同步资料后再使用。</p>}<small>来源：{preview.source} · 正文 SHA-256：{preview.sha256}{preview.source_sha256&&<> · 原文件 SHA-256：{preview.source_sha256}</>}</small><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{preview.text}</pre></article>}
    {loading?<p role="status" className="muted">正在读取资料…</p>:!error&&!data.items.length?
     <p className="empty-state">没有匹配资料。请调整分类或搜索词。</p>:!error&&<>
      {mode==='folders'?<div className="folder-list">{Object.entries(folders).map(([folder,items]:any)=><details className="panel folder" key={folder}><summary>{folder} <span>{items.length} 个文件</span></summary>{items.map(row)}</details>)}</div>:<div className="panel asset-list">{data.items.map(row)}</div>}
      <div className="toolbar"><button disabled={!offset} onClick={()=>load(Math.max(0,offset-limit))}>上一页</button><span>{data.total?offset+1:0}–{Math.min(offset+limit,data.total)} / {data.total}</span><button disabled={offset+limit>=data.total} onClick={()=>load(offset+limit)}>下一页</button></div>
     </>}
  </section>
}
