import {useStore, type Mode} from '../../stores/useStore';
import Icon, {type IconName} from '../layout/Icon';

const chapters = [
  ['overview', '概览'],
  ['features', '功能与入口'],
  ['architecture', '系统架构'],
  ['workflow', '一次问数怎么跑'],
  ['data', '外部数据与口径'],
  ['settings', '模型、Skills 与 MCP'],
] as const;

const features: {workspace: string; mode?: Mode; icon: IconName; title: string; detail: string}[] = [
  {workspace: 'query', mode: 'nl', icon: 'spark', title: '智能问数', detail: '用一句话描述游戏、范围和指标。取数完成后，在原对话里看表格、分析解读和 CSV。'},
  {workspace: 'query', mode: 'sql', icon: 'query', title: 'SQL 工作台', detail: '指定数据连接和项目，编写并确认执行 SQL。需要时在结果侧栏发起分析解读。'},
  {workspace: 'assets', icon: 'assets', title: '项目知识库', detail: '按游戏查看业务规则、分析案例与参考 SQL。问数按项目和版本取用相关证据。'},
  {workspace: 'dashboard', icon: 'dashboard', title: '订阅看板', detail: '从查询结果保存报表，配置图表和刷新方式。可以重跑已存 SQL，也可以由模型重新生成查询。'},
  {workspace: 'tasks', icon: 'tasks', title: '查询记录', detail: '查看执行 SQL 和结果，提炼 SQL 或分析方法，审核通过后纳入知识库。'},
  {workspace: 'promotions', icon: 'promotions', title: '知识沉淀', detail: '分别核对 SQL、分析方法及其来源查询，审核通过后可在项目知识库中检索和复用。'},
];

const sources = [
  ['数数中国', 'AE CLI · 中国环境', '按国内环境登记的游戏和项目执行。'],
  ['数数海外', 'AE CLI · 海外环境', '按海外环境登记的游戏、版本和项目执行。'],
  ['阿里云中国', 'MaxCompute / Hologres', '使用中国环境已配置的游戏库和项目。'],
  ['阿里云海外', 'MaxCompute', '使用海外环境已配置的游戏库和项目。'],
  ['本地历史备份', 'DuckDB · CSV / Excel / Parquet / SQLite', '按选中文件或工作表的实际覆盖范围取数。'],
];

export default function AboutWorkspace() {
  const set = useStore(s => s.set);

  function open(workspace: string, mode?: Mode) {
    set(mode ? {workspace, mode} : {workspace});
  }

  return <section className="workspace-page about-page">
    <div className="about-layout">
      <nav className="about-toc" aria-label="介绍页目录">
        {chapters.map(([id, label]) => <a key={id} href={`#about-${id}`}>{label}</a>)}
      </nav>

      <article className="about-document">
        <header id="about-overview" className="about-hero">
          <span className="about-icon"><Icon name="about" size={23}/></span>
          <h1>关于工作台</h1>
          <p>FiveCross 的本地数据工作台。把业务问题转成有数据源、有口径、可回查的查询结果，常用的分析还能保存成报表持续跟踪。</p>
          <div className="about-actions">
            <button className="primary" onClick={() => open('query', 'nl')}>开始问数 <Icon name="arrowRight" size={15}/></button>
            <a href="#about-workflow">查看查询流程</a>
          </div>
        </header>

        <section id="about-features" className="about-chapter">
          <h2>功能与入口</h2>
          <div className="about-feature-grid">
            {features.map(feature => <div className="about-feature" key={feature.title}>
              <span className="about-icon"><Icon name={feature.icon}/></span>
              <div>
                <h3><button className="quiet-button" onClick={() => open(feature.workspace, feature.mode)}>
                  {feature.title}<Icon name="arrowRight" size={13}/>
                </button></h3>
                <p>{feature.detail}</p>
              </div>
            </div>)}
          </div>
        </section>

        <section id="about-architecture" className="about-chapter">
          <h2>系统架构</h2>
          <figure className="about-architecture">
            <div className="architecture-entry">
              <Icon name="query"/><div><strong>浏览器工作台</strong><span>智能问数、SQL 工作台、知识库、订阅看板</span></div>
            </div>
            <div className="architecture-link" aria-hidden="true"/>
            <div className="architecture-entry architecture-core">
              <Icon name="context"/><div><strong>Harness 本地服务</strong><span>项目识别、资料检索、只读校验、查询调度和结果保存</span></div>
            </div>
            <div className="architecture-branches">
              <div className="architecture-entry"><Icon name="assets"/><div><strong>本地资料</strong><span>游戏口径、参考 SQL、备份字典</span></div></div>
              <div className="architecture-entry"><Icon name="sources"/><div><strong>数据连接</strong><span>数数、阿里云、本地备份</span></div></div>
              <div className="architecture-entry"><Icon name="spark"/><div><strong>AI 模型</strong><span>OpenAI 兼容接口，用于生成 SQL 和解读结果</span></div></div>
            </div>
            <figcaption>工作台在本机协调资料、模型和数据连接。查询结果与执行记录留在本地。</figcaption>
          </figure>
        </section>

        <section id="about-workflow" className="about-chapter">
          <h2>一次问数怎么跑</h2>
          <div className="about-example">「灌篮台服上线前 30 天，历史备份里每天的收入是多少？」</div>
          <ol className="about-steps">
            <li><strong>确定查询范围</strong><p>识别灌篮台服、历史备份和收入指标。只有范围或口径仍有歧义时，才继续追问。</p></li>
            <li><strong>读取业务口径</strong><p>检索同项目、同版本的资料。选中备份文件后，结合相邻数据字典、实际字段和文件覆盖日期确定开服锚点与收入币种。</p></li>
            <li><strong>生成并执行 SQL</strong><p>根据数据源生成 SQL，通过只读校验后执行。SQL 工作台也可由用户自己编辑并确认执行。</p></li>
            <li><strong>回看结果或保存为报表</strong><p>在对话看结果与解读，核对日期和缺口，再下载 CSV 或保存到订阅看板。</p></li>
          </ol>
        </section>

        <section id="about-data" className="about-chapter">
          <h2>外部数据与口径</h2>
          <div className="table-scroll about-table" role="region" aria-label="数据源与接入方式" tabIndex={0}>
            <table>
              <thead><tr><th scope="col">数据源</th><th scope="col">接入方式</th><th scope="col">取数范围</th></tr></thead>
              <tbody>{sources.map(([name, connector, detail]) => <tr key={name}>
                <th scope="row">{name}</th><td>{connector}</td><td>{detail}</td>
              </tr>)}</tbody>
            </table>
          </div>
          <dl className="about-definitions">
            <div><dt>项目与版本</dt><dd>用数据源、游戏、地区和版本一起确定项目。同一个数字编号在不同环境中可能对应不同项目。</dd></div>
            <div><dt>日期与缺口</dt><dd>历史数据按备份文档的开服日和实际覆盖范围判断。缺少记录的日期保留为未知。</dd></div>
            <div><dt>金额与粒度</dt><dd>使用字段定义标注币种。日收入优先取每日整体行，避免重复叠加系统或国家维度。</dd></div>
          </dl>
          <button className="quiet-button about-inline-action" onClick={() => set({workspace:'assets',knowledgeView:'sources'})}>查看资料来源<Icon name="arrowRight" size={15}/></button>
        </section>

        <section id="about-settings" className="about-chapter">
          <h2>模型、Skills 与 MCP</h2>
          <dl className="about-definitions">
            <div><dt>AI 模型</dt><dd>在 AI 配置填写兼容 OpenAI 的 Base URL 和 API Key，保存后选择模型并测试连接。模型用于生成 SQL 和按需解读查询结果。</dd></div>
            <div><dt>项目 Skills</dt><dd>在 AI 配置中导入、预览和启用 SKILL.md。启用的正文会随问数发给当前模型，用于补充业务规则和 SQL 约定。</dd></div>
            <div><dt>AE CLI 与 MCP</dt><dd>数数连接使用 AE CLI，中国与海外分别登录。Codex、Cline 等外部助手使用的 MCP 工具在对应助手里配置。</dd></div>
          </dl>
          <button className="quiet-button about-inline-action" onClick={() => open('settings')}>打开 AI 配置<Icon name="arrowRight" size={15}/></button>
        </section>
      </article>
    </div>
  </section>;
}
