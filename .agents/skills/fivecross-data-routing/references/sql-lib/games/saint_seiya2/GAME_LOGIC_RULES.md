# 圣斗士星矢 2 数据逻辑规则

## 项目路由

圣斗士星矢 2 在共享 TA 项目 `19` 中包含两个产品区域：

| 区域 | 产品标识 | MaxCompute 游戏表 / App | 常用主键 |
|---|---|---|---|
| TC / 台湾 | `23000113` 或 `seiya30tw` | `g23000113` / `23000113` | `lcm_id` |
| SEA | `60000001` | `g60000001` / `60000001` | `lcm_id` |

识别时应同时检查 `applicationid`、`productid`、`lcxproductid`、`affcode` 和 `payload.productid`。TC 的文本标识 `seiya30tw` 也必须纳入：

```sql
CASE
  WHEN applicationid IN ('23000113', 'seiya30tw')
    OR productid IN ('23000113', 'seiya30tw')
    OR regexp_extract(lcxproductid, 'g(\d+)', 1) = '23000113'
    OR substring(affcode, -8) = '23000113'
    OR regexp_extract(json_extract_scalar(CAST(payload AS JSON), '$.productid'), 'g(\d+)', 1) IN ('23000113', 'seiya30tw')
  THEN 'TC'
  WHEN applicationid = '60000001'
    OR productid = '60000001'
    OR regexp_extract(lcxproductid, 'g(\d+)', 1) = '60000001'
    OR substring(affcode, -8) = '60000001'
    OR regexp_extract(json_extract_scalar(CAST(payload AS JSON), '$.productid'), 'g(\d+)', 1) = '60000001'
  THEN 'SEA'
END
```

- 共享项目 19 必须先按产品和区域分流。
- TA 数据可能混用 `#account_id` 与 `lcm_id`；跨事件关联前需验证身份字段。
- 本目录已有游戏识别 SQL，应优先复用并与实际 schema 核验。

## 查询前检查

- [ ] 已区分 TC (`23000113` / `seiya30tw`) 与 SEA (`60000001`)。
- [ ] 已确认每类事件可用的产品标识字段。
- [ ] 已确认账号映射、测试订单和收入换算口径。
