# 游戏与数据源对照表

本表根据用户于 2026-11-10 提供的数据库列表整理，统一数据源名称、游戏中文名与区域名称。原始名称保留用于匹配后台；事件表统一写为 `ta.v_event_N`。本次仅整理配置说明，未连接数据库验证可用性。

## 命名与使用规则

- 数据源统一称为：**数数中国**、**数数海外**、**阿里云中国**、**阿里云海外**、**本地备份**。数数对应 ThinkingData / Trino；阿里云查询的具体引擎、项目和连接沿用现有配置，不能仅凭产品 ID 推定。
- 游戏显示名使用中文，区域统一为中国大陆、台湾、日本、韩国、东南亚、全球；台湾与东南亚必须分开，不能因共用事件表合并为同一产品。
- `ta.v_event_N` 中的 `N` 是数数项目编号；八位数字是产品 / App ID，两者不是同一种标识。跨数据源定位必须同时确认数据源、游戏、区域和版本。
- 本地备份与阿里云海外的产品清单相同，但连接位置和数据时效不同；使用备份前需核实备份日期、覆盖范围和实际表结构。
- 本表是本次提供清单的统一入口，不代表穷尽全部历史数据源。例如仓库已记录的小新新加坡 App 13、Jump CBT 原项目 16，仍按对应游戏规则使用。
- 路由与标识以本表及后续用户校正为准；事件、身份、收入与历史阶段口径仍查阅各游戏的 `GAME_LOGIC_RULES.md`。旧 SQL 文件名或注释与路由不符时，先核对实际过滤条件，不能直接沿用。

## 数数中国（1 项）

| 统一中文名 | 原始名称 | 区域 | 事件表 | 游戏目录 |
|---|---|---|---|---|
| 漫画群星：大集结 | Jump Assemble 中国 | 中国大陆 | `ta.v_event_4` | [jump_assemble](games/jump_assemble/) |

## 数数海外（16 项）

| 统一中文名 | 原始名称 | 区域 | 事件表 | 游戏目录 / 说明 |
|---|---|---|---|---|
| 调试项目 | Debug | 未指定 | `ta.v_event_1` | 调试用途，不归入正式游戏 |
| 蜡笔小新 | Crayon Shin-chan TW | 台湾 | `ta.v_event_18` | [crayon_shinchan](games/crayon_shinchan/)；CBT 与正式服按阶段区分 ;含新加坡OB数据|
| 蜡笔小新 | Crayon Shin-chan KR | 韩国 | `ta.v_event_24` | [crayon_shinchan](games/crayon_shinchan/) |
| 乌龙派出所 | 乌龙派出所 | 未指定 | `ta.v_event_25` | [kochikame](games/kochikame/) |
| 街头篮球 | Street Rivals | 日本（沿用现有游戏规则） | `ta.v_event_5` | [street_rivals](games/street_rivals/)；中文名沿用仓库现有称呼 |
| 黑子的篮球 | Kuroko TW | 台湾 | `ta.v_event_10` | [kurokos_basketball](games/kurokos_basketball/) |
| 黑子的篮球 | Kuroko JP | 日本 | `ta.v_event_9` | [kurokos_basketball](games/kurokos_basketball/) |
| 黑子的篮球 | Kuroko KR | 韩国 | `ta.v_event_12` | [kurokos_basketball](games/kurokos_basketball/) |
| 灌篮高手 | Slam Dunk TW | 台湾 | `ta.v_event_20` | [slam_dunk](games/slam_dunk/) |
| 灌篮高手 | Slam Dunk GL | 全球 | `ta.v_event_21` | [slam_dunk](games/slam_dunk/) |
| 灌篮高手 | Slam Dunk KR | 韩国 | `ta.v_event_22` | [slam_dunk](games/slam_dunk/) |
| 漫画群星：大集结 | Jump Assemble TW | 台湾 | `ta.v_event_23` | [jump_assemble](games/jump_assemble/)；3v3 项目，含迁移后的 CBT 数据 |
| 圣斗士星矢 2 | Saint Seiya TW | 台湾 | `ta.v_event_19` | [saint_seiya2](games/saint_seiya2/)；产品 ID `23000113` |
| 圣斗士星矢 2 | Saint Seiya SEA | 东南亚 | `ta.v_event_19` | [saint_seiya2](games/saint_seiya2/)；产品 ID `60000001` |
| 新三国志 | Three Kingdoms | 全球 | `ta.v_event_19` | [new_three_kingdoms](games/new_three_kingdoms/)；产品 ID `65002004` |
| 队长小翼 | Captain Tsubasa | 全球 | `ta.v_event_19` | [captain_tsubasa](games/captain_tsubasa/)；产品 ID `65002005` |

### 共享项目 19 的隔离

`ta.v_event_19` 同时承载上述四个产品，查询必须先按产品和区域过滤，不能把整张表当作单一游戏。识别字段可能包括 `applicationid`、`productid`、`lcxproductid`、`affcode` 和 `payload.productid`；需按实际事件字段及游戏规则选择。圣斗士星矢 2 台湾还存在文本标识 `seiya30tw`。

详见 [圣斗士星矢 2](games/saint_seiya2/GAME_LOGIC_RULES.md)、[新三国志](games/new_three_kingdoms/GAME_LOGIC_RULES.md)和[队长小翼](games/captain_tsubasa/GAME_LOGIC_RULES.md)的项目路由。

## 阿里云中国（8 项）

| 产品 / App ID | 统一中文名 | 原始名称 | 区域 | 游戏目录 / 说明 |
|---|---|---|---|---|
| `13002008` | 死神 2 | 死神2[简] | 中国大陆 | 暂无对应游戏目录 |
| `12000128` | 航海王 | 航海王[简] | 中国大陆 | [one_piece](games/one_piece/) |
| `10000001` | 圣斗士星矢 2 | 圣斗士星矢2[简] | 中国大陆 | [saint_seiya2](games/saint_seiya2/) |
| `13002010` | 灌篮高手 2 | 灌篮高手2[简] | 中国大陆 | 与海外“灌篮高手”保留版本名称差异；目录暂不指定 |
| `13001230` | 敢达决战 | 敢达决战[简] | 中国大陆 | 暂无对应游戏目录 |
| `15002011` | 圣斗士星矢 3 | 圣斗士星矢3[简体] | 中国大陆 | [saint_seiya3](games/saint_seiya3/) |
| `13002023` | 足球小将 | 足球小将[简] | 中国大陆 | 与海外“队长小翼”保留地区名称差异；目录暂不指定 |
| `15002003` | 漫画群星：大集结 | 漫画群星：大集结[简] | 中国大陆 | [jump_assemble](games/jump_assemble/) |

## 阿里云海外（8 项）与本地备份（8 项）

两套数据源分别具有以下完整清单。产品 ID 相同表示产品相同，不表示数据库连接、表结构、数据覆盖日期或记录数量相同。

| 产品 / App ID | 统一中文名 | 原始名称 | 区域 / 版本 | 游戏目录 |
|---|---|---|---|---|
| `23000113` | 圣斗士星矢 2 | 圣斗士星矢 2 台湾 | 台湾 | [saint_seiya2](games/saint_seiya2/) |
| `23002013` | 灌篮高手 | 灌篮高手台湾 | 台湾 | [slam_dunk](games/slam_dunk/) |
| `33002013` | 灌篮高手 | 灌篮高手韩国 | 韩国 | [slam_dunk](games/slam_dunk/) |
| `60000001` | 圣斗士星矢 2 | 圣斗士星矢 2 东南亚 | 东南亚 | [saint_seiya2](games/saint_seiya2/) |
| `63002013` | 灌篮高手 | 灌篮高手全球 | 全球 | [slam_dunk](games/slam_dunk/) |
| `65002004` | 新三国志 | 新三国志全球 | 全球 | [new_three_kingdoms](games/new_three_kingdoms/) |
| `65002005` | 队长小翼 | 队长小翼全球 | 全球 | [captain_tsubasa](games/captain_tsubasa/) |
| `65002007` | Jump Assemble（早期 MOBA） | Jump 早期 MOBA | 早期 MOBA；区域未指定 | [jump_assemble](games/jump_assemble/)；与当前 3v3 版本分开 |

本次共登记 41 个“数据源 × 项目 / 产品”条目：数数中国 1 项、数数海外 16 项、阿里云中国 8 项、阿里云海外 8 项、本地备份 8 项。该数量不是独立游戏数，也不是物理数据库或事件表的去重数量。
