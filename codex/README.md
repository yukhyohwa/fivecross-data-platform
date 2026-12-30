# Codex 查询接入

Codex 通过 [codex-query.ps1](./codex-query.ps1) 检索平台资料、提交只读 SQL、读取结果并进行分析。平台负责执行和留档，网页「查询记录」可按 `[Codex]` 或问题摘要搜索。

## Codex Skill

[fivecross-platform-query / SKILL.md](C:/Users/5xgames/.agents/skills/fivecross-platform-query/SKILL.md)

```text
C:\Users\5xgames\.agents\skills\fivecross-platform-query\SKILL.md
```

Skill 安装在本机 Codex 的用户级目录。它说明如何核对数据源、选择业务口径、提交查询和记录引用。

## 查询与留档

启动平台后，在仓库根目录运行。脚本默认连接本机端口 `8770`。

```powershell
& .\codex\codex-query.ps1 sources
& .\codex\codex-query.ps1 retrieve -Game slam_dunk -Version kr -Category payment
& .\codex\codex-query.ps1 run -Source thinkingdata -Region global -Project 22 -Game slam_dunk -Version kr -Category payment -SqlFile .\query.sql -Title '灌篮高手韩国 12 月收入' -MetadataFile .\query-context.json
& .\codex\codex-query.ps1 status -Id '运行ID' -IncludeExternalContext
& .\codex\codex-query.ps1 result -Id '运行ID'
```

`-MetadataFile` 可省略。使用 UTF-8 JSON，填写必填的 `task_id` 和 `question`，可附上 `scope` 和 `references`。一个问题拆成多条查询时，共用同一任务 ID。每条引用包含资料路径，可附 SHA-256。

```json
{
  "task_id": "kr-revenue-2026-12",
  "question": "查询所有韩国项目的 12 月收入",
  "scope": "灌篮高手韩国，2026-12-01 至 2026-12-29，现金充值折算 USD",
  "references": [
    {"path": "workspace/manual-sql/overseas-kpi-2026-12/22_monthly_kpi.sql"}
  ]
}
```

查询 SQL、结果和回执按运行 ID 保存于 `workspace/adhoc/runs/<运行ID>/`。提交的上下文保存在同一目录的 `run.json` 和平台记录库中。已有历史记录保留原内容。

## 相关改动

| 文件 | 用途 |
| --- | --- |
| [codex-query.ps1](./codex-query.ps1) | 读取可选元数据文件，按需读取已保存的查询上下文。 |
| [harness/query.py](../harness/query.py) | 校验并随运行记录保存 `external_context`。 |
| [harness/core.py](../harness/core.py) | 保持查询历史列表的原有响应结构。 |
| [harness/server.py](../harness/server.py) | 通过 `GET /api/runs/{id}?include=external_context` 显式返回上下文。 |
| [docs/api-contract.md](../docs/api-contract.md) | 记录请求字段和兼容行为。 |

旧请求、查询提交响应、历史列表和默认详情沿用原有接口结构。更新后端后，正在运行的服务需要重新启动以加载改动。网页暂无按任务聚合和自动预填知识提炼草稿的功能。
