# 游戏规则快照索引

同步时间：2026-12-03T17:00:47+08:00（北京时间）。

内容版本：`9b22c46a7ced`；源仓库 HEAD：`230b260fd3a07502b745227abf6abbc98e25e890`。

来源：`C:\Users\5xgames\Desktop\github\fivecross-sql-lib`。共 10 份规则，另附 README 与数据源对照表。

这是原文件的逐字节副本，不是单独注册的 Skill。版本及时间记录在本索引和 rules-manifest.json，原文件内容保持不变。

| 文档 | 源文件修改时间（北京时间） | 最近 Git 提交 | 未提交修改 | SHA-256 前12位 |
|---|---|---|---|---|
| [README.md](sql-lib/README.md) | 2026-11-19T11:05:47+08:00 | `230b260fd3a0` | 无 | `9b289308bd01` |
| [DATA_SOURCES.md](sql-lib/DATA_SOURCES.md) | 2026-11-10T13:26:03+08:00 | `ef1818a564f2` | 无 | `74c888d3c2be` |
| [games/captain_tsubasa/GAME_LOGIC_RULES.md](sql-lib/games/captain_tsubasa/GAME_LOGIC_RULES.md) | 2026-11-10T13:21:38+08:00 | `ef1818a564f2` | 无 | `813b2983a9f5` |
| [games/crayon_shinchan/GAME_LOGIC_RULES.md](sql-lib/games/crayon_shinchan/GAME_LOGIC_RULES.md) | 2026-11-27T20:11:38+08:00 | `230b260fd3a0` | 无 | `bf095370589b` |
| [games/GAME_LOGIC_RULES.md](sql-lib/games/GAME_LOGIC_RULES.md) | 2026-11-10T13:21:38+08:00 | `ef1818a564f2` | 无 | `dd495f7baa89` |
| [games/jump_assemble/GAME_LOGIC_RULES.md](sql-lib/games/jump_assemble/GAME_LOGIC_RULES.md) | 2026-10-21T15:50:19+08:00 | `c9fa57749534` | 无 | `69b16ddc3abe` |
| [games/kurokos_basketball/GAME_LOGIC_RULES.md](sql-lib/games/kurokos_basketball/GAME_LOGIC_RULES.md) | 2026-08-12T14:57:27+08:00 | `bb7ff986dd7f` | 无 | `0b1d0dee63e1` |
| [games/new_three_kingdoms/GAME_LOGIC_RULES.md](sql-lib/games/new_three_kingdoms/GAME_LOGIC_RULES.md) | 2026-08-21T16:53:59+08:00 | `30cc6b2c56f5` | 无 | `42d226822fae` |
| [games/saint_seiya2/GAME_LOGIC_RULES.md](sql-lib/games/saint_seiya2/GAME_LOGIC_RULES.md) | 2026-08-21T16:53:59+08:00 | `30cc6b2c56f5` | 无 | `d8270b70c86a` |
| [games/saint_seiya3/GAME_LOGIC_RULES.md](sql-lib/games/saint_seiya3/GAME_LOGIC_RULES.md) | 2026-08-21T16:53:59+08:00 | `30cc6b2c56f5` | 无 | `cf744ead3674` |
| [games/slam_dunk/GAME_LOGIC_RULES.md](sql-lib/games/slam_dunk/GAME_LOGIC_RULES.md) | 2026-08-18T13:03:16+08:00 | `748db712a0c4` | 无 | `c32a74a0381a` |
| [games/street_rivals/GAME_LOGIC_RULES.md](sql-lib/games/street_rivals/GAME_LOGIC_RULES.md) | 2026-10-27T11:31:55+08:00 | `c74c6f22507e` | 无 | `2cece44a4c25` |

更新原件后运行：

```powershell
cd C:\Users\5xgames\Desktop\github\thinkingdata-cli
python .\skills\fivecross-data-routing\scripts\sync_game_rules.py --check
python .\skills\fivecross-data-routing\scripts\sync_game_rules.py
```

源仓库仍是维护入口；不要直接编辑快照。--check 只检查内容，存在新增、修改或删除时返回退出码 1。同步会保护手工修改过的副本；源文件删除时保留旧副本并在清单标记为过期，不再列入当前索引。

只复制规则与两个入口文档，未复制 SQL、维表或其他附件。文档中的这类链接请到源仓库相同相对路径读取。
