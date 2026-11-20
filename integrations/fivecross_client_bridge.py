"""Bridge executed inside fivecross-data-client's Python environment.
Reads one SQL query from stdin and writes a JSON DataFrame payload to stdout.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

PLATFORM_ROOT = Path(__file__).resolve().parents[1]
CLIENT_ROOT = PLATFORM_ROOT / "vendor" / "fivecross_data_client"
load_dotenv(PLATFORM_ROOT / ".env")
if str(CLIENT_ROOT) not in sys.path:
    sys.path.insert(0, str(CLIENT_ROOT))


def materialize_result(result, started: float) -> pd.DataFrame:
    """Read the fresh client export, not its file descriptor as a data row."""
    if isinstance(result, pd.DataFrame):
        df = result
    elif isinstance(result, list) and result and all(isinstance(x, dict) and x.get("type") == "file" for x in result):
        frames = []
        output = (CLIENT_ROOT / "data" / "output").resolve()
        for item in result:
            path = Path(item["file_path"]).resolve()
            if not path.is_relative_to(output) or not path.is_file():
                raise RuntimeError("Client export is missing or outside the built-in output directory")
            if path.stat().st_mtime < started - 2:
                raise RuntimeError("Client returned a stale export")
            frame = pd.read_csv(path, encoding="utf-8-sig")
            if len(frame) >= 1_000_000:
                raise RuntimeError("TA export reached 1,000,000-row cap; split and reconcile before use")
            frames.append(frame)
        df = pd.concat(frames, ignore_index=True)
    else:
        raise RuntimeError("Client returned no verified tabular result/export")
    return df


def main() -> int:
    engine_name = (sys.argv[1] if len(sys.argv) > 1 else "odps").strip().lower()
    region = (sys.argv[2] if len(sys.argv) > 2 else "china").strip().lower()
    sql = sys.stdin.read()
    if not sql.strip():
        raise ValueError("SQL is empty")

    started = time.time()
    from src.config import settings
    if engine_name == "odps":
        from src.core.engines.ali_engine import ODPSEngine
        cfg = settings.ALI_CREDENTIALS[region]["odps"]
        df = ODPSEngine(cfg).fetch(sql)
    elif engine_name in {"ta", "thinkingdata"}:
        from src.core.engines.ta_engine import ThinkingDataEngine
        cfg = settings.TA_CREDENTIALS[region]
        # Credentials come from the platform environment; session stays in vendor.
        df = ThinkingDataEngine(cfg).fetch(sql, headless=True)
    elif engine_name == "holo":
        from src.core.engines.ali_engine import HoloEngine
        cfg = settings.ALI_CREDENTIALS[region]["holo"]
        df = HoloEngine(cfg).fetch(sql)
    else:
        raise ValueError(f"Unsupported fivecross engine: {engine_name}")

    df = materialize_result(df, started)
    payload = {"columns": [str(c) for c in df.columns], "rows": df.astype(object).where(pd.notna(df), None).values.tolist()}
    print(json.dumps(payload, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
