# 新三国志（New Three Kingdoms）数据逻辑规则

## 项目路由

| 平台 | 项目 / 产品标识 | 常用主键 |
|---|---|---|
| ThinkingData / Trino | 共享 TA 项目 `19`；游戏产品 ID `65002004` | `#account_id` / `lcm_id` |
| MaxCompute | App ID `65002004`；部分历史共享逻辑涉及 `15002011`，使用前必须按表核验 | `lcm_id` |

共享 TA 项目 19 中，以下任一字段识别为新三国：

```sql
applicationid = '65002004'
OR productid = '65002004'
OR regexp_extract(lcxproductid, 'g(\d+)', 1) = '65002004'
OR substring(affcode, -8) = '65002004'
OR regexp_extract(json_extract_scalar(CAST(payload AS JSON), '$.productid'), 'g(\d+)', 1) = '65002004'
```

## 数据规则

- MaxCompute 充值明细通常位于 `dm_platform.daily_lcx_user_purchase`。
- 账号映射通过 `dm_platform.lcx_user_info` 将 `lid`、`did` 关联到 `lcm_id`。
- TA 数据可能混用 `#account_id` 与 `lcm_id`；跨事件查询前应验证并统一为字符串主键。
- 与圣斗士等游戏共用项目或研发逻辑时，必须先按产品 ID 分流，不能直接统计整个项目 19。

## 查询前检查

- [ ] 已按产品 ID `65002004` 隔离新三国数据。
- [ ] 已确认当前查询的物理表与实际 MaxCompute App ID。
- [ ] 已确认账号映射、充值明细表、测试订单和汇率口径。
