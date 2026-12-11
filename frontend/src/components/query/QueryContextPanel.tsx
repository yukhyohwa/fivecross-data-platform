import {useEffect,useState} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
export default function QueryContextPanel(){
 const s=useStore();const [games,setGames]=useState<string[]>([]);const [connections,setConnections]=useState<any[]>([]);
 useEffect(()=>{api.retrieval().then(d=>setGames(d.projects||[])).catch(e=>s.add({kind:'error',text:e.message}));api.sources().then(d=>setConnections(d.items||[])).catch(e=>s.add({kind:'error',text:e.message}))},[]);
 if(s.mode==='nl')return <div className="panel context"><div className="section-title">查询上下文 <span>从问题自动识别</span></div><div className="inferred-context" aria-label="已从问题识别"><b>已从问题识别</b><span>{s.game||'待识别'} · {s.version||'待识别'} · {s.category||'待识别'} · {s.source||'待识别'}</span><small>项目 {s.project||'待识别'}。修改游戏、版本、日期或口径时，请在问题中说明。</small></div></div>;
 const selected=connections.findIndex(x=>x.source===s.source&&x.region===s.region&&x.project===s.project);
 return <div className="panel context"><div className="section-title">SQL 查询上下文</div><div className="form-grid"><label>数据连接<select aria-label="数据连接" value={selected} onChange={e=>{const c=connections[Number(e.target.value)];if(c)s.set({source:c.source,region:c.region,project:c.project})}}><option value={-1}>请选择明确连接</option>{connections.map((c,i)=><option key={i} value={i}>{c.source} · {c.region} · 项目 {c.project}</option>)}</select></label><label>游戏项目<select id="ai-game" value={s.game} onChange={e=>s.set({game:e.target.value})}><option value="">请选择游戏</option>{games.map(g=><option key={g}>{g}</option>)}</select></label><label>版本<input id="ai-version" value={s.version} onChange={e=>s.set({version:e.target.value})} placeholder="kr / tw / cn"/></label><label>业务分类<select id="ai-category" value={s.category} onChange={e=>s.set({category:e.target.value})}>{['kpi','event','payment','schema','other'].map(c=><option key={c}>{c}</option>)}</select></label></div></div>
}
