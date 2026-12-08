"""Grid over a few parameters, scored on several train sub-windows: keep configs good everywhere."""
import itertools, json, sys
sys.path.insert(0, "research")
from coord_search import run

comp = sys.argv[1] if len(sys.argv) > 1 else "24h"
every = 2 if comp == "24h" else 3
base = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {"nu": 10, "context_days": 30}
grid = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {"hl_short": [60, 240, 720], "tau": [360, 1440], "eta": [0.2, 0.3, 0.45]}
wins = [("2026-11-04", "2026-11-10"), ("2026-11-10", "2026-11-17")]
rows = []
for vals in itertools.product(*grid.values()):
    p = {**base, **dict(zip(grid, vals))}
    res = [run(p, comp, every, a, b) for a, b in wins]
    sc = [r[0] for r in res]; rk = [r[1].get("rank") for r in res]
    rows.append((max(rk), sc, rk, p))
    print(f"{json.dumps(dict(zip(grid, vals)))}: scores {[round(x,1) for x in sc]} ranks {rk}", flush=True)
rows.sort(key=lambda r: (r[0], sum(r[1])))
print("BEST by worst-window rank:", rows[0])
