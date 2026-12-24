import {useEffect, useState} from 'react';
import {useStore} from '../../stores/useStore';
import {api} from '../../services/api';
import ConversationPanel from '../chat/ConversationPanel';
import QueryModeSwitch from '../query/QueryModeSwitch';
import QueryContextPanel from '../query/QueryContextPanel';
import SqlDraftPanel from '../query/SqlDraftPanel';
import ResultPanel from '../query/ResultPanel';
import RunHistorySidebar from '../runs/RunHistorySidebar';
import KnowledgeEvidence from '../knowledge/KnowledgeEvidence';
import AISettings from '../settings/AISettings';
import AssetCatalog from '../catalog/AssetCatalog';
import Dashboard from '../dashboard/Dashboard';
import SourceWorkspace from '../workspaces/SourceWorkspace';
import AboutWorkspace from '../workspaces/AboutWorkspace';
import {TaskWorkspace, PromotionWorkspace} from '../workspaces/RecordsWorkspace';
import Icon from './Icon';

const workspaceLabels = {
  query: '智能问数',
  dashboard: '自定义报表',
  assets: '知识库',
  tasks: '查询记录',
  promotions: '方法沉淀',
  sources: '外部数据',
  settings: 'AI 配置',
  about: '关于工作台',
};

const navGroups = [
  {label: '分析', items: ['query', 'dashboard', 'tasks', 'promotions']},
  {label: '资源', items: ['assets', 'sources', 'settings', 'about']},
] as const;

const workspaces = {
  dashboard: Dashboard,
  assets: AssetCatalog,
  tasks: TaskWorkspace,
  promotions: PromotionWorkspace,
  sources: SourceWorkspace,
  settings: AISettings,
  about: AboutWorkspace,
};

export default function Layout() {
  const {workspace, mode, set, queryKey} = useStore();
  const [syncing, setSyncing] = useState(false);
  const [syncStatus, setSyncStatus] = useState<{message: string; error?: boolean} | null>(null);
  const Workspace = workspaces[workspace as keyof typeof workspaces];
  const title = workspace === 'query' && mode === 'sql' ? 'SQL 工作台' :
    workspaceLabels[workspace as keyof typeof workspaceLabels] || workspace;

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [workspace]);

  async function syncIndex() {
    setSyncing(true);
    setSyncStatus(null);
    try {
      const result = await api.post('knowledge/sync', {});
      setSyncStatus({message: `已同步 ${result.total} 项资料`});
    } catch (error) {
      setSyncStatus({message: error instanceof Error ? error.message : '同步失败', error: true});
    } finally {
      setSyncing(false);
    }
  }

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
            onClick={() => set({workspace: item})}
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
          <span className="sync-status" role={syncStatus?.error ? 'alert' : 'status'}>{syncStatus?.message}</span>
          <button className="sync-button" onClick={syncIndex} disabled={syncing}>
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
            {mode === 'nl' ? <ConversationPanel key={queryKey}/> : <QueryContextPanel/>}
            <SqlDraftPanel/>
          </section>
          <aside className="query-side" aria-label="查询信息">
            {mode === 'nl' && <QueryContextPanel/>}
            {mode === 'sql' && <ResultPanel/>}
            {mode === 'nl' && <KnowledgeEvidence/>}
            <RunHistorySidebar/>
          </aside>
        </div>
      </div> : Workspace ? <Workspace/> : <section className="empty-workspace">
        <h1>{title}</h1>
        <p>没有可显示的工作区内容。</p>
      </section>}
    </main>
  </div>;
}
