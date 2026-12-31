import {useState} from 'react';
import Icon from '../layout/Icon';

export default function SqlAdjustment({saved, initial, busy, onSuggest, onSubmit, onCancel}: {
  saved:string; initial:string; busy:boolean;
  onSuggest:(sql:string,instruction:string)=>Promise<{sql:string;edit_count:number}>;
  onSubmit:(sql:string)=>void; onCancel:()=>void;
}) {
  const [sql,setSql]=useState(initial);
  const [instruction,setInstruction]=useState('');
  const [suggesting,setSuggesting]=useState(false);
  const [notice,setNotice]=useState('');
  const [error,setError]=useState('');
  const locked=busy||suggesting;

  async function suggest() {
    if (locked || !instruction.trim() || !sql.trim()) return;
    setSuggesting(true);setError('');setNotice('');
    try {
      const revised=await onSuggest(sql,instruction.trim());
      setSql(revised.sql);
      setNotice(`已应用 ${revised.edit_count} 处修改到草稿。确认后可运行。`);
    } catch (cause) {
      setError(cause instanceof Error?cause.message:'AI 调整失败。');
    } finally {setSuggesting(false)}
  }

  return <form className="board-settings" onSubmit={e=>{e.preventDefault();onSubmit(sql.trim())}}>
    <label>调整提示词<textarea rows={2} value={instruction} maxLength={2000} disabled={locked} autoFocus
      placeholder="例如：改查 2027 年 1 月，按平台分组" onChange={e=>setInstruction(e.target.value)}/></label>
    <div className="toolbar">
      <button type="button" onClick={()=>void suggest()} disabled={locked||!instruction.trim()||!sql.trim()}>
        <Icon name="spark" size={15}/>{suggesting?'AI 正在调整…':'生成修改'}
      </button>
      {notice&&<small role="status">{notice}</small>}
    </div>
    {error&&<p role="alert">{error}</p>}
    <label>报表 SQL<textarea className="board-sql" rows={10} value={sql} maxLength={60000} onChange={e=>setSql(e.target.value)} disabled={locked} spellCheck={false}/></label>
    <p className="board-meta">沿用原数据连接。取数成功后，更新这张报表和后续刷新使用的 SQL。</p>
    <div className="toolbar">
      <button className="primary" disabled={locked||!sql.trim()||sql.trim()===saved.trim()}>运行并更新报表</button>
      <button type="button" onClick={onCancel} disabled={locked}>取消</button>
    </div>
  </form>;
}
