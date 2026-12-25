"""12/23〜24 の本番の表を、縮尺の補正なし（本人の決定 2026-12-25）で出し直す。元の値（メジャーの補正あり）も並べる。

本人の決定（12/25）:
  A-1「補正なしに切り替えよう」→ 配置はメジャーの補正（×1.0107）を外したもの（../20261224_board_floor/layout_notape.json）。
  A-2「C で進めよう」→ part2 の左（part2#3、向きの変化 +35.9°、ケーブルが機体の下で輪になっていた）は有効のまま全部で数え、除いた値も並べる。

量は auto_measure が 1 回ごとに書いた値（runs.jsonl の along_m・lateral_m・heading_change_deg・rate・phases）をそのまま使う。
補正なしの値は、配置を f 倍・背中のマーカーの高さを h' にしたときの倍率 g = (f H − h') / (H − h) を、距離と速さに掛けて出す
（../20261224_board_floor/rescale_combined.py と同じ計算。向きと旋回の速さは変わらない）。録画から出し直さなくてよい理由は同ファイルの説明。

  python experiments/real/20261223_auto/table_notape.py [--md out.md] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from combine_sessions import ORDER, SESSIONS  # noqa: E402

H_NEW = 0.2745        # 背中のマーカーの高さ [m]（12/24 の本人の定規 27.5・27.4 cm の平均、rescale_combined.py の既定と同じ）
D3 = {"forward": ("along_m", 0.3, 7.0), "left": ("lateral_m", 0.15, 8.0), "right": ("lateral_m", -0.15, 8.0)}
OUTLIER = "part2#3"   # A-2 の回


def load_runs():
    runs = []
    for name, d in SESSIONS:
        for line in (d / "runs.jsonl").read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                r["session"] = name
                r["tag"] = f"{name}#{r['k']}"
                runs.append(r)
    return runs


def ms(v, nd=3, sign=True):
    v = np.asarray([x for x in v if x is not None], float)
    f = f"{{:{'+' if sign else ''}.{nd}f}}"
    return (f.format(v.mean()) + f" ± {v.std(ddof=1):.{nd}f}") if len(v) > 1 else f.format(v[0])


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--md", default=None)
    p.add_argument("--json", default=None)
    a = p.parse_args()
    lay = json.loads((HERE / "layout.json").read_text())
    k = lay["tape_scale"]["factor"]
    H, h0 = lay["camera"]["height_m"], lay["robot_height_m"]
    g = (H / k - H_NEW) / (H - h0)
    runs = [r for r in load_runs() if r["result"] == "有効"]
    L = []
    L.append(f"倍率 g = ({1 / k:.5f} × {H} − {H_NEW}) / ({H} − {h0}) = {g:.5f}（{(g - 1) * 100:+.2f} %）。"
             f"有効 {len(runs)} 回（5 つの通しの合計）。\n")
    out = {"g": g, "tape_factor": k, "H": H, "h_old": h0, "h_new": H_NEW, "six": {}, "d3": {}}

    for lab, s in (("補正なし（12/25 から使う値）", g), ("補正あり（12/23〜24 の記録の値）", 1.0)):
        L.append(f"#### 6 方向、{lab}\n")
        L.append("| 方向 | 有効（うち逆向き） | 前 [m] | 左 [m] | 向きの変化 [°] | 指令の区間の速さ | 指令に対する割合 |")
        L.append("|---|---|---|---|---|---|---|")
        for d in ORDER:
            v = [r for r in runs if r["dir"] == d]
            ax = v[0]["rate"]["axis"]
            turn = ax == "yaw_dps"
            gs = 1.0 if turn else s
            spd = [r["rate"][ax] * gs for r in v]
            ratio = [r["rate"]["ratio"] * gs for r in v]
            unit, nd = ("°/s", 1) if turn else ("m/s", 3)
            L.append(f"| {v[0]['name']} | {len(v)}（{sum(r['flip'] for r in v)}） | {ms([r['along_m'] * s for r in v])} | "
                     f"{ms([r['lateral_m'] * s for r in v])} | {ms([r['heading_change_deg'] for r in v], 1)} | {ms(spd, nd)} {unit} | "
                     f"{np.mean(ratio) * 100:.1f} % |")
            if s != 1.0:
                out["six"][d] = {"n": len(v), "along_m": [r["along_m"] * s for r in v], "lateral_m": [r["lateral_m"] * s for r in v],
                                 "heading_change_deg": [r["heading_change_deg"] for r in v], "rate": spd, "ratio": ratio,
                                 "tags": [r["tag"] for r in v]}
        L.append("")

    L.append("#### D3（前進と左右の横移動の比べ）\n")
    L.append("移動は「指令の区間＋前後の足踏み」の全体、比は指令の速度と時間の積（前進 2.1 m、左右 1.2 m）に対する値。"
             "「指令の区間だけ」は phases の 2 番目（指令を出していた区間）の移動。\n")
    L.append("| 方向 | 縮尺 | 数えた回 | 回数 | 移動 [m] | 比 [%] | 指令の区間だけ [m] | 指令の区間の比 [%] |")
    L.append("|---|---|---|---|---|---|---|---|")
    for d, (key, vcmd, T) in D3.items():
        v = [r for r in runs if r["dir"] == d]
        sets = [("全部", v)]
        if any(r["tag"] == OUTLIER for r in v):
            sets.append((f"{OUTLIER} を除く", [r for r in v if r["tag"] != OUTLIER]))
        for lab, s in (("補正なし", g), ("補正あり", 1.0)):
            for sl, vv in sets:
                m = [abs(r[key]) * s for r in vv]
                c = [abs(r["phases"][1][key]) * s for r in vv]
                den = abs(vcmd) * T
                L.append(f"| {vv[0]['name']} | {lab} | {sl} | {len(vv)} | {ms(m, 3, False)} | {ms([100 * x / den for x in m], 1, False)} | "
                         f"{ms(c, 3, False)} | {100 * np.mean(c) / den:.1f} |")
                out["d3"][f"{d}/{lab}/{sl}"] = {"n": len(vv), "move_m": m, "cmd_only_m": c, "den_m": den, "tags": [r["tag"] for r in vv]}
    L.append("")
    text = "\n".join(L)
    print(text)
    if a.md:
        Path(a.md).write_text(text + "\n")
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
