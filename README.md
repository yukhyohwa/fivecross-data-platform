# FiveCross Data Harness

单用户、只读数据查询工作台。自然语言查询先确定游戏、版本、数据源和项目，再使用受控资料生成 SQL；执行结果、上下文、SQL 与校验收据保留在本项目。

## 自然语言对话

直接提问即可，不需要填写固定模板。查询会保存原问题、澄清问题和后续补充，“确认”“按这个来”“改成2025年”等回答会衔接上一轮。能从当前日期和游戏规则确定的月份、币种直接采用并说明；确有歧义时只问缺少的信息。切换工作区或刷新会恢复当前对话，显式新建/清空则开始新对话。

12月7日已完成此会话链路回归；真实AI接口检查仍遇到HTTP500，见最新交接记录。

## 当前进度

2026-12-05 已通过：韩国小新 project 24 的自然语言收入查询、UTC+9 参数、异步导出、CSV 校验和浏览器结果展示；中国 TA 项目 4 的常量 probe 与 `ta.v_event_4` 单日 login 聚合、服务端 SQL_ID 关联及全量 CSV 下载。

这不表示九个游戏、所有版本与连接器都已验收。AI 服务曾返回 HTTP 500；中国已通过一条明确排除和币种口径的收入自然语言样例，其他业务指标和项目映射仍需逐项验证。当前证据与剩余事项见 [HANDOFF_STATUS_ZH.md](HANDOFF_STATUS_ZH.md)。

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

四类资料：

- 游戏知识：SQL Library README、数据源对照、通用与各游戏规则。
- 泛知识：已整理的外部业务方法，见 `docs/methodology-curation.json`。外部表、字段、部署约定和阈值不能当作本项目定义。
- Cases：允许游戏目录内的 README，保留方法、口径与验证思路；历史数字不是新结果。
- SQL：SQL Library 和 Cases README 明确引用的 SQL，执行参考按数据源、版本和物理项目隔离。

同步仅写 Harness 本地索引，不修改外部仓库：

```powershell
.venv\Scripts\python.exe -B -m harness knowledge-sync
```

统一资料库支持分类、游戏、全文搜索、分页、文件夹/List 和正文预览。备份、原始结果和未审查的外部实现说明不进入受控知识。模型上下文保存原路径、源文件 SHA-256、实际使用段落的位置及校验值；完整 SQL 超出预算时跳过并披露，不截断为可执行片段。

## 执行与证据

- 海外数数使用安装的 AE CLI 与原生认证，保留 Windows 用户环境；CLI host 读取现有 thinkingdata-cli 配置，所有查询结果留在 Harness。
- 中国数数使用 Harness 自有浏览器会话，核验实际加载项目与事件表。必须匹配服务端查询历史中的项目、提交 SQL 和新的 SQL_ID；完整下载后再核对 CSV 与历史行数。
- Chromium 边界使用普通 Windows 绝对路径；内部文件访问仍保留路径检查。扩展路径 `\\?\` 作为 Chromium 下载目录会造成下载取消，已有对照实验证据。
- SQL 通过 AST 只读验证，物理事件表、维表与名单表的项目标识不能跨路由。自动业务查询不能用历史常量冒充在线结果。
- 文件上限 32 MiB、100,000 行；只接受完整成功结果。查询记录不会自动获得业务认可，方法候选需要用户核对结果并填写实际口径。

AI 设置读取 Harness `.env` / 进程环境与非敏感配置；不输出或复制密钥、token 和外部凭据。AI 失败明确返回错误，不切换模型或使用临时收入模板。ODPS/Hologres 等其他连接器尚未完成本轮全量验收。

## 检查

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s tests -q
```

离线测试不等于真实连接验收。`tests/resume_browser_acceptance.py` 会提交一条真实韩国查询；`tests/resume_ui_existing_run.py` 复用本次已完成运行检查 UI，不重复提交。实际记录在 `verification/resume-20261205/` 和 `workspace/adhoc/runs/`，这些产物不用于外部自动晋升。
