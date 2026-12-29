import {useRef,useState} from 'react';
import Icon from '../layout/Icon';
import {useAskSessions} from '../../stores/askSessions';

const statusLabels:Record<string,string>={queued:'取数中',running:'取数中',needs_clarification:'待补充',paused:'待恢复'};

export default function SessionSidebar(){
  const {sessions,activeId,create,activate,patch,remove}=useAskSessions();
  const [query,setQuery]=useState('');
  const [editingId,setEditingId]=useState<string|null>(null);
  const [name,setName]=useState('');
  const list=useRef<HTMLDivElement>(null);
  const visible=[...sessions].sort((a,b)=>b.updatedAt-a.updatedAt)
    .filter(s=>s.id===editingId||s.title.toLowerCase().includes(query.trim().toLowerCase()));
  return <aside className="panel session-sidebar" aria-label="问数会话">
    <div className="session-header">
      <h2>会话</h2>
      <button type="button" className="session-new" onClick={()=>{
        setEditingId(null);
        setQuery('');
        create();
        list.current?.scrollTo(0,0);
      }}><Icon name="plus" size={15}/>新建会话</button>
    </div>
    {(sessions.length>4||query)&&<input aria-label="搜索会话" placeholder="搜索会话" value={query} onChange={e=>setQuery(e.target.value)}/>}
    <div className="session-list" ref={list}>{visible.map(session=>{
      const active=session.id===activeId;
      const locked=session.busy||!!session.pendingRunId||session.awaitingReceipt;
      const status=session.busy?'取数中':statusLabels[session.state];
      return <div className="session-row" key={session.id} data-active={active}>
        {editingId===session.id?<form className="session-name" onSubmit={e=>{
          e.preventDefault();
          if(!name.trim())return;
          patch(session.id,{title:name.trim()});
          setEditingId(null);
        }} onKeyDown={e=>{if(e.key==='Escape')setEditingId(null)}}>
          <input aria-label="会话名称" value={name} maxLength={80} onChange={e=>setName(e.target.value)} onFocus={e=>e.currentTarget.select()} autoFocus/>
          <button type="submit" className="session-action" title="保存名称" aria-label="保存名称" disabled={!name.trim()}><Icon name="check" size={15}/></button>
          <button type="button" className="session-action" title="取消重命名" aria-label="取消重命名" onClick={()=>setEditingId(null)}><Icon name="close" size={15}/></button>
        </form>:<>
          <button type="button" className="session-item" aria-current={active?'true':undefined}
            onClick={()=>{setEditingId(null);activate(session.id)}}>
            <Icon name="chat" size={16}/>
            <span><b title={session.title}>{session.title}</b>{status&&<small>{status}</small>}</span>
          </button>
          <button type="button" className="session-action" title="重命名" aria-label={`重命名「${session.title}」`}
            onClick={()=>{setEditingId(session.id);setName(session.title)}}><Icon name="edit" size={15}/></button>
          <button type="button" className="session-action session-delete" disabled={locked}
            title={locked?'查询结束后可删除':'删除会话'} aria-label={`删除「${session.title}」`}
            onClick={()=>{if(confirm(`删除会话「${session.title}」？查询记录仍可查看。`)){remove(session.id);setEditingId(null)}}}>
            <Icon name="trash" size={15}/>
          </button>
        </>}
      </div>;
    })}</div>
    {!visible.length&&<small className="muted">{sessions.length?'没有匹配的会话。':'暂无会话。'}</small>}
  </aside>;
}
