"""Build the judge's event calendar ledger (agents/eval/calendar/ledger.parquet). Run by the HUMAN.

    FRED_API_KEY=... .venv/bin/python agents/eval/build_calendar.py      # all sources
    .venv/bin/python agents/eval/build_calendar.py                        # keyless sources only

Uses synth-lib's calendar builder: each event row carries `as_of`, the time its date was public, so
the judge can hand a candidate only the dates known before its prompts. The key is used only for the
FRED requests and is never written anywhere. Then: `python agents/tools/agentctl.py lock-eval`.
"""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
from synth_lib.preparation.event_calendar import build
from synth_lib.preparation.event_calendar.events import CALENDAR_DIR, LEDGER_FILE

OUT = Path(__file__).resolve().parent / "calendar" / LEDGER_FILE
START, END = date(2026, 9, 1), date(2027, 3, 31)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sources = ["nyse", "fomc", "eia"] + (["fred"] if os.environ.get("FRED_API_KEY") else [])
    if "fred" not in sources:
        logging.warning("FRED_API_KEY not set: CPI/NFP/PPI/PCE/retail sales/GDP dates are left out")
    with tempfile.TemporaryDirectory() as tmp:
        view = build.update(Path(tmp), START, END, pd.Timestamp.now(tz="UTC"), sources)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(tmp) / CALENDAR_DIR / LEDGER_FILE, OUT)
    print(f"{OUT}: {len(view)} events now: {view.groupby('event').size().to_dict()}")


if __name__ == "__main__":
    main()
