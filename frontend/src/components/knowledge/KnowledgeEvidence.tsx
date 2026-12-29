import {useActiveAsk} from '../../stores/askSessions';
import Icon from '../layout/Icon';
const layerLabels:Record<string,string>={database:'游戏规则',methodology:'方法论',cases:'分析案例',sql:'参考 SQL',backup:'备份口径'};
export default function KnowledgeEvidence(){
 const evidence=useActiveAsk()?.evidence??[];
 return <section className="panel evidence">
  <div className="section-title"><h2><Icon name="evidence"/>知识证据</h2>{evidence.length>0&&<span>{evidence.length} 项</span>}</div>
  {evidence.length?<div className="evidence-list">{evidence.map((x:any,i)=><div key={x.id||i}>
   <b>{layerLabels[x.layer]||x.layer||'未知层级'}</b>
   <span>{x.source_path||x.path||x.source||'未提供路径'}</span>
   <small>{x.version_basis||'显式项目/版本上下文'}</small>
  </div>)}</div>:<p className="muted">检索到的业务规则、案例和参考 SQL 将显示在这里。</p>}
 </section>
}
