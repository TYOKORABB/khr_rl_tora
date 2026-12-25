"""指摘 C13: 実機の歩行（2026-10-13）で目標関節角を可動域の内側に収めた方策の周期を，関節ごとに数える。

実行: python experiments/thesis_review_v21/clamp_joints_c13.py
入力: real/data/raw/walk_20261013_201837.npz の policy_log（列: t | q 22 | target 22 | w 3 | down 3 | cmd 3 | act 22 | heading | tilt）
収めたかの判定: target が joint_limits()（URDF の可動域を 0.03 rad 内側に寄せたもの）の境界に厳密に一致する（walk_session.py の np.clip と同じ境界）。
"""
import json

import numpy as np

from real.walk_session import joint_limits

N = 22
z = np.load("real/data/raw/walk_20261013_201837.npz", allow_pickle=True)
L, names = z["policy_log"], [str(n) for n in z["joint_names"]]
lo, hi = joint_limits(names)
tg = L[:, 1 + N:1 + 2 * N]
at_lo = (tg == lo)
at_hi = (tg == hi)
anyc = (at_lo | at_hi).any(axis=1)
out = {"policy_steps": int(len(L)), "steps_any_clamped": int(anyc.sum()), "per_joint": {}}
for j, n in enumerate(names):
    a, b = int(at_lo[:, j].sum()), int(at_hi[:, j].sum())
    if a or b:
        out["per_joint"][n] = {"lower": a, "upper": b}
print(json.dumps(out, ensure_ascii=False, indent=1))
json.dump(out, open("experiments/thesis_review_v21/clamp_joints_c13.json", "w"), ensure_ascii=False, indent=1)
