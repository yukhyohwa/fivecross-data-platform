# Script inventory and boundaries

| Entry | Role | Boundary |
|---|---|---|
| `python -m harness scan` | scan configured read-only sources | catalog metadata only; no external writes |
| `python -m harness knowledge-sync` | build four managed knowledge layers | writes `.harness/knowledge` only |
| `python -m harness serve` | loopback API/UI | binds loopback; no arbitrary file serving |
| `harness/worker.py` | isolated query execution | Harness temp/runtime only; bounded and fail-closed |
| `verification/*.py` | acceptance/probes | probes are bounded; no guessed live project and no business query |

No script may use shell concatenation for provider commands, import external credentials/configuration, write `thinkingdata-cli/output`, or treat a catalog/listing as proof of query execution.
