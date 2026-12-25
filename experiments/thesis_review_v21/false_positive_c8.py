"""指摘 C8 の目安: 実際のシード間のばらつきが σ_pool のとき，3 シードずつの平均の差が 2σ_v23 を超える確率（差が本当はない場合）。

実行: python experiments/thesis_review_v21/false_positive_c8.py
入力: experiments/thesis_review_v21/pooled_sigma.json（n − 1 で計算し直した σ_v23 と σ_pool）
仮定: 指標はシードごとに正規分布，2 つの版は 3 シードずつ，判定は平均の差だけ（3 シードが同じ側かは見ない）。
"""
import json
import math
from statistics import NormalDist

P = json.load(open("experiments/thesis_review_v21/pooled_sigma.json"))["sigma"]
N = NormalDist()
out = {}
for k in ["torque_mean_pct", "torque_p99_pct", "speed_mps", "lateral_pct", "knee_rom_deg",
          "sole_tilt_touchdown_deg", "duty_asym_pt", "gait_match_pct"]:
    r = P[k]["ratio"]                       # σ_pool / σ_v23
    z = 2.0 / (r * math.sqrt(2.0 / 3.0))     # 2σ_v23 を，差の標準偏差 σ_pool·√(2/3) で割ったもの
    out[k] = {"ratio": r, "p_false_diff": 2 * (1 - N.cdf(z))}
    print(f"{k:26s} σpool/σv23 {r:.2f}  P = {out[k]['p_false_diff'] * 100:.1f} %")
json.dump(out, open("experiments/thesis_review_v21/false_positive_c8.json", "w"), ensure_ascii=False, indent=1)
