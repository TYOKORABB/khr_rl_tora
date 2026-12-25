"""walk_session の記録（walk_*.npz）から、go ごとの BNO055 の加速度の校正の段階（Meridim[11] の bit 4-5）を数える（2026-12-23）。

12/23 に、ESP32 を起動し直した直後は加速度の校正の段階が 1 になり、重力の向きが数度ずれると分かった（../20261223_walk/README.md）。
本番の各回がどの段階で測られたかを残すために使う。読むだけで、記録は書き換えない。

  python experiments/real/20261223_auto/accel_by_go.py real/data/raw/walk_<時刻>.npz [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from khr_common.gravity import decode_status  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("npz")
    p.add_argument("--json", default=None)
    a = p.parse_args()
    z = np.load(a.npz, allow_pickle=True)
    t = float(z["t_start_mono"]) + z["t_rx"]
    acc = np.array([decode_status(w).accel_calib for w in z["meridim"][:, 11]])
    sysc = np.array([decode_status(w).sys_calib for w in z["meridim"][:, 11]])
    marks = json.loads(str(z["go_marks"])) if z["go_marks"].size else []
    pl, pt = z["policy_log"], z["policy_t_mono"]   # policy_log の 48..50 列は方策に入れた重力の向き（機体の座標: x 下、y 左、z 前）
    out = {"npz": Path(a.npz).name, "whole": {str(k): int((acc == k).sum()) for k in range(4)}, "gos": []}
    print(f"{Path(a.npz).name}: 全体 {len(acc)} 行  加速度の校正 0/1/2/3 = " + "/".join(str(int((acc == k).sum())) for k in range(4)))
    for g in marks:
        s = (t >= g["t_go_mono"]) & (t <= g["t_end_mono"])
        n = int(s.sum())
        cnt = {str(k): int((acc[s] == k).sum()) for k in range(4)}
        share3 = cnt["3"] / n if n else None
        ps = (pt >= g["t_go_mono"]) & (pt <= g["t_go_mono"] + 0.5)   # go の最初の 0.5 秒（まだ初期姿勢に近い）
        if ps.any():
            d = np.median(pl[ps, 48:51], axis=0)
            head_up = float(np.degrees(np.arctan2(-d[2], d[0])))
            left_down = float(np.degrees(np.arctan2(d[1], d[0])))
        else:
            head_up = left_down = None
        out["gos"].append({"id": g["id"], "n_rows": n, "accel_calib": cnt, "share_3": share3,
                           "sys_calib_med": float(np.median(sysc[s])) if n else None,
                           "grav_head_up_deg": head_up, "grav_left_down_deg": left_down, "reason": g.get("reason")})
        print(f"  go {g['id']}  {n:5d} 行  0/1/2/3 = {cnt['0']}/{cnt['1']}/{cnt['2']}/{cnt['3']}"
              f"  段階 3 の割合 {'-' if share3 is None else f'{share3:.0%}'}"
              f"  重力の読み 頭上げ {'-' if head_up is None else f'{head_up:+.1f}°'} 左下げ {'-' if left_down is None else f'{left_down:+.1f}°'}")
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
