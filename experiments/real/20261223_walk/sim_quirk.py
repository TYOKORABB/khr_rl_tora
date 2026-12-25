"""機体 C の癖（腰・頭のヨーの回転の向き、胴体が頭の側に上がる）が、前進の速さをどれだけ変えるかを学習環境で見る（2026-12-23）。

  python experiments/real/20261223_walk/sim_quirk.py            # CPU、条件を 1 体ずつ同時に動かす

方策 khr-quadruped31-s2 model_3999、指令の列は実機と同じ 0:2,0.3:7,0:2。動かし方は sysid/closed_loop.py の run
（walk_session と同じ観測の作り方、乱数化なし）。条件:
  nominal          そのまま
  flip腰 / flip腰頭 腰のヨー（と頭のヨー）の向きが逆（実際の角度 = −指令、サーボが返す角度 = −実際の角度）
  imu前後          IMU の前後の誤差だけ（方策が見る重力が回る。胴体は傾かない）
  trim <関節>      左右同じ関節の 0 点のずれ（実際の角度 = 指令 + ずれ、方策には見えない）。胴体を本当に傾ける候補
速さは実機と同じ式（real/run_quant.command_rate）。前後の傾きは本当の重力（down_true）から、足踏みの区間（0.5〜2 秒）と前進の区間（2.5〜9 秒）の平均。
出力: 同じフォルダの sim_quirk.json
"""
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from khr_common.paths import chdir_repo_root  # noqa: E402

chdir_repo_root()
from real import run_quant as rq  # noqa: E402
from real import walk_session as ws  # noqa: E402
from sysid.closed_loop import Cond, run  # noqa: E402

OUT = Path(__file__).with_name("sim_quirk.json")
SCHED_S = "0:2,0.3:7,0:2"


def both(j: str, v: float) -> dict:
    return {f"l_{j}": v, f"r_{j}": v}


conds = [Cond("nominal"),
         Cond("flip腰", flip=("c_chest_yaw",)),
         Cond("flip腰頭", flip=("c_chest_yaw", "c_head_yaw")),
         Cond("imu前後-7", imu_deg=(0.0, -7.0)),
         Cond("imu前後-10", imu_deg=(0.0, -10.0))]
for j, a in (("shoulder_pitch", 0.12), ("elbow_pitch", 0.15), ("hip_pitch", 0.12), ("knee_pitch", 0.15), ("ankle_pitch", 0.12)):
    for s in (+1, -1):
        conds.append(Cond(f"trim {j} {s * a:+.2f}", trim_rad=both(j, s * a)))

sched = ws.parse_schedule(SCHED_S)
t0 = time.time()
r = run(sched, conds)
print(f"[info] {len(conds)} 体、{time.time() - t0:.0f} 秒", file=sys.stderr)

res = []
for b, c in enumerate(conds):
    rows, pos, dt_ = r["rows"][b], r["pos"][b], r["down_true"][b]
    t = rows[:, 0]
    yaw = np.degrees(np.cumsum(-rows[:, 45]) * 0.02)            # 歩行座標系の鉛直の角速度の積分（sim_disp と同じ）
    tj = np.c_[t, pos[:, 0], pos[:, 1], yaw]
    rate = rq.command_rate(tj, sched)
    rate3 = rq.command_rate(tj, ws.parse_schedule("0:2,0.3:3,0:2"))
    pitch = np.degrees(np.arcsin(np.clip(dt_[:, 2], -1, 1)))
    obs_pitch = np.degrees(np.arcsin(np.clip(rows[:, 48 + 2], -1, 1)))   # 方策が見た重力（列 48〜50）
    m = lambda x, a, b: round(float(x[(t >= a) & (t < b)].mean()), 2)
    res.append({"cond": c.name, "fell_t": None if np.isnan(r["fell_t"][b]) else float(r["fell_t"][b]),
                "fwd_mps_7s": rate["forward_mps"], "ratio_7s": rate["ratio"], "fwd_mps_3s": rate3["forward_mps"],
                "left_mps_7s": rate["left_mps"], "yaw_dps_7s": rate["yaw_dps"],
                "pitch_true_step": m(pitch, 0.5, 2.0), "pitch_true_fwd": m(pitch, 2.5, 9.0),
                "pitch_obs_step": m(obs_pitch, 0.5, 2.0), "pitch_obs_fwd": m(obs_pitch, 2.5, 9.0)})
    q = res[-1]
    print(f"{c.name:24s} 速さ {q['fwd_mps_7s']:.3f} m/s（{q['ratio_7s']:.2f}）・最初の 3 秒 {q['fwd_mps_3s']:.3f}・横 {q['left_mps_7s']:+.3f}・"
          f"向き {q['yaw_dps_7s']:+.1f}°/s・前後（本当）足踏み {q['pitch_true_step']:+.1f} 前進 {q['pitch_true_fwd']:+.1f}・"
          f"（方策が見た）{q['pitch_obs_step']:+.1f} / {q['pitch_obs_fwd']:+.1f}・転倒 {q['fell_t']}")
json.dump({"exp": "khr-quadruped31-s2", "ckpt": 3999, "schedule": SCHED_S, "results": res}, open(OUT, "w"), ensure_ascii=False, indent=1)
print(f"[ok] {OUT}", file=sys.stderr)
