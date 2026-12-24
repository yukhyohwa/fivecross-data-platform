# FiveCross Data Harness

单用户、只读数据查询工作台。自然语言查询先确定游戏、版本、数据源和项目，再使用受控资料生成 SQL；执行结果、上下文、SQL 与校验收据保留在本项目。

## 智能问数

直接提问即可，不需要填写固定模板。查询会保存原问题、澄清问题和后续补充，“确认”“按这个来”“改成2025年”等回答会衔接上一轮。能从当前日期和游戏规则确定的月份、币种直接采用并说明；确有歧义时只问缺少的信息。切换工作区或刷新会恢复当前对话，显式清空则开始新对话。

「数数海外所有线上项目当月收入、加权日均 AU、加权日均 NU」走跨项目月报。各项目的业务规则由 `harness/portfolio.py` 维护，按项目执行只读 SQL 后合并结果。取数窗口截至最近一个完整自然日，项目缺源或取数失败会在结果中列出。

12月7日已完成此会话链路回归；真实AI接口检查仍遇到HTTP500，见最新交接记录。

## 当前进度

2026-12-05 已通过：韩国小新 project 24 的自然语言收入查询、UTC+9 参数、异步导出、CSV 校验和浏览器结果展示；中国 TA 项目 4 的常量 probe 与 `ta.v_event_4` 单日 login 聚合、服务端 SQL_ID 关联及全量 CSV 下载。

这不表示九个游戏、所有版本与连接器都已验收：未登记 provider 映射的游戏/版本会明确失败，不会顶替默认连接；业务口径仍需逐项验证。当前架构与接口契约见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) 与 [docs/api-contract.md](docs/api-contract.md)；运行证据在 `workspace/adhoc/runs/` 与 `verification/`（旧交接文档已归档至 `verification/archive/HANDOFF_STATUS_ZH.md`，仅作历史参考）。

## 启动

Windows 双击 `start.bat`，访问 http://127.0.0.1:8770/。使用本项目虚拟环境，只运行一个服务实例：

```powershell
.venv\Scripts\python.exe -B -m harness serve --port 8770
```

前端修改后构建：

```powershell
npm.cmd --prefix frontend run build
```

## 资料库

`config.json` 中的 `knowledge_scope` 限定九个有游戏规则的目录；`provider_routes` 独立登记已验证的游戏、版本、数据源、区域与 provider 项目，不能用默认连接覆盖。未知映射在自动执行前明确失败。

前置知识库文档保存在项目内的 `knowledge/prerequisite/`。新增文档时，在 `config.json` 的「前置知识库」条目登记文件名，再同步知识库索引。

四类资料：

- 游戏知识：SQL Library README、数据源对照、通用与各游戏规则。
- 泛知识：已整理的外部业务方法，见 `docs/methodology-curation.json`。外部表、字段、部署约定和阈值不能当作本项目定义。
- Cases：允许游戏目录内的 README，保留方法、口径与验证思路；历史数字不是新结果。
- SQL：SQL Library 和 Cases README 明确引用的 SQL，执行参考按数据源、版本和物理项目隔离。

同步仅写 Harness 本地索引，不修改外部仓库：

```powershell
.venv\Scripts\python.exe -B -m harness knowledge-sync
```

知识库支持分类、游戏、全文搜索、分页、文件夹/List 和正文预览。备份、原始结果和未审查的外部实现说明不进入受控知识。模型上下文保存原路径、源文件 SHA-256、实际使用段落的位置及校验值；完整 SQL 超出预算时跳过并披露，不截断为可执行片段。

## 执行与证据

- 中国和海外数数通过 AE CLI 提交查询、等待结果和下载 CSV。两个 host 统一读取 `../thinkingdata-cli/ae.config.json`，海外使用 `host`，中国使用 `chinaHost`。每次查询的产物和校验收据均保存在 Harness 的运行目录。
- AE CLI 需要 Node.js 20 或更高版本。安装方法与版本同步见 [AE CLI 使用指南](https://docs.thinkingai.cn/zh/manual/cli_user_guide)。两个环境分别授权，项目 ID 以本环境配置为准。
- SQL 通过 AST 只读验证，物理事件表、维表与名单表的项目标识不能跨路由。自动业务查询不能用历史常量冒充在线结果。
- 文件上限 32 MiB、100,000 行；只接受完整成功结果。查询记录不会自动获得业务认可，方法候选需要用户核对结果并填写实际口径。

AI 设置读取 Harness `.env` / 进程环境与非敏感配置；不输出或复制密钥、token 和外部凭据。AI 失败明确返回错误，不切换模型或使用临时收入模板。ODPS/Hologres 等其他连接器尚未完成本轮全量验收。

首次连接中国数数时使用以下命令。业务命令如果报告 `AE_CLI_VERSION_SYNCED`，表示该环境要求的 CLI 和 Skills 已同步，重新提交查询即可。

```powershell
ae-cli.cmd auth login --host https://ss-web.5xgames.cn
ae-cli.cmd auth status --host https://ss-web.5xgames.cn
```

如果两个仓库不在同一父目录，用 `THINKINGDATA_CLI_CONFIG` 指定共享配置文件。独立部署可用 `THINKINGDATA_CLI_HOST` 和 `THINKINGDATA_CLI_HOST_CN` 分别覆盖。

## 检查

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s tests -q
```

Playwright 只用于本工作台的前端验收，通过 `uv sync --extra ui-test` 安装。`tests/conversation_browser_acceptance.py` 使用本地样例测试交互。`tests/resume_browser_acceptance.py` 会提交一条真实韩国查询，`tests/resume_ui_existing_run.py` 可以复用已有运行。

## 项目 Skills

在 Web UI 的「AI 配置 → 项目 Skills」中查看、导入和启用 `SKILL.md`。导入写入 `.agents/skills/<目录名>/SKILL.md`，初始为关闭。该目录同样可供 [Codex](https://developers.openai.com/api/reference/cli) 和 [Cline](https://docs.cline.bot/getting-started/config) 使用。有脚本或参考文件的 Skill 可以整个目录放入项目中，保留原有相对路径。

Harness 依次查找 `.agents/skills`、`.cline/skills`、`.clinerules/skills`、`.claude/skills`，同名时使用第一份。启用的正文会随问题发送给已配置的 AI 模型，用于 SQL 规划，并在本次上下文中记录相对路径和 SHA-256。Skill 的脚本、链接和附件仍由相应的工具按需使用。直接编写并执行 SQL 的流程不加载问数 Skills。
