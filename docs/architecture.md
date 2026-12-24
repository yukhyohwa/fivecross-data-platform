# Architecture

## Module responsibility and dependency direction

| Area | Files/folder | Owns | Must not contain |
|---|---|---|---|
| Query lifecycle | `harness/query.py`, `harness/worker.py` | validation, Adhoc records, worker handoff, fresh result verification | provider credentials, prompt policy, external repository writes |
| AI domain | `harness/ai.py`, `frontend/src/components/settings/` | route/context approval, SQL generation/revision, env-backed provider call | API keys in JSON/SQLite/frontend, business execution, whole files |
| Connectors | `harness/connectors.py`, `harness/connectors/` | local DuckDB, Aliyun, ThinkingData CLI argv execution and bounded artifacts | shell strings, external CLI output dirs, silent fallback |
| Knowledge | `harness/knowledge.py`, `.harness/knowledge/`, `frontend/src/components/knowledge/` | four-layer sync, sanitization, manifests, provenance, layer filtering | credentials, raw results, case non-README files, SQL in methodology |
| Storage | `harness/core.py`, `.harness/catalog.sqlite3`, `workspace/` | catalog metadata, managed run/case/promotion artifacts | external source mutation, secrets, provider caches |
| Dashboard | `harness/dashboards.py`, `frontend/src/components/dashboard/` | saved queries, viz config, manual/daily refresh scheduling, SVG charts | new chart dependencies, bypassing SQL/routing gates on refresh |
| API | `harness/server.py`, `frontend/src/services/api.ts` | loopback JSON API, typed client boundary and disclosure/citations | direct provider calls from components, hidden routing, secret values |
| React frontend | `frontend/src/`, `frontend/dist/` | Layout, central UI state, query workspaces, responsive presentation | connector calls, credential storage, business routing |

Dependency direction is `frontend/src → API(server) → (AI, Query, Retrieval) → (Knowledge, Connectors) → Core storage`; `Knowledge` and `Connectors` never depend on the UI. `frontend/dist` is the only served frontend; a missing build is an explicit installation error. External repositories are read-only inputs. `thinkingdata-cli` is invoked as an executable boundary; its `.ae-cli`, credentials, output and results never enter Harness.

## Provider routing

| Route | Adapter | Required reference |
|---|---|---|
| ThinkingData overseas | `thinkingdata-cli` | explicit `THINKINGDATA_PROJECT_ID`; async submit/wait/resume artifacts under the Harness run |
| ThinkingData China | `thinkingdata-cli` | `chinaHost` in the shared sibling `ae.config.json`; native CLI auth; async submit/wait artifacts under the Harness run |
| Aliyun China/overseas | `odps` or `hologres` | data-client-compatible env names and read-only connection settings; errors/caps remain fail-closed |
| local backup | DuckDB/SQLite reader | configured external backup root, read-only and freshness checked |

The data-client directory is a read-only authority for configuration and recovery behavior, not an import path. Credentials and sessions are never copied.

## Natural-language query chain

1. NL mode submits only the question and optional overrides to `POST /api/ai/ask` (alias `/api/ai/auto-query`).
2. The server resolves registry project aliases, exact region/version tokens, metric vocabulary and the configured source; ambiguous fields alone produce clarification.
3. Retrieval enforces exact project/version isolation and persists bounded evidence.
4. The configured AI provider receives bounded context, never raw result rows, and returns structured read-only SQL. Provider failure stops at `ai_generation`; no fallback SQL or fabricated result is used.
5. The server validates SQL, connects through the selected connector, polls the run, reads the fresh checksum-verified result, and runs technical checks (columns, row count, nulls, date/amount columns) with explicit semantic limitations.
6. Every stage is persisted under `workspace/adhoc/runs/<id>/run.json`; the API returns `run_id` immediately and clients poll it. SQL mode remains the explicit context/edit/execute workflow.
7. Historical/pre-launch windows (上线前/开服前/内测/历史/备份) route to the read-only local backup, not the live provider; the NL pipeline auto-selects a backup data file matching game + version (tw/tc directory tokens are equivalent) within the 128 MiB interactive cap, and clarifies when none matches.
8. Feedback is typed: data-type requests return rows plus technical verification; analysis-type requests (composition/decline/trend/comparison intent) additionally run a bounded interpretation step (`ai.analyze`, ≤100 result rows disclosed to the provider) producing summary/composition/declines/findings/caveats. Missing business definitions produce structured clarification instead of guessed fields; unsupported analysis sections are omitted with caveats, never fabricated.

The canonical route is retained for audit (for example `crayon_shinchan / kr / payment / ThinkingData CLI`); configured provider identity is used only at the connector boundary.

## Four knowledge layers

- `database`: routing rules, data-source rules and GAME_LOGIC_RULES; source/hash metadata retained.
- `methodology`: generic method reasoning only. SQL blocks and physical table/field identifiers are stripped.
- `cases`: only `README.md` under `fivecross-analysis-cases`, organized by project/version.
- `sql`: exact SQL from `fivecross-sql-lib/games/**`, grouped by game/version/dialect and executable only after normal validation.

`project-registry.json` is generated inside the managed knowledge state from registered SQL-library game entities. UI project candidates come only from this registry; README/Markdown/SQL/CSV asset names are never project entities. Versions remain an explicit user/registry choice and are not silently inferred as business truth.

The query view is a message stream: user questions, route/evidence, SQL drafts, connection/execution state, result cards and verification are appended in order. NL mode runs the autonomous pipeline after submission; SQL mode remains the explicit edit/execute workflow.

Run `python -m harness knowledge-sync` (or POST `/api/knowledge/sync`). The sync writes only `.harness/knowledge`; it does not write external trees.

## Configuration boundary

AI reads Harness-root `.env` / process environment for initial `AI_BASE_URL`, `AI_API_KEY`, and `DEFAULT_MODEL`. User-saved provider/model settings and API key take precedence once saved; the key is stored only as a Windows DPAPI blob under ignored `.harness/config/ai.json`. Plaintext keys never enter SQLite, frontend responses, ordinary JSON, prompts, or source repositories. ThinkingData CLI uses `THINKINGDATA_PROJECT_ID`, `THINKINGDATA_CLI_COMMAND`, `THINKINGDATA_CLI_HOST` (overseas) and `THINKINGDATA_CLI_HOST_CN` (China). `.env` is ignored; use `.env.example`. Settings API accepts provider/model metadata and a write-only API key; secrets are not returned.

## React/Vite frontend architecture

`frontend/` is the primary served UI after `npm run build`. Its structure follows the reference platform's separation of layout, store, services, and workspaces, without importing platform business, database, or company assets:

- `src/app/App.tsx` bootstraps API hydration; `src/components/layout/Layout.tsx` owns grouped navigation and secondary workspaces.
- `src/stores/useStore.ts` is the central UI/query state: mode, explicit context, conversation messages, editable SQL, evidence, and run selection.
- `src/services/api.ts` is the typed-ish boundary to the existing JSON API; components do not call providers directly.
- `components/chat`, `query`, `knowledge`, `runs`, `settings`, and `catalog` separate interaction/state display concerns.
- `styles/tokens.css` and `styles/app.css` provide a local design-token layer and responsive shell. Execution results, knowledge evidence and run history form the right query sidebar on desktop and move below the query at narrow widths. AI settings is a separate workspace page.

Flow: `Layout → context/store → ConversationPanel → /api/ai/retrieve → evidence → editable SQL → explicit /api/runs confirmation → polling/result`. Project options come from `/api/ai/retrieval` registry entities only; README, SQL, CSV and arbitrary assets are never promoted to project selectors. The four knowledge layers always display layer and source path.

Commands: `cd frontend && npm install && npm run typecheck && npm run build`. The Python server serves only the built React application from `frontend/dist` for `/` and safe SPA fallback paths. No legacy page, CDN, or external frontend path is used.
