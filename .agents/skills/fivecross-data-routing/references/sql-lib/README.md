# Fivecross SQL Library

This repository hosts standardized SQL scripts used for data analysis and reporting across Fivecross games and platforms.

## 游戏与数据源索引

统一中文游戏名、区域、数数事件表及阿里云 / 本地备份产品 ID，见 [游戏与数据源对照表](DATA_SOURCES.md)。查询前先按数据源、游戏、区域和版本定位，再查阅对应游戏的业务规则；共享 `ta.v_event_19` 必须按产品分流。

## 数数 SQL 日期参数规则（必须遵守）

数数的 `${PartDate:date}`、`${PartDate:date1}`、`${PartDate:date2}` 是完整的日期筛选条件，不是日期值。例如，用户选择 2026-10-15 至 2026-10-21 时，条件展开为：

```sql
"$part_date" BETWEEN '2026-10-15' AND '2026-10-21'
```

- 直接写在日志源的 `WHERE` 中，如 `WHERE v.${PartDate:date1}`。保留当前 SQL 或用户指定的参数名称，不擅自改名。
- 同时在日志源限定 `v."$part_event"`，只读取统计必需的事件；活跃统计通常只需 `login`、`new_role`。
- 不得为了取得参数的起止日期，额外扫描日志计算 `MIN/MAX("$part_date")`，或创建 `PeriodRange`、`ReportRange` 等边界查询。
- 不得生成 `SEQUENCE` 日历再套用参数推算日期边界；不得用 `CURRENT_DATE`、硬编码日期区间替代用户选择的区间。业务确有 OBT 起点限制时，可以额外保留起点条件。
- 不得把完整条件当作单个日期，传给 `CAST`、`DATE_ADD` 等函数；不得从宏文本解析起止日期。
- 两个独立筛选分别直接作用于对应 CTE。例如开服记录使用 `v.${PartDate:date1}`，活跃记录使用 `v.${PartDate:date2}`，最后按区服关联。不要为这两个条件增加日历或日期边界查询。
- 默认不额外生成日期网格、补零或扩展查询历史；确有补齐或历史累计需求时按明确的业务口径实现，不得顺便加入。
- 新用户群后续观察是明确例外：日期参数直接筛选 `new_role` 用户群；“创角后 +7 天”等观察窗口按各账号的创角日计算，不能再用选群参数截断在线日志。可以从已筛选的队列推导最早创角日、最晚创角日加观察天数，限定观察日志分区；这不等于扫描全部日志重建参数边界。不得把新用户队列擅自改为首日活跃账号队列。
- “时段起始日”“第N天”“历史累计”等字段若确实需要参数边界，必须说明现有参数能提供什么；不能暗中增加扫描或日历，也不能将“最早有数据日期”冒充“参数起始日”。保留输出字段名称，口径发生变化时明确说明。

```sql
-- 日期和事件过滤必须直接落在事件表查询上。
FROM ta.v_event_18 v
WHERE v.${PartDate:date1}
  AND v."$part_event" IN ('login', 'new_role')
```

### 小新繁中 OBT 身份与注册时间

- 繁体 iOS 曾误写至 App 13 的新手引导数据已迁回 App 18。繁体 OBT 新手引导统一读取 `ta.v_event_18` 和 `ta_dim.dim_18_0_52779`，不再 UNION App 13。新加坡 OBT 数据也已迁入 App 18，查询须限定 `data_transfer = 'shin-sg-obt'`；繁体分析须排除该批次并保留 NULL 来源值，详见[小新数据逻辑规则](games/crayon_shinchan/GAME_LOGIC_RULES.md)。
- 新手引导完整漏斗的创角选择、身份映射、引导日志直接使用原日期参数，不生成日历、不自动扩展前一天。为保持首次 OBT 新增分母，可对选中账号核验首次创角；这不是重建参数日期边界。
- 服务端日志已有 `fc_id`：账号统计直接使用 `fc_id`；角色统计使用 `#account_id`，需要展示账号标识时输出 `fc_id`，不要换成 `#user_id`。
- 不得为了普通活跃、余额、抽卡或购买统计，扫描完整 OBT 注册历史、建立 `AccountRegistrationRanked`，或要求事件发生在首次 `new_role` 之后。仅在明确需要注册队列、留存等口径时读取注册记录。
- OBT 黑名单通过 `user_result_cluster_18."#varchar_id"` 匹配 `fc_id`；Windows 和水量标签为 `is_windows_new`、`is_water_new`。是否排除 `internal_users_new` 按具体报表要求，不擅自改变。

## Directory Structure

Scripts are organized as `games/{game_name}/{platform}/{script_name}.sql`.

### Platforms

- **`maxcomputer`**: MaxCompute (ODPS) batch processing.
- **`trino`**: distributed SQL queries.
- **`hologres`**: real-time interactive analytics.

## SQL Naming Convention

All SQL filenames use lowercase letters and underscores (`_`):

```text
{game}_{region}_{category}_{business_tag_or_audience}_{metric_type}.sql
```

### Game abbreviations

| Code | Game |
| :--- | :--- |
| `ja` | Jump Assemble |
| `kb` | Kuroko's Basketball |
| `ntk` | New Three Kingdoms |
| `sc` | Shin Chan |
| `ss2` | Saint Seiya 2 |
| `ss3` | Saint Seiya 3 |
| `ct` | Captain Tsubasa |
| `sd` | Slam Dunk |
| `gc` | Guilty Crown |

### Region tags

- `gl`: Global / multi-region
- `tc`: Traditional Chinese (TW/HK/MO)
- `jp`: Japan
- `sea`: Southeast Asia
- `cn`: Mainland China

### Categories

| Code | Scope | Typical topics |
| :--- | :--- | :--- |
| `rev` | Revenue | Recharge, LTV, product sales, currency value, IAP analysis |
| `user` | Users | Active users, retention, level distribution, lifecycle, new/returning users |
| `play` | Gameplay | Mode participation, progression, skins, awakening, talents, drops, items |
| `search` | Search / audit | ID and role lookups, order matching, blacklist details, individual audits |
| `lib` | Query library | Consolidated reusable query blocks |
| `kpi` | KPI | Core performance indicators and summaries |

Keep business labels specific and recognizable. Avoid vague labels such as `growth_system` or `lifecycle`. Do not encode a long list of output metrics (for example, `d1_d3_d7_d14_d30`) in a filename; calculate those details inside the SQL instead.

### Examples

Avoid overly long or parameter-heavy names:

```text
kb_tc_user_new_return_user_retention_d1_d3_d7_d14_d30.sql
kb_tc_player_output_skin_awaken_talent_stats.sql
```

Prefer concise, searchable names:

```text
kb_tc_user_retention_new_return.sql
kb_tc_play_char_skin_awaken_stats.sql
ss2_gl_rev_daily_recharge_tiers.sql
```

## Data Client Integration

Use the sibling `fivecross-data-client` repository to execute SQL and export data. Keep the repositories alongside each other:

```text
/github
  ├── fivecross-data-client/  # Data extraction engine
  └── fivecross-sql-lib/      # SQL scripts and analysis logic
```

From a Python script nested three levels below this repository root, locate the client dynamically:

```python
import os

CLIENT_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "fivecross-data-client")
)
```

### Fetch with a task file

Create a task JSON file under `fivecross-data-client/tasks/configs/`, for example `my_task.json`:

```json
{
  "name": "my_export_task",
  "engine": "odps",
  "region": "global",
  "sql": "SELECT * FROM dm_platform.daily_lcx_user_purchase LIMIT 100",
  "formats": ["csv", "xlsx"]
}
```

Run it from the data-client directory:

```powershell
python main.py fetch --task my_task.json
```

For an ad-hoc query:

```powershell
python main.py fetch --sql "SELECT count(*) FROM dm_platform.daily_lcx_user_purchase WHERE day = 20250701" --engine odps --region global --name debug_query
```

For automated analysis scripts under `common/`, construct a task configuration, save it under `tasks/configs/`, run the client with `subprocess.run`, and read the latest result from `fivecross-data-client/data/output/`. Output files normally follow `{task_name}_{timestamp}.{format}`. See `common/order_matching_ss2/match_free_orders.py` for a template.

On Windows, set `PYTHONUTF8=1` to avoid encoding errors. Ensure the data client's `.env` contains the required credentials, including `ALIYUN_AK_OVERSEAS`. ODPS supports script mode (`odps.sql.submit.mode=script`), including complex `WITH` statements. When `free_amount` is absent from `daily_lcx_user_purchase`, retrieve it by left joining `transaction_wallet`.

## Python Virtual Environments

For projects with dependencies such as Playwright or TA Client, use a project-local virtual environment rather than the system Python. This avoids conflicts among Conda, Windows Store, and official Python installations.

Create a `setup_venv.bat` in the project root:

```batch
@echo off
cd /d "%~dp0"
echo [SETUP] Creating Virtual Environment...
python -m venv venv
echo [SETUP] Installing Dependencies...
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt
:: Required for Playwright projects
.\venv\Scripts\python.exe -m playwright install chromium
echo [SUCCESS] Environment ready!
pause
```

Task runners should invoke the environment explicitly:

```batch
".\venv\Scripts\python.exe" main.py
```

Do not rely on the global `python` command: it can resolve differently according to `PATH` order or an active Conda environment. Use the virtual-environment executable in scripts and schedulers, quote paths that may contain spaces, and inspect `(Get-Command python).Source` (or `where python`) when diagnosing an environment issue. Install Playwright browsers with the same Python executable used to run the project.

## Game Coverage

- **Slam Dunk** (`games/slam_dunk`)
- **Jump Assemble** (`games/jump_assemble`)
- **Kuroko's Basketball** (`games/kurokos_basketball`)
- **Saint Seiya 2** (`games/saint_seiya2`)
- **Saint Seiya 3** (`games/saint_seiya3`)
- **New Three Kingdoms** (`games/new_three_kingdoms`)
- **Shin Chan** (`games/crayon_shinchan`)
- **Captain Tsubasa** (`games/captain_tsubasa`)
- **Guilty Crown** (`games/guilty_crown`)

---

*Last updated: 2026-08-21*
