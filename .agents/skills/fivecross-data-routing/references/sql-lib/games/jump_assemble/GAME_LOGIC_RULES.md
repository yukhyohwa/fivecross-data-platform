---
name: Jump Assemble Data Logic Rules
description: Jump Assemble 各版本（早期 MOBA、3v3 CBT、3v3 OBT）的数据源、身份、指标和事件口径。
---

# Jump Assemble 数据逻辑规则

> 本文档是 Jump Assemble 数据分析的详细权威说明。开始分析前，必须先确认产品版本和数据平台；不同版本的数据源、主键和口径不得直接混用。
>
> 若本文与旧 SQL 注释冲突：**当前 3v3/OBT 的 Trino 实现优先**。若是复盘某一历史报告，则以该报告所使用的数据源和时间范围为准，并在结论中声明。

## 1. 版本、平台与可用性

| 产品版本 / 阶段 | 平台 | 主要数据源 | 状态与适用范围 |
|---|---|---|---|
| **CN 中国大陆（数数 China）** | **Trino / ThinkingData** | **`ta.v_event_4`、`user_result_cluster_4`** | **中国大陆版本；不得与 Global/TC 的事件表混用。** |
| 早期 MOBA | MaxCompute / Hologres | `dm_platform.*`、`g65002007.*`、App ID `65002007` | 已下线，仅作历史归档和旧报告复盘；不可作为当前线上指标口径。 |
| 3v3 CBT / TC 台湾 | Trino / ThinkingData | 原数据源：`ta.v_event_16`、`user_result_cluster_16`；迁移后的事件：`ta.v_event_23` | CBT1、CBT2 数据已迁移至 Jump OB，通过 `data_transfer` 区分批次，见下文。 |
| 3v3 OBT（当前线上版本） | Trino / ThinkingData | `ta.v_event_23`、`user_result_cluster_23` | 当前线上分析的权威来源；事件表也包含已迁移的 CBT 历史数据。 |

### 强制隔离规则

1. `v_event_16` 与 `v_event_23` **都属于 3v3**；前者是 CBT 原数据源，后者是 OBT 数据源且已纳入迁移的 CBT 数据。查询 `v_event_23` 时，需结合 `data_transfer` 和日期区分 CBT/OBT，不能仅凭表名判断版本。它们不是早期 MOBA 数据源。
2. 早期 MOBA 的历史数据在 MaxCompute/Hologres；不要用 Trino 中是否存在 `NUU` 来反推 MOBA 的数据源或事件口径。
3. 使用 TA 事件表时，标签表后缀必须与事件表保持一致：`v_event_16` 配 `user_result_cluster_16`，`v_event_23` 配 `user_result_cluster_23`。
4. MaxCompute/ODPS 与 Trino 的 SQL 方言不同。旧 ODPS 脚本不可直接在 Trino 执行。
5. 旧文件名中的 `ja_gl_*`、`ja_tc_*` 不是可靠的数据归属依据；应以物理表、App ID、日期和 SQL 实际过滤条件为准。

### CBT 数据迁移至 Jump OB（2026-10-21 记录）

根据用户确认，Jump CBT 数据已迁移到 Jump OB，并在事件字段 `data_transfer` 中标记来源批次。迁移后的 CBT 历史事件从 `ta.v_event_23` 查询：

| 历史阶段 | `"$part_date"` 范围（含首尾） | `data_transfer` 标签 |
|---|---|---|
| CBT1 | `2025-11-23` 至 `2025-12-03` | `jump-tc-cbt1` |
| CBT2 | `2026-04-15` 至 `2026-04-23` | `jump-tc-cbt2` |

以下为用户提供的数据转移过程 SQL，按原逻辑留存；`"#event_time"` 映射为 `"#time"`，并输出对应批次的 `data_transfer` 常量：

```sql
SELECT *, "#event_time" "#time", 'jump-tc-cbt1' data_transfer
FROM ta.v_event_23
WHERE "$part_date" BETWEEN '2025-11-23' AND '2025-12-03'
  AND data_transfer = 'jump-tc-cbt1';

SELECT *, "#event_time" "#time", 'jump-tc-cbt2' data_transfer
FROM ta.v_event_23
WHERE "$part_date" BETWEEN '2026-04-15' AND '2026-04-23'
  AND data_transfer = 'jump-tc-cbt2';
```

- 分析迁移后的 CBT 数据时，按对应日期范围和 `data_transfer` 标签筛选；不要再将 CBT 历史查询限定为只能读取 `v_event_16`。
- 仅分析 OBT 时，需排除上述 CBT 迁移批次，避免混入封测数据。这里记录的是事件数据迁移，不代表原 CBT 用户标签已同步迁移；使用标签前仍需核实目标标签表及口径。

## 2. 身份与统计粒度

### 版本路由补充（用户校正）

- **Jump CN = 数数 China = `ta.v_event_4`**。
- 这里的 `event4` 是中国大陆版本，不是 Global；涉及 Jump CN 的查询必须使用 `v_event_4` 及对应的 `user_result_cluster_4`。

## 2.1 账号 ID

Jump 的事件级账号标识不能默认只用 `"#account_id"`。跨 3v3 数据的账号提取优先使用 SDK 中的 `lcx_id`，并按事件实际可用字段回退：

```sql
COALESCE(
    JSON_EXTRACT_SCALAR(CAST(v.fc_sdk_common AS JSON), '$.lcx_id'),
    v.sdkcommon.lcx_id,
    v.lcxsdkcommon.lcx_id,
    v."#account_id"
) AS account_id
```

- 上述表达式是跨来源/跨事件需要统一账号时的推荐模式；具体字段是否为 JSON 或结构体，应以目标表 schema 为准。
- 若已验证某一事件中 `"#account_id"` 与 SDK `lcx_id` 完整一致，可以为性能使用前者，但 SQL 注释应说明验证范围。
- 不要把账号 ID 与角色 ID 混用。战斗、快照等事件内常见角色字段为 `rolecommon.role_id`，其粒度是角色而非账号。

### 2.2 当前 OBT KPI 使用设备粒度

当前 3v3/OBT 核心 KPI 以 `fixed_deviceid` 去重，而不是以账号去重。

```sql
COALESCE(NULLIF(fixed_deviceid, ''), CONCAT('unknown_', account_id)) AS device_id
```

规则如下：

- `fixed_deviceid` 来源于 `user_result_cluster_23`。
- 空值或空字符串设备 ID 使用 `unknown_<account_id>` 作为虚拟设备，避免将未知设备合并到同一用户。
- 同一设备关联多个账号时，设备注册日取 `MIN(fixed_regdate)`。
- 如果黑名单账号映射到某设备，应排除该设备整体，不能只排除该账号的事件。
- 账号级报表与设备级 KPI 不能直接对比或相加；需要先明确映射关系和最终去重粒度。

### 2.3 常用 OBT 用户标签

| 标签 | 用途 | 说明 |
|---|---|---|
| `fixed_regdate` | 新增 cohort / 注册日期 | 当前设备 KPI 的注册批次权威来源。 |
| `fixed_deviceid` | 设备去重 | 当前 KPI 的默认去重键。 |
| `fixed_os` | 系统分层 | 常用于 iOS / Android 拆分。 |
| `fixed_country` | 国家/地区分层 | 现有 KPI 会归并中国大陆、台港澳和其他国家。 |
| `fixed_affcode` | 渠道分层 | 渠道分析使用。 |
| `fixed_zone` | 区服分层 | 当前 OBT KPI 使用。 |
| `is_water` | 水军/测试排除 | 现有核心 KPI 的标准排除标签。 |
| `internal_users` | 内部用户排除 | 部分分析使用；是否排除必须显式说明。 |

## 3. 3v3 Trino 事件口径

> 下列事件规则只适用于 3v3 CBT/OBT 的 Trino 数据，不能套用到早期 MOBA 的 MaxCompute 历史数据。

| 业务含义 | 事件 / 来源 | 标准用法 |
|---|---|---|
| 活跃 | `LOGIN_SUCCESS`、`NUU` | 对日期和最终统计粒度去重。当前 KPI 同时纳入两类事件。 |
| 新增事件 | `NUU` | 用于事件层新增识别及 CBT/OBT 行为核对。 |
| 新增 cohort | `fixed_regdate` | 当前 OBT 设备 KPI 的权威 cohort 来源；设备下取最早值。 |
| 付费 / 收入 | `PURCHASE` | 排除沙盒订单后按汇率换算 USD。 |
| 钱包消费核对 | `LCX_WALLET_SPEND_TRANSACTION` | 产品级净收入分析中可用于扣除 `freeamount`。 |
| 对局结算 | `arena_fight` | 英雄选择、战绩、排名、机器人、匹配平衡等核心来源。 |
| 对局过程 / 禁用 | `battle_process` | 如 `log_type = 7` 的禁用英雄信息。 |
| 角色日快照 | `daily_role_snapshot` | 角色等级、角色信息等。 |
| 英雄/卡牌日快照 | `daily_role_card_snapshot` | 英雄或卡牌持有及状态。 |
| 新手引导 | `role_guide_before`、`role_guide`、`force_guide` | 引导漏斗分析。 |
| 商店与资源 | `active_shop`、`item_exchange`、`resource_change` | 商品、兑换、资源流转分析。 |
| 战令 | `battlepass_reward`、`battlepass_advance` | 战令奖励和进阶分析。 |

## 4. 当前 OBT 核心 KPI 口径

### 4.1 Cohort、活跃与留存

当前设备 KPI 的推荐流程：

1. 从 `user_result_cluster_23` 提取 `fixed_regdate`、`fixed_deviceid` 与所需维度标签。
2. 将账号映射为 `device_id`；同设备注册日期取最早 `fixed_regdate`。
3. 使用 `NUU` 与 `LOGIN_SUCCESS` 构建设备活跃日期集合。
4. 先按目标注册窗口筛选 cohort 设备，再计算回访和收入。
5. 将黑名单账号映射到设备后排除全部关联设备。

留存编号采用当前 KPI 的**序号命名**，不是自然日编号：

| 字段 | 实际回访日 | 含义 |
|---|---:|---|
| `rr_1` | D0 | 注册当日活跃 |
| `rr_2` | D1 | 次日留存 |
| `rr_3` | D2 | 3 留 |
| `rr_8` | D7 | D8 留存 |
| `rr_14` | D13 | D14 留存 |
| `rr_N` | D(N-1) | 一般规则 |

计算时，先取 `DATE_DIFF('day', reg_date, active_date)` 得到回访天数，再判断是否包含对应偏移量。

### 4.2 实时与成熟 cohort

- **实时口径**：当前 `ja_obt_user_kpi_stats_device_accel_with_zone.sql` 的默认方式。观察截止日至 `CURRENT_DATE`，所有选中 cohort 都在留存/LTV 分母中，不做生命周期成熟过滤。
- **成熟口径**：仅将已达到所需观察天数的 cohort 放入对应留存/LTV 分母。适合稳定复盘，但会排除最近 cohort。
- 同一报表不得混用两种分母。输出必须声明是“实时”还是“成熟”口径。

### 4.3 LTV

LTV_N 是从注册日 D0 起累计 N 天的收入：

```sql
DATE_DIFF('day', reg_date, pay_date) >= 0
AND DATE_DIFF('day', reg_date, pay_date) < N
```

因此：

- `LTV1` 只包含 D0；
- `LTV3` 包含 D0–D2；
- `LTV7` 包含 D0–D6。

分母使用对应 cohort 的去重设备数；不要把账号收入直接除以设备新增数。

## 5. 收入、排除与数据质量

### 5.1 Trino 收入换算

`PURCHASE` 的金额从 `payload.curamt` 提取，币种从 `payload.cur` 提取，并按支付日期关联 `ta_dim.ta_exchange`：

```sql
CAST(JSON_EXTRACT_SCALAR(CAST(v.payload AS JSON), '$.curamt') AS DOUBLE)
/ COALESCE(ex.exchange, 1)
```

关联条件：

```sql
v."$part_date" = ex.ex_date
AND JSON_EXTRACT_SCALAR(CAST(v.payload AS JSON), '$.cur') = ex.currency
```

收入 SQL 至少应做到：

1. 过滤 `"$part_event" = 'PURCHASE'`；
2. 排除 `COALESCE(payload.validationtype, '') = 'SANDBOX_RECEIPT'`；
3. 输出币种、汇率缺失处理及最终金额单位；
4. 产品级净收入需要时，按交易 ID 关联钱包消费并扣除 `freeamount`，避免把免费货币/卡消耗计为现金收入。

### 5.2 测试与内部用户

- 当前核心 KPI 脚本排除 `is_water`。
- 部分在线时长、平衡等分析同时排除 `is_water` 与 `internal_users`。
- 新报表必须在 SQL 和输出中明确排除范围；除非需求明确要求保留，建议将两者都作为待确认项，而不是静默沿用某一旧脚本。

### 5.3 安全计算

所有 ARPU、ARPPU、付费率、留存率等比率使用 `NULLIF(denominator, 0)`，避免 Trino 除零错误。

## 6. 对局与玩法数据字典

### 6.1 `arena_fight`

常见字段如下，字段类型和含义仍需以目标事件 schema 验证：

| 范畴 | 常用字段 |
|---|---|
| 对局标识 | `battle_id`、`rolecommon.role_id` |
| 模式 | `game_type`、`model_type` |
| 结果 | `rank`、`mvp`、`score` |
| 匹配与机器人 | `player_ladder_level`、`robot_num` |
| 英雄与表现数组 | `hero_id_list`、`damage`、`kill_num`、`dead_num`、`takedamage`、`assist_num`、`ShieldDamage`、`hero_level`、`card_awake`、`card_super_slot` |

已观察到的 `model_type`：`1` 休闲、`2` 排位、`3` 自定义/选人、`5` 漫斗。该映射来自现有分析，新增模式或版本变更时必须重新验证。

### 6.2 `battle_process`

对局过程事件可补充禁用及匹配过程信息。现有禁用英雄分析使用 `log_type = 7` 和 `ban_hero_id`；不要假设其他 `log_type` 的语义相同。

### 6.3 已知数据限制

当前 `arena_fight` 中没有已验证的组队/队伍人数字段。因此不能只用该事件可靠地区分单排、双排和三排；需要额外的队伍或匹配关系数据后才可下结论。

## 7. 在线时长

推荐使用“修正心跳”方法：按设备和自然日排序事件时间，只累计相邻事件间隔小于 120 秒的时长，不给最后一条事件虚增时长。通常排除 `"#event_name" LIKE '%app%'` 的事件。

该方法是当前可复用的标准计算方式；若展示其他在线时长算法，应标为对照口径，不得与修正心跳结果混合。

## 8. 早期 MOBA 的离线归档规则

早期 MOBA 仅使用 MaxCompute/Hologres 的归档数据。常见对象包括：

| 对象 | 用途 |
|---|---|
| `dm_platform.daily_lcx_user_info` | 日活、注册、收入、留存、LTV；主键通常为 `lcm_id`，分区为 `day`。 |
| `dm_platform.lcx_user_info` | `lcm_id`、`did`、`lid` 等身份映射。 |
| `g65002007.daily_game_log` | 历史原始游戏日志。 |
| `g65002007.lcx_user_login`、`g65002007.lcx_user_consume`、`g65002007.lcx_user_info` | 历史登录、消费、用户数据。 |

- 历史脚本通常以 `app_id = '65002007'` 过滤，并使用 `reg_day`、`day`、`purchase`、`is_water` 等字段。
- 历史 MOBA 的新增、活跃、收入和留存定义应以该数仓表字段和原报告为准；不得套用 3v3 的 `NUU` / `LOGIN_SUCCESS` / `PURCHASE` 事件口径。
- ODPS 常见语法包括 `` `day` ``、`TO_DATE`、`DATEDIFF(..., 'dd')`、`GETDATE()`，与 Trino 的 `date_add`、`date_diff`、`JSON_EXTRACT_SCALAR` 等不兼容。
- 该平台已离线。文档和 SQL 仅用于理解历史结果、迁移定义或核验旧报告，不能假设可以重新执行。

## 9. SQL 模板与参考实现

### 当前 3v3 OBT（Trino）

- [设备级 KPI、实时留存和 LTV](trino/obt/ja_obt_user_kpi_stats_device_accel_with_zone.sql)
- [MOBA 历史用户与当前 3v3 用户对比](trino/obt/ja_obt_moba_vs_3v3_cohort_comparison.sql)：该文件的分类仅是特定报表逻辑；`v_event_16` 和 `v_event_23` 均为 3v3 数据，不能将它们解释为 MOBA 数据源。
- [支付产品统计与免费货币扣除](trino/obt/ja_obt_payment_product_stats.sql)
- [三种在线时长方法与 cohort 对照](trino/obt/ja_obt_online_duration_3methods_cohort.sql)
- [排位平衡与机器人审计](trino/obt/ja_obt_ranked_match_balance_and_bot_audit.sql)
- [新手引导漏斗](trino/obt/ja_obt_device_guide_funnel_comparison.sql)

### 3v3 CBT（Trino）

- [CBT 用户 KPI](trino/cbt2/jp_kpi/ja_tc_user_kpi_stats.sql)

### 早期 MOBA（MaxCompute）

- [开服 30 日 KPI](maxcomputer/ja_tc_obt_launch_30d_kpi_analysis.sql)
- [历史回流用户 LTV](maxcomputer/ja_tc_return_user_ltv_20240327_20250327.sql)

## 10. 分析前检查清单

- [ ] 目标是早期 MOBA、3v3 CBT 还是当前 3v3 OBT？
- [ ] 表和标签表后缀是否与版本一致（`16` / `23`）？
- [ ] 使用 `v_event_23` 时，是否按日期与 `data_transfer` 区分迁移的 CBT1、CBT2 和 OBT 数据？
- [ ] 统计单位是账号、设备还是角色？是否完成了必要 ID 映射？
- [ ] 若跨事件/跨版本关联账号，是否使用并验证了 SDK `lcx_id` 回退逻辑？
- [ ] 新增 cohort 是否按目标口径使用 `fixed_regdate`（当前 OBT 设备 KPI）？
- [ ] 活跃是否使用正确的版本专属定义？3v3 Trino 为 `LOGIN_SUCCESS` / `NUU`，不是旧 MOBA 的通用替代。
- [ ] 是否排除沙盒订单、`is_water`，并明确了 `internal_users` 的处理？
- [ ] 收入是否按日期和币种关联汇率表并统一为 USD？
- [ ] 留存字段是否按 `rr_N = D(N-1)` 解读，且报表明确了实时或成熟 cohort？
- [ ] 是否避免将 MaxCompute/ODPS 旧 SQL 直接复制到 Trino？
