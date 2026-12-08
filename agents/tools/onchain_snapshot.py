#!/usr/bin/env python3
"""On-chain snapshot of a subnet's miner rewards, for the watcher agent.

    pip install -r agents/tools/requirements.txt
    python agents/tools/onchain_snapshot.py NETUID [--days 7] [--json]

Reports for now and for each of the last N days (one archive read per day):
- share of miner incentive burned (sent to the subnet owner's hotkey)
- top miners (uid, hotkey, coldkey, share), all incentive mechanisms combined
  (share = sum over mechanisms of split_m * incentive_m)
- TAO emission the subnet receives (SubnetTaoInEmission + SubnetExcessTao) and alpha price

Read-only: needs no wallet. The archive node rate-limits historical reads; the
script backs off and retries.
"""
from __future__ import annotations

import argparse
import json
import time

import bittensor as bt
from bittensor._generated.storage import SubtensorModule as S

DAY = 7200          # blocks per day (12 s blocks)
MECH_STRIDE = 4096  # storage index = mechid * 4096 + netuid


def retry(fn, *args, **kw):
    wait = 10
    for attempt in range(7):
        try:
            return fn(*args, **kw)
        except Exception as e:  # rate limit or transient RPC error
            if attempt == 6:
                raise
            time.sleep(wait)
            wait = min(wait * 2, 300)


def snapshot(st, netuid: int, block: int) -> dict:
    m = retry(st.subnets.metagraph, netuid, block=block, commitments=False)
    hk = m.hotkeys
    ck = [n.coldkey for n in m.neurons]
    n_mech = retry(st.query, S.MechanismCountCurrent, [netuid], block=block) or 1
    split = retry(st.query, S.MechanismEmissionSplit, [netuid], block=block) if n_mech > 1 else None
    weights = [w / 65535 for w in split] if split else [1.0]
    share = [0.0] * len(hk)
    for mech, w in enumerate(weights):
        inc = list(retry(st.query, S.Incentive, [mech * MECH_STRIDE + netuid], block=block) or [])
        tot = sum(inc)
        if tot:
            for i, x in enumerate(inc[: len(hk)]):
                share[i] += w * x / tot
    burn = sum(s for i, s in enumerate(share) if hk[i] == m.owner_hotkey)
    miners = sorted((i for i in range(len(hk)) if share[i] > 0 and hk[i] != m.owner_hotkey), key=lambda i: -share[i])
    tao_in = retry(st.query, S.SubnetTaoInEmission, [netuid], block=block) or 0
    excess = retry(st.query, S.SubnetExcessTao, [netuid], block=block) or 0
    return {
        "block": m.block,
        "name": m.name,
        "mechanisms": len(weights),
        "mechanism_split": weights,
        "burn_share": round(burn, 4),
        "miners_paid": len(miners),
        "miners_ge_1pct": sum(1 for i in miners if share[i] >= 0.01),
        "top": [{"uid": i, "hotkey": hk[i], "coldkey": ck[i], "share": round(share[i], 4),
                 "registered_at": m.neurons[i].block_at_registration} for i in miners[:5]],
        "tao_emission_per_day": round((tao_in + excess) / 1e9 * DAY, 2),
        "alpha_price_tao": m.price,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("netuid", type=int)
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    st = bt.Subtensor("archive")
    now = st.block
    snaps = []
    for d in range(a.days + 1):
        snaps.append(snapshot(st, a.netuid, now - d * DAY))
        time.sleep(1)
    if a.json:
        print(json.dumps(snaps, indent=1))
        return
    print(f"SN{a.netuid} {snaps[0]['name']}  mechanisms={snaps[0]['mechanisms']} split={snaps[0]['mechanism_split']}")
    for d, s in enumerate(snaps):
        t = s["top"][0] if s["top"] else None
        top = f"uid{t['uid']} {t['coldkey'][:6]}…{t['coldkey'][-4:]} {t['share']:.2f}" if t else "-"
        print(f"J-{d:<2} burn={s['burn_share']:.2f} paid={s['miners_paid']:>3} >1%={s['miners_ge_1pct']:>3} "
              f"top={top:<28} subnetτ/j={s['tao_emission_per_day']:>7} price={s['alpha_price_tao']:.5f}")


if __name__ == "__main__":
    main()
