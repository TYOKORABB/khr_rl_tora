"""1 回ごとの区切りと量。機体の動かし方は問わない（コンソール・標準モーション・ボタン・方策）。

区切り方は 2 つ:
  - 止まり（既定）: 止まっている区間にはさまれた、動いた区間を 1 回とする（real/marker_track.py の segment_runs と同じ考え方）
  - 印: その場で Enter を押した時刻（marks.csv）。2 回押すごとに 1 回（始めと終わり）。止まらずに続けて動く機体のとき
1 回の量（本番の測定と同じ定義）: 始めと終わりに止まっている姿勢の中央値の差。前・横は始めの向きの座標、向きの変化は左回りが正。
速さの時間変化（speed_series）は本番の real/run_quant.py と同じ式（歩容 1 周期の幅でならした位置の差分を、その時の機体の
向きから見た前・左の速さに直す）。
"""
from __future__ import annotations

import math

import numpy as np


def _interp_valid(t, v, ok):
    return np.interp(t, t[ok], v[ok]) if ok.any() else np.full_like(t, np.nan)


def still_mask(rows: np.ndarray, cfg: dict) -> np.ndarray:
    s = cfg["segment"]
    t, x, y, yaw, vis = rows[:, 0], rows[:, 1], rows[:, 2], rows[:, 3], rows[:, 4] > 0
    if vis.sum() < 3:
        return np.zeros(len(t), bool)
    dt = float(np.median(np.diff(t)))
    w = max(1, int(round(0.4 / dt)))

    def sm(v):
        return np.convolve(np.pad(v, (w, w), mode="edge"), np.ones(w) / w, "same")[w:-w]
    xi, yi, yw = _interp_valid(t, x, vis), _interp_valid(t, y, vis), _interp_valid(t, yaw, vis)
    sp = np.r_[0, np.hypot(np.diff(sm(xi)), np.diff(sm(yi)))] / dt
    yr = np.r_[0, np.abs(np.diff(sm(yw)))] / dt
    return (sp < s["still_speed_mps"]) & (yr < s["still_yaw_dps"]) & vis


def still_segments(rows: np.ndarray, cfg: dict) -> list[tuple[int, int]]:
    """still_s 秒以上続く止まりの区間（行の番号の始めと終わり）。"""
    still = still_mask(rows, cfg)
    t = rows[:, 0]
    segs, i = [], 0
    while i < len(t):
        if still[i]:
            j = i
            while j + 1 < len(t) and still[j + 1]:
                j += 1
            if t[j] - t[i] >= cfg["segment"]["still_s"] - 1e-9:
                segs.append((i, j))
            i = j + 1
        else:
            i += 1
    return segs


def speed_series(traj: np.ndarray, t0: float, t1: float, gait_s: float = 0.5):
    """traj = (時刻, 前, 左, 向き deg) の列。0.1 秒の格子で gait_s の幅の平均の位置を取り、差分をその時の向きから見た
    前・左の速さ [m/s] と向きの速さ [deg/s] に直す（real/run_quant.speed_series と同じ式）。"""
    tj = traj[np.isfinite(traj).all(1)]
    g = np.arange(t0, t1 + 1e-9, 0.1)
    if len(g) < 2 or len(tj) < 2:
        return np.zeros(0), np.zeros((0, 3))

    def mean(a, b):
        gg = np.clip(np.arange(a, b + 1e-9, 0.02), tj[0, 0], tj[-1, 0])
        return np.array([np.interp(gg, tj[:, 0], tj[:, k]).mean() for k in (1, 2, 3)])
    P = np.array([mean(tt - gait_s / 2, tt + gait_s / 2) for tt in g])
    psi = np.radians((P[1:, 2] + P[:-1, 2]) / 2)
    d = np.diff(P, axis=0) / np.diff(g)[:, None]
    v = np.c_[np.cos(psi) * d[:, 0] + np.sin(psi) * d[:, 1], -np.sin(psi) * d[:, 0] + np.cos(psi) * d[:, 1], d[:, 2]]
    return (g[1:] + g[:-1]) / 2, v


def run_between(rows: np.ndarray, a: tuple[int, int], b: tuple[int, int], cfg: dict) -> dict:
    """止まり a（行の番号 a0..a1）と止まり b のあいだの 1 回の量。"""
    s = cfg["segment"]
    t, x, y, yaw, vis = rows[:, 0], rows[:, 1], rows[:, 2], rows[:, 3], rows[:, 4] > 0
    (a0, a1), (b0, b1) = a, b
    p0 = np.array([np.nanmedian(x[a0:a1 + 1]), np.nanmedian(y[a0:a1 + 1])])
    p1 = np.array([np.nanmedian(x[b0:b1 + 1]), np.nanmedian(y[b0:b1 + 1])])
    h0, h1 = float(np.nanmedian(yaw[a0:a1 + 1])), float(np.nanmedian(yaw[b0:b1 + 1]))
    d = p1 - p0
    f = np.array([math.cos(math.radians(h0)), math.sin(math.radians(h0))])
    left = np.array([-f[1], f[0]])
    along, lateral, tot = float(d @ f), float(d @ left), float(np.linalg.norm(d))
    mid = slice(a1, b0 + 1)
    tm = t[mid]
    gap, cur, prev = 0.0, 0.0, None
    for tt, v in zip(tm, vis[mid]):                                     # いちばん長く見えなかった時間
        if not v:
            cur = cur + (tt - prev if prev is not None else 0.0)
            gap = max(gap, cur)
        else:
            cur = 0.0
        prev = tt
    jumps = np.hypot(np.diff(x[mid]), np.diff(y[mid]))
    jump = float(np.nanmax(jumps)) if np.isfinite(jumps).any() else 0.0
    flags = (["見えない時間"] if gap > s["max_gap_s"] else []) + (["跳び"] if jump > s["jump_m"] else [])
    # 一定の速さ: 道に沿った距離が全体の 20〜80 % のあいだの傾き
    ok = vis[mid]
    u = d / max(tot, 1e-9)
    sv = (np.c_[x[mid], y[mid]] - p0) @ u
    sel = ok & (sv >= 0.2 * tot) & (sv <= 0.8 * tot)
    v_steady = float(np.polyfit(tm[sel], sv[sel], 1)[0]) if sel.sum() > 5 and tot > 0.1 else None
    # 速さの時間変化（始めの向きの座標の道）と、動いた時間の真ん中 60 % の平均
    rel = np.c_[t - t[a1], (np.c_[x, y] - p0) @ f, (np.c_[x, y] - p0) @ left, yaw - h0][max(a0, a1 - 30):b0 + 30]
    dur = float(t[b0] - t[a1])
    ts, vs = speed_series(rel, 0.2 * dur, 0.8 * dur, s["gait_period_s"]) if dur > 1.0 else (np.zeros(0), np.zeros((0, 3)))
    dh = h1 - h0
    kind = ("turn_left" if dh > 0 else "turn_right") if abs(dh) > 45 and tot < 0.3 else \
        ("forward" if along > 0 else "backward") if abs(along) >= abs(lateral) else ("left" if lateral > 0 else "right")
    return {"t_start": round(float(t[a1]), 3), "t_end": round(float(t[b0]), 3), "duration_s": round(dur, 3), "kind": kind,
            "along_m": round(along, 4), "lateral_m": round(lateral, 4), "distance_m": round(tot, 4), "heading_change_deg": round(dh, 2),
            "steady_speed_mps": None if v_steady is None else round(v_steady, 4),
            "mid_forward_mps": round(float(vs[:, 0].mean()), 4) if len(vs) else None,
            "mid_left_mps": round(float(vs[:, 1].mean()), 4) if len(vs) else None,
            "mid_yaw_dps": round(float(vs[:, 2].mean()), 2) if len(vs) else None,
            "max_gap_s": round(gap, 3), "max_jump_m": round(jump, 4), "flags": flags, "valid": not flags,
            "start_pose": [round(float(p0[0]), 4), round(float(p0[1]), 4), round(h0, 2)],
            "end_pose": [round(float(p1[0]), 4), round(float(p1[1]), 4), round(h1, 2)]}


def runs_from_still(rows: np.ndarray, cfg: dict) -> list[dict]:
    segs = still_segments(rows, cfg)
    return [run_between(rows, a, b, cfg) for a, b in zip(segs[:-1], segs[1:])]


def runs_from_marks(rows: np.ndarray, marks: list[float], cfg: dict, still_s: float = 0.5) -> list[dict]:
    """印の時刻 [t0, t1, t2, t3, …] の組 (t0, t1)、(t2, t3)、… を 1 回とする。始めは t0 の前、終わりは t1 の後の still_s 秒の中央値。"""
    t = rows[:, 0]
    out = []
    for ta, tb in zip(marks[0::2], marks[1::2]):
        ia = np.where((t >= ta - still_s) & (t <= ta))[0]
        ib = np.where((t >= tb) & (t <= tb + still_s))[0]
        if len(ia) < 2 or len(ib) < 2:
            continue
        out.append(run_between(rows, (int(ia[0]), int(ia[-1])), (int(ib[0]), int(ib[-1])), cfg))
    return out


def attach_falls(runs: list[dict], events: list[dict]) -> None:
    """転倒の出来事が 1 回の途中か終わりの止まりの始め（1 秒以内）にあれば、その回を「転倒」にする（距離の平均には入れない）。"""
    for r in runs:
        ev = [e for e in events if r["t_start"] - 0.2 <= e["t"] <= r["t_end"] + 1.0]
        if ev:
            r["fall"] = ev[0]["what"]
            r["valid"] = False
            r["flags"] = r["flags"] + ["転倒"]
