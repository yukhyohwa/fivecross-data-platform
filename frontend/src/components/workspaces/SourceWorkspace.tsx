import {useEffect,useState} from 'react';
import {api,type AnyRecord} from '../../services/api';

const sourceDescriptions:Record<string,string>={
 events:'游戏项目说明和埋点验收产物',
 'event-schedule':'活动日程表来源',
 'forecast-models':'模型说明和输入契约',
};

export default function SourceWorkspace(){
 const [sources,setSources]=useState<AnyRecord[]>([]);
 const [connections,setConnections]=useState<AnyRecord[]>([]);
 const [error,setError]=useState('');
 const load=()=>{
  setError('');
  void api.get('sources').then(d=>setSources(d.items||[])).catch(e=>setError(e.message));
  void api.sources().then(d=>setConnections(d.items||[])).catch(e=>setError(e.message));
 };
 useEffect(load,[]);
 return <section className="workspace-page">
  <div className="section-title"><h1>外部数据</h1><span>只读注册源</span></div>
  <div className="toolbar"><button onClick={load}>刷新来源</button></div>
  {error&&<p role="alert">{error}</p>}
  <div className="source-grid">{sources.map(source=>{
   const games=Object.values(source.games||{});
   const projects=connections.filter(item=>item.source==='thinkingdata'&&games.includes(item.game));
   return <article className="panel source-card" key={source.id}>
    <h3>{source.label}</h3>
    <p>{sourceDescriptions[source.role]||source.role}</p>
    <code>{source.root}</code>
    {source.files?.map((file:string)=><code key={file}>{file}</code>)}
    <div className="badge">{source.status} · {source.asset_count??0} 项</div>
    {!!projects.length&&<details>
     <summary>对应数数项目</summary>
     <ul>{projects.map(item=><li key={`${item.region}:${item.project}`}>
      {item.display_name||item.project_name||`${item.game} / ${item.version}`} · {item.project}
     </li>)}</ul>
    </details>}
    {source.error&&<small>{source.error}</small>}
   </article>;
  })}</div>
  {!sources.length&&!error&&<div className="empty-state">没有已注册的外部数据。请检查来源配置（config.json）与索引。</div>}
 </section>;
}
