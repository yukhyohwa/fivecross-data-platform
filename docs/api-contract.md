# Data Harness API contract

## Query execution (primary workflow)

Use `.venv/Scripts/python.exe -B -m harness serve --port 8770`. Additional errors: 429 for two active queries. Query APIs do not accept cloud credentials or arbitrary cloud endpoints. The separate local AI settings API accepts an HTTPS provider/key with the restrictions below.

- GET `/api/query-sources` → `{items:[{source,region,project,configured}]}`. Sources: `local`, `thinkingdata`, `odps`, `hologres`. Only configured region/project tuples may execute. `configured` is credential presence, not live health.
- GET `/api/assets/<id>/worksheets` lists visible Excel worksheets in a registered local backup. A local run against `.xlsx` uses `worksheet` to select the sheet when the workbook contains multiple visible worksheets. The query reads the selected data through `input`.
- POST `/api/runs` → **202** run. Body `{source,region,project,sql,title?,asset_id?,sqlite_table?}`. Local requires a catalog asset ID from a backup-role root, not a filename; it fixes region/project to `local`/`backup`. Cloud requires an exact discovery tuple. One parsed read-only SELECT; no parameter macros or arbitrary script execution.
- GET `/api/runs` → `{items:[run]}` newest first. GET `/api/runs/{id}` → run. Fields include `id,path,title,source,region,project,asset_id,sqlite_table,sql,provenance,state,created_at,started_at?,finished_at?,validation,error?,row_count?,columns?,sha256?,bytes?,receipt?`. State: queued/running/completed/failed. Error messages suppress provider payloads. The persisted receipt contains success/failure, timestamps, row count, checksum and nonsecret connector metadata.
- GET `/api/runs/{id}/result` → `{columns,rows,total,preview_limit:100,download}`. `rows` are arrays of CSV strings. Completed and checksum-valid runs only; empty complete results retain headers and total 0.
- External callers can submit `external_context` with a run. Fields are `task_id`, `question`, optional `scope` and optional `references` (up to 30 entries with `path` and optional `sha256`). These are caller-supplied annotations stored with the run. Read them with `GET /api/runs/{id}?include=external_context`. Existing responses keep their original shape, including the submission response, the history list and the default run detail.
- GET `/api/runs/{id}/download` → attachment CSV (UTF-8 BOM), only completed/checksum-valid runs. This is raw CSV; import as text to avoid spreadsheet formula evaluation.
- POST `/api/runs/{id}/analyze` `{question?}` → interpretation object `{id,created_at,model,provider,request_rows,request_sha256,summary,composition,declines,findings,caveats,disclosure}`. Completed runs only; sends at most 100 bounded result rows (≤16 KiB payload) to the configured provider and persists the object on the run. NL runs whose question matches analysis intent (构成/占比/下滑/趋势/对比/分析…) are interpreted automatically after verification; data-type runs stay rows-only unless this endpoint is called. Unsupported sections are omitted and explained in caveats; no numbers are invented.
- POST `/api/runs/{id}/validate` with `{confirmed:true,reviewer:string,note:string}` → run with `validation:{reviewer,note,at,result_sha256,meaning}`. Requires completed intact output. This explicitly records the user's attestation; it is not automated business certification or an identity-authenticated approval system.
- POST `/api/runs/{id}/promote` → **201** local method case. Requires prior validation of the current output hash. Required string fields: `title,objective,approach,grain_identity,source_routing,parameters_windows,transformations,exclusions_currency,verification,caveats,rerun_instructions`. Output `{id,path,run_id,created_at,method,title,installed:false}`. Only `README.md` and `manifest.json` are created under `workspace/cases/{id}`. No CSV, source data, credential file, executed SQL or current report is automatically copied. Users must keep method prose free of sensitive data/current conclusions.
- GET `/api/method-cases` → `{items:[case]}` for readback.

Every run writes a fresh directory under `workspace/adhoc/runs`. 100,000 output rows, 32 MiB CSV, 180 seconds, two concurrent jobs. Exceeding limits is failure, never partial success. TA exact-million exports are rejected by the stricter row limit. Local input max 128 MiB; CSV/gzip/TSV/Parquet/SQLite supported; table is `input`. Local external I/O and configuration changes are disabled before execution. See README for the conservative function allowlist and restart/timeout limitations.

## Natural-language AI (primary entry)

All routes use existing loopback Host/Origin protections. No automatic execution or fallback model.

- GET `/api/ai/settings`: nonsecret `base_url,model,models,configured,key_present,provenance,connection`. Never returns encrypted/plaintext key.
- GET `/api/ai/models?base_url=<https>`: lists selectable model ids from that connection's `/models` using the stored key (server-side only); returns `{items,error?}` and never exposes the key. Failures are reported as `error`, not raised, so the UI can fall back to manual model entry.
- POST `/api/ai/settings`: `{base_url?,model?,api_key?}`. Key blank preserves; changing base requires a new key. HTTPS only, no URL credentials/query/fragment. A supplied key is persisted as a Windows DPAPI blob under ignored `.harness/config` and takes precedence over environment keys; plaintext is never returned. Saving clears connection-test state.
- POST `/api/ai/import-platform` `{}`: explicitly reads only selected LLM dotenv fields and SQL model mapping, never user DB or history. Returns public settings.
- POST `/api/ai/test` `{}`: actual minimal chat, returns `state: connected|failed,at,kind,error?`. HTTP 200 means test completed, **not necessarily connected**; check state. This does not test SQL generation or data connectors.
- GET `/api/ai/retrieval`: canonical projects/categories, optional events-root existence/configuration state.
- POST `/api/ai/retrieve`: `{game,version,category,keywords?}`; categories `kpi,event,payment,schema,other`. Explicit project identity and version required (409 clarification otherwise). Exact project directory + version path token filtering occurs before category/keyword matching. Only matching SQL Library/Cases tier is returned when present; otherwise same-project Adhoc/events text definitions. Returns `{game,version,category,tier,fallback_reason,unconfirmed,items,total}`. At most 60 candidates; total is full count. Cross-project/version/unversioned files excluded.
- POST `/api/ai/context`: `{question,source,region,project,asset_id?,sqlite_table?,game,version,category,keywords?,reference_ids?:[],draft_id?,edited_sql?}`. Requires explicit source tuple. Max five explicitly selected eligible small text definitions (6000 characters each), revalidated against retrieval tier; stale hashes/injection/credential-like text rejected. Local zero-row schema discovery uses regular bounded worker, no raw rows. Cloud schema is explicitly unknown. Returns saved context `{id,created_at,system,context,disclosure}` for exact transmission review. This endpoint **does not call AI**.
- POST `/api/ai/generate`: `{context_id,context_confirmed:true}`. Sends only disclosed system/context; returns draft `{id,context,plan,model,provider,previous_draft_id,validation}`. Plan string fields `sql,clarification,assumptions,date_window,currency,grain_identity,exclusions,caveats`. Empty SQL means clarification; frontend preserves prior edits. Nonempty SQL must pass the same parser gate. Safe provider failures are 502 containing actual HTTP status or network class; no response body/secret/fake SQL.
- POST `/api/runs` additionally accepts `{draft_id,execution_confirmed:true,game,version,category}` with normal routing and current edited `sql`. Draft route/game/version/category must match. `run.ai` retains question, revision chain, source evidence, generated and edited SQL; result approval remains false until separate user validation. Direct manual SQL remains supported without a draft. Generation does not execute.

Context and drafts are local catalog records; executing a draft snapshots them into adhoc `run.json`. No raw result rows are sent for result summarization; table/CSV remains authoritative. Local observed column types are available in receipt metadata. Source configuration is not connectivity; schema discovery is not business-metric validation.

## Catalog and managed workflow


Local stdlib server, `python -m harness serve --port 8770`, binds 127.0.0.1 only and serves only the React build in `frontend/dist`. JSON requests/responses UTF-8. Error: `{ "error": "message" }` with 400/403/404/409/413/500. Mutations require application/json; same-origin Origin if present; cross-site Fetch Metadata rejected; Host must be localhost or 127.0.0.1 with actual server port. No CORS. Bodies <=128 KiB.

- GET `/api/sources` -> `{items:[{id,label,root,role,status,asset_count,last_scan,error}]}`. IDs: adhoc, sql-library, cases, aliyun-backup. Missing roots explicitly missing, never silently aliased.
- GET `/api/stats` -> `{total_assets,by_source:{},by_kind:{},promotions:{draft,approved,rejected},tasks,last_scan}`.
- GET `/api/assets?q=&source=&kind=&limit=50&offset=0` -> `{items:[asset],total,limit,offset}`; max limit 200; kind sql/document/script/config/data/other. Search path and bounded safe text, literal substring, not SQL syntax.
- asset: `{id,source,path,name,kind,size,mtime_ns,sha256,preview_available,metadata_only}`. Stable SHA256 source+relative path ID. sha256 null when not safe text. Data files metadata only (never rows).
- GET `/api/assets/{id}` -> asset plus `{preview,preview_truncated,preview_reason,links:[{asset_id,type,evidence}],promotions:[],tasks:[]}`. Preview <=16 Ki characters; only allowlisted text <=512 KiB. Links are explicit references or exact content duplicates, not inferred semantic equivalence.
- POST `/api/scan` `{}` -> `{total_assets,added,updated,removed,sources:[...]}`. Incremental content read based on size+mtime; stale entries removed on successfully scanned roots, missing roots marked unavailable and removed.
- GET `/api/promotions` -> `{items:[promotion]}`.
- POST `/api/promotions` `{asset_ids:[id],target:"sql-library",title:string,quality:{game,version,engine,table,date,currency,exclusions,verification_evidence},notes?:string}` -> promotion (201). Only adhoc SQL assets. Cases are rejected here and must use the validated-run method endpoint. Legacy case exports are also rejected. Metadata values strings, may be blank in draft; all fields required/nonblank for approval. This stages immutable bytes under workspace/promotions/{id}/candidate; does NOT install to source repos.
- promotion: `{id,title,target,state,quality,notes,asset_ids,created_at,updated_at,review_note,exports:[{path,created_at}],candidate_path}`.
- POST `/api/promotions/{id}/review` `{state:"draft"|"approved"|"rejected",quality?:{...},review_note?:string}` -> promotion. Approval requires all quality fields and nonblank review_note. Exported packages immutable; later review changes do not alter previous export.
- POST `/api/promotions/{id}/export` `{}` -> `{path,manifest,promotion}`. Approved only. Export inside workspace/promotions/{id}/exports/{uuid}; includes candidate files, manifest.json SHA256/provenance, README.md quality and review context. No external writes. Export verifies candidate hashes first.
- GET `/api/tasks` -> `{items:[task]}`.
- POST `/api/tasks` `{title,question,scope,asset_ids?:[id],quality?:{...}}` -> `{id,title,question,scope,asset_ids,quality,path,created_at}` (201). Creates managed adhoc task at workspace/adhoc/{id}/task.json and README.md, no query/script execution. Links retain source provenance.

## Frontend-compatible aliases

Promotion input additionally accepts `metadata:{game,version,engine,tables,date_scope,currency,exclusions,verification}` instead of `quality`, plus `target_path` (informational desired destination only; never used as a write path). Promotion output includes both `state`/`status` and `quality`/`metadata`. Review accepts `{status:'approved'|'rejected',note:'...'}`; a nonblank note remains required for approval. Stats also includes `assets` (integer total) and `sources` (health array). Source, promotion and task collection responses have `{items,total}`. Asset detail is a direct object. Additional kinds `config` and `other` are valid alongside sql/document/script/data. Task payload matches `{title,question,scope,asset_ids:[]}`. Backup `games/` files, including dictionaries that could contain examples, are metadata only. Windows extended-length paths are supported; junction traversal is rejected.

Static frontend `/`, `/app.js`, `/queries.js`, `/style.css` comes only from harness/web; no arbitrary filesystem serving. Source roots configured in config.json; all harness writes contained within this project. Secrets, hidden directories, credentials/session/token files, git/venv/cache/node_modules and reparse points excluded. Catalog backup entries are metadata-only; explicit query endpoints above load selected supported files. XLSX is catalog-only. No cloud coverage claims. Files too large or binary are metadata only. Review metadata is human evidence, not automated SQL correctness certification.
## Dashboard (saved queries / 看板)

- GET `/api/dashboards` → `{items:[widget]}`. Widget: `{id,title,question,sql,route,viz:{type,x,y},refresh:{mode,time,strategy},next_run_at,last_run_id,last_run_at,source_run_id,created_at,updated_at}`.
- POST `/api/dashboards` `{run_id,title?,viz?,refresh?}` → **201** widget. Only completed runs; NL origin questions are recovered from the parent NL run so relative windows can roll. `viz.type` ∈ line/bar/pie/table (defaults inferred from result columns); `refresh.mode` ∈ manual/daily with `time` HH:MM (local); `refresh.strategy` ∈ `sql` (re-run stored SQL, no AI) / `ai` (re-ask stored question through the NL pipeline).
- POST `/api/dashboards/{id}/update` `{title?,viz?,refresh?}` → widget; changing to daily recomputes `next_run_at`.
- POST `/api/dashboards/{id}/refresh` `{}` → `{run_id,status}`; 409 while a refresh is already running.
- POST `/api/dashboards/{id}/delete` `{}` → `{ok,id}`.
- GET `/api/dashboards/{id}/result` → preview of the latest completed execution plus `{state,title,viz,finished_at}`; non-completed states return `{state,error,run_id}`.
- A daemon scheduler tick (20s) fires due daily refreshes once per window and advances `next_run_at` by one day. Refresh never bypasses SQL validation or routing gates.

# Managed knowledge and provider API additions

- `POST /api/knowledge/sync` builds the four local layers and returns deterministic counts/manifest path. It never writes an external source.
- `GET /api/ai/retrieval` returns registered project entities, layer names, knowledge freshness and read-only event-root status.
- `GET /api/health/thinkingdata-cli?region=china` reports the shared China host, CLI executable availability and whether a project is configured. Omit `region` or use `region=global` for the overseas environment. Run AE CLI's `auth status` to check login.
- `GET /api/skills` lists project Skills and selected IDs. `GET /api/skills/<id>` returns the Markdown, relative path and digest.
- `POST /api/skills/import` accepts `{id,text}` and creates a local `SKILL.md`. `POST /api/skills` accepts `{selected:[id,...]}` to save the Skills included in future SQL planning contexts.
- `POST /api/ai/retrieve` requires explicit project, version and category. Evidence items expose `layer`, `source`, `source_path`, `sha256`, and bounded preview. Methodology previews are sanitized; executable SQL remains in the SQL layer.

AI secrets are not accepted in ordinary API responses or persisted as plaintext JSON. Initial values may come from `AI_BASE_URL`, `AI_API_KEY`, and `DEFAULT_MODEL` in the Harness-root `.env`; a user-saved key is stored only as a DPAPI blob. `.env.example` documents all provider names, including separate ThinkingData China/overseas CLI hosts.
