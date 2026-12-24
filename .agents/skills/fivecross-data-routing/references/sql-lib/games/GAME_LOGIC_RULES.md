# 游戏数据通用规则

本文档保存跨游戏通用的数据分析规则。只适用于某个游戏、区域或版本的口径，应以对应游戏目录下的 `GAME_LOGIC_RULES.md` 为准。

统一的数据源名称、中文游戏名、区域、事件表和产品 ID 见[游戏与数据源对照表](../DATA_SOURCES.md)。定位数据源时优先核对该表，不能仅凭游戏英文别名或 SQL 文件名判断。

## 1. 游戏规则索引

| 游戏 | 规则文件 |
|---|---|
| Jump Assemble | [`jump_assemble/GAME_LOGIC_RULES.md`](jump_assemble/GAME_LOGIC_RULES.md) |
| 蜡笔小新 | [`crayon_shinchan/GAME_LOGIC_RULES.md`](crayon_shinchan/GAME_LOGIC_RULES.md) |
| 灌篮高手 | [`slam_dunk/GAME_LOGIC_RULES.md`](slam_dunk/GAME_LOGIC_RULES.md) |
| 黑子的篮球 | [`kurokos_basketball/GAME_LOGIC_RULES.md`](kurokos_basketball/GAME_LOGIC_RULES.md) |
| 街头篮球 | [`street_rivals/GAME_LOGIC_RULES.md`](street_rivals/GAME_LOGIC_RULES.md) |
| 新三国志 | [`new_three_kingdoms/GAME_LOGIC_RULES.md`](new_three_kingdoms/GAME_LOGIC_RULES.md) |
| 圣斗士星矢 2 | [`saint_seiya2/GAME_LOGIC_RULES.md`](saint_seiya2/GAME_LOGIC_RULES.md) |
| 圣斗士星矢 3 | [`saint_seiya3/GAME_LOGIC_RULES.md`](saint_seiya3/GAME_LOGIC_RULES.md) |
| 队长小翼 | [`captain_tsubasa/GAME_LOGIC_RULES.md`](captain_tsubasa/GAME_LOGIC_RULES.md) |

## 2. 先确认数据引擎

同一个游戏可能同时存在 MaxCompute/Hologres 与 ThinkingData/Trino 数据。查询前必须先确认平台、项目、区域、版本和时间范围，不能把两套平台的表结构、主键或事件定义直接混用。

### MaxCompute / Hologres

- 活跃与用户维度通常来自 `dm_platform.daily_lcx_user_info`，常用账号标识为 `lcm_id`，业务日期为 `day`。
- 注册日通常取 `daily_user_snapshot` 的最早 `day`，或使用 `daily_lcx_user_info.reg_day`。
- 汇总收入常使用 `daily_lcx_user_info.purchase`；交易明细根据游戏使用 `transaction_wallet` 或 `daily_lcx_user_purchase`。
- 账号、设备和角色映射常通过 `dm_platform.lcx_user_info` 的 `lcm_id`、`did`、`lid` 完成。
- 金额换算通常关联 `dm_platform.itunes_exchange_rate_fmp`，使用前需确认原金额是否已经换算。

### ThinkingData / Trino

- 原始事件通常位于 `ta.v_event_N`，用户标签通常位于 `user_result_cluster_N`；事件表与标签表后缀必须属于同一项目。
- 活跃、注册和充值事件名因游戏而异，必须查阅对应游戏规则，不能假定所有游戏都使用 `login`、`new_role`、`charge`。
- 金额通常按事件日期和币种关联 `ta_dim.ta_exchange`，连接字段为 `$part_date = ex_date` 和支付币种字段 `= currency`。
- 测试数据需按游戏规则显式排除 `sandbox`、`is_water`、`internal_users` 或沙盒订单。
- Trino 是强类型引擎；JOIN、UNION 和 JSON/数组展开前应统一字段类型。

## 3. 常见 SQL 方言差异

| 功能 | MaxCompute / ODPS | Trino / Presto |
|---|---|---|
| 日期格式化 | `TO_CHAR(date_col, 'yyyy-mm-dd')` | `format_datetime(date_col, 'yyyy-MM-dd')` |
| 当前日期时间 | `GETDATE()` / `SYSDATE()` | `current_timestamp` / `current_date` |
| 日期加减 | `DATEADD(date_col, delta, 'dd')` | `date_add('day', delta, date_col)` |
| 字符串截取 | `SUBSTR(str, start, len)` | `substr(str, start, len)` |
| JSON 标量提取 | `GET_JSON_OBJECT(json_col, '$.key')` | `json_extract_scalar(json_col, '$.key')` |
| 字符串类型 | `CAST(col AS STRING)` | `CAST(col AS VARCHAR)` |
| 除零保护 | 依引擎行为核验 | 使用 `TRY(a / b)` 或 `a / NULLIF(b, 0)` |

## 4. 通用分析检查清单

- [ ] 已确认数据平台是 Trino、MaxCompute 还是 Hologres。
- [ ] 已确认游戏、区域、版本、物理事件表和标签表后缀。
- [ ] 已确认统计粒度及主键：账号、用户、设备、角色或区服。
- [ ] 已确认活跃、注册、新增、充值事件及收入字段的游戏专属定义。
- [ ] 已明确排除沙盒、内部用户、水军和其他测试数据的规则。
- [ ] 已确认金额单位、汇率表、关联日期和缺失汇率处理。
- [ ] 跨平台数据已先分别聚合，再按验证过的身份键合并。
- [ ] 比率计算已使用 `NULLIF` 等方式防止除零。
- [ ] 输出已注明数据来源、覆盖日期、指标口径和已知限制。
