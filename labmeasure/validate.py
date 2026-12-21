"""精度の確かめ: 床に印を付けた既知の点へマーカーを順に置いて止めた記録（セッション）から、正確さと繰り返し性を出す。

ISO 9283（産業用ロボットの位置の正確さと繰り返し性）の考え方を借りる:
  - 繰り返し性 RP = 同じ点へ置いた位置の、平均からの距離の平均 + 3 × 標準偏差（置き方の散らばりも入る）
  - 正確さ = 点ごとの平均と、印の位置の差（印の座標と床の座標の回転と平行移動は当てはめて消す。縮尺は当てはめない）
置き方: 点の列（--points）を 1 巡として、その順に --repeats 巡置く。置くたびに 2 秒ほど止め、点と点の間では 3 cm 以上動かすか
一度マーカーを隠す。マーカーは歩くときと同じ高さ（プロファイルの robot_marker.height_m）に置く（箱などに載せる）。
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from labmeasure.core import rigid_fit
from labmeasure.io import read_csv_array, read_yaml, write_yaml


def parse_points(text: str) -> list[tuple[float, float, float]]:
    out = []
    for p in text.split(";"):
        v = [float(x) for x in p.split(",")]
        out.append((v[0], v[1], v[2] if len(v) > 2 else 0.0))
    return out


def placements(pose: np.ndarray, min_still_s: float = 1.5, move_m: float = 0.03, move_deg: float = 10.0,
               sd_mm: float = 1.0, sd_deg: float = 0.3) -> list[dict]:
    """止まっている区間（位置の揺れ sd_mm・向きの揺れ sd_deg 以下が min_still_s 秒以上）を 1 回置いたものとする。
    前の置き場所から move_m・move_deg 以上動いていないか、間で隠れなかった区間は、同じ置き方の続きとして捨てる。"""
    t, x, y, yaw, vis = pose[:, 0], pose[:, 1], pose[:, 2], pose[:, 3], pose[:, 4] > 0
    out, i, n = [], 0, len(t)
    prev, hidden_since_prev = None, True
    while i < n:
        if not vis[i]:
            hidden_since_prev = True
            i += 1
            continue
        j = i
        while j + 1 < n and vis[j + 1] and t[j + 1] - t[i] < min_still_s:
            j += 1
        if t[j] - t[i] < min_still_s * 0.95 or not vis[i:j + 1].all():
            i += 1
            continue
        w = slice(i, j + 1)
        if x[w].std() * 1000 > sd_mm or y[w].std() * 1000 > sd_mm or yaw[w].std() > sd_deg:
            i += 1
            continue
        # 止まりを後ろへ延ばす
        k = j
        while k + 1 < n and vis[k + 1] and math.hypot(x[k + 1] - x[i:k + 1].mean(), y[k + 1] - y[i:k + 1].mean()) * 1000 < 3 * sd_mm \
                and abs(yaw[k + 1] - yaw[i:k + 1].mean()) < 3 * sd_deg:
            k += 1
        p = {"t0": float(t[i]), "t1": float(t[k]), "x": float(np.median(x[i:k + 1])), "y": float(np.median(y[i:k + 1])),
             "yaw_deg": float(np.median(yaw[i:k + 1])), "n": int(k - i + 1)}
        moved = prev is None or hidden_since_prev or math.hypot(p["x"] - prev["x"], p["y"] - prev["y"]) > move_m or \
            abs((p["yaw_deg"] - prev["yaw_deg"] + 180) % 360 - 180) > move_deg
        if moved:
            out.append(p)
            prev, hidden_since_prev = p, False
        i = k + 1
    return out


def analyze(pl: list[dict], points, repeats: int) -> dict:
    n_need = len(points) * repeats
    recs = [{**p, "point": k % len(points), "nominal": points[k % len(points)]} for k, p in enumerate(pl[:n_need])]
    pts = sorted({r["point"] for r in recs})
    per = {}
    for i in pts:
        rr = [r for r in recs if r["point"] == i]
        P = np.array([[r["x"], r["y"]] for r in rr])
        yaw = np.radians([r["yaw_deg"] for r in rr])
        my = math.atan2(np.sin(yaw).mean(), np.cos(yaw).mean())
        dy = np.degrees((yaw - my + math.pi) % (2 * math.pi) - math.pi)
        l = np.linalg.norm(P - P.mean(0), axis=1) * 1000
        per[i] = {"n": len(rr), "mean": P.mean(0).tolist(), "yaw_deg": math.degrees(my),
                  "sd_x_mm": float(P[:, 0].std(ddof=1) * 1000) if len(rr) > 1 else None,
                  "sd_y_mm": float(P[:, 1].std(ddof=1) * 1000) if len(rr) > 1 else None,
                  "rp_mm": float(l.mean() + 3 * l.std(ddof=1)) if len(rr) > 1 else None,
                  "rp_deg": float(3 * dy.std(ddof=1)) if len(rr) > 1 else None}
    out = {"n_placements": len(pl), "n_used": len(recs), "per_point": per, "pairs": [], "yaw_pairs": [], "fit": None}
    pos: dict = {}
    for i in pts:
        pos.setdefault(tuple(points[i][:2]), []).append(i)
    if len(pos) >= 2:
        keys = list(pos)
        A = np.array([[k[0] / 100, k[1] / 100] for k in keys])
        B = np.array([np.mean([per[i]["mean"] for i in pos[k]], axis=0) for k in keys])
        R, t, th = rigid_fit(A, B)
        res = np.linalg.norm(B - (A @ R.T + t), axis=1) * 1000
        out["fit"] = {"rot_deg": math.degrees(th), "res_max_mm": float(res.max())}
        for a in range(len(keys)):
            for b in range(a + 1, len(keys)):
                dn, dm = float(np.linalg.norm(A[b] - A[a])), float(np.linalg.norm(B[b] - B[a]))
                out["pairs"].append({"a": list(keys[a]), "b": list(keys[b]), "nominal_m": dn, "measured_m": dm, "err_mm": (dm - dn) * 1000,
                                     "err_pct": 100 * (dm - dn) / dn})
        z = [i for i in pts if abs(points[i][2]) < 1e-9]
        if z:
            out["yaw0_vs_line_deg"] = float(np.mean([(per[i]["yaw_deg"] - out["fit"]["rot_deg"] + 180) % 360 - 180 for i in z]))
    for k, ii in pos.items():
        for a in range(len(ii)):
            for b in range(a + 1, len(ii)):
                i, j = ii[a], ii[b]
                dn = points[j][2] - points[i][2]
                dm = (per[j]["yaw_deg"] - per[i]["yaw_deg"] + 180) % 360 - 180
                out["yaw_pairs"].append({"pos": list(k), "a": points[i][2], "b": points[j][2], "err_deg": (dm - dn + 180) % 360 - 180})
    rp = [p["rp_mm"] for p in per.values() if p["rp_mm"] is not None]
    out["rp_mm_max"] = max(rp) if rp else None
    out["dist_err_pct_max"] = max((abs(q["err_pct"]) for q in out["pairs"]), default=None)
    out["yaw_err_deg_max"] = max((abs(q["err_deg"]) for q in out["yaw_pairs"]), default=None)
    return out


def run(session: Path, points_text: str, repeats: int) -> tuple[dict, str]:
    _, pose = read_csv_array(session / "pose.csv")
    cfg = read_yaml(session / "session.yaml").get("profile", {})
    pts = parse_points(points_text)
    pl = placements(pose)
    an = analyze(pl, pts, repeats)
    an.update(points=points_text, repeats=repeats, marker_height_m=cfg.get("robot_marker", {}).get("height_m"))
    write_yaml(session / "validate.yaml", an)
    lines = [f"# 精度の確かめ（{session.name}）", "", f"置いた回数 {len(pl)}（使ったのは {an['n_used']}、予定 {len(pts) * repeats}）。"
             f"マーカーの高さ {an['marker_height_m']} m。", "",
             "| 点 | 印 x・y [cm]・向き [°] | 回数 | 標準偏差 x・y [mm] | RP [mm] | 向きの ±3σ [°] |", "|---|---|---|---|---|---|"]
    f = lambda v, nd=2: "―" if v is None else f"{v:.{nd}f}"
    for i, p in an["per_point"].items():
        lines.append(f"| {i + 1} | {pts[i][0]:g}・{pts[i][1]:g}・{pts[i][2]:g} | {p['n']} | {f(p['sd_x_mm'])}・{f(p['sd_y_mm'])} | {f(p['rp_mm'])} | {f(p['rp_deg'])} |")
    if an["pairs"]:
        lines += ["", "| 印 | 印 | 印の距離 [m] | 測った距離 [m] | 差 [mm] | 差 [%] |", "|---|---|---|---|---|---|"]
        lines += [f"| {q['a'][0]:g},{q['a'][1]:g} | {q['b'][0]:g},{q['b'][1]:g} | {q['nominal_m']:.3f} | {q['measured_m']:.4f} | {q['err_mm']:+.1f} | "
                  f"{q['err_pct']:+.2f} |" for q in an["pairs"]]
    if an["yaw_pairs"]:
        lines += ["", "| 位置 | 向き | 向き | 測った差 − 印の差 [°] |", "|---|---|---|---|"]
        lines += [f"| {q['pos'][0]:g},{q['pos'][1]:g} | {q['a']:g} | {q['b']:g} | {q['err_deg']:+.2f} |" for q in an["yaw_pairs"]]
    if "yaw0_vs_line_deg" in an:
        lines += ["", f"印の線と、0° で置いたマーカーの向きの差: {an['yaw0_vs_line_deg']:+.2f}°（台を印の線にそろえて置いたなら、貼り付けの角度に近い）"]
    text = "\n".join(lines) + "\n"
    (session / "validate.md").write_text(text)
    return an, text
