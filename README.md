# FiveCross Data Harness

单用户、只读数据查询工作台。自然语言查询先确定游戏、版本、数据源和项目，再使用受控资料生成 SQL；执行结果、上下文、SQL 与校验收据保留在本项目。

## 智能问数

可以新建、切换或重命名会话。在同一会话里，「确认」或「改成 2025 年」会衔接上一轮。工作台会说明从当前日期及游戏规则推断的口径。

一条问题可覆盖多个游戏、版本或数据源，例如「小新韩国、小新繁体、灌篮中国过去 7 天每天活跃」。各目标独立执行，结果校验粒度、日期覆盖、字段和币种后合并。「执行过程」可查看取数范围、引用资料、当前阶段及生成的 SQL。

跨项目查询部分失败后，在同一会话输入「继续」会补查未完成的目标。指定已有地区或版本可单独追问该目标；调整指标口径时，沿用上一轮的比较范围。补查结果和上一轮已取得的结果都保留在会话里。

合并校验发现字段、日期窗口、粒度或币种不符时，工作台会尝试修订不兼容的子查询一轮，并保留修订前的结果供核对。

分日人均点券横比默认对各目标使用同一未额外排除黑名单的样本；用户要求排除时才采用各版本已验证的排除口径。模型准备追问时，工作台先补查同版本资料，并可对已登记数数事件表里的资源数组做只读类型探查。字段类型与资源 ID 的业务含义分别核对。

## 订阅看板

每张报表可设为「中」或「大」。「大」占满一行。可用「前移」「后移」调整同组顺序，置顶卡片显示在普通卡片之前。布局保存在工作台，刷新页面后仍会保留。

智能问数和 SQL 工作台都可以停止查询。跨项目问数会保留已取得的结果并停止发起剩余目标。对已提交的云端查询，页面会提示远端任务可能仍在运行。

### 预测能力

在「智能问数」里指定预测指标、游戏版本、注册窗口和预测周期，例如「预估 Jump 繁体 12 月新增用户的 LTV90」。首个已注册模型是 cohort LTV，适用于能提供匹配口径的游戏版本，支持 1–365 天；当前每次预测一个版本。

[harness/forecast.py](harness/forecast.py) 维护模型注册表和输入契约。工作台先走正常路由和只读 SQL 取数，再把经过校验的 cohort 日表交给模型。模型保留已观察收入，用最近最多 30 个完整历史注册日补齐未成熟日龄，并在样本足够时用更早已成熟的 cohort 回测。页面可查看预计 LTV、实测覆盖、回测误差及输入 CSV。

## 目录结构

| 路径 | 用途 |
| --- | --- |
| [harness/](harness/) | Python 后端，包括问数、路由、SQL 连接、知识索引和订阅任务。 |
| [frontend/](frontend/) | 工作台前端。源码在 `src/`，静态资源在 `public/`，构建产物在 `dist/`，运行中的工作台使用后者。 |
| [knowledge/](knowledge/) | 项目内的前置知识和游戏规则补充。外部 SQL 库、案例、埋点文档等来源在 `config.json` 登记。 |
| [.agents/skills/](.agents/skills/) | 可在工作台中启用的项目 Skills。 |
| [docs/](docs/) | 项目维护文档。 |
| `workspace/` | 查询产物、手工 SQL 和知识沉淀。 |
| `.harness/` | 本地数据库、AI 配置、知识索引和运行目录。数据库包含订阅看板等工作台记录。 |
| `verification/` | 历史验收证据和归档。 |

### docs

| 文件 | 用途 |
| --- | --- |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | 后端模块、数据源路由、智能问数流程、知识层及前端架构。 |
| [api-contract.md](docs/api-contract.md) | 工作台 API 的入口、请求参数和返回结构，覆盖查询、问数、知识库与订阅看板。 |
| [SCRIPTS.md](docs/SCRIPTS.md) | 项目脚本和验收入口清单，说明各脚本的用途及读写范围。 |
| [verification.md](docs/verification.md) | 已完成的验收、实际云端探测及当时记录的限制。 |

### knowledge

| 路径 | 用途 |
| --- | --- |
| [knowledge/prerequisite/](knowledge/prerequisite/) | 收入、KPI、留存、买量等前置知识。目录中的 Markdown 自动纳入索引，外部方法摘要随文保存来源及复核记录。 |
| [knowledge/games/](knowledge/games/) | 本项目按游戏维护的补充规则。 |
| [knowledge/games/slam_dunk/](knowledge/games/slam_dunk/) | 灌篮高手的补充资料，当前的 `kr/` 记录韩服 ThinkingData 收入参考。其他游戏和版本沿用 `games/<游戏>/<版本>/`。 |

### .harness

| 路径 | 用途 |
| --- | --- |
| `.harness/config/` | 工作台本地设置，例如 AI 配置和项目 Skills 启用状态。 |
| `.harness/knowledge/` | 为问数和知识库浏览生成的检索副本，包含索引清单、条目清单和项目注册表。要改口径时编辑原稿并重新同步。 |
| `.harness/knowledge/database/` | 游戏规则、数据源口径和其他数据库参考的索引副本。 |
| `.harness/knowledge/methodology/` | 前置资料、指标库和分析方法的索引副本。 |
| `.harness/knowledge/cases/` | 历史分析案例的索引副本。 |
| `.harness/knowledge/sql/` | 可供检索的参考 SQL 副本。 |
| `.harness/runtime/` | 查询子进程的临时目录。其下的 `.ae-cli/` 和 `Microsoft/` 是 CLI 或系统组件产生的运行文件。 |
| `.harness/test-tmp/` | 自动测试创建的临时目录。 |
| `.harness/catalog.sqlite3` | 本地工作台数据库，保存查询记录、订阅看板等状态。 |

### workspace

| 路径 | 用途 |
| --- | --- |
| `workspace/adhoc/` | 临时分析任务和在线查询的产物。 |
| `workspace/adhoc/runs/` | 每次问数或 SQL 执行按运行 ID 留档，包括 SQL、结果和回执。 |
| `workspace/adhoc/<任务 ID>/` | 在 `runs/` 之外单独保存的临时分析任务，通常含任务说明和 `task.json`。 |
| `workspace/manual-sql/` | 手工编写的 SQL 按交付主题归档。 |
| `workspace/manual-sql/overseas-kpi-2026-12/` | 2026 年 12 月海外 KPI SQL 交付，包括按项目的 SQL、汇总 SQL 和说明。 |
| `workspace/promotions/` | 从查询提炼出的 SQL 和分析方法的知识沉淀目录。 |
| `workspace/promotions/<沉淀 ID>/` | 单条沉淀的目录。候选稿放在 `candidate/`，导出内容放在 `exports/`。已发布内容进入知识库。 |

清理调试文件时，可删除确认废弃的探针、测试临时目录、旧日志、Python 字节码和 TypeScript 增量缓存；查询记录、配置、知识沉淀及正在使用的前端构建保留。

## 启动

首次搭建时，使用已安装的 Python 3.14，将后端依赖安装到当前 Windows 用户：

```powershell
py -3.14 -m pip install --user -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

新环境可参考 [.env.example](.env.example) 创建本地 `.env`，填写 AI 和所需数据源的配置。

Windows 双击 `start.bat`，或运行下面的命令。服务启动后访问 [工作台](http://127.0.0.1:8770/)。

```powershell
py -3.14 -B -m harness serve --port 8770
```

## 资料库

「知识库 → 资料目录」支持按游戏、通用资料和数据源浏览，也可全文搜索和预览。「资料来源」显示登记路径。项目内的 Markdown、登记的外部资料和已发布的沉淀统一生成本地索引，再按问题检索。

### 外部资料来源

以下目录默认与工作台仓库位于同一父目录。实际路径、允许索引的目录和文件以 [config.json](config.json) 为准。

| 来源 | 索引和使用范围 |
| --- | --- |
| `ai-agent-adhoc` | 日常查询资料。登记在资料来源中，按检索层和可用范围提供参考。 |
| `fivecross-sql-lib` | 总 README 中的数据源对照、跨游戏规则和指标索引，各游戏规则中的指标口径，以及参考 SQL。 |
| `fivecross-analysis-cases` | 分析案例 README、明确链接的 SQL 及登记的通用案例。案例里的历史数据只能作为历史证据。 |
| `fivecross-aliyun-backup` | 阿里云历史备份。通过 CSV、Excel 等文件执行，先确定游戏、版本、上线阶段和覆盖日期，再读文件字段及口径。 |
| `thinkingdata-events-validation` | 埋点检验通用说明和登记游戏的项目文档、验收产物。按游戏、版本关联。 |
| `jumptc-weekly-report` | 读取 `config/report.yaml`，生成漫画群星大集结繁体的活动日程表，服务于匹配项目的活动查询。 |
| `fivecross-forecast-models` | 预测模型文档和输入约定。工作台登记的内容用于检索和核对模型口径。 |

### 提示词和引用证据

| 功能 | 维护入口 | 输入与作用 |
| --- | --- | --- |
| SQL 生成与智能问数 | [harness/ai.py](harness/ai.py) 中的 `SYSTEM`、`SYSTEM_AUTO` | 可执行 SQL 采用只读方言和结构化输出。接收本轮问题、相关对话、已选路由、日期解释、允许的参考资料和已发现的字段。 |
| 补充约束 | 同文件的 `BACKUP_POLICY`、`COMPARISON_SQL_POLICY`、`SKILL_POLICY` | 分别处理本地备份、跨项目的输出粒度与统一字段，以及用户选择的项目 Skills。共享项目还会带入产品 ID。 |
| 已保存 SQL 的 AI 调整 | 同文件的 `suggest_sql_edits` | 接收当前 SQL 草稿及修改要求，返回精确替换建议。应用到草稿后，可在页面确认并运行。 |
| 分析解读 | 同文件的 `ANALYSIS_SYSTEM` | 读取有限的结果预览和元数据，按已有数字解释，不扩大取数范围。 |
| 跨项目模型复核 | 同文件的 `review_comparison` | 手动复核使用结构和程序校验依据；程序先验证日期、粒度、币种等。 |

[harness/retrieval.py](harness/retrieval.py) 负责范围识别和候选检索，[harness/context_pack.py](harness/context_pack.py) 负责组装上下文和记录引用证据。常规 KPI 优先找匹配游戏、版本和数据源的指标口径及完整 SQL，证据不足再补查案例和方法。查询记录保留引用路径、SHA-256 和使用片段。超出预算的完整 SQL 会跳过。智能问数等待模型响应头超时时，沿用同一上下文和模型重试一次。

### 运行控制在哪里配置

| 行为 | 维护入口 |
| --- | --- |
| 模型接口超时 | `.env` 的 `AI_READ_TIMEOUT_SECONDS`。原固定 90 秒已改为默认 240 秒，可设 30–600 秒。连接超时为 10 秒，由 [harness/ai.py](harness/ai.py) 的 `_model_response` 执行。 |
| 生成 SQL 时超时重试 | [harness/ai.py](harness/ai.py) 的 `_auto_worker`。首次等待响应头超时，用同一模型和上下文重试一次，回执会记录两次尝试的状态。 |
| 生成 SQL 时输出截断 | 同文件的 `generate` 和 `chat`。生成 SQL 先请求 4,096 token，模型报告输出截断时按 16,384 token 重试，仍不完整则保留明确报错。 |
| 数数报错后修订 SQL | 同文件的 `_repairable` 和 `_auto_worker`。识别数数返回的 SQL 错误后，模型可修订一次，校验通过后沿用原路由执行。 |
| 跨项目拆分和合并 | [harness/retrieval.py](harness/retrieval.py) 识别目标，[harness/ai.py](harness/ai.py) 的 `_compare` 调度各目标，[harness/comparison_review.py](harness/comparison_review.py) 核对结果。传给模型的窗口、粒度和字段约束来自 `COMPARISON_SQL_POLICY` 和每个子任务的比较要求。 |

### 更新与核对

1. 游戏口径、案例或 SQL 更新到它所属的维护仓库；项目内的新规则写进对应游戏和版本目录。
2. 在 [config.json](config.json) 登记新增来源。用 `knowledge_scope` 控制索引范围、用 `provider_routes` 登记取数路由。共享项目还需登记对应产品 ID。
3. 服务每 15 秒检查已登记资料的变化，也可以点击「更新索引」。索引失败时保留上一份成功版本。
4. 在知识库查看新增资料，在查询记录核对实际引用。在线取数权限需通过对应数据源另行验证。

同步仅写 Harness 本地索引，不修改外部仓库：

```powershell
py -3.14 -B -m harness knowledge-sync
```

## 执行与证据

- 中国和海外数数通过 AE CLI 提交查询、等待结果和下载 CSV。海外地址由本项目 `.env` 的 `THINKINGDATA_CLI_HOST` 配置，中国地址由 `THINKINGDATA_CLI_HOST_CN` 配置。
- AE CLI 需要 Node.js 20 或更高版本。安装方法与版本同步见 [AE CLI 使用指南](https://docs.thinkingai.cn/zh/manual/cli_user_guide)。两个环境分别授权，项目 ID 以本环境配置为准。
- SQL 通过 AST 只读验证，物理事件表、维表与名单表的项目标识不能跨路由。自动业务查询不能用历史常量冒充在线结果。
- 文件上限 32 MiB、100,000 行；只接受完整成功结果。查询记录不会自动获得业务认可，方法候选需要用户核对结果并填写实际口径。

AI 设置读取 Harness `.env` / 进程环境与非敏感配置；不输出或复制密钥、token 和外部凭据。AI 失败明确返回错误，不切换模型或使用临时收入模板。ODPS/Hologres 等其他连接器尚未完成本轮全量验收。

首次连接中国数数时使用以下命令。业务命令如果报告 `AE_CLI_VERSION_SYNCED`，表示该环境要求的 CLI 和 Skills 已同步，重新提交查询即可。

```powershell
ae-cli.cmd auth login --host https://ss-web.5xgames.cn
ae-cli.cmd auth status --host https://ss-web.5xgames.cn
```

登录凭证由 AE CLI 的用户级安全存储管理。显式配置过 `THINKINGDATA_CLI_CONFIG` 的部署仍可用它填补未设置的地址。

## 项目 Skills

在 Web UI 的「AI 配置 → 项目 Skills」中查看、导入和启用 `SKILL.md`。导入写入 `.agents/skills/<目录名>/SKILL.md`，初始为关闭。该目录同样可供 [Codex](https://developers.openai.com/api/reference/cli) 和 [Cline](https://docs.cline.bot/getting-started/config) 使用。有脚本或参考文件的 Skill 可以整个目录放入项目中，保留原有相对路径。

Harness 依次查找 `.agents/skills`、`.cline/skills`、`.clinerules/skills`、`.claude/skills`，同名时使用第一份。启用的正文会随问题发送给已配置的 AI 模型，用于 SQL 规划，并在本次上下文中记录相对路径和 SHA-256。Skill 的脚本、链接和附件仍由相应的工具按需使用。直接编写并执行 SQL 的流程不加载问数 Skills。
