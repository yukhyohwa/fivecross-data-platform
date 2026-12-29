# Query-first acceptance report

Historical acceptance record. The ThinkingData IDE probes below predate the migration to AE CLI. The maintained front-end checks are under `tests/`.

## 2026-12-05 数数验收

- 韩国蜡笔小新项目 24 通过自然语言收入查询、UTC+9 参数、异步导出、CSV 校验和浏览器结果展示。
- 数数中国项目 4 通过常量探针、`ta.v_event_4` 单日登录聚合、服务端 SQL ID 关联和全量 CSV 下载。

验收范围限于上述两个项目及列出的查询场景。

## Executed checks

- `.venv/Scripts/python.exe -B -m unittest discover -s tests -v`: **16 tests, 15 passed, one Windows symlink-permission skip**. Windows junction rejection passes. Receipt: `verification/query-tests.txt`.
- Negative SQL tests reject writes, stacked statements, writable CTEs, INTO, locks, filesystem/network table functions, arbitrary functions, catalog traversal and arbitrary input paths. Local CSV/gzip/Parquet/SQLite aggregation, empty results, failed runs, cap failure, CSV checksum readback, validation gate, method-only export and tamper rejection pass against actual local worker processes.
- Real backup aggregate over `inventory/slam_dunk_gl_63002013/historical_user_lists/europe/odps_independent_count.csv`: SQL returned one backup row, summed `role_rows=448124`, `unique_accounts=434595`. Independent Python CSV/Decimal aggregation matched every field. These are **historical backup values**, not fresh cloud population counts. Run: `586b8c5bd5e2463cb4471f3e3e161538`; receipt: `verification/local-reconciliation.json`.
- Browser acceptance via harness-owned Chromium: default query view, source/region/project controls, real backup submission, completed result table, CSV download, explicit user-validation controls and catalog navigation all pass with no JavaScript errors. Latest receipt: `verification/ui-acceptance.json`; screenshot: `verification/query-ui.png`; downloaded readback: `verification/ui-result.csv`. Run `.venv/Scripts/python.exe -B tests/browser_acceptance.py` against the server.
- Screenshot was visually inspected after alignment fixes: labels and checkbox align, no visible overlap/clipping.
- Existing catalog retains 10,155 assets; old task `719b33e988314cb0bd7b494c1cd4cc47` remains readable. This does not certify backup completeness.
- Method promotion tests use disposable fixture runs and a clearly labelled fixture reviewer. **No real run was marked user-validated and no real case was promoted on the user's behalf.**

## Actual cloud probes (not mocks)

Only `SELECT 1 AS probe` was submitted; no large production scans.

| Source | Region / project | Observed result |
| --- | --- | --- |
| ODPS | china / g13001230 | Completed, one row `probe=1`; run `0a1984d074ae4d53963098585915ce03` |
| ODPS | global / dm_platform | Not separately re-probed: overseas display is closed; uses the same ODPS connector and read-only safety path as the verified China route |
| Hologres | china / online | Failed, `OperationalError`; run `de9b660e2bfd46a7bd8a41314ba817d0` |
| Hologres | global / online | Failed, `OperationalError`; run `b5a6070270cf40d98a33cc8b9545ba6d` |
| ThinkingData | china / configured IDE -1 | Isolated browser attempt timed out; headed retry also failed; latest run `b27f59be00884182aa3a99bfb7119a54` |
| ThinkingData | global / configured IDE -1 | Isolated browser attempt timed out; headed retry also failed; latest run `c2323f0528034eaf8913be76358d29de` |

Receipts: `verification/query-probes.json`, `verification/ta-retry.json`, and each `workspace/adhoc/runs/<id>/receipt.json`. Provider error payloads are deliberately suppressed, so do not infer a more specific Hologres/TA cause than the observed exception class. These sources are implemented but **not live-proven**. Existing system Edge/Chrome automation could not start; the harness-owned testing Chromium binary does start. Its package download timed out, so an already-installed testing binary distribution was copied into `.venv` without any user profile or credentials.

## External write boundary

All commands/edits for this iteration target Harness. External connector source/config files were read only. No external code was imported/executed; no external client cache/session/output was used. Dependencies and testing-browser binaries are under Harness `.venv`; worker runtime directories are under Harness `.harness`.

Rechecked the old baseline's 7,612 adhoc, 537 SQL-library, 6,813 case, 1,573 backup and 2,122 platform entries using file size/mtime. **Do not claim the external baseline is unchanged:**

- `fivecross-sql-lib/games/crayon_shinchan/GAME_LOGIC_RULES.md` differs from the baseline (19,394 → 22,028 bytes). This iteration never wrote that file; it appears to be an independent concurrent change and was not restored or modified.
- The old `fivecross-data-platform/NUL` baseline recorded the Windows device stat `(0,0)`, not the literal file. Extended-path stat finds the literal file; this entry is not comparable, not evidence of a new Harness write.
- No other baseline-file changes/removals were observed. This check makes no added-file or byte-hash claim. Receipt: `verification/query-external-comparison.json`; the boundary check intentionally exits nonzero while the independent SQL-library change remains.

## Remaining constraints

- Hologres connectivity/TLS/credentials and TA IDE authentication/readiness still need operator follow-up; overseas ODPS does not require a separate probe because its display is closed and its connector logic is shared with the verified China route. No fake cloud data replaces live results.
- Conservative SQL function allowlisting and the 128 MiB local input bound deliberately limit interactive queries. Complex vendor macros/UDFs are not silently executed.
- Cases contain user-authored method fields only; users must not paste personal datasets, credentials or current report conclusions into them. External installation is not performed.
- Validation is a single-user attestation, not a cryptographically authenticated approval service. Completion, business verification and source completeness remain separate states.
- Source size/mtime checks do not provide atomic snapshots of concurrently edited files; cloud jobs may outlive a disconnected client despite local timeout cancellation.
- No commit, push, scheduled job or old-platform restart was performed.
