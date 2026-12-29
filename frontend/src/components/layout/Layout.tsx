import {useEffect, useState} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import ConversationPanel from '../chat/ConversationPanel';
import SessionSidebar from '../chat/SessionSidebar';
import QueryModeSwitch from '../query/QueryModeSwitch';
import QueryContextPanel, {AskQueryContext} from '../query/QueryContextPanel';
import SqlDraftPanel from '../query/SqlDraftPanel';
import ResultPanel from '../query/ResultPanel';
import RunHistorySidebar from '../runs/RunHistorySidebar';
import KnowledgeEvidence from '../knowledge/KnowledgeEvidence';
import AISettings from '../settings/AISettings';
import AssetCatalog from '../catalog/AssetCatalog';
import Dashboard from '../dashboard/Dashboard';
import AboutWorkspace from '../workspaces/AboutWorkspace';
import {TaskWorkspace, PromotionWorkspace} from '../workspaces/RecordsWorkspace';
import Icon from './Icon';

type IndexStatus = {state:string; error?:string; built_at?:string; revision:string; total:number;
  changes?:{added:number;updated:number;removed:number}};

const workspaceLabels = {
  query: '智能问数',
  dashboard: '订阅看板',
  assets: '知识库',
  tasks: '查询记录',
  promotions: '知识沉淀',
  settings: 'AI 配置',
  about: '关于工作台',
};

const navGroups = [
  {label: '分析', items: ['query', 'dashboard', 'tasks', 'promotions']},
  {label: '资源', items: ['assets', 'settings', 'about']},
] as const;

const workspaces = {
  dashboard: Dashboard,
  assets: AssetCatalog,
  tasks: TaskWorkspace,
  promotions: PromotionWorkspace,
  settings: AISettings,
  about: AboutWorkspace,
};

export default function Layout() {
  const {workspace, mode, set} = useStore();
  const [syncing, setSyncing] = useState(false);
  const [syncStatus, setSyncStatus] = useState<{message: string; error?: boolean} | null>(null);
  const [index,setIndex] = useState<IndexStatus|null>(null);
  const Workspace = workspaces[workspace as keyof typeof workspaces];
  const title = workspace === 'query' && mode === 'sql' ? 'SQL 工作台' :
    workspaceLabels[workspace as keyof typeof workspaceLabels] || workspace;

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [workspace]);

  const applyIndex=(next:IndexStatus)=>{
    setIndex(next);
    if(next.revision!==useStore.getState().knowledgeRevision){
      useStore.getState().set({knowledgeRevision:next.revision});
      setSyncStatus(null);
    }
  };

  useEffect(()=>{
    let active=true;
    let timer:ReturnType<typeof setTimeout>;
    const refresh=async()=>{
      try{
        const status=await api.get('knowledge/status');
        if(active)applyIndex(status);
      }catch{ /* A transient connection loss leaves the last displayed index status available. */ }
      finally{if(active)timer=setTimeout(refresh,8000)}
    };
    void refresh();
    return()=>{active=false;clearTimeout(timer)};
  },[]);

  async function syncIndex() {
    setSyncing(true);
    setSyncStatus(null);
    try {
      const result = await api.post('knowledge/sync', {});
      applyIndex(result);
      setSyncStatus({message: `已同步 ${result.total} 项资料`});
    } catch (error) {
      setSyncStatus({message: error instanceof Error ? error.message : '同步失败', error: true});
    } finally {
      setSyncing(false);
    }
  }
  const indexMessage=index?.state==='pending'?'检测到资料变化，等待文件写入完成…'
    :index?.state==='syncing'?'正在自动更新知识库…'
    :index?.state==='failed'?'索引更新遇到问题，仍使用上次索引'
    :index?.built_at?`索引更新于 ${new Date(index.built_at).toLocaleTimeString('zh-CN',{hour12:false})}`:'';
  const indexDetail=index?.error||(index?.changes&&`新增 ${index.changes.added} · 更新 ${index.changes.updated} · 移除 ${index.changes.removed}`);

  return <div className="app-shell">
    <aside className="nav">
      <div className="brand">
        <span className="brand-logo" aria-hidden="true"><img src="/fivecross-logo.webp" alt=""/></span>
        <div>FiveCross<small>数据工作台</small></div>
      </div>
      <nav aria-label="工作台导航">
        {navGroups.map(group => <div className="nav-group" key={group.label}>
          <div className="nav-label">{group.label}</div>
          {group.items.map(item => <button
            key={item} className={workspace === item ? 'active' : undefined}
            aria-current={workspace === item ? 'page' : undefined}
            onClick={() => item==='assets' ? set({workspace:item,knowledgeView:'projects'}) : set({workspace:item})}
          >
            <Icon name={item}/>
            {workspaceLabels[item]}
          </button>)}
        </div>)}
      </nav>
      <div className="side-note">
        <span className="status-dot"/>
        <div><strong>本地工作区</strong><small>外部仓库只读</small></div>
      </div>
    </aside>
    <main className="main">
      <header className="topbar">
        <div className="breadcrumb">
          <span>工作台</span><Icon name="chevron" size={13}/><strong>{title}</strong>
        </div>
        <div className="topbar-actions">
          <span className="sync-status" title={indexDetail||undefined} role={syncStatus?.error||index?.state==='failed' ? 'alert' : 'status'}>
            {syncing?'':index?.state==='failed'?indexMessage:syncStatus?.message||indexMessage}
          </span>
          <button className="sync-button" onClick={syncIndex} disabled={syncing||index?.state==='syncing'}>
            <Icon name="sync" size={16}/>{syncing ? '同步中…' : '更新索引'}
          </button>
        </div>
      </header>
      {workspace === 'query' ? <div className="query-workspace">
        <section className="hero">
          <div className="hero-art" aria-hidden="true">
            <div className="hero-orbits"/>
            <div className="hero-point hero-point-one"/>
            <div className="hero-point hero-point-two"/>
            <div className="hero-point hero-point-three"/>
          </div>
          <div className="hero-copy">
            <h1>{title}</h1>
            <p>{mode === 'nl' ? '用自然语言提问，在对话里查看结果、追问和核对口径。' : '选择数据源，编写并确认执行 SQL。'}</p>
          </div>
        </section>
        <QueryModeSwitch/>
        <div className="query-layout">
          <section id="query-form" role="tabpanel" aria-labelledby={`query-tab-${mode}`} className="query-main">
            {mode === 'nl' ? <ConversationPanel/> : <QueryContextPanel/>}
            <SqlDraftPanel/>
          </section>
          <aside className="query-side" aria-label="查询信息">
            {mode==='nl'&&<SessionSidebar/>}
            {mode === 'nl' && <AskQueryContext/>}
            {mode === 'sql' && <ResultPanel/>}
            {mode === 'nl' && <KnowledgeEvidence/>}
            <RunHistorySidebar sessionOnly={mode==='nl'}/>
          </aside>
        </div>
      </div> : Workspace ? <Workspace/> : <section className="empty-workspace">
        <h1>{title}</h1>
        <p>没有可显示的工作区内容。</p>
      </section>}
    </main>
  </div>;
}
