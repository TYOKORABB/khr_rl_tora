"""今夜の本番（../20261223_auto/combined.json）の距離と速さを、配置の縮尺を変えた値に直す（2026-12-24）。

カメラの真下が床の座標の原点なので、配置全体（床のマーカーの位置とカメラの高さ H）を f 倍し、背中のマーカーの高さを h から h' に
変えると、背中の高さの面の点はすべて原点まわりに g = (f H − h') / (H − h) 倍になる（向きは変わらない）。録画から出し直さなくてよい。
本番の値は「メジャーの補正の配置（f = 1.0107、H = 1.7838 m）、h = 0.2775 m」で出している。

  python experiments/real/20261224_board_floor/rescale_combined.py [--f-rel 1/1.0107] [--h 0.2745]
"""
import argparse
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
AUTO = HERE.parent / "20261223_auto"
NAMES = {"forward": "前進", "backward": "後退", "left": "左", "right": "右", "turn_left": "左旋回", "turn_right": "右旋回"}


def main():
    lay = json.loads((AUTO / "layout.json").read_text())
    k = lay["tape_scale"]["factor"]
    H, h0 = lay["camera"]["height_m"], lay["robot_height_m"]
    p = argparse.ArgumentParser()
    p.add_argument("--f-rel", type=float, default=1 / k, help="今の配置に対する倍率（既定はメジャーの補正を外す 1/1.0107）")
    p.add_argument("--h", type=float, default=0.2745, help="背中のマーカーの高さ [m]（既定は 12/24 の本人の定規 27.5・27.4 cm の平均）")
    p.add_argument("--json", default=str(HERE / "combined_rescaled.json"))
    a = p.parse_args()
    g = (a.f_rel * H - a.h) / (H - h0)
    print(f"倍率 g = ({a.f_rel:.5f} × {H} − {a.h}) / ({H} − {h0}) = {g:.5f}（{(g - 1) * 100:+.2f} %）\n")
    d = json.loads((AUTO / "combined.json").read_text())
    out = {"g": g, "f_rel": a.f_rel, "h": a.h, "by_dir": {}}
    print("| 方向 | 有効 | 前 [m] 今 → 直す | 左 [m] 今 → 直す | 速さ 今 → 直す | 指令に対する割合 今 → 直す |")
    print("|---|---|---|---|---|---|")
    for key, v in d["by_dir"].items():
        al, la, rt, ra = (np.array(v[x]) for x in ("along_m", "lateral_m", "rate", "ratio"))
        turn = v["rate_axis"].endswith("dps") or "turn" in key
        g_rate = 1.0 if turn else g
        unit = "°/s" if turn else "m/s"
        out["by_dir"][key] = {"along_m": (al * g).round(4).tolist(), "lateral_m": (la * g).round(4).tolist(),
                              "rate": (rt * g_rate).round(4).tolist(), "ratio": (ra * g_rate).round(4).tolist()}
        print(f"| {NAMES.get(key, key)} | {v['n_valid']} | {al.mean():+.3f} → {al.mean() * g:+.3f} | {la.mean():+.3f} → {la.mean() * g:+.3f} | "
              f"{rt.mean():+.3f} → {rt.mean() * g_rate:+.3f} {unit} | {ra.mean() * 100:.1f} → {ra.mean() * g_rate * 100:.1f} % |")
    Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
