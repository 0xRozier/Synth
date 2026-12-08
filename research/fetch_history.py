"""Research data only: minute prices from 2026-09-01 and field scores for 2026-10-05 -> 2026-11-04
(before the judge's windows), into data/market_data and data/research_field."""
import os, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; DATA = ROOT / "data"
os.environ.setdefault("BINANCE_API_HOST", "https://data-api.binance.vision")
os.environ.pop("SYNTH_BACKTESTER_OFFLINE_DATA_ROOT", None)
os.chdir(DATA)
import synth_lib
from synth_lib.backtester.scripts.build_offline_bundle import build_bundle
script = Path(synth_lib.__file__).parent / "preparation" / "market_data.py"
for a in ["BTC", "ETH", "SOL", "XRP"]:
    subprocess.run([sys.executable, str(script), "--asset", a, "--start", "2026-09-01", "--end", "2026-10-16"], check=True)
for slug in ["crypto-24h", "crypto-1h"]:
    build_bundle(slug=slug, days=30, eval_end=datetime(2026, 11, 4, tzinfo=timezone.utc),
                 assets=["BTC", "ETH", "SOL", "XRP"], out=DATA / "research_field", realized_paths=False)
