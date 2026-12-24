# 01 KPI 与留存/LTV 口径

> 来源：hlhy `knowledge/docs/KPI口径大全.md`（SHA 见 MANIFEST）。TA 依据：`fivecross-sql-lib/games/GAME_LOGIC_RULES.md`、`crayon_shinchan/GAME_LOGIC_RULES.md`。

## 可迁移的方法

1. **留存/LTV 编号 off-by-one**：N=1 为注册/创角当日（当日留存恒 100%，不作留存指标汇报）；次日留存 N=2、7 日留存 N=7。复述与 SQL 都不得差一天。
2. **观察期处理：根据指令处理, 区分成熟与不成熟**。
3. **人日 ≠ 人数**：按日求和的活跃是“人日”，均值只能叫“日均活跃”；不得把加权平均说成简单平均。
4. **sum/mean 陷阱**：`sum(x)/mean(y) = K·sum(x)/sum(y)`（K=期数）；跨 30 天直接除均值会把 ARPU/ARPPU 放大 30 倍。
5. **口径随文件走**：导出工作簿首页恒为“参数与口径”，观察期留空等前提必须跟着交付物。

## 数数(TA)侧对应口径

- 队列锚点：小新以 `new_role` 或匹配版本的 `fixed_regdate` 为新增/注册锚点；**小新没有 `NUU` 事件**，不得用 NUU 做新增或活跃。
- 活跃事件：小新为 `login`；其他游戏事件名以各自 `GAME_LOGIC_RULES.md` 为准（不能假定 login/new_role/charge 通用）。
- 粒度：账号指标按目标粒度去重（小新繁体 OBT 客户端事件需 `#distinct_id → fc_id` 映射后再按 `fc_id` 去重）；`#user_id`/`#account_id`/`lid` 不是同一粒度。
- 比率除零：Trino 用 `TRY(a/b)` 或 `a/NULLIF(b,0)`。
- 收入币种见 02 篇；LTV 金额币种必须标注。
