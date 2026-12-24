---
name: fivecross-data-routing
description: 为五叉（Fivecross）的游戏数据查询、SQL 编写和报表分析选择数据源及业务规则。涉及数数中国/海外、阿里云中国/海外、本地备份，或 fivecross-sql-lib 中的游戏、项目、产品映射时使用；结合本机 AE CLI 和现有 data-client 执行用户要求的工作。
---

# Fivecross 数据源与 SQL 规则

## 先读本地事实来源

在选择数据源、编写或修改 SQL 前，先看[快照索引与版本](references/rules-index.md)。已随 Skill 收录全部游戏规则及两个入口文档，时间、Git 版本和 SHA-256 见[同步清单](references/rules-manifest.json)。

1. [SQL 库 README](references/sql-lib/README.md)：仓库约定、日期参数和跨游戏规则。
2. [数据源对照表](references/sql-lib/DATA_SOURCES.md)：数据源、游戏中文名、区域、版本、数数事件表与产品 ID。
3. [跨游戏通用规则及游戏目录](references/sql-lib/games/GAME_LOGIC_RULES.md)：定位游戏后，读取其目录下的规则。只加载有关游戏，不一次读取全部规则。未复制 SQL 或附件，按相同相对路径到源仓库读取。

源仓库 `C:/Users/5xgames/Desktop/github/fivecross-sql-lib` 是维护入口。源仓库可访问时，可运行 `python scripts/sync_game_rules.py --check`（从本 Skill 目录执行）检查快照。发现变化时以源文件当前内容为准，并说明副本待同步；用户要求更新时运行同一脚本去掉 `--check`。源仓库不可访问时可使用快照，但应说明其同步日期。源文件删除时不要继续采用清单标记的过期副本。不要直接修改快照或把 Git 提交时间当作业务数据覆盖日期。

用户当前明确指令和修正优先。缺少来源文件或发现冲突时说明影响，不猜映射。数据源、游戏、区域、版本无法从当前请求和资料唯一确定时，先做可独立完成的检查，再询问缺失项。

## 路由与执行

- **数数海外**：本机 AE CLI 环境入口是 `C:/Users/5xgames/Desktop/github/thinkingdata-cli/ae.config.json` 的 `host`。用 `ae-cli.cmd --host <已读取的地址> ...`，也可调用同目录的 `ae.ps1`。
- 查询 AE 项目、资产、元数据或业务数据时，使用已安装的 `ae-analysis` Skill，并遵循其 context preparation、语义和知识检索流程。未知能力使用 `ae-capability` 的发现/inspect 流程，不猜能力 ID、参数或 SQL 执行接口。仅修改本地文档或编写本地 SQL 时无需为了触发流程而发起业务查询。
- **数数中国**：从同一份 `ae.config.json` 读取 `chinaHost`，也可调用 `ae.ps1 -Region china`。中国和海外分别授权；按目标环境核对项目 ID。
- **阿里云中国/海外**：按 `C:/Users/5xgames/Desktop/github/fivecross-data-client/README.md` 和实际任务配置选择连接、引擎及项目。阿里云继续走现有 data-client。
- **本地历史备份**：先看[备份口径与数据字典入口](references/local-backups.md)，按游戏与版本找到所选文件同目录的 `备份数据说明与样例.md`。用文件的公测日、时间覆盖、字段与实际维度判断查询范围。Harness 将 CSV、Excel 工作表、TSV、Parquet 和 SQLite 所选数据统一映射到 `input`。
- 旧数数 SQL 模板不等于已验证可用的 CLI SQL 能力。若 AE CLI 当前能力不能表达或执行该查询，查阅 data-client 已有 TA 执行方式，说明后沿用适用的现有入口；不能伪称已完成 CLI 查询或默认迁移已有定时任务。

## 数数海外跨项目月报

- 先识别「海外所有线上项目」范围，再处理游戏名。提到某游戏或版本的口径修正属于该行的配置，不应把整份月报缩成该项目。
- 海外月报参考分析案例仓库的 `platforms/kpi_overview_v2/all_games_monthly_kpi.sql` 与 SQL 库的 `DATA_SOURCES.md`，用当前 AE 项目清单复核范围。逐项目提交相应事件表，项目 19 再按产品隔离。小新加入韩服 24，繁体 18 排除新加坡迁入批次，旧项目 13 不纳入。
- 黑子 JP／TW／KR 按 `uuid` 去重。每日新增取对应新增事件或已确认的历史首次登录口径；窗口内首次活跃不能替代新增。按游戏版本与日期归并后，日均 AU／NU 分别用已观测人日之和除以已观测项目日之和。收入用 USD，缺汇率、缺源及取数失败在结果里标明。

原生登录凭证由 CLI 管理。可检查 `auth status`，不读取、展示或复制凭证文件。当前版本和兼容性应实时检查，不能把安装时的结果当作永久事实。

## 必须保留的本地约束

- 数数项目编号与八位产品/App ID 不同；匹配时同时确认数据源、游戏、区域及版本。
- `ta.v_event_19` 是共享表，按游戏规则落实产品和区域过滤后再统计。
- `${PartDate:date}` 等宏是完整日期条件，直接用于日志源 WHERE，保留参数名并限制必要事件。不把宏当日期值，不额外扫描日志重建起止日期，不擅自生成日历或扩展历史。注册队列观察窗口等例外按 README 和游戏规则处理。
- 小新 App 18 的繁体与迁入新加坡数据分流、账号/角色标识和黑名单按最新游戏规则处理，不沿用 App 13 的旧合并逻辑。
- 沿用仓库 SQL 命名规则。输出说明实际数据源、项目/产品、时间范围、口径、结果完整性；区分已执行验证与仅编写 SQL。

本 Skill 只负责路由和本地约定，不授权创建、修改、删除线上资产或自动化任务。按用户实际请求决定是否写入。
