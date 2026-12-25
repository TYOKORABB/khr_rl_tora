"""ケーブルの引きずりと歩き方の関係（2026-12-24）。cable_motion.json（ケーブルが動いた量の時系列）と、本番の位置の記録から:

  1. 回ごとに、指令の区間の中で「遠くのケーブルが 10 cm 以上動いた」最初の時刻 t_drag（引きずりの始まり）
  2. 同じ回の中で、t_drag の前と後の回る速さ [°/s] と進む速さ [m/s]（指令の区間の中だけ、前後それぞれ 1.5 秒以上あるとき）。
     同じ機体・同じ回の中の比べなので、機体自身の癖は打ち消される
  3. 方向ごとに、回の向きの変化・速さと、終わりのケーブルの動いた量の順位相関（Spearman）

  python experiments/real/20261224_cable/cable_effect.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AUTO = ROOT / "experiments/real/20261223_auto"
SDIR = {"本体": AUTO, "part2": AUTO / "part2", "part3": AUTO / "part3", "part4": AUTO / "part4_fwdflip", "part5": AUTO / "part5"}
NM = {"forward": "前進", "backward": "後退", "left": "左", "right": "右", "turn_left": "左旋回", "turn_right": "右旋回"}
AREA_TO_CM = 1 / 2 / 4.0 * 2.3 / 10      # cable_motion.py と同じ（遠くの面積 → 動いたケーブルの長さ）
DRAG_CM = 10.0


def spearman(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 4:
        return math.nan
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def window_rates(P, t0, t1, axis):
    m = (P[:, 0] >= t0) & (P[:, 0] <= t1)
    if m.sum() < 5:
        return None
    t, x, y, psi = P[m, 0], P[m, 1], P[m, 2], np.unwrap(P[m, 3])
    yaw = math.degrees(np.polyfit(t - t[0], psi, 1)[0])
    c, s = math.cos(psi[0]), math.sin(psi[0])
    dx, dy = x[-1] - x[0], y[-1] - y[0]
    fwd, left = c * dx + s * dy, -s * dx + c * dy
    v = (fwd if axis == "forward_mps" else left) / (t[-1] - t[0])
    return yaw, v


def main():
    cm = json.loads((HERE / "cable_motion.json").read_text())
    runs, raws = {}, {}
    for name, d in SDIR.items():
        s = json.loads((d / "session.json").read_text())
        raws[name] = np.load(Path(s["raw_dir"]) / "poses.npz")["rows"]
        for line in open(d / "runs.jsonl"):
            r = json.loads(line)
            runs[(name, r["k"])] = r
    out = []
    print("## 1・2. 同じ回の中で、引きずりの前と後\n")
    print("| 回 | 方向 | 引きずりの始まり（go から） | 回る速さ 前 → 後 [°/s] | 進む速さ 前 → 後 [m/s] | 終わりの動いた量 [cm] |")
    print("|---|---|---|---|---|---|")
    for c in cm:
        r = runs[(c["sess"], c["k"])]
        if r["result"] != "有効":
            continue
        segs = [float(x.split(":")[1]) for x in r["schedule"].split(",")]
        cmd0, cmd1 = segs[0], segs[0] + segs[1]          # 指令の区間（go から）
        ser = np.array(c["series"], float)
        far_cm = ser[:, 1] * AREA_TO_CM
        idx = np.where((far_cm >= DRAG_CM) & (ser[:, 0] >= 0))[0]
        t_drag = float(ser[idx[0], 0]) if len(idx) else None
        rec = {"sess": c["sess"], "k": c["k"], "dir": c["dir"], "flip": c["flip"], "heading": c["heading"], "rate": c["rate"],
               "far_end_cm": c["far_end_cm"], "t_drag": t_drag}
        axis = (r.get("rate") or {}).get("axis")
        if t_drag is not None and cmd0 + 1.5 <= t_drag <= cmd1 - 1.5 and axis in ("forward_mps", "left_mps"):
            P = raws[c["sess"]]
            g = r["t_go_mono"]
            b, a = window_rates(P, g + cmd0 + 0.5, g + t_drag, axis), window_rates(P, g + t_drag, g + cmd1, axis)
            if b and a:
                rec.update(yaw_before=b[0], yaw_after=a[0], v_before=b[1], v_after=a[1])
                print(f"| {c['sess']} の {c['k']} | {NM[c['dir']]}{'（逆）' if c['flip'] else ''} | {t_drag:.1f} 秒 | {b[0]:+.2f} → {a[0]:+.2f} | "
                      f"{b[1]:+.3f} → {a[1]:+.3f} | {c['far_end_cm']:.0f} |")
        out.append(rec)
    pr = [o for o in out if "yaw_before" in o]
    if pr:
        dy = np.array([o["yaw_after"] - o["yaw_before"] for o in pr])
        dv = np.array([abs(o["v_after"]) - abs(o["v_before"]) for o in pr])
        print(f"\n途中で引きずりが始まった {len(pr)} 回: 回る速さの変化 {dy.mean():+.2f} ± {dy.std(ddof=1):.2f} °/s（左回りが +、増えた回 {int((dy > 0).sum())}）、"
              f"進む速さの変化 {dv.mean():+.4f} ± {dv.std(ddof=1):.4f} m/s（遅くなった回 {int((dv < 0).sum())}）")
    print("\n## 3. 方向ごと: 終わりのケーブルの動いた量と、向きの変化・速さ\n")
    print("| 方向 | 有効 | 動いた量 [cm]（中央値、範囲） | 引きずりのあった回 | 向きの変化との順位相関 | 速さ（絶対値）との順位相関 |")
    print("|---|---|---|---|---|---|")
    summ = {}
    for dk in NM:
        sel = [o for o in out if o["dir"] == dk]
        if not sel:
            continue
        f = np.array([o["far_end_cm"] for o in sel])
        h = [o["heading"] for o in sel]
        v = [abs(o["rate"]) for o in sel]
        nd = sum(o["t_drag"] is not None for o in sel)
        rh, rv = spearman(f, h), spearman(f, v)
        summ[dk] = {"n": len(sel), "far_median": float(np.median(f)), "n_drag": nd, "rho_heading": rh, "rho_speed": rv}
        print(f"| {NM[dk]} | {len(sel)} | {np.median(f):.0f}（{f.min():.0f}〜{f.max():.0f}） | {nd} | {rh:+.2f} | {rv:+.2f} |")
    (HERE / "cable_effect.json").write_text(json.dumps({"runs": out, "by_dir": summ}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
