import {useEffect,useRef,useState,type ReactNode} from 'react';
import {api} from '../../services/api';
import {useStore} from '../../stores/useStore';
import Icon from '../layout/Icon';
import ProjectAvatar from './ProjectAvatar';
import SourceWorkspace from '../workspaces/SourceWorkspace';
import {projectNameOf as nameOf} from '../../services/projectNames';
import {openSqlTrial} from '../../services/sqlTrial';
const methodLayer='reviewed-method';
const trackingLayer='tracking';
const scheduleLayer='event-schedule';
const metricsLayer='metrics';
const labels:Record<string,string>={database:'游戏知识库',methodology:'泛知识与方法论',cases:'分析案例',sql:'参考 SQL',tracking:'埋点文档',[scheduleLayer]:'活动日程表',[metricsLayer]:'指标库',[methodLayer]:'分析方法',reviewed:'知识沉淀'};
const isTracking=(asset:any)=>asset.kind==='tracking-document'||asset.knowledge_category===trackingLayer;
const labelOf=(asset:any)=>labels[isTracking(asset)?trackingLayer:asset.knowledge_category===metricsLayer?metricsLayer:[methodLayer,scheduleLayer].includes(asset.kind)?asset.kind:asset.layer]||'资料';
type SourceCategory={id:string;label:string;total:number};
const sourceLogos:Record<string,string>={
  odps:'/source-icons/alibaba-cloud.png',
  hologres:'/source-icons/alibaba-cloud.png',
  thinkingdata:'/source-icons/thinkingai.ico',
};

function SourceAvatar({source}:{source:string}){
  const logo=sourceLogos[source];
  return <span className={`project-avatar data-source-avatar data-source-${source}`} aria-hidden="true">
    {logo?<img src={logo} alt="" width={27} height={27} decoding="async"/>
      :<Icon name={source==='local'?'assets':source==='mixed'?'evidence':'sources'} size={21}/>}
  </span>;
}

function CatalogCard({avatar,title,summary,onOpen}:{avatar:ReactNode;title:string;summary:string[];onOpen:()=>void}){
  return <button className="panel catalog-card" type="button" onClick={onOpen}>
    {avatar}
    <span className="catalog-card-body">
      <strong title={title}>{title}</strong>
      <small title={summary.join(' · ')}>{summary.map(detail=><span key={detail}>{detail}</span>)}</small>
    </span>
    <Icon name="chevron" size={15}/>
  </button>;
}

export default function AssetCatalog(){
  const [projects,setProjects]=useState<any[]>([]);
  const [sources,setSources]=useState<SourceCategory[]>([]);
  const [engine,setEngine]=useState('');
  const [projectSearch,setProjectSearch]=useState('');
  const [loadingProjects,setLoadingProjects]=useState(true);
  const [game,setGame]=useState('');
  const [data,setData]=useState<any>({items:[],total:0});
  const [q,setQ]=useState('');const [layer,setLayer]=useState('');
  const [mode,setMode]=useState<'folders'|'list'>('list');
  const [offset,setOffset]=useState(0);const [error,setError]=useState('');
  const [loading,setLoading]=useState(false);
  const [preview,setPreview]=useState<any>(null);const limit=100;
  const [openingTrial,setOpeningTrial]=useState(false);
  const focus=useStore(s=>s.knowledgeFocus);
  const view=useStore(s=>s.knowledgeView);
  const revision=useStore(s=>s.knowledgeRevision);
  const setView=(knowledgeView:'projects'|'sources')=>useStore.getState().set({knowledgeView});
  const request=useRef(0);
  const previewRequest=useRef(0);
  useEffect(()=>{
    let active=true;
    api.get('knowledge/projects').then(d=>{if(active){setProjects(d.items||[]);setSources(d.data_sources||[])}}).catch(e=>{if(active)setError(e.message)})
      .finally(()=>{if(active)setLoadingProjects(false)});
    return()=>{active=false};
  },[revision]);
  const load=async(next=0,g=game,l=layer,query=q,source=engine,background=false)=>{
    const requestId=++request.current;
    ++previewRequest.current;
    if(!background){setPreview(null);setLoading(true)}
    setError('');
    try{
      const params=new URLSearchParams({q:query,layer:l,game:g,engine:source,limit:String(limit),offset:String(next)});
      let result=await api.get(`knowledge?${params}`);
      if(l===metricsLayer&&!result.total){
        // Older local servers can read new index files but lack the metrics filter.
        const cards=new URLSearchParams({q:'/metrics/',layer:'database',game:g,engine:source,limit:'200'});
        const list=await api.get(`knowledge?${cards}`);
        const overview=g||source?[]:(await api.get('knowledge?game=__metric_library__')).items;
        const needle=query.trim().toLowerCase();
        const items=[...overview,...list.items].filter(item=>
          `${item.title||''} ${item.collection_label||''} ${item.source_path}`.toLowerCase().includes(needle));
        result={items:items.slice(next,next+limit),total:items.length};
      }
      if(requestId===request.current){
        if(background&&next>=result.total&&next>0){
          void load(Math.max(0,Math.floor((result.total-1)/limit)*limit),g,l,query,source,true);
          return;
        }
        setData(result);setOffset(next);
        if(background)setPreview((previous:any)=>previous&&!result.items?.some((item:any)=>item.id===previous.id)
          ?{...previous,stale:true}:previous);
      }
    }catch(e:any){if(requestId===request.current)setError(e.message)}
    finally{if(requestId===request.current)setLoading(false)}
  };
  useEffect(()=>{
    if(view==='projects'&&(game||engine||layer===methodLayer||layer===metricsLayer))void load(offset,game,layer,q,engine,true);
  },[revision]);
  const openCategory=(g:string,source='',category='')=>{setView('projects');setGame(g);setEngine(source);setLayer(category);setQ('');setMode('list');void load(0,g,category,'',source)};
  const back=()=>{++request.current;++previewRequest.current;setGame('');setEngine('');setLayer('');setData({items:[],total:0});setPreview(null);setError('');setLoading(false)};
  const open=async(id:string)=>{
    const requestId=++previewRequest.current;
    try{const item=await api.get(`knowledge/${id}`);if(requestId===previewRequest.current){setPreview(item);setError('')}}
    catch(e:any){if(requestId===previewRequest.current)setError(e.message)}
  };
  useEffect(()=>{
    if(!focus)return;
    useStore.getState().set({knowledgeFocus:null});
    openCategory(focus.game||'','',focus.layer);
    if(focus.id)void open(focus.id);
  },[focus]);
  const folders=(data.items||[]).reduce((groups:any,a:any)=>{
    const folder=isTracking(a)?(game?'':nameOf(a.game)):a.source_path.split('/').slice(0,-1).join('/');
    const key=[labelOf(a),folder].filter(Boolean).join(' / ');
    (groups[key]??=[]).push(a);return groups;
  },{});
  const allMethods=!game&&!engine&&layer===methodLayer;
  const allMetrics=!game&&!engine&&layer===metricsLayer;
  const row=(a:any)=><div className="asset-row" key={a.id}>{a.kind!==scheduleLayer&&<b>{allMethods?nameOf(a.game):allMetrics&&a.kind==='metric-definition'?nameOf(a.game):labelOf(a)}</b>}<button onClick={()=>open(a.id)}>{a.title||a.source_path}</button><small>{allMetrics?sources.find(source=>source.id===a.data_source)?.label:a.version==='unversioned'?'':a.version}</small></div>;
  const projectName=(p:any)=>p.label||nameOf(p.game);
  const matching=projects.filter(p=>`${p.game} ${projectName(p)}`.toLowerCase().includes(projectSearch.trim().toLowerCase()));
  const projectCards=(items:any[])=><div className="catalog-card-grid">{items.map(p=>{
    const summary=Object.entries(p.by_layer||{}).filter(([l,n])=>labels[l]&&n).map(([l,n])=>`${labels[l]} ${n}`);
    return <CatalogCard key={p.game} avatar={<ProjectAvatar game={p.game}/>} title={projectName(p)}
      summary={summary.length?summary:[p.total?`${p.total} 项资料`:'暂无资料']}
      onOpen={()=>openCategory(p.game,'',p.by_layer?.[trackingLayer]===p.total?trackingLayer:'')}/>;
  })}</div>;
  const games=matching.filter(p=>!p.game.startsWith('__'));
  const shared=matching.filter(p=>p.game.startsWith('__'));
  const relatedProjects: string[] = projects.find(p=>p.game===game)?.related_projects || [];
  if(view==='sources'||(!game&&!engine&&!allMethods&&!allMetrics))return <section className="catalog">
    <div className="section-title"><h1>知识库</h1>{view==='projects'&&<span>{projects.reduce((n,p)=>n+p.total,0)} 项资料</span>}</div>
    <div className="mode-switch catalog-switch" role="group" aria-label="知识库视图">
      <button type="button" className={view==='projects'?'selected':undefined} aria-pressed={view==='projects'}
        onClick={()=>{back();setView('projects')}}><Icon name="assets" size={16}/>资料目录</button>
      <button type="button" className={view==='sources'?'selected':undefined} aria-pressed={view==='sources'}
        onClick={()=>{back();setView('sources')}}><Icon name="sources" size={16}/>资料来源</button>
    </div>
    {view==='sources'?<SourceWorkspace onOpenProject={(project,category)=>openCategory(project,'',category)}/>:<>
    <div className="toolbar catalog-shortcuts">
      {projects.length>0&&<input className="project-search" aria-label="搜索项目" value={projectSearch} onChange={e=>setProjectSearch(e.target.value)} placeholder="搜索游戏或资料库名称"/>}
      <button onClick={()=>openCategory('','',methodLayer)}>分析方法</button>
      <button onClick={()=>openCategory('','',metricsLayer)}>指标库</button>
    </div>
    {error&&<p role="alert">{error}</p>}
    {loadingProjects?<p role="status" className="muted">正在读取项目…</p>:
     !error&&!matching.length?<p className="empty-state">{projectSearch?'没有匹配项目。':'尚未同步知识。请先点击「更新索引」。'}</p>:
      <>
        {games.length>0&&<section className="catalog-group" aria-labelledby="catalog-games">
          <h2 id="catalog-games" className="catalog-section-heading">游戏项目</h2>
          {projectCards(games)}
        </section>}
        {shared.length>0&&<section className="catalog-group" aria-labelledby="catalog-shared">
          <h2 id="catalog-shared" className="catalog-section-heading">通用资料</h2>
          {projectCards(shared)}
        </section>}
      </>}
    {sources.length>0&&<section className="catalog-group" aria-labelledby="catalog-sources">
      <h2 id="catalog-sources" className="catalog-section-heading"><Icon name="sources" size={18}/>按数据源浏览</h2>
      <div className="catalog-card-grid">{sources.map(source=><CatalogCard key={source.id}
        avatar={<SourceAvatar source={source.id}/>} title={source.label} summary={[`${source.total} 项资料`]}
        onOpen={()=>openCategory('',source.id)}/>)}</div>
    </section>}
    </>}
  </section>;
  return <section className="catalog">
    <div className="section-title">{game?<ProjectAvatar game={game}/>:engine&&<SourceAvatar source={engine}/>}<h1>{allMethods||allMetrics?labels[layer]:game?projectName(projects.find(p=>p.game===game)||{game}):sources.find(s=>s.id===engine)?.label}</h1><span>{data.total} 项资料</span><button onClick={back}>← 知识库</button></div>
    {relatedProjects.length>0&&<div className="toolbar"><b>涉及项目</b>{relatedProjects.map(project=>
      <button className="mini-project-button" key={project} aria-label={nameOf(project)} title={nameOf(project)}
        onClick={()=>openCategory(project)}><ProjectAvatar game={project} compact/></button>)}</div>}
    <div className="toolbar catalog-toolbar">
      <input aria-label="搜索资料" value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>{if(e.key==='Enter')load(0)}} placeholder="搜索路径、业务口径或方法论"/>
      {!allMethods&&!allMetrics&&<select aria-label="资料分类" value={layer} onChange={e=>{setLayer(e.target.value);load(0,game,e.target.value)}}><option value="">全部分类</option>{Object.entries(labels).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select>}
      {game&&<select aria-label="数据源" value={engine} onChange={e=>{setEngine(e.target.value);load(0,game,layer,q,e.target.value)}}><option value="">全部数据源</option>{sources.map(source=><option key={source.id} value={source.id}>{source.label}</option>)}</select>}
      <button onClick={()=>load(0)}>搜索</button>
      <button aria-pressed={mode==='list'} className={mode==='list'?'active':''} onClick={()=>setMode('list')}>列表</button>
      <button aria-pressed={mode==='folders'} className={mode==='folders'?'active':''} onClick={()=>setMode('folders')}>文件夹</button>
    </div>
    {error&&<p role="alert">{error}</p>}
    {preview&&<article className="panel">
      <div className="toolbar">
        <b>{preview.title||preview.source_path}</b>
        {preview.download&&!preview.stale&&<a href={preview.download} download>下载验收 Excel</a>}
        {preview.review_id&&<button onClick={()=>useStore.getState().set({workspace:'promotions',reviewFocus:preview.review_id})}>查看审核记录</button>}
        {preview.kind==='reviewed-sql'&&preview.review_id&&!preview.stale&&<button disabled={openingTrial}
          onClick={()=>{setOpeningTrial(true);void openSqlTrial(preview.review_id).catch(e=>setError(e.message)).finally(()=>setOpeningTrial(false))}}>
          带入 SQL 工作台试跑
        </button>}
        <button onClick={()=>setPreview(null)}>关闭预览</button>
      </div>
      <p>{preview.kind===scheduleLayer?`${nameOf(preview.game)} ${preview.version==='tw'?'繁体':preview.version} · 项目 ${preview.provider_project} · ${preview.table.rows.length} 条活动`:preview.review_id?'来自已审核的查询记录':preview.historical_case?'历史案例：方法与口径供参考，历史数字不代表本次结果。':preview.reviewed?'业务整理稿，原文件只读保留；外部参数不作为当前游戏默认规则。':labelOf(preview)}</p>
      {preview.review_id&&<p>第 {preview.revision||1} 版{preview.sql_changed?' · SQL 经过编辑，来源结果仅对应原稿。':''}</p>}
      {preview.stale&&<p role="alert">源文件已变化，请同步资料后再使用。</p>}
      <small>来源：{preview.source} · 正文 SHA-256：{preview.sha256}{preview.source_sha256&&<> · 原文件 SHA-256：{preview.source_sha256}</>}</small>
      {preview.table?<div className="table-scroll" role="region" aria-label="活动日程明细" tabIndex={0}>
        <table>
          <thead><tr>{preview.table.columns.map((column:string)=><th scope="col" key={column}>{column}</th>)}</tr></thead>
          <tbody>{preview.table.rows.map((values:string[],index:number)=><tr key={index}>
            {values.map((value,column)=><td key={column}>{value||'—'}</td>)}
          </tr>)}</tbody>
        </table>
      </div>:<pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{preview.text}</pre>}
    </article>}
    {loading?<p role="status" className="muted">正在读取资料…</p>:!error&&!data.items.length?
     <p className="empty-state">{allMethods&&!q?'通过审核的分析方法会显示在这里。':'没有匹配资料。请调整分类或搜索词。'}</p>:!error&&<>
      {mode==='folders'?<div className="folder-list">{Object.entries(folders).map(([folder,items]:any)=><details className="panel folder" key={folder}><summary>{folder} <span>{items.length} 个文件</span></summary>{items.map(row)}</details>)}</div>:<div className="panel asset-list">{data.items.map(row)}</div>}
      <div className="toolbar"><button disabled={!offset} onClick={()=>load(Math.max(0,offset-limit))}>上一页</button><span>{data.total?offset+1:0}–{Math.min(offset+limit,data.total)} / {data.total}</span><button disabled={offset+limit>=data.total} onClick={()=>load(offset+limit)}>下一页</button></div>
     </>}
  </section>
}
