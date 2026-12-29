import {useEffect,useState} from 'react';
import {api,type AnyRecord} from '../../services/api';
import {projectNameOf} from '../../services/projectNames';
import ProjectAvatar from '../catalog/ProjectAvatar';
import {useStore} from '../../stores/useStore';

const sourceDescriptions:Record<string,string>={
 adhoc:'日常取数与分析资料',
 'sql-library':'SQL 模板和业务口径',
 cases:'历史分析案例与方法',
 backup:'历史备份表格和数据',
 events:'游戏项目说明和埋点验收产物',
 'event-schedule':'活动日程表来源',
 'forecast-models':'模型说明和输入契约',
 'published-knowledge':'审核通过并收录的 SQL 和分析方法',
};
const sourceStatus:Record<string,string>={ok:'已索引',unscanned:'待索引',partial:'部分可用',missing:'目录缺失',blocked:'无法读取',published:'已入库'};
const projectLayers:Record<string,string>={'sql-library':'sql',cases:'cases',events:'tracking','event-schedule':'event-schedule','published-knowledge':'reviewed'};

export default function SourceWorkspace({onOpenProject}:{onOpenProject:(project:string,category:string)=>void}){
 const [sources,setSources]=useState<AnyRecord[]>([]);
 const [error,setError]=useState('');
 const revision=useStore(s=>s.knowledgeRevision);
 const load=()=>{
  setError('');
  void api.get('sources').then(d=>setSources(d.items||[])).catch(e=>setError(e.message));
 };
 useEffect(load,[revision]);
 return <section className="catalog-group" aria-labelledby="catalog-external-sources">
  <div className="source-heading">
   <h2 id="catalog-external-sources" className="catalog-section-heading">资料来源</h2><button onClick={load}>刷新来源</button>
  </div>
  {error&&<p role="alert">{error}</p>}
  <div className="source-grid">{sources.map(source=>{
   const projects=(source.related_projects as string[]|undefined || []).map(id=>({id,name:projectNameOf(id)}))
    .sort((a,b)=>a.name.localeCompare(b.name,'zh-CN'));
   return <article className="panel source-card" key={source.id}>
    <h3>{source.label}</h3>
    <p>{sourceDescriptions[source.role]||'已登记资料'}</p>
    <code>{String(source.root||'').replace(/^\/\/\?\//,'')}</code>
    <div className="badge">{sourceStatus[source.status]||source.status} · {source.asset_count??0} 项</div>
    <div className="source-card-footer">
     {!!projects.length&&<div className="source-projects">
      <small>涉及项目</small>
      <ul>{projects.map(({id,name})=><li key={id}>
       <button className="mini-project-button" type="button" title={name} aria-label={name}
         onClick={()=>onOpenProject(id,projectLayers[source.role]||'')}><ProjectAvatar game={id} compact/></button>
      </li>)}</ul>
     </div>}
     {source.error&&<small>{source.error}</small>}
    </div>
   </article>;
  })}</div>
  {!sources.length&&!error&&<div className="empty-state">暂无已登记的资料来源。请检查来源配置（config.json）与索引。</div>}
 </section>;
}
