---
name: Kuroko Basketball Data Logic Rules
description: 黑子的篮球 JP、TC、KR 三个 ThinkingData/Trino 项目的数据源、身份、收入和资源分析规则。
---

# 黑子的篮球（Kuroko Basketball）数据逻辑规则

> 本文档是 `games/kurokos_basketball` 的详细分析口径。黑篮当前查询均基于 ThinkingData / Trino，但 JP、TC、KR 的历史脚本在用户标识和 KPI 粒度上并不完全一致。开始分析前必须先确认 App、时间范围和目标统计粒度。

## 1. 区域与数据源

| 项目 | TA App | 事件表 | 标签表 |
|---|---:|---|---|
| JP / 日本 | `9` | `ta.v_event_9` | `user_result_cluster_9` |
| TC / 繁体、台湾 | `10` | `ta.v_event_10` | `user_result_cluster_10` |
| KR / 韩国 | `12` | `ta.v_event_12` | `user_result_cluster_12` |

- 以 App 和事件表后缀判定项目；标签表必须使用同后缀。
- 不要依据 SQL 文件名中的 `jp`、`tc`、`kr` 反推数据源，也不要混用不同 App 的资源/用户标签。
- 黑篮没有本目录内已验证的 MaxCompute 迁移逻辑；本规则只覆盖 Trino。

## 2. 用户标识与统计粒度

### 2.1 不存在跨所有脚本的单一主键

目录内同时存在 `#user_id`、`#account_id`、`#device_id` 和 `uuid`。它们不能默认互换：

| 用途 | 已验证写法 | 说明 |
|---|---|---|
| KR 当前核心 KPI | `uuid` | `kb_kr_user_kpi_stats.sql` 明确按 `uuid` 做新增、留存、LTV 和活跃。 |
| JP/TC 历史设备 KPI | `#user_id` + `#device_id` | 首次 `login` 归因设备，以设备做新用户、留存、LTV cohort；付费通过用户→首设备映射挂载。 |
| 黑名单 | 多数 KPI 用 `#user_id` | 从项目对应的 `user_result_cluster_*` 读取，先排除用户及关联设备/uuid。 |
| 特定事件/旧查询 | `#account_id` | 只能在该事件 schema 已验证时使用，不应替代用户/设备 KPI 的主键。 |

全局摘要所称“主用 `uuid`”是当前方向，但现有 JP/TC 报表仍有经验证的设备级历史口径。新 SQL 需先确认目标项目、时间范围与指标是否要求沿用设备 cohort；不能把 KR 的 `uuid` 查询直接复制到 JP/TC，也不能把设备数误报为账号数。

### 2.2 设备 cohort

JP/TC 设备指标通常遵循：

1. 从 `login` 找到每个 `#user_id` 第一次登录的 `#device_id`；
2. 以首次 `login` 日期作为设备注册/归因日；
3. 使用同一设备的 `login` 日期数组计算留存；
4. 用用户→首设备映射，把充值挂到设备的 cohort LTV。

空 `#device_id` 不可直接参与设备去重。设备和用户是一对多/多对一风险来源，结果必须清楚标为“设备”或“用户/uuid”。

### 2.3 KR uuid cohort

KR 的现行 KPI 使用 `uuid`：

- 从 `new_role` 取得用户的 `create_os`；
- 以 `uuid` 首次 `login` 日期作为 cohort 注册日；
- 用 `uuid` 的 `login` 日期数组计算留存；
- 付费直接按 `uuid` 关联 cohort。

`new_role` 在该口径中主要补充创建平台；“新增”若以首次 login 推导，必须在结果中说明它是 KPI 代理口径，而非独立创角事件计数。

## 3. 事件与核心指标

| 业务含义 | 常用事件/字段 | 注意事项 |
|---|---|---|
| 活跃 | `login` | 用户、uuid 或设备去重取决于报表粒度。 |
| 创角 | `new_role` | KR KPI 可用于 `create_os` 归因；新增定义仍需明确。 |
| 现金充值 | `charge` | 排除内部币、sandbox 和指定无效订单。 |
| 非现金购买 | `scroin_buy`、`srcoin_buy` | 部分 KPI 将其纳入资源流水/LTV；不能混称为现金充值。 |
| 资源变化 | `a_rst` | 按具名字段读取资源 ID、前后值和变动。 |
| 角色/球员 | `card_id`、角色与天赋字段 | 需按活动/角色专项脚本的维表及时间范围验证。 |

留存日序需按 cohort 注册日计算 `DATE_DIFF('day', reg_date, login_date)`。当前设备 KPI 常将 `1/7/30/90/180/360` 分别作为 D1/D7/D30/D90/D180/D360；实时 cohort 尚未到达目标天数时，不应与成熟 cohort 混合解释。

## 4. 有效收入与汇率

### 4.1 现金充值

常用有效 `charge` 规则：

```sql
"$part_event" = 'charge'
AND pay_currency <> 'kuroko_pay'
AND (sandbox = FALSE OR sandbox IS NULL)
AND (order_id NOT IN ('11') OR order_id IS NULL)
```

- `kuroko_pay` 是内部币，不能计入真实现金流水。
- `sandbox` 为 true 的订单不计入；NULL 是否保留遵循完整 KPI 的现有规则。
- `order_id = '11'` 在部分 KPI 中被明确排除，应在新报表确认是否属于目标范围的无效订单，不要无说明地推广到所有活动明细。

### 4.2 非现金流水

`scroin_buy`、`srcoin_buy` 在若干 KPI 的 LTV map 中与 `charge` 一起出现，但它们属于脚本特定的资源流水口径。报表应分列：

- `cash_revenue`：仅有效 `charge`；
- `resource_purchase_value`：如确实需要，再纳入 `scroin_buy` / `srcoin_buy`，并说明没有等同现金收入。

### 4.3 汇率

本地币金额通常按日期和币种关联 `ta_dim.ta_exchange`：

```sql
LEFT JOIN ta_dim.ta_exchange ex
  ON v."$part_date" = ex.ex_date
 AND v.pay_currency = ex.currency

CAST(v.pay_amount / COALESCE(ex.exchange, 1) AS DOUBLE)
```

- 换算目标币种、金额单位和缺失汇率的处理必须在报表中写明。
- 使用 `COALESCE(ex.exchange, 1)` 的历史脚本不等于缺汇率可以无条件按 1 换算；异常记录应单独核验。
- ARPU、ARPPU、付费率等分母使用 `NULLIF(denominator, 0)`。

## 5. 黑名单与数据清洗

完整用户 KPI 常从对应标签表排除：

```sql
cluster_name IN ('cohort_20231116_224917', 'cohort_waternew')
```

规则：

1. 黑名单通常以 `#user_id` 读取；设备 cohort 要排除黑名单用户关联的设备，uuid cohort 要在用户映射后排除对应 uuid。
2. 活动专项 SQL 未必都应用相同黑名单。新查询必须显式写出排除范围，不能把某个 KPI 的标签当作所有专题分析的强制条件。
3. 排除前后统计粒度必须一致，避免先按设备聚合后才丢弃黑名单用户造成污染。

## 6. 资源、抽卡和角色养成

### 6.1 `a_rst` 资源流水

活动和资源分析通常展开：

```sql
CROSS JOIN UNNEST(a_rst) AS t(id, "before", diff, "after", "key")
```

常见具名字段：

| 字段 | 含义 |
|---|---|
| `id` | 资源/道具 ID |
| `before` | 变动前数量 |
| `diff` | 增减数量；负值通常是消耗 |
| `after` | 变动后数量 |
| `key` | 资源类别/扩展键 |

必须按字段名读取，不依赖跨事件或跨 App 的隐式数组位置。

已在 TC 资源分析脚本中使用的常见 ID：

- `10000000`：点券；
- `10000003`：钻石。

资源消耗应以 `diff < 0` 和业务事件语义共同判断；获得目标物品不必然代表同一事件内的所有资源都属于支付消耗。

### 6.2 专项业务

目录中已有以下专项：

- 球员、觉醒和天赋；
- LG/NBA/周年活动；
- 徽章、潜能、印记、宝箱和抽卡；
- 新增、回流、流失、鲸鱼用户和 LTV。

这些主题常有硬编码活动日期、角色 ID、道具 ID 或商品 ID。复用时先验证活动周期和配置是否仍有效，不能将历史活动范围直接用于当前版本。

## 7. 代表性 SQL

### 核心 KPI

- [KR uuid 用户 KPI](trino/kb_kpi/kb_kr_user_kpi_stats.sql)
- [TC 设备 cohort KPI](trino/kb_kpi/kb_tc_kpi_new_user_stats.sql)
- [JP 设备 KPI](trino/kb_kpi/kb_jp_user_kpi_stats.sql)
- [TC 新增/回流/付费用户 KPI](trino/kb_tc_new&return&vip_user_kpi_stats/)
- [KR 新增/回流留存与收入](trino/kb_kpi/kb_kr_new_return_retention_revenue_20260701_20260721.sql)

### 收入与资源

- [TC 资源兑换统计](trino/kb_kpi/kb_tc_rev_exchange_stats.sql)
- [TC 商品收入](trino/kb_kpi/kb_tc_rev_product_stats.sql)
- [TC 资源收入](trino/kb_kpi/kb_tc_rev_resource_revenue_stats.sql)
- [JP 点券库存](trino/kb_kpi/kb_jp_rev_stamps_inventory_stats.sql)

### 活动与角色

- [TC 道具消耗报告](trino/kb_act/kb_tc_act_item_consumption_report.sql)
- [TC 角色觉醒统计](trino/kb_char/kb_tc_char_awaken_stats_20260424.sql)
- [KR 回流用户明细](trino/kb_act/kb_kr_act_return_user_detail_20260701.sql)

## 8. 查询前检查清单

- [ ] 已确认 JP/TC/KR 项目及 `v_event_9/10/12`、`user_result_cluster_9/10/12` 后缀一致。
- [ ] 已确认目标是用户/uuid、角色，还是设备指标。
- [ ] 新增、活跃、留存是否明确了 `login`、`new_role` 与首次 login cohort 的关系。
- [ ] KR 是否使用已验证的 `uuid`；JP/TC 是否需要沿用设备 cohort，而不是强制改成 uuid。
- [ ] 黑名单是否在正确粒度和正确阶段排除。
- [ ] 现金充值是否排除 `kuroko_pay`、sandbox 和适用的无效 `order_id`。
- [ ] 是否将非现金 `scroin_buy` / `srcoin_buy` 与现金收入分开说明。
- [ ] 汇率是否按日期和币种关联，且对缺失汇率有明确处理。
- [ ] `a_rst` 是否按具名字段展开，活动的日期/角色/道具配置是否仍然有效。
