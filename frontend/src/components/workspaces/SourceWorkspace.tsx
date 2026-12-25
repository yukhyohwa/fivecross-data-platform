import {useEffect,useState} from 'react';
import {api,type AnyRecord} from '../../services/api';
import {projectNameOf} from '../../services/projectNames';

const sourceDescriptions:Record<string,string>={
 adhoc:'日常取数与分析资料',
 'sql-library':'SQL 模板和业务口径',
 cases:'历史分析案例与方法',
 backup:'历史备份表格和数据',
 events:'游戏项目说明和埋点验收产物',
 'event-schedule':'活动日程表来源',
 'forecast-models':'模型说明和输入契约',
};
const sourceStatus:Record<string,string>={ok:'已索引',unscanned:'待索引',partial:'部分可用',missing:'目录缺失',blocked:'无法读取'};

export default function SourceWorkspace(){
 const [sources,setSources]=useState<AnyRecord[]>([]);
 const [error,setError]=useState('');
 const load=()=>{
  setError('');
  void api.get('sources').then(d=>setSources(d.items||[])).catch(e=>setError(e.message));
 };
 useEffect(load,[]);
 return <section className="workspace-page">
  <div className="section-title"><h1>外部数据</h1><span>只读注册源</span></div>
  <div className="toolbar"><button onClick={load}>刷新来源</button></div>
  {error&&<p role="alert">{error}</p>}
  <div className="source-grid">{sources.map(source=>{
   const projects=(source.related_projects||[] as string[]).map(projectNameOf).sort((a:string,b:string)=>a.localeCompare(b,'zh-CN'));
   return <article className="panel source-card" key={source.id}>
    <h3>{source.label}</h3>
    <p>{sourceDescriptions[source.role]||source.role}</p>
    <code>{source.root}</code>
    <div className="badge">{sourceStatus[source.status]||source.status} · {source.asset_count??0} 项</div>
    {!!projects.length&&<details>
     <summary>涉及项目</summary>
     <ul>{projects.map((name:string)=><li key={name}>{name}</li>)}</ul>
    </details>}
    {source.error&&<small>{source.error}</small>}
   </article>;
  })}</div>
  {!sources.length&&!error&&<div className="empty-state">没有已注册的外部数据。请检查来源配置（config.json）与索引。</div>}
 </section>;
}
