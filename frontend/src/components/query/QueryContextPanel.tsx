import {useEffect,useState} from 'react';
import {useStore} from '../../stores/useStore';
import {useActiveAsk} from '../../stores/askSessions';
import {api} from '../../services/api';
import {projectNameOf} from '../../services/projectNames';
import Icon from '../layout/Icon';
const PLATFORMS=[
 {key:'local',label:'Local-本地备份',source:'local',region:'local'},
 {key:'td-global',label:'Thinkingdata-Global',source:'thinkingdata',region:'global'},
 {key:'td-china',label:'Thinkingdata-China',source:'thinkingdata',region:'china'},
 {key:'mc-global',label:'Maxcomputer-Global',source:'odps',region:'global',muted:true},
 {key:'mc-china',label:'Maxcomputer-China',source:'odps',region:'china'},
 {key:'holo-china',label:'Hologres-China',source:'hologres',region:'china'},
];
export function AskQueryContext(){
 const context=useActiveAsk()?.context??{};
 return <section className="panel context">
  <div className="section-title"><h2><Icon name="context"/>查询上下文</h2></div>
  <div className="inferred-context" aria-label={context.project||context.targetCount?'已从问题识别':'待识别'}>
   {context.targetCount!==undefined?<><strong>跨游戏查询</strong><small>{context.targetCount} 个查询目标</small></>:
    <><div className="context-state"><span className={`status-dot${context.project?'':' pending'}`}/>{context.project?'已识别':'待识别'}</div>
    {context.project?<><span>{[context.game&&projectNameOf(context.game),context.version,context.category,context.source].filter(Boolean).join(' · ')}</span>
      <small>项目 {context.project}</small></>:<small>发送问题后识别游戏、版本和数据源。</small>}</>}
  </div>
 </section>;
}
export default function QueryContextPanel(){
 const s=useStore();const [connections,setConnections]=useState<any[]>([]);
 const [platform,setPlatform]=useState(()=>PLATFORMS.find(p=>p.source===s.source&&p.region===s.region)?.key||'');const [assets,setAssets]=useState<any[]>([]);const [backupReady,setBackupReady]=useState(false);
 const [sheets,setSheets]=useState<{id:string;items:string[];error?:string}|null>(null);
 const selectedAsset=assets.find(a=>a.id===s.asset_id);
 const workbookId=platform==='local'&&/\.xlsx$/i.test(selectedAsset?.path||'')?s.asset_id:'';
 const workbook=workbookId&&sheets?.id===workbookId?sheets:null;
 const platformConfig=PLATFORMS.find(item=>item.key===platform);
 const projects=connections.filter(item=>item.source===platformConfig?.source&&item.region===platformConfig?.region);
 useEffect(()=>{
  api.sources().then(d=>setConnections(d.items||[])).catch(e=>s.add({kind:'error',text:e.message}));
  api.get('sources').then(d=>{const b=(d.items||[]).find((x:any)=>x.role==='backup');if(b){setBackupReady(true);api.assets(`source=${b.id}&kind=data&limit=200`).then(r=>setAssets((r.items||[]).filter((a:any)=>a.size<=128*1024*1024&&/\.(csv(\.gz)?|tsv|parquet|sqlite|sqlite3|db|xlsx)$/i.test(a.path)))).catch(()=>{})}}).catch(()=>{});
 },[]);
 useEffect(()=>{
  const id=s.asset_id;
  if(!id||selectedAsset||s.source!=='local')return;
  let active=true;
  api.get(`assets/${encodeURIComponent(id)}`).then(asset=>{
   if(active)setAssets(items=>items.some(item=>item.id===id)?items:[...items,asset]);
  }).catch(()=>{});
  return()=>{active=false};
 },[s.asset_id,s.source,selectedAsset]);
 useEffect(()=>{
  if(s.mode!=='sql'||!workbookId)return;
  let active=true;
  api.get(`assets/${encodeURIComponent(workbookId)}/worksheets`).then(r=>{
   if(!active)return;
   const items:string[]=r.items||[];
   setSheets({id:workbookId,items});
   const current=useStore.getState();
   if(current.asset_id===workbookId&&!items.includes(current.worksheet)){
    current.set({worksheet:items.length===1?items[0]:''});
   }
  }).catch(e=>{if(active)setSheets({id:workbookId,items:[],error:e.message})});
  return()=>{active=false};
 },[s.mode,workbookId]);
 const selectPlatform=(key:string)=>{const p=PLATFORMS.find(x=>x.key===key);if(!p)return;setPlatform(key);
  let project='';
  if(p.source==='local')project='backup';
  else{const c=connections.find(x=>x.source===p.source&&x.region===p.region&&x.configured)||connections.find(x=>x.source===p.source&&x.region===p.region);project=c?.project||'';}
  s.set({source:p.source,region:p.region,project,game:'',version:'',asset_id:'',worksheet:'',sqlite_table:''});
 };
 // SQL workbench defaults to Thinkingdata-Global. The first pass may run before
 // /api/query-sources resolves, so refill the project once the list arrives.
 useEffect(()=>{
  if(s.mode!=='sql')return;
  const key=platform||'td-global';
  const p=PLATFORMS.find(x=>x.key===key);
  if(!p)return;
  if(!s.source||(!s.project&&p.source!=='local'))selectPlatform(key);
 },[s.mode,connections,platform]);
 return <section className="panel context"><div className="section-title"><h2><Icon name="context"/>数据连接</h2></div>
  <div className="form-grid">
   <label>数据连接<select aria-label="数据连接" className={platform==='mc-global'?'select-muted':undefined} value={platform} onChange={e=>selectPlatform(e.target.value)}><option value="">请选择数据连接</option>{PLATFORMS.map(p=><option key={p.key} value={p.key} className={p.muted?'option-muted':undefined}>{p.label}</option>)}</select></label>
   {platformConfig?.source==='thinkingdata'&&<label>数数项目<select value={s.project} onChange={e=>{
    const project=projects.find(item=>item.project===e.target.value);
    s.set({project:e.target.value,game:project?.game||'',version:project?.version||''});
   }}>
    <option value="" disabled>请选择数数项目</option>
    {projects.map(item=><option key={item.project} value={item.project}>
     {item.display_name||item.project_name||[item.game,item.version].filter(Boolean).join(' / ')||'数数项目'} · {item.project}
    </option>)}
   </select></label>}
   {platform==='local'&&<label>备份文件<select aria-label="备份文件" value={s.asset_id||''} onChange={e=>s.set({asset_id:e.target.value,worksheet:''})}><option value="">{assets.length?'请选择备份文件':'无可用备份文件'}</option>{assets.map(a=><option key={a.id} value={a.id} title={a.path}>{a.name||a.path.split('/').pop()}</option>)}</select></label>}
   {workbookId&&<label>Excel 工作表<select value={s.worksheet} disabled={!workbook?.items.length}
    onChange={e=>s.set({worksheet:e.target.value})}>
    <option value="">{workbook?'请选择工作表':'正在读取工作表…'}</option>
    {workbook?.items.map(name=><option key={name}>{name}</option>)}
   </select></label>}
  </div>
  <p className="muted">{platform==='local'?'所选文件或 Excel 工作表在 SQL 中使用 input。':platformConfig?.source==='thinkingdata'?'数数通过所选项目执行 SQL。':'在 SQL 中使用目标数据库和表名。'}</p>
  {workbook?.error&&<p role="alert">{workbook.error}</p>}
  {platform&&platform!=='local'&&!s.project&&<p role="alert">该平台尚未配置可用连接，请先在环境变量或 .env 配置。</p>}
  {platform==='local'&&!backupReady&&<p className="muted">当前未注册备份来源（role=backup），Local 查询暂不可用。</p>}
 </section>
}
