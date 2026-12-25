"""卒論 v23 の「真上のカメラによる各方向の測定」の表の値（2026-12-25）。12/23〜24 の本番（機体 B、v31 シード 2）と、同じ指令の列のシミュ。

本人の決定（12/25）: 縮尺はメジャーの補正なし（倍率 g、table_notape.py と同じ）、part2 の左は全部有効で除いた値も並べる。
- 実機: runs.jsonl（5 つの通しの有効 50 回）の rate（指令が変わって 0.5 s 後から区間の終わりまでの、その時の機体の向きから見た速さ）と
  along_m・lateral_m（止まっている前と後の差、止まるときの分も入る）、heading_change_deg。距離と並進の速さに g を掛ける。
- シミュ: experiments/real/auto_measure/sim_traj/<方向>_kp<K>.json（sysid/sim_disp.py、1 体、乱数化なし、同じ指令の列）を、
  real/auto_measure.py の sim_run と同じ手順（背中のマーカーの位置に直し、real/run_quant.py の command_rate）で計算する。
  シミュには止まる動作がないので、距離は比べず、指令の区間の速さだけを比べる。

  python experiments/real/20261223_auto/thesis_overhead.py [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE))
from real import run_quant as rq          # noqa: E402  （読むだけ。real/ は 1/8 まで凍結）
from real import walk_session as ws       # noqa: E402
from combine_sessions import ORDER        # noqa: E402
from table_notape import H_NEW, OUTLIER, load_runs  # noqa: E402

KPS = (25, 15, 10, 7)


def sim_rate(d: str, kp: int) -> dict:
    j = json.loads((REPO / "experiments" / "real" / "auto_measure" / "sim_traj" / f"{d}_kp{kp}.json").read_text())
    tj, sched = rq.base_to_marker(j["xy_t"]), ws.parse_schedule(j["schedule"])
    return {"rate": rq.command_rate(tj, sched), "schedule": j["schedule"], "fell_t": j["fell_t"]}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--json", default=None)
    a = p.parse_args()
    lay = json.loads((HERE / "layout.json").read_text())
    H, h0, k = lay["camera"]["height_m"], lay["robot_height_m"], lay["tape_scale"]["factor"]
    g = (H / k - H_NEW) / (H - h0)
    runs = [r for r in load_runs() if r["result"] == "有効"]
    out = {"g": g, "dirs": {}}
    print(f"g = {g:.5f}\n")
    print("| 方向 | 指令の列 | 回数 | 指令の区間の速さ | 指令に対する割合 [%] | 向きの変化 [°] | シミュ Kp25 の割合 | Kp15 | Kp10 | Kp7 | 実機 ÷ シミュ Kp25 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for d in ORDER:
        v = [r for r in runs if r["dir"] == d]
        ax = v[0]["rate"]["axis"]
        turn = ax == "yaw_dps"
        gs = 1.0 if turn else g
        sp = np.array([r["rate"][ax] for r in v]) * gs
        ra = np.array([r["rate"]["ratio"] for r in v]) * gs
        hd = np.array([r["heading_change_deg"] for r in v])
        sims = {kp: sim_rate(d, kp) for kp in KPS}
        sim_ratio = {kp: s["rate"]["ratio"] for kp, s in sims.items()}
        assert all(s["schedule"] == v[0]["schedule"] for s in sims.values()), (d, v[0]["schedule"])
        nd = 1 if turn else 3
        row = {"n": len(v), "n_flip": sum(r["flip"] for r in v), "schedule": v[0]["schedule"], "axis": ax,
               "speed": sp.tolist(), "ratio": ra.tolist(), "heading_change_deg": hd.tolist(),
               "sim_ratio": sim_ratio, "sim_speed": {kp: s["rate"][ax] for kp, s in sims.items()},
               "sim_fell": {kp: s["fell_t"] for kp, s in sims.items()}, "tags": [r["tag"] for r in v]}
        if any(r["tag"] == OUTLIER for r in v):
            m = np.array([r["tag"] != OUTLIER for r in v])
            row["excl"] = {"n": int(m.sum()), "speed_mean": float(sp[m].mean()), "speed_sd": float(sp[m].std(ddof=1)),
                           "ratio_mean": float(ra[m].mean()), "heading_mean": float(hd[m].mean()), "heading_sd": float(hd[m].std(ddof=1))}
        out["dirs"][d] = row
        print(f"| {v[0]['name']} | {v[0]['schedule']} | {len(v)} | {sp.mean():+.{nd}f} ± {sp.std(ddof=1):.{nd}f} | {100 * ra.mean():.1f} | "
              f"{hd.mean():+.1f} ± {hd.std(ddof=1):.1f} | " + " | ".join(f"{100 * sim_ratio[kp]:.1f}" for kp in KPS) +
              f" | {100 * ra.mean() / sim_ratio[25]:.0f} % |")
        if "excl" in row:
            e = row["excl"]
            print(f"| （{OUTLIER} を除く） | | {e['n']} | {e['speed_mean']:+.{nd}f} ± {e['speed_sd']:.{nd}f} | {100 * e['ratio_mean']:.1f} | "
                  f"{e['heading_mean']:+.1f} ± {e['heading_sd']:.1f} | | | | | {100 * e['ratio_mean'] / sim_ratio[25]:.0f} % |")
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
