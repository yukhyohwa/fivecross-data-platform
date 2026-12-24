# 队长小翼（Captain Tsubasa）数据逻辑规则

统一中文名为“队长小翼”，区域为全球。完整清单见[游戏与数据源对照表](../../DATA_SOURCES.md)：数数海外使用 `ta.v_event_19` 并按产品 ID `65002005` 隔离；阿里云海外与本地备份均登记产品 ID `65002005`，使用备份时需另行确认数据覆盖日期。

## 项目路由

| 平台 | 项目 / 产品标识 | 常用主键 |
|---|---|---|
| ThinkingData / Trino | 共享 TA 项目 `19`；游戏产品 ID `65002005` | `#account_id` / `lcm_id` |
| MaxCompute | App ID `65002005` | `lcm_id` |

共享 TA 项目 19 中，以下任一字段识别为队长小翼：

```sql
applicationid = '65002005'
OR productid = '65002005'
OR regexp_extract(lcxproductid, 'g(\d+)', 1) = '65002005'
OR substring(affcode, -8) = '65002005'
OR regexp_extract(json_extract_scalar(CAST(payload AS JSON), '$.productid'), 'g(\d+)', 1) = '65002005'
```

- TA 查询必须先按产品 ID 分流，不能直接统计共享项目 19 的全部事件。
- MaxCompute 查询应使用 App ID `65002005` 或对应 `g65002005` 游戏表。
- 跨平台结果应分别聚合后，再通过已验证的账号映射合并。

## 查询前检查

- [ ] 已按产品 ID `65002005` 隔离队长小翼数据。
- [ ] 已确认平台、主键、事件定义和金额单位。
- [ ] 已明确测试用户、沙盒订单和汇率处理。
