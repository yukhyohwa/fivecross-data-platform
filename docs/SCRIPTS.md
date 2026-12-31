# Script inventory and boundaries

| Entry | Role | Boundary |
|---|---|---|
| `py -3.14 -m harness scan` | scan configured read-only sources | catalog metadata only; no external writes |
| `py -3.14 -m harness knowledge-sync` | build four managed knowledge layers | writes `.harness/knowledge` only |
| `start.bat` / `py -3.14 -m harness serve` | loopback API/UI | binds loopback; no arbitrary file serving |
| `harness/worker.py` | isolated query execution | Harness temp/runtime only; bounded and fail-closed |
| `tests/` | unit tests and UI/API acceptance | live probes are explicit; local fixture checks run without provider credentials |

No script may use shell concatenation for provider commands, import external credentials/configuration, write `thinkingdata-cli/output`, or treat a catalog/listing as proof of query execution.
