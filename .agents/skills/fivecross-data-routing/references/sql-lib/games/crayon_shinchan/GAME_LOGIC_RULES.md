---
name: Crayon Shin-chan Data Logic Rules
description: 蜡笔小新新加坡、小新CBT 与正式服小新繁体的 Trino 数据源、事件、身份与收入口径。
---
# 蜡笔小新数据逻辑规则

> 本文档是小新数据分析的详细规则。当前数据主要在数数 ThinkingData / Trino；开始查询前必须先确认版本、区域 App 和事件表。小新繁体已正式上线，原繁体测试阶段改称“小新CBT”；正式服沿用原 CBT 的数数项目（App 18），查询时必须明确统计阶段和日期范围。

## 1. 区域与数据源

| 版本                                  | 覆盖区域                  | TA App | 事件表                                                    | 标签表                     |
| ------------------------------------- | ------------------------- | -----: | --------------------------------------------------------- | -------------------------- |
| 新加坡 / SEA OBT（已迁移）            | Singapore、Southeast Asia | `18` | `ta.v_event_18`，限定 `data_transfer = 'shin-sg-obt'` | `user_result_cluster_18` |
| 新加坡 / SEA 原项目（历史参考）       | Singapore、Southeast Asia | `13` | `ta.v_event_13`                                         | `user_result_cluster_13` |
| 小新CBT / TC CBT（原小新繁体）        | Taiwan、Hong Kong、Macau  | `18` | `ta.v_event_18`                                         | `user_result_cluster_18` |
| 小新繁体 / TC 正式服（沿用 CBT 项目） | Taiwan、Hong Kong、Macau  | `18` | `ta.v_event_18`                                         | `user_result_cluster_18` |

2026-11-10 用户补充的数数海外清单还包含“Crayon Shin-chan KR（蜡笔小新韩国）”，事件表为 `ta.v_event_24`。完整路由见[游戏与数据源对照表](../../DATA_SOURCES.md)。本文件下文主要描述新加坡与台湾项目；韩国项目的事件、身份和收入口径需单独核实。

- App ID、事件表与迁移标记共同确定数据来源；App 18 同时包含繁体数据与迁入的新加坡 OBT 数据，不能仅凭表名判断区域。
- “小新繁体”默认指正式服；查询历史测试数据时明确使用“小新CBT”。两者共用 App 18、事件表和标签表，不能仅凭 App ID 区分测试与正式运营阶段。
- 现有 `trino/` 下的 `cs_tc_*.sql` 保留原文件名和 App 18 数据源；含 CBT 固定日期、cohort 或对比周期的历史脚本仍按 CBT 解释。用于正式服时必须检查日期参数、创角 cohort 和标签适用范围，避免混入测试期数据。
- CBT 与正式服各自的开服日期和统计截止日期需在具体查询中明确指定；本规则不假定正式上线日期。
- `fixed_country`、`fixed_countrycode` 是用户分群字段，不是选择 App 的依据。
- 台湾/繁体与新加坡大部分事件定义一致；台湾额外保留 `fcsdk_info`，可补充 FiveCross 账号身份。
- 查询事件表和标签表时，后缀必须一致：迁移后的新加坡 OBT、小新CBT 与小新繁体正式服均为 18 配 18；复盘 App 13 原项目时才使用 13 配 13。标签覆盖范围需单独核验，不能假定原项目标签已同步迁移。

### 新加坡 OBT 迁入 App 18（2026-11-19 用户确认）

小新新加坡 OBT 数据已迁移至小新繁体数数项目，当前从 `ta.v_event_18` 查询，来源标记为 `data_transfer = 'shin-sg-obt'`。小新繁体 CBT 与新加坡 OBT 的事件及时间范围存在重合，不能仅通过事件名称或日期区间区分两者，必须结合 `data_transfer` 隔离来源。

- 分析新加坡 OBT：限定 `data_transfer = 'shin-sg-obt'`。
- 分析小新繁体 CBT / 正式服：排除该新加坡迁移批次，再结合目标阶段的日期范围与 cohort；排除 SG 本身不能区分繁体 CBT 与正式服。
- 来源过滤必须覆盖参与分析的全部事件扫描，包括创角 cohort、登录、充值、客户端事件和身份映射，避免跨版本串联。

```sql
-- 新加坡 OBT：选择迁移批次，并补充分析日期范围
FROM ta.v_event_18 v
WHERE v.data_transfer = 'shin-sg-obt'

-- 小新繁体：排除新加坡 OBT 迁移批次，保留 NULL 来源值
FROM ta.v_event_18 v
WHERE v.data_transfer IS DISTINCT FROM 'shin-sg-obt'
```

不要单独使用 `data_transfer <> 'shin-sg-obt'` 排除 SG，否则会同时丢弃 `data_transfer IS NULL` 的记录。历史 `cs_sg_*.sql` 中的 App 13 路由不再代表迁移后查询入口，复用前应改为 App 18 并添加来源过滤。迁移不代表身份、事件 schema、收入字段或维表已与繁体版本统一，仍需按来源核验。

## 2. 核心事件与指标

| 业务含义  | 事件                                   | 规则                                                         |
| --------- | -------------------------------------- | ------------------------------------------------------------ |
| 活跃      | `login`                              | 按目标统计粒度去重；不能替换成通用游戏的 `LOGIN_SUCCESS`。 |
| 新增/创角 | `new_role`                           | 新增用户以创角事件或 `fixed_regdate` cohort 为准。         |
| 充值      | `charge`                             | 仅保留有效现金订单。                                         |
| 广告      | `game_ad_impression`、`gamer_ad_*` | 通常用 `#distinct_id` 回溯到账号。                         |
| 新手引导  | `gamer_guide_event`                  | 常缺账号 ID，使用 `#distinct_id` 关联创角 cohort。         |
| 角色快照  | `user_snapshot`                      | 角色 ID 常记录在 `lid` 或 `payload.lid`。                |

**小新没有 `NUU` 事件。** 不得把 `NUU` 用作新增或活跃条件；这是与 Jump 等游戏的关键差异。

有效充值的通用过滤：

```sql
WHERE "$part_event" = 'charge'
  AND (sandbox IS NULL OR sandbox = FALSE)
  AND (is_freebuy IS NULL OR is_freebuy = FALSE)
```

如果某字段在目标事件中为字符串，应先按实际 schema 转换后再判断，不能假设所有版本类型完全相同。

## 3. 收入换算

### 新加坡 OBT（现 App 18，原 App 13）

历史 `ta.v_event_13.pay_amount_usd` 已是 USD，直接 `SUM(pay_amount_usd)`，不重复换算。迁入 App 18 后，先限定 `data_transfer = 'shin-sg-obt'` 并核验迁移记录的金额字段；已保留有效 USD 金额时仍不重复换算，不能仅因事件表变为 App 18 就直接套用繁体的收入规则。

### 小新CBT / 小新繁体正式服 App 18

`pay_amount_usd` 通常为空，使用本地金额和币种换算：

```sql
CAST(v.pay_amount AS DOUBLE) / NULLIF(ex.exchange, 0) AS revenue_usd
```

```sql
LEFT JOIN ta_dim.ta_exchange ex
  ON v."$part_date" = ex.ex_date
 AND v.pay_currency = ex.currency
```

- 缺失或零汇率不能静默当成 1；应记录异常并由指标负责人确认处理方式。
- 金额、汇率、最终币种必须在报表说明中明确。
- 付费率、ARPU、ARPPU、LTV 等比率的分母必须使用 `NULLIF(denominator, 0)`。

正式服沿用 App 18 的项目与上述收入换算规则；若正式运营后埋点字段或币种处理发生变化，按对应日期的实际 schema 核验。

### 3.1 繁体 App 18：商品名称与商品系列分类

**商品系列回答「买了什么」，支付渠道回答「用什么付」。** 明细保留 `product_id`、配置原名和配置类型；另建「商品系列」列，不以系列名称覆盖原名，也不将系列当作活动归属。

商品维表为 `ta_dim.dim_18_0_52801`。按 `"product_id@product_id"` 关联；名称优先繁体，空字符串或纯空格也视为缺失：

```sql
COALESCE(NULLIF(TRIM("product_id@product_name_tc"), ''),
         NULLIF(TRIM("product_id@product_name_sc"), '')) AS product_name
```

保留名称来源字段及 `"product_id@product_type"` 原值。关联前核验每个 ID 的名称和类型冲突，确保维表一 ID 一行；两种名称都空或维表无此 ID 时，保留原 ID 待核，不合并不同的未知商品。

按以下优先级归类；新增 SKU 核对配置名和商品用途，不按相邻 ID 或单个「晶」字推断：

| 优先级 | 配置商品与例子 | 商品系列 |
|---|---|---|
| 1 | `121001` 晶鑽返還7日禮；`136010`、`136011` 晶钻宝物培育礼；积分兑换商品如 `138004` 紅鑽x50 | 非充值：保留各自系列，不并入下面两个货币系列。 |
| 2 | 星钻充值档位（少量星鑽、一堆星鑽、海量星鑽等）；数额＋晶钻返利礼（如 `137007` 3000晶钻返利礼）；充值额＋赠额的晶钻礼（如 `136005` 1000+200晶钻礼、`136008` 5000+1000晶钻礼、`136009` 10000+2000晶钻礼） | **星钻/晶钻**。三种形式属于同一系列；不因配置类型为 `web商品` 而漏算。 |
| 3 | 少量鑽石、一堆鑽石、一袋鑽石、一籃鑽石、一箱鑽石、一車鑽石等普通钻石档位（含对应简体写法） | **鑽石**。与星钻/晶钻分开；即使使用晶钻支付，商品系列也不变。 |
| 4 | 其他有档位的同系列商品 | 仅去掉已确认表示档位的末尾序号：`園長奇遇禮II` → `園長奇遇禮`，`座騎升級連鎖禮-2` → `座騎升級連鎖禮`，`藏品購物連鎖禮包2` → `藏品購物連鎖禮包`。罗马数字（含 `Ⅱ`）和阿拉伯数字均先判断含义。保留数量、期限及活动期数，如 `紅鑽x50`、`晶鑽返還7日禮`、`首充三日2期`。无法确认档位时保留原名。 |

汇总时，同一 SKU 只归一个系列；保留仅有晶钻支付的 SKU。现金金额（TWD）和商城晶钻消耗分列，分别与 SKU 总额核对，不相加为现金收入。各周系列购买人数按该周系列内 `fc_id` 去重；跨渠道购买人数取账号并集，不相加各 SKU 或各渠道人数。

## 4. 账号、设备和角色粒度

### 4.1 账号 ID

新加坡与繁体 App 18（CBT / 正式服）的基础玩家标识通常是 `#user_id`。客户端事件生命周期不完整：

- `new_role` 之前的 `ta_app_start`、`ta_app_install` 等事件可能已经生成临时 `#user_id`，直接统计会虚增新增和活跃用户。
- 新增基数应使用 `new_role`，或使用与目标版本匹配的 `fixed_regdate`。
- `#account_id`、`lid`、角色 ID 与 `#user_id` 不是同一粒度，必须先建立映射。

### 4.2 `#distinct_id`

`#distinct_id` 是一次安装/设备关联标识，卸载重装或清除缓存后可能变化，不是永久账号主键。

- 设备级分析优先使用标签表中的 `fixed_deviceid`。
- 空设备 ID 可使用 `unknown_<user_id>`，保证不同未知账号不被合并。
- 需要把客户端事件回溯到账号时，应使用经 `login`/`new_role`/`charge` 验证过的 `user_id ↔ distinct_id` 映射。
- 映射可能一对多或多对一；跨日期分析应明确采用首次、最近一次或有效期内映射。

### 4.3 小新繁体 OBT 客户端事件的 `session_id → fc_id` 映射

小新繁体 OBT 的部分客户端事件没有 `fc_id`。已确认缺失 `fc_id` 的事件包括：

- `ta_app_start`
- `ta_app_end`
- `limited_draw_prompt`
- `game_movie`
- `ta_app_install`
- `ta_app_crash`
- `dress_preview`
- `game_ad_impression`
- `gamer_guide`
- `toysbox_theme_change`
- `shriosaving_fight`

针对这些客户端事件，使用 `#distinct_id` 作为 `session_id`，再通过带有非空 `fc_id` 的事件建立映射：

```sql
SELECT DISTINCT
    "#distinct_id" AS session_id,
    fc_id
FROM ta.v_event_18
WHERE ${PartDate:date1}
  AND fc_id IS NOT NULL
  AND "$part_event" IN ('login', 'new_role')
```

映射规则：

1. `session_id` 每次安装生成一个；同一 `fc_id` 可以对应多个 `session_id`，即 `session_id → fc_id` 为多对一映射。
2. `login`、`new_role` 并非仅有的可用映射事件；示例限制这两个事件只是为了减少扫描量。
3. 客户端事件本身 `fc_id IS NULL` 时不能直接丢弃，应先按 `#distinct_id = session_id` 回连映射，再按 `fc_id` 统计账号指标。
4. 映射查询的日期范围必须覆盖待分析客户端事件及其可用于识别账号的登录/创角记录；不得因窗口过窄把可映射事件误判为匿名事件。
5. 账号指标按映射后的 `fc_id` 去重；安装或会话指标才直接按 `session_id` 去重。

## 5. 繁体 App 18 的 `fcsdk_info`

繁体 App 18（CBT / 正式服）事件中可从 `fcsdk_info` 补充 FiveCross 账号信息。推荐处理顺序：先 JSON 提取，失败后将字段转为字符串再用正则兜底。

常见字段：

```sql
TRY(json_extract_scalar(fcsdk_info, '$.uuid')) AS fivecross_uuid
TRY(json_extract_scalar(fcsdk_info, '$.profiles.apple.email')) AS apple_email
TRY(json_extract_scalar(fcsdk_info, '$.profiles.google.email')) AS google_email
```

当 JSON 不规范或字段为字符串时，可使用类似：

```sql
regexp_extract(CAST(fcsdk_info AS VARCHAR), '"uuid"\\s*:\\s*"([^"]+)"', 1)
```

规则：

1. 取同一 `#user_id` 最新且非空的 `fcsdk_info`，避免使用旧身份快照。
2. 过滤空值、`{}`、`404`、`data-not-found` 等无效占位内容。
3. UUID、Apple 邮箱、Google 邮箱是身份补充/核验字段，不能未经验证直接替代 `#user_id`。
4. 匹配邮箱时先去除首尾空格、统一大小写；输出报表默认脱敏，只有授权的用户调查才输出完整邮箱。
5. 新加坡通常没有这套额外账号信息，不能因为 SG 缺少 `fcsdk_info` 就判定账号无效。

## 6. 埋点特殊处理

### 6.1 新手引导

`gamer_guide_event` 可能发生在创角前，缺少稳定账号字段，并且同一 `#distinct_id` 下可能出现多个临时 `#user_id`。标准步骤：

1. 先从 `new_role` 取得 cohort 用户和当次 `#distinct_id`；
2. 用 `#distinct_id` 关联同日或指定窗口内的引导事件；
3. 通过 `ta_dim.dim_13_0_18504` 按 `guide_id + skip` 等字段补充步骤名称；
4. 按实际需求排除无效步骤（现有引导漏斗示例排除 step 17、guide ID 2049/2050、名称 2_0/0_0、order > 46）。

以上步骤名称维表与排除示例属于新加坡／历史版本，不应直接套用繁体 OBT。繁体 OBT 使用 `gamer_guide` 和 `ta_dim.dim_18_0_52779`，按 `gamer_guide_id + gamer_skip` 去重映射，保留未映射步骤。

繁体 iOS 误写到 App 13 的引导数据已迁回 App 18，繁体 OBT 漏斗仅查询 `ta.v_event_18`，不再补读 App 13。优先使用事件 `fc_id`，缺失时按 4.3 节映射 `#distinct_id`，必要时以 `#user_id` 回退。完整漏斗的创角选择、身份映射、引导事件直接使用原日期参数，不生成日历或额外扩展前一天；首次创角核验仅用于保持新增 cohort 分母。这次繁体 iOS 引导纠正与新加坡 OBT 整体迁移属于不同事项；新加坡 OBT 当前按第 1 节从 App 18 的 `shin-sg-obt` 批次查询，繁体漏斗及身份映射须排除该批次。

### 6.2 广告

广告曝光可能没有 `#account_id`，`#user_id` 也可能和服务端/充值事件不一致：

1. 用 `login`、`new_role`、`charge` 建立 `#user_id ↔ #distinct_id` 映射；
2. 广告事件按 `#distinct_id` 聚合；
3. 再回连账号、地区、新增 cohort。

上述 `#user_id` 映射适用于历史脚本；小新繁体 OBT 使用 4.3 节的 `session_id（#distinct_id）→ fc_id` 映射。

有效广告收入通常要求 `status = 1`；Android 广告金额在现有脚本中需要按 `/ 1000` 处理，必须在输出中标明单位。

### 6.3 角色快照

`user_snapshot` 的角色标识常在 `lid` 或 `payload.lid`。先用 `login` / `new_role` 建立 `#user_id` 与角色 ID 的映射，再关联快照；不能直接把快照的 `lid` 当作用户 ID。

## 7. 排除标签

完整的繁体 App 18 KPI 和玩法分析常见排除（正式服需核验标签的适用范围与更新时间）：

- `internal_users`
- `is_windows`
- `is_water`

但历史脚本并不完全一致：有的新加坡脚本只排除 `is_windows`，全局看板也可能不做黑名单过滤。因此新 SQL 必须显式写出排除范围，并在结果说明中记录。禁止把某一脚本的排除条件默认为所有报表的统一标准。

## 8. 玩法数据字典

### 8.1 主线与玩法阶段

`stage_fight` 常用 `a_rst[1].key` 表示阶段类型；`stage_type = 1001` 是主线。现有阶段类型包括：

- `1002` 玩具小偷、`1003` 扭蛋怪物、`1004` 竞技场、`1005` 古代都市、`1006` 海滩、`1007` 恐龙拳击手；
- `1008` 图片、`1009` 魔法门、`1010` 宝物预览、`1011` 忍者、`1012` 冒险、`1013` 宠物旅行；
- `1014`–`1016` 鼹鼠试炼、`1017` 英雄争夺战、`1018` 兔子、`1019` 猫巴士、`1020` 公会、`1021` 方块、`1022` 花朵 PVP、`1023` 切磋、`1024` 跨服竞技场。

主线 `stage_id` 通常为“章节-小节-关卡”，每小节第 5 关为 Boss。Boss 没有直接失败事件，失败后回到该小节第 1 关；因此重复进入同小节第 1 关只能作为失败代理，不能声称是直接失败记录。

### 8.2 商店与资源

- `item_change` 的 `a_rst` 使用具名字段 `id`、`before`、`after`、`diff`，不要依赖不同 App 间不稳定的数组序号。
- 游乐园门票 `430001` 表示参与消耗；`430002` 是兑换币，只用于兑换分析。
- 红钻 `10009`、晶钻 `10206` 用于资源消耗分析。
- 商店分析常关联 `ta_dim.dim_18_0_52801`（繁体配置更完整）；查询 SG 商品时可在主维表缺失后回退 `ta_dim.dim_13_0_20639`。

#### 8.2.1 韩国小新晶钻消耗

- 韩服使用数数 App 24 的 `ta.v_event_24`。晶钻道具 ID 为 `10206`。库存流水 `item_change` 展开 `a_rst`，以 `before - after > 0` 识别扣减，直接按差值计晶钻。晶钻商城支付取 `shop_buy.shop_item[1].num` 原值。韩服这两个字段的晶钻量均无需除以 100。
- 台服 App 18 的对应库存差值和商城支付量均按 `/ 100.0` 换算。同为「限时伙伴·机器犬小白」，2026-11-24 至 2026-11-26 样本中，韩服原始扣减为 `10`、`50`，台服为 `330`、`1500`，换算为 `3.3`、`15`。韩服活动筛选用 `IN (10, 50)`，适用范围为已核实的这档活动。其他活动先按实际库存流水核对档位。
- 活动报表按同一 `fc_id` 和角色匹配扣减后 0–2 秒内最早的目标 `active_reward`。同账号、同角色在扣减前后 2 秒内有晶钻 `shop_buy` 时，直接消耗分支排除该笔流水，避免与商城分支重复计量。
- 核对样本中，韩服有 19 笔商城支付匹配到库存扣减，`num` 与原始差值逐笔一致，例如 `999` 对 `999`。活动报表的商品归类沿用原 SQL 的繁体商品维表 `ta_dim.dim_18_0_52801`。

[韩服活动现金与晶钻消耗汇总](trino/cs_act/cs_kr_act_cash_gem_spend_summary_obt.sql)

### 8.3 繁体 CBT 日报约定

繁体 CBT 日报使用 App 18 数据，并通常排除 `internal_users`、`is_windows`、`is_water`。活跃和玩法渗透率按 `#account_id` 去重；新手引导用 `#distinct_id` 回溯创角当日；`daily_role_snapshot` 的业务归属日为快照日期减一天。正式服日报同样使用 App 18，需限定正式运营的日期与 cohort，并核验快照日期和用户粒度。

主线进度报告采用“进入更高关卡”作为推进代理，不把重复挑战直接认定为失败；Boss 失败仍仅能按回到同小节第 1 关的行为代理识别。

### 8.4 角色战力：战斗观测值与按键回放

- **默认实测口径**：`battle_start.battlepower` 是该次战斗开始的观测值，不是官方日终快照。按版本 × `server_id` × 完整角色 `#account_id` 匹配；不要以 FC ID、`#user_id` 或裸角色 ID 跨服代替。先锁定当日最后一条 `battle_start` 再验值；空、非有限、非正或末次并列冲突时留空，不用更早的有效战斗补洞。
- **用户指定的双源比较（2026-11-27）**：同一角色日比较上述当日末次战斗观测值，与 `card_battlepower.a_rst[*]` 内每个 `key` 的最后一个 `after` 的和；两边有效取较大，相等标为相等，只有一边有效取该边，两边无效则 `NULL`。这只是用于本次开服竞技场对比及显式选择该口径的分析，不替代默认实测口径，也不代表游戏官方总战力。`card_battlepower.battlepower` 顶层样本和角色 ID 重合，不参与计算；不累加 `diff`，不使用任何历史 `MAX`（也不加总各键独立历史峰值）。
- **回放和时间**：`a_rst` 已核实字段顺序为 `after,before,diff,id,key,name`；只以非空 `key` 原值分组，从不早于同服开服与该角色观测创角起回放，到较早的次日零点或冻结截止之前（均为不含的上界）。当天未更新的键可沿用此前末次，战斗观测不可跨日沿用。先按 `#event_time` 排序，同刻再按 `#server_time`（NULL 在后）；两者仍相同且值冲突不靠事件 ID 或数组位置强行排序，同值重复只算一次。键的末次有限非负值有效，真实 `0` 保留；末次坏值或冲突不回退，任一已观测键不合法、出现无法归键的卡片记录（含空数组）或没有任何已知键时，卡片侧留空。不用已知键数假定完整业务覆盖；保留观测时间、键数和异常诊断以便核对。
- **本次三版本日期与区服**：沿用前版 73 服开服自然日为 D1（D2、D3 按自然日顺延），统一按北京时间 UTC+8 定日；韩国 App 24 原事件时间为 KST（UTC+9），先减一小时再按日匹配，分区保留原 KST 相邻日；繁体 CBT（自 2026-07-29，限前版 D1–D3）与正式 OBT（自 2026-10-14）用 App 18 原 UTC+8，均 `data_transfer IS DISTINCT FROM 'shin-sg-obt'`。本次观察截止固定为 2026-11-27 19:02:22（北京）；当天只到截止前，尚未到达的日期留空。两种战力只能在同版本、同服务器、同角色比较。
- **排名和分母**：冻结前版同日本服 `pvp_chapter` `zonetype=0` 的末次 `rank_after` 重排前 10，同批角色计算当日均值和最大，只用有效值、标明样本数，不以第 11 名补位，不改变现金数据。竞技场名单是日志重排，不是官方榜单；卡片回放与战斗观测时点不同，其差异也不是对官方真值的误差。

繁体 OBT 单角色日查询：[cs_tc_user_battlepower_by_day.sql](trino/cs_kpi/cs_tc_user_battlepower_by_day.sql)。它只查指定角色、不做标签排除，不复用旧竞技场 SQL 中未实测的卡片取值方案。

## 9. 参考 SQL

- [双区域 CBT KPI 汇总](trino/cs_kpi/01_cbt_kpi_summary.sql)
- [SG 用户 KPI](trino/cs_kpi/cs_sg_user_kpi_stats.sql)
- [TC 小时累计 KPI](trino/cs_kpi/cs_tc_user_kpi_hourly_cumulative_stats.sql)
- [TC 用户与 `fcsdk_info` 档案](trino/cs_kpi/cs_tc_users_profile.sql)
- [SG 广告日统计](trino/cs_ad/cs_sg_ad_daily_stats.sql)
- [双区域新手引导对比](trino/cs_act/02_novice_guide_comparison.sql)
- [TC 玩法渗透](trino/cs_play/cs_tc_play_stage_penetration_stats.sql)
- [TC 商店购买](trino/cs_act/cs_tc_act_shop_purchase_stats.sql)
- [TC 账号搜索与 `fcsdk_info`](trino/cs_search/cs_tc_search_user_by_rolename.sql)

## 10. 查询前检查清单

- [ ] 已确认目标版本与区域：新加坡 OBT 使用 App 18 且限定 `data_transfer = 'shin-sg-obt'`；小新CBT / 小新繁体正式服使用 App 18 并排除该批次，再明确阶段日期与 cohort。App 13 仅作原项目历史参考。
- [ ] 来源过滤已覆盖全部事件扫描、创角 cohort 和身份映射；排除 SG 时使用保留 NULL 的条件。
- [ ] 事件表和标签表后缀一致。
- [ ] 活跃/新增/付费是否分别使用 `login`、`new_role`、`charge`，没有误用 `NUU`。
- [ ] 新增是否排除了 `new_role` 前的临时用户。
- [ ] 引导、广告等客户端事件是否通过可靠的 `#distinct_id` 映射回账号；小新繁体 OBT 是否映射到 `fc_id`。
- [ ] 繁体 App 18 收入是否使用 `pay_amount / ta_exchange`，SG 是否避免重复换算 `pay_amount_usd`。
- [ ] 是否排除 `sandbox` 和 `is_freebuy`，并明确三类内部标签的处理范围。
- [ ] `fcsdk_info` 提取是否使用最新非空记录、JSON 优先和 regex 兜底，并对邮箱脱敏。
- [ ] 角色快照、阶段、资源事件是否按正确字段和粒度关联。

## 11. SQL 目录

查询按引擎和主题组织，`trino/` 根目录不再直接放 SQL。

| 目录                                            | 内容                                                       |
| ----------------------------------------------- | ---------------------------------------------------------- |
| [trino/cs_act/](trino/cs_act/)                   | 活动、限时伙伴／坐骑／技能／玩具抽卡、派对、幸运礼盒及兑换 |
| [trino/cs_ad/](trino/cs_ad/)                     | 广告行为及留存                                             |
| [trino/cs_char/](trino/cs_char/)                 | 角色、坐骑、伙伴及养成                                     |
| [trino/cs_kpi/](trino/cs_kpi/)                   | KPI、付费、用户画像、留存及 LTV                            |
| [trino/cs_play/](trino/cs_play/)                 | 玩法、关卡及卡点                                           |
| [trino/cs_questionaire/](trino/cs_questionaire/) | 问卷关联分析                                               |

服务器开服首日 cohort LTV 查询：[`cs_tc_server_open_day_cohort_ltv.sql`](trino/cs_kpi/cs_tc_server_open_day_cohort_ltv.sql)。原位于 `fivecross-analysis-cases/crayon_shinchan/tc_obt_server_ltv_20261016/sql/server_open_day_cohort_ltv.sql`，2026-11-04 更名迁入，文件内容未改动。

2026-11-04 的目录整理将 13 个根目录散落查询归入活动、KPI 和玩法目录，路径调整时已校验 SHA256 一致，未改变各查询的参数、数据源和筛选口径。迁移后的数据源和来源隔离以本文第 1 节为准；复用历史 SQL 时仍需检查实际表名与筛选条件。
