"""二足の足跡（研究室版の 14、試作）: 足の甲に貼った色のシールを真上から追い、接地の位置から歩幅と歩隔を出す。

合成画像では確かめたが、実物で見えるか（照明・シールの色・足の甲の向き・脚に隠れる）は別に確かめる（README の「足跡」）。
  - シールは左右で違う色（既定は左が緑、右が赤紫）。HSV のしきい値はプロファイルの footprint で変える
  - 位置はシールの高さ（footprint.sticker_height_m）の面へ直す
  - 接地: シールの速さが contact_speed_mps より遅い状態が contact_s 秒続いた区間。その区間の位置の中央値を足跡とする
  - 歩幅: 続いた 2 つの足跡（左右が入れ替わる）の、進む向きに沿った距離。歩隔: 進む向きに直角な距離
    （進む向きは、足跡の全体を直線で当てはめた向き。曲がって歩くときは使えない）
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from labmeasure.core import ray_plane


def detect_stickers(bgr: np.ndarray, fcfg: dict) -> dict[str, tuple[float, float] | None]:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    out = {}
    for side in ("left", "right"):
        c = fcfg[side]
        lo, hi = c["h"]
        m = cv2.inRange(hsv, (int(lo), int(c["s_min"]), int(c["v_min"])), (int(hi), 255, 255))
        n, lab, stats, cent = cv2.connectedComponentsWithStats(m)
        k = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= fcfg["min_area_px"]]
        out[side] = None if not k else tuple(cent[max(k, key=lambda i: stats[i, cv2.CC_STAT_AREA])])
    return out


def track_feet(frames, est, fcfg: dict) -> dict[str, np.ndarray]:
    """{"left": (時刻, x, y) の列, "right": …}。見えないフレームは nan。est は labmeasure.track.Estimator（校正と配置）。"""
    h = float(fcfg["sticker_height_m"])
    rows = {"left": [], "right": []}
    for t, img in frames:
        d = detect_stickers(img, fcfg)
        for side, uv in d.items():
            if uv is None:
                rows[side].append((t, math.nan, math.nan))
            else:
                p = ray_plane(np.array([uv]), est.K, est.dist, est.R, est.t, h)[0]
                rows[side].append((t, float(p[0]), float(p[1])))
    return {k: np.array(v, float).reshape(-1, 3) for k, v in rows.items()}


def contacts(tr: np.ndarray, speed: float, hold_s: float) -> list[dict]:
    t, x, y = tr[:, 0], tr[:, 1], tr[:, 2]
    ok = np.isfinite(x)
    if ok.sum() < 3:
        return []
    dt = float(np.median(np.diff(t)))
    xi, yi = np.interp(t, t[ok], x[ok]), np.interp(t, t[ok], y[ok])
    sp = np.r_[0, np.hypot(np.diff(xi), np.diff(yi))] / dt
    still = (sp < speed) & ok
    out, i = [], 0
    while i < len(t):
        if still[i]:
            j = i
            while j + 1 < len(t) and still[j + 1]:
                j += 1
            if t[j] - t[i] >= hold_s:
                out.append({"t0": float(t[i]), "t1": float(t[j]), "x": float(np.median(xi[i:j + 1])), "y": float(np.median(yi[i:j + 1]))})
            i = j + 1
        else:
            i += 1
    return out


def steps(feet: dict[str, np.ndarray], fcfg: dict) -> dict:
    cs = sorted([{**c, "side": s} for s in ("left", "right") for c in contacts(feet[s], fcfg["contact_speed_mps"], fcfg["contact_s"])],
                key=lambda c: c["t0"])
    if len(cs) < 3:
        return {"contacts": cs, "steps": []}
    P = np.array([[c["x"], c["y"]] for c in cs])
    u = np.linalg.svd(P - P.mean(0))[2][0]                              # 足跡全体の向き
    if (P[-1] - P[0]) @ u < 0:
        u = -u
    n = np.array([-u[1], u[0]])
    st = []
    for a, b in zip(cs[:-1], cs[1:]):
        if a["side"] == b["side"]:
            continue
        d = np.array([b["x"] - a["x"], b["y"] - a["y"]])
        st.append({"t": b["t0"], "from": a["side"], "to": b["side"], "length_m": float(d @ u), "width_m": float(abs(d @ n))})
    L = [s["length_m"] for s in st]
    W = [s["width_m"] for s in st]
    return {"contacts": cs, "steps": st, "length_mean_m": float(np.mean(L)) if L else None, "width_mean_m": float(np.mean(W)) if W else None,
            "cadence_steps_per_s": (len(st) / (st[-1]["t"] - st[0]["t"])) if len(st) > 1 and st[-1]["t"] > st[0]["t"] else None}


# ---- 合成（selftest 用） ------------------------------------------------------------------------------
def biped_feet_fn(step_len=0.04, width=0.07, t_step=0.6, swing_frac=0.5, x0=-0.3, y0=0.0, n_steps=8):
    """二足の足の位置（床の座標）: 左右が交互に 2 × step_len ずつ前へ出る。最初の 1 歩だけ step_len（そろえた足から）。
    返すのは f(t) → {"left": (x, y), "right": (x, y)} と、本当の歩幅・歩隔。"""
    def pos(t):
        k, r = divmod(max(t, 0.0), t_step)
        k = int(min(k, n_steps))
        swing = r / (t_step * swing_frac) if r < t_step * swing_frac and k < n_steps else 1.0
        lx = rx = x0
        for i in range(k + 1):
            dx = (step_len if i == 0 else 2 * step_len) * (min(swing, 1.0) if i == k else 1.0)
            if i >= n_steps:
                break
            if i % 2 == 0:
                rx += dx
            else:
                lx += dx
        return {"left": (lx, y0 + width / 2), "right": (rx, y0 - width / 2)}
    return pos


def draw_feet(K, R, t, pos, h, radius=0.012):
    """合成画像に足のシールを描く関数（SyntheticScene の extra_fn）。左は緑、右は赤紫。"""
    rv, _ = cv2.Rodrigues(R)
    col = {"left": (0, 200, 0), "right": (200, 0, 180)}

    def fn(tt, img):
        for side, (x, y) in pos(tt).items():
            P = np.array([[x, y, h]], float)
            px, _ = cv2.projectPoints(P, rv, t, K, None)
            depth = float((R @ P[0] + t)[2])
            r_px = max(2, int(round(K[0, 0] * radius / depth)))
            cv2.circle(img, tuple(int(round(v)) for v in px.ravel()), r_px, col[side], -1, lineType=cv2.LINE_AA)
    return fn
