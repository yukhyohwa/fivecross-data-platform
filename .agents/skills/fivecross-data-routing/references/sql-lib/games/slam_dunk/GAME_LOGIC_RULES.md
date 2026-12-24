---
name: Slam Dunk Data Logic Rules
description: 灌篮高手台湾、全球、韩国项目的 Aliyun 到 ThinkingData 迁移、跨平台合并和 Trino 数据格式规则。
---

# 灌篮高手（Slam Dunk）数据逻辑规则

> 本文档是 `games/slam_dunk` 的详细数据口径。灌篮有台湾（TC）、全球（GL）、韩国（KR）三个项目，数据经历了 Aliyun/MaxCompute 到数数 ThinkingData/Trino 的迁移。跨平台任务必须先确认数据世代、项目和统计粒度。

## 1. 三个项目与数据源

| 项目 | 区域 | 旧 Aliyun/MaxCompute App | 新 ThinkingData/Trino 事件表 | 常用 game_id |
|---|---|---:|---|---:|
| TC | 台湾/繁体 | `23002013` | `ta.v_event_20` | `23002013` |
| GL | 全球（含 SEA、Europe、SA、NA） | `63002013` | `ta.v_event_21` | `63002013` |
| KR | 韩国 | `33002013` | `ta.v_event_22` | `33002013` |

旧平台常见数据表：

- `dm_platform.daily_lcx_user_info`：账号日活、账号属性、充值汇总等；
- `g63002013.daily_user_snapshot`（或对应项目 `g<app_id>.daily_user_snapshot`）：角色、区服、注册日和快照状态；
- `dm_platform.transaction_wallet`：需要订单/资源流水明细时使用；
- Hologres 脚本是旧数据的查询通道或备份实现，不代表迁移后的新事件表。

新平台的区域路由由 `ta.v_event_20`、`ta.v_event_21`、`ta.v_event_22` 决定，不能只看 SQL 文件名或 `zone` 标签来推断项目。

## 2. 2026 年迁移与重叠期

### 2.1 数据覆盖

| 数据源 | 覆盖范围 | 主要用途 |
|---|---|---|
| Aliyun/MaxCompute | 历史至 `2026-05-27` | 旧角色、历史登录、历史充值、长期 cohort |
| ThinkingData/Trino | `2026-05-01` 起 | 新事件格式、迁移后的登录/新增/充值、后续实时数据 |

`2026-05-01` 至 `2026-05-27` 是两边都存在数据的重叠期。

### 2.2 正确合并方式

重叠期不能采用以下方式：

- 以 `2026-05-01` 为硬切点，只保留 TA；
- 直接对两侧明细 `UNION ALL` 后计数或求和；
- 只用来源优先级覆盖另一侧的同一账号。

标准方式是：

1. Aliyun 和 Trino 分别查询、分别聚合；
2. 用跨平台账号键、角色键合并结果；
3. 首次出现日取两侧的 `MIN(first_seen_day)`；
4. 最后登录日、是否充值等状态取两侧的 `MAX`；
5. 完成跨角色账号级汇总；
6. **最后**再筛选“超过 N 天未登录”“历史未充值”等条件。

重叠数据代表两套来源的互补证据，不应因为日期重叠就删除一边。最终输出建议保留 `source_coverage`、`observed_through` 和跨源重叠审计字段。

代表性实现：[`common/sd_gl_kr_mixed_platform_return_user/README.md`](../../common/sd_gl_kr_mixed_platform_return_user/README.md)、[`sys_run_sd_gl_na_mixed_platform_return_user.py`](../../common/sd_gl_kr_mixed_platform_return_user/sys_run_sd_gl_na_mixed_platform_return_user.py)。SEA 使用同一思想，见该目录的 SEA 查询和合并脚本。

## 3. 身份与统计粒度

### 3.1 跨平台账号

- 旧端通常使用 `mbga_uid` / `lcm_id` 体系；新端事件使用 `#account_id`。
- 跨端输出应先统一为字符串类型的 `account_id`，并保留来源字段用于审计。
- 不要把角色 ID 当成账号 ID，也不要把设备、角色和账号混在同一个去重字段中。

### 3.2 角色与区服

角色级结果推荐使用：

```text
account_id + zone_id + role_id
```

GL 的 `zone` 首位常用于区域分群：

| 首位 | 区域 |
|---:|---|
| `1` | SEA |
| `2` | Europe |
| `3` | South America |
| `4` | North America |

未确认具体项目或区服时，不要仅凭文件名前缀或历史脚本目录猜测区域。

旧端 `daily_user_snapshot` 可以提供角色和 zone；旧端 `daily_lcx_user_info.purchase` 是账号粒度充值。账号下任意角色/区服有充值时，账号级“历史付费”会影响该账号的所有角色结果。

新端的 `NUU` / `LOGIN_SUCCESS` 通常没有角色和 zone。跨平台回流、未付费用户等任务应把新端事件作为账号级补充，并传播到旧端角色，而不是伪造一个新端角色。

### 3.3 账号级与角色级的筛选顺序

例如“北美一年未登录且从未充值”的任务：

1. 旧端按角色和 zone 取得历史状态；
2. 新端按 `#account_id` 汇总登录/充值；
3. 将账号级新端状态关联到旧端 NA 角色；
4. 在跨源、跨角色合并完成后，再应用截止日和未付费筛选。

如果在合并前筛选，会把同一账号的其他角色充值或新端登录遗漏掉。

## 4. 迁移后的事件字段格式

### 4.1 `a_tar` 展平

Aliyun 事件属性原本大量嵌套在 `a_tar` JSON 中。ThinkingData 对单个 JSON 的子属性数量有 200 key 限制，因此迁移后将 `a_tar` 子属性全部展平到顶层，并按类型添加后缀：

- `_str`：字符串，包括字符化的 `0`、`false`、`[]`；
- `_num`：数值；
- `_array`：数组/列表。

`a_typ`、`a_usr`、`a_rst` 仍然保留在顶层。新 Trino SQL 不应继续读取 `a_tar.xxx`；应先查看字段实际后缀和类型。

### 4.2 资源流水 `a_rst`：TC 与 GL 不同

| 项目 | `a_rst` 类型 | 读取方法 |
|---|---|---|
| TC / `v_event_20` | `array(varchar)`，每项是 JSON 字符串 | `UNNEST` 成单列后用 `json_parse` / `json_extract_scalar` |
| GL / `v_event_21` | `array(row(before, obj, diff, after))` | `UNNEST` 时声明四个列别名，直接访问 `obj/diff/before/after` |
| KR / `v_event_22` | 使用前必须核验具体事件 schema | 不凭 TC 或 GL 规则推断 |

TC 示例：

```sql
CROSS JOIN UNNEST(
    filter(a_rst, x -> x IS NOT NULL AND x <> '')
) AS t(item_str)

json_extract_scalar(json_parse(t.item_str), '$.obj') AS obj
```

GL 示例：

```sql
CROSS JOIN UNNEST(
    filter(a_rst, x -> x IS NOT NULL AND x.obj IS NOT NULL AND x.obj <> '')
) AS t(before_val, obj, diff, after_val)

CAST(t.diff AS DOUBLE) AS diff
```

GL 的 Row 数组不能再用 `json_parse`；TC 的字符串数组也不能直接按 Row 成员访问。混用会产生 Trino 类型错误或字段错位。

## 5. 角色 ID、账号 ID 与活跃行为

### 5.1 role ID 提取

- snapshot 类事件：通常使用事件中的 `user_id` 作为角色 ID；
- 非 snapshot 事件：通常从 `SPLIT(a_usr, '@')[2]` 提取角色 ID；
- 平台级事件：`#account_id` 是 `lcm_id`/账号，不应当被当作角色 ID。

具体事件若有独立业务文档或已验证字段，应优先使用该事件的字段定义。

### 5.2 行为 DAU

平台事件没有可靠 role/zone 时，行为 DAU 不应把所有系统事件当成活跃。常见清洗条件为：

```sql
WHERE NOT regexp_like("$part_event", 'snapshot$')
  AND "$part_event" NOT IN (
      'NUU', 'PURCHASE', 'LOGIN_SUCCESS',
      'LCX_WALLET_SPEND_TRANSACTION',
      'LCX_WALLET_PURCHASE_TRANSACTION'
  )
  AND SPLIT(a_usr, '@')[2] IS NOT NULL
```

这只是行为 DAU 的过滤示例；登录 DAU、新增、充值用户应使用各自的事件口径，不要直接复用该排除列表。

### 5.3 快照注册时间 (user_snapshot)

在 TA 系统中，历史老用户的注册时间可通过每日上报的 `user_snapshot` 快照事件提取：
- `mbga_uid` 即为账号级 ID（对应 `PURCHASE` 里的 `#account_id` / `lcx_id`）。
- `reg_date` 字段是一个秒级 UNIX 时间戳（例如 `"1720828837"`），需要转为时间：`FROM_UNIXTIME(CAST(reg_date AS BIGINT))`。
- 因为一个 `mbga_uid` 账号下可能有多个 `user_id`（即 `role_id`），获取账号注册时间时应当取最小值：`MIN(FROM_UNIXTIME(CAST(reg_date AS BIGINT)))`。

## 6. 充值与收入

新 Trino 充值事件通常为 `PURCHASE`。有效订单至少应满足：

```sql
"$part_event" = 'PURCHASE'
AND COALESCE(JSON_EXTRACT_SCALAR(CAST(payload AS JSON), '$.validationtype'), '') <> 'SANDBOX_RECEIPT'
AND COALESCE(TRY_CAST(JSON_EXTRACT_SCALAR(CAST(payload AS JSON), '$.curamt') AS DOUBLE), 0) > 0
```

常见字段从 `payload` 读取：`channeltype`、`store`、`curamt`、`cur`、`validationtype`。金额按事件日期和原币种关联 `ta_dim.ta_exchange`，需要换算为目标币种（例如 CNY）：

```sql
paid_amount / COALESCE(exchange_from_currency, 1.0)
  * COALESCE(exchange_to_cny, 1.0)
```

缺失汇率和默认 1 的处理必须在结果中说明，不能把换算后的金额与旧端已经汇总的金额重复累计。旧端交易明细和账号充值汇总应先确认是否已经去重、是否包含测试单。

参考：[`trino/sd_gl_tc_kr_rev_monthly_revenue_by_channel.sql`](trino/sd_gl_tc_kr_rev_monthly_revenue_by_channel.sql)。

## 7. 三项目差异与区域分析

- TC 与 GL 的资源流水格式已经确认不同；写 SQL 时必须按事件表 schema 分支处理。
- KR 的 `v_event_22` 与迁移事件使用前要先检查实际字段类型，不能直接复制 TC 或 GL 的 `a_rst` 解析。
- GL 区域通常由 `zone` 首位区分；SEA、Europe、SA、NA 的首位分别为 1、2、3、4。
- 跨平台任务若把 TA 的账号级登录/充值应用到旧端角色，必须在文档或 SQL 中标识这是账号级传播，不是角色事件。

## 8. 参考 SQL 与外部迁移资料

### 游戏目录

- [三项目 Trino 月度充值与渠道](trino/sd_gl_tc_kr_rev_monthly_revenue_by_channel.sql)
- [GL 历史区域 DAU（MaxCompute）](maxcomputer/sd_gl_daily_dau_by_region_2020.sql)
- [GL/KR 历史 DAU（Hologres）](holo/sd_gl_kr_daily_dau_2020_to_now.sql)
- [GL/TC/KR 充值与资源分析](trino/sd_gl_tc_kr_rev_monthly_revenue_by_channel.sql)
- [KR 新增/回流 LTV](trino/sd_kr_daily_ltv_new_return.sql)

### 跨平台 common 任务

- [跨平台回流规则](../../common/sd_gl_kr_mixed_platform_return_user/README.md)
- [GL NA 旧端状态](../../common/sd_gl_kr_mixed_platform_return_user/sys_sd_gl_na_odps_user_status.sql)
- [GL NA TA 状态](../../common/sd_gl_kr_mixed_platform_return_user/sys_sd_gl_na_ta_user_status.sql)
- [跨端合并脚本](../../common/sd_gl_kr_mixed_platform_return_user/sys_run_sd_gl_na_mixed_platform_return_user.py)
- [跨平台月度 KPI](../../../fivecross-analysis-cases/slam_dunk/cross_platform_monthly_user_kpi/)

### 迁移仓库

- [`fivecross-sd-tabi` 迁移说明](../../../../fivecross-sd-tabi/README.md)

迁移仓库记录了 `a_tar` 展平原因、字段后缀和 TC/GL `a_rst` 类型差异。它不是本 SQL 库内的查询目录，链接失效时应以本地迁移仓库和对应 SQL 为准。

## 9. 分析前检查清单

- [ ] 已确认 TC、GL、KR 项目和对应事件表后缀。
- [ ] 已确认分析日期是否跨越 2026-05-01～2026-05-27 重叠期。
- [ ] 跨平台结果是否分别聚合后再按账号/角色合并，而不是明细 `UNION ALL`。
- [ ] 是否区分账号、角色、区服和 `lcm_id` 粒度。
- [ ] 是否按 TC/GL 实际 `a_rst` 类型选择解析方式，且 KR 已验证 schema。
- [ ] 是否按新端展平字段读取，未继续依赖 `a_tar` 嵌套路径。
- [ ] 充值是否排除 `SANDBOX_RECEIPT` 和非正金额，汇率连接是否正确。
- [ ] 账号级 TA 登录/充值传播到旧角色时，是否保留并说明传播逻辑。
- [ ] 结果是否保留 source、coverage 和重叠审计字段。
