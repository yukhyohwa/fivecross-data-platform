# 内置客户端路由修复验收

## 范围与根因

基线：`b735c56`。未 commit/push，未重启父服务。

- `backend.deps.get_engine()` 仍创建被禁用的旧 MySQL/StarRocks engine，早于实际项目查询报错。现返回非空 FiveCross 路由对象；实际执行必须显式传递注册 `project_key`。
- 普通聊天、Agent、MCP、SQL 试运行、报告与 eval 统一走内置客户端。注册表元数据无需连接；TA 字段读取注册项目对应的真实 `information_schema.columns`，不查询旧公司的元数据表。
- 原先 `jump 台湾` 的共享产品关键词按注册顺序选中了 CN；现以产品匹配为前提、地区关键词消歧，绑定 `jump_assemble_tw` → TA global / `ta.v_event_23`。
- 客户端路径固定到 `vendor/fivecross_data_client`，子进程使用平台 `sys.executable`；不使用外部 checkout 或 client venv。`.env` 仅移除 `FIVECROSS_DATA_CLIENT_ROOT` 设置，未改其它配置。
- 真实探针揭示 TA 返回的是 CSV 文件描述列表而非直接数据。bridge 现读取新导出，拒绝缺失/过期/百万行封顶结果，避免把文件路径当成查询数据。
- 旧 `Legacy MySQL/StarRocks route is disabled...` 防护仍保留于 `backend/config.py`。本地备份继续隔离，显式项目即使收到非路由 engine 也不能绕过文件源边界。

## 实际验证

使用本项目 `.venv/Scripts/python.exe`：

1. 新回归修复前：5 failed，覆盖 get_engine、台湾识别、Agent/MCP/SQL 与外部路径覆盖。
2. 修复后相关回归：**43 passed + 13 subtests passed**（一个 Starlette/httpx 弃用警告）。命令：
   ```text
   .venv/Scripts/python.exe -m pytest tests/test_internal_client_routing.py tests/test_routing_cleanup.py tests/test_local_backup_regression.py tests/test_local_backup_tools.py tests/test_runtime_contamination_regression.py tests/test_integration_cleanup.py tests/test_sql_precheck.py -q
   ```
3. `compileall` 覆盖 analysis/backend/integrations/eval；backend.main、chat、agent、sql_admin、report、bridge import 成功。`git diff --check` 成功。
4. 真正内置 client + 项目 Python + TA global：`SELECT 1 AS routing_probe` 返回并读回 `[{"routing_probe":1}]`。
5. 真正 event23 schema：**920 列**；确认 `payload` 是 row，含 `curamt double`、`cur varchar`、`validationtype varchar`，`$part_date/$part_event` 是 varchar，`#event_time` 是 timestamp(3)。
6. 在新进程内用 FastAPI TestClient（非替换路由的 mock）请求 `/api/chat`，header `X-Game: __any__`，原文 `jump 台湾 最近3月收入`：HTTP 200 SSE，正确发出 `bound_games: jump_assemble_tw`，没有旧 engine 错误。上游对话理解失败显示 **HTTP 503 model_not_found：deepseek-v4-pro 无可用 channel**，随后进入正常 SQL 候选改写确认。这不是 MySQL 路由失败，也不是这次已观察到的 429。

初次真实客户端测试遇到继承的 Hermes Playwright 私有浏览器目录缺少 chromium-1254。已安装项目 Playwright 对应 Chromium 至系统标准 ms-playwright 缓存；bridge 不再继承宿主代理的 `PLAYWRIGHT_BROWSERS_PATH`。完整 `playwright install chromium` 下载 headless-shell 时曾超时，但已完成的 Chromium 正常运行并通过上述两个真实探针；不声称整套可选浏览器下载全部完成。

## 尚未完成 / 不应误报

- **未生成收入结果**。原始问题的“最近3月”窗口仍未确认；不能擅自把它替换为固定 90 天或过去三个完整自然月。以验证日 2026-11-10（UTC+08:00）为例，过去三个完整自然月是 `[2026-08-01, 2026-11-01)`；滚动三个月至昨日则是 `[2026-08-10, 2026-11-10)`。这里只解释差异，不代表用户已选定。
- 权威口径已读：`fivecross-sql-lib/games/jump_assemble/trino/obt/ja_obt_user_kpi_hourly_cumulative.sql` 第 12–16、72–87 行。event23 PURCHASE；`payload.curamt / COALESCE(ta_dim.ta_exchange.exchange, 1.0)` 转 USD；汇率按 `$part_date=ex_date`、`payload.cur=currency`；排除 SANDBOX_RECEIPT 和 internal_users/is_water 标签。日期粒度沿用源 `$part_date`；schema 不证明源时区。未对实际收入窗口执行查询，亦未认证缺失汇率的业务合理性。
- 真实聊天当前返回的候选是历史 Hologres DAU SQL 的改写确认，不能把这个确认视为已得到正确收入 SQL。需要后续模型可用、明确窗口并核对 event23 收入口径后才可执行收入分析。
- 扩展尝试旧 `test_cross_game.py/test_game_selector_none.py` 出现大量旧参考公司 fixture 失败并超时。单独 `-x` 的首个失败为期望 `ro_hmt`，当前 FiveCross 注册表返回默认 `jump_assemble_cn`。没有改动这些旧测试来伪装全套通过；本报告仅声明上述相关测试集合通过。
- 父服务保持原状态。父代理需按原进程参数重新启动并复测当前已加载代码；本次确认新进程可 import/请求，不代表旧进程已热更新。

## 原件备份

`../backup/fivecross-data-platform-legacy-knowledge/internal-client-routing/`

含修改前 13 个已有文件、SHA-256 manifest，以及仅包含移除的客户端路径设置的 `removed-client-root-setting.txt`。13 个原件哈希已独立校验；未复制整份凭据环境文件。外部真实 Aliyun 备份未移动或复制。新增 Git 忽略规则保护内置客户端查询导出与浏览器会话。
