# 灌篮高手韩国数数收入参考

适用范围为灌篮高手韩国正式服，数数海外项目 22，事件表 `ta.v_event_22`。参考 SQL 来源为 `fivecross-sql-lib/games/slam_dunk/trino/sd_gl_tc_kr_rev_monthly_revenue_by_channel.sql` 中读取韩国项目的查询分支。下列口径来自该项目的参考 SQL，线上字段结构仍以实际查询为准。

- 充值事件使用 `"$part_event" = 'PURCHASE'`。从 `CAST(payload AS JSON)` 中用 `JSON_EXTRACT_SCALAR` 读取 `$.curamt`（原币金额，转为 DOUBLE）、`$.cur`（原币币种）和 `$.validationtype`（校验类型）。排除 `SANDBOX_RECEIPT`，仅纳入金额大于零的记录。
- 参考月报将收入换算为 CNY，按事件分区日和原币币种关联 `ta_dim.ta_exchange`。如需统一为其他币种，以查询要求为准。跨项目比较应标明币种和有效覆盖区间。
