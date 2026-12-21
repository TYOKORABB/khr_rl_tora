"""計算の部品: マーカーの検出、画素 → 床の座標、カメラの校正、床のマーカーの配置、合成画像。

本番の測定（real/marker_track.py・real/overhead_cam.py、2026-12）の同じ計算を、Genesis・torch・Meridian・四脚の方策に
依存しない形に写したもの。本番のコードは測定の期間中（12/21〜1/8）変えないので、こちらを研究室版として育てる。

床の座標: カメラの真下が原点、画面の右が +x、画面の上が +y、z は上（m）。向きは +x から左回り。
"""
from __future__ import annotations

import math

import cv2
import numpy as np

ARUCO = cv2.aruco
DICT = ARUCO.getPredefinedDictionary(ARUCO.DICT_4X4_50)          # 機体と床のマーカー
CH_DICT = ARUCO.getPredefinedDictionary(ARUCO.DICT_5X5_100)      # 校正の板（ID が重ならないよう別の辞書）
CH_SQUARES, CH_SQ, CH_MK = (5, 7), 0.035, 0.026                  # 校正の板: 5 × 7 マス、1 マス 35 mm、マーカー 26 mm（A4）
R0 = np.diag([1.0, -1.0, -1.0])                                  # 床 → カメラ（傾きなし、真下を見る）


def detector(d=DICT) -> "cv2.aruco.ArucoDetector":
    p = ARUCO.DetectorParameters()
    p.cornerRefinementMethod = ARUCO.CORNER_REFINE_SUBPIX
    p.adaptiveThreshWinSizeMin, p.adaptiveThreshWinSizeMax, p.adaptiveThreshWinSizeStep = 5, 45, 8   # 12/17 の実物で決めた窓
    return ARUCO.ArucoDetector(d, p)


def detect_all(gray, det=None) -> dict[int, np.ndarray]:
    """{ID: 4 隅 (4, 2) 画素}。隅の順は左上・右上・右下・左下（マーカーの上の辺から時計回り）。"""
    corners, ids, _ = (det or detector()).detectMarkers(gray)
    if ids is None:
        return {}
    return {int(i): c.reshape(4, 2) for c, i in zip(corners, ids.ravel())}


def charuco_board() -> "cv2.aruco.CharucoBoard":
    return ARUCO.CharucoBoard(CH_SQUARES, CH_SQ, CH_MK, CH_DICT)


def calibrate(frames, every: int = 3, min_frames: int = 10) -> dict:
    """校正の板（ChArUco）を写したグレーのフレームの列 → 内部パラメータ {K, dist, size, rms_px, frames}。"""
    det = ARUCO.CharucoDetector(charuco_board())
    obj, img, size = [], [], None
    for k, g in enumerate(frames):
        size = g.shape[::-1]
        if k % every:
            continue
        cc, ci, _, _ = det.detectBoard(g)
        if ci is None or len(ci) < 12:
            continue
        o, i = charuco_board().matchImagePoints(cc, ci)
        obj.append(o)
        img.append(i)
    if len(obj) < min_frames:
        raise RuntimeError(f"板が写ったフレームが {len(obj)} 枚しかない（{min_frames} 枚以上要る）")
    rms, K, dist, _, _ = cv2.calibrateCamera(obj, img, size, None, None)
    return {"K": K.tolist(), "dist": dist.ravel().tolist(), "size": list(size), "rms_px": round(float(rms), 3), "frames": len(obj)}


def floor_points(layout: dict) -> dict[int, np.ndarray]:
    """床のマーカーの 4 隅の床の座標 (4, 3)。"""
    s = float(layout["floor_size_m"]) / 2
    out = {}
    for k, v in layout["floor"].items():
        cx, cy = v[:2]
        th = math.radians(v[2]) if len(v) > 2 else 0.0
        c, n = math.cos(th), math.sin(th)
        out[int(k)] = np.array([[cx + c * x - n * y, cy + n * x + c * y, 0.0] for x, y in [(-s, s), (s, s), (s, -s), (-s, -s)]])
    return out


def camera_pose_from_layout(layout: dict) -> tuple[np.ndarray, np.ndarray]:
    cam = layout["camera"]
    R = cv2.Rodrigues(np.array([math.radians(cam["tilt_deg"][0]), math.radians(cam["tilt_deg"][1]), 0.0]))[0] @ R0
    C = np.array([0.0, 0.0, cam["height_m"]])
    return R, -R @ C


def ray_plane(px: np.ndarray, K, dist, R, t, h: float) -> np.ndarray:
    """画素 → 床の座標で z = h の平面との交点。R, t は床 → カメラ（x_cam = R x_floor + t）。"""
    u = cv2.undistortPoints(np.asarray(px, np.float64).reshape(-1, 1, 2), K, dist).reshape(-1, 2)
    d_floor = np.c_[u, np.ones(len(u))] @ R
    c = -R.T @ t
    s = (h - c[2]) / d_floor[:, 2]
    return c[None, :] + s[:, None] * d_floor


def marker_xy_yaw(P4: np.ndarray) -> tuple[np.ndarray, float]:
    """床に平行な面に直したマーカーの 4 隅 → 中心と向き [rad]（上の辺の向き = 前）。4 本の辺の向きを平均して揺れを抑える。"""
    un = lambda v: v / max(np.linalg.norm(v), 1e-12)
    rot = lambda v: np.array([-v[1], v[0]])
    f = un(P4[0] - P4[3]) + un(P4[1] - P4[2]) + un(rot(P4[1] - P4[0])) + un(rot(P4[2] - P4[3]))
    return P4.mean(0), math.atan2(f[1], f[0])


def marker_pnp(px: np.ndarray, size_m: float, K, dist, R, t) -> list[tuple[np.ndarray, np.ndarray, float]]:
    """マーカーの 4 隅の画素 (4, 2) → 姿勢の 2 つの解 [(面の法線 (3,)（床の座標、上向き）, 中心 (3,), 再投影の誤差 px)]。
    小さなマーカーを真上から見ると、法線を視線について折り返した 2 つの解がほぼ同じ誤差で出る（IPPE）。どちらを取るかは
    呼ぶ側が前のフレームとのつながりで決める（labmeasure.track.Estimator）。"""
    r = size_m / 2
    obj = np.array([[-r, r, 0], [r, r, 0], [r, -r, 0], [-r, -r, 0]], np.float64)
    n, rvs, tvs, errs = cv2.solvePnPGeneric(obj, px.reshape(4, 1, 2).astype(np.float64), K, dist, flags=cv2.SOLVEPNP_IPPE_SQUARE)
    out = []
    for rv, tv, e in zip(rvs, tvs, np.ravel(errs)):
        Rm, _ = cv2.Rodrigues(rv)
        nw = R.T @ Rm[:, 2]
        if nw[2] < 0:
            nw = -nw
        out.append((nw, R.T @ (tv.ravel() - t), float(e)))
    return out


def tilt_deg(normal: np.ndarray) -> float:
    return math.degrees(math.acos(max(-1.0, min(1.0, float(normal[2]) / float(np.linalg.norm(normal))))))


def rigid_fit(A: np.ndarray, B: np.ndarray):
    """B ≈ R A + t（2 次元、縮尺なし）→ (R, t, 回転の角度 [rad])。"""
    ca, cb = A.mean(0), B.mean(0)
    U, _, Vt = np.linalg.svd((A - ca).T @ (B - cb))
    D = np.diag([1.0, np.sign(np.linalg.det(Vt.T @ U.T))])
    R = Vt.T @ D @ U.T
    return R, cb - R @ ca, math.atan2(R[1, 0], R[0, 0])


def estimate_layout(frames, K, dist, floor_size: float, ids, min_frac: float = 0.5) -> dict:
    """固定したカメラで数秒写した床のマーカーから、マーカーの (x, y, 向き) とカメラの高さ・傾きを同時に当てはめる（メジャーの代わり）。
    大きさは印刷したマーカーの一辺で決まる。フレームの間で揺れる隅と、残りが 1 画素を超える隅は外して当てはめ直す。"""
    from scipy.optimize import least_squares
    det = detector()
    obs: dict[int, list] = {}
    n = 0
    for g in frames:
        n += 1
        for i, c in detect_all(g, det).items():
            if i in ids:
                obs.setdefault(i, []).append(c)
    keep = {i: np.array(v) for i, v in obs.items() if len(v) >= min_frac * n}
    if len(keep) < 3:
        raise RuntimeError(f"床のマーカーが {len(keep)} 枚しか安定して写っていない（3 枚以上要る）: {sorted(obs)}")
    med = {i: np.median(v, axis=0) for i, v in keep.items()}
    jitter_px = float(np.median([np.median(np.linalg.norm(v - med[i], axis=2)) for i, v in keep.items()]))
    nrm = {i: cv2.undistortPoints(m.reshape(-1, 1, 2).astype(np.float64), K, dist).reshape(4, 2) for i, m in med.items()}
    order = sorted(nrm)
    s = floor_size / 2
    loc = np.array([(-s, s), (s, s), (s, -s), (-s, -s)])
    side = [np.mean([np.linalg.norm(nrm[i][k] - nrm[i][(k + 1) % 4]) for k in range(4)]) for i in order]
    H0 = float(np.median([floor_size / sd for sd in side]))
    x0 = [H0, 0.0, 0.0]
    for i in order:
        c = nrm[i].mean(0)
        e = nrm[i][1] - nrm[i][0]
        x0 += [c[0] * H0, -c[1] * H0, math.atan2(-e[1], e[0])]

    def proj(p):
        H, a, b = p[:3]
        R = cv2.Rodrigues(np.array([a, b, 0.0]))[0] @ R0
        res = []
        for k, i in enumerate(order):
            x, y, th = p[3 + 3 * k:6 + 3 * k]
            c, sn = math.cos(th), math.sin(th)
            P = np.c_[x + c * loc[:, 0] - sn * loc[:, 1], y + sn * loc[:, 0] + c * loc[:, 1], np.zeros(4)]
            q = (P - [0.0, 0.0, H]) @ R.T
            res.append(q[:, :2] / q[:, 2:3] - nrm[i])
        return np.concatenate(res).ravel()
    spread = np.array([np.linalg.norm(np.percentile(keep[i], 95, axis=0) - np.percentile(keep[i], 5, axis=0), axis=1) for i in order])
    use = spread <= max(1.0, 3 * float(np.median(spread)))
    for k in range(len(order)):
        if use[k].sum() < 2:
            use[k] = spread[k] <= np.sort(spread[k])[1]
    p = np.array(x0)
    for _ in range(6):
        m = np.repeat(use.ravel(), 2)
        sol = least_squares(lambda q: proj(q)[m], p, method="lm")
        p = sol.x
        res_px = np.linalg.norm(proj(p).reshape(len(order), 4, 2), axis=2) * K[0, 0]
        bad = np.where(use & (use.sum(1, keepdims=True) > 2), res_px, 0.0)
        k, c = np.unravel_index(int(bad.argmax()), bad.shape)
        if bad[k, c] <= 1.0 or use.sum() * 2 - 2 < len(p) + 4:
            break
        use[k, c] = False
    rms_px = float(np.sqrt(np.mean(sol.fun ** 2)) * K[0, 0])
    H = float(p[0])
    return {"floor_size_m": floor_size,
            "floor": {str(i): [round(float(p[3 + 3 * k]), 4), round(float(p[4 + 3 * k]), 4), round(math.degrees(float(p[5 + 3 * k])), 2)]
                      for k, i in enumerate(order)},
            "camera": {"height_m": round(H, 4), "tilt_deg": [round(math.degrees(float(p[1])), 3), round(math.degrees(float(p[2])), 3)]},
            "fit_rms_px": round(rms_px, 3), "jitter_px": round(jitter_px, 3), "jitter_mm": round(jitter_px / K[0, 0] * H * 1000, 2),
            "dropped_corners": {str(i): [int(c) for c in np.flatnonzero(~use[k])] for k, i in enumerate(order) if not use[k].all()},
            "frames": n}


def apply_tape_scale(layout: dict, checks: list[tuple[int, int, float]]) -> dict:
    """メジャーで測った床のマーカーの中心どうしの距離で縮尺を直す（カメラの高さと全部の位置を同じ倍率で）。"""
    f = [d / float(np.linalg.norm(np.array(layout["floor"][str(i)][:2]) - np.array(layout["floor"][str(j)][:2]))) for i, j, d in checks]
    k = float(np.mean(f))
    for v in layout["floor"].values():
        v[0], v[1] = round(v[0] * k, 4), round(v[1] * k, 4)
    layout["camera"]["height_m"] = round(layout["camera"]["height_m"] * k, 4)
    layout["floor_size_m"] = layout["floor_size_m"] * k
    layout["tape_scale"] = {"factor": round(k, 5), "spread_pct": round(100 * (max(f) - min(f)) / k, 3) if len(f) > 1 else None,
                            "checks": [list(c) for c in checks]}
    return layout


# ---- 合成画像（selftest 用） -------------------------------------------------------------------------------
def render(K, R, t, quads, size, floor_gray: int = 170) -> np.ndarray:
    """quads: (マーカー画像, 床の座標の 4 隅 (4, 3)) の列を、灰色の床の上に透視で描く（白いふち付き）。"""
    W, H = size
    img = np.full((H, W), floor_gray, np.uint8)
    rv, _ = cv2.Rodrigues(R)
    for mimg, P in quads:
        n = mimg.shape[0]
        pad = n // 6
        big = np.full((n + 2 * pad, n + 2 * pad), 255, np.uint8)
        big[pad:pad + n, pad:pad + n] = mimg
        c = P.mean(0)
        Pb = c + (P - c) * (n + 2 * pad) / n
        pxb, _ = cv2.projectPoints(Pb.astype(np.float64), rv, t, K, None)
        e0, e1, e2 = -0.5, big.shape[1] - 0.5, big.shape[0] - 0.5
        M = cv2.getPerspectiveTransform(np.float32([[e0, e0], [e1, e0], [e1, e2], [e0, e2]]), pxb.reshape(4, 2).astype(np.float32))
        warped = cv2.warpPerspective(big, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=0)
        mask = cv2.warpPerspective(np.full(big.shape, 255, np.uint8), M, (W, H), flags=cv2.INTER_NEAREST) > 0
        img[mask] = warped[mask]
    return img


def synthetic_camera(size=(1280, 720), hfov_deg: float = 70.0, H: float = 1.62, floor_ids=(10, 11, 12, 13, 14, 15),
                     floor_size: float = 0.15, seed: int = 0):
    """合成の配置: 高さ H のカメラを少し傾け（3°・−2°）、床の座標から 2° 回して置く。床のマーカーを画面の縁の内側に並べる。"""
    W, Hh = size
    f = (W / 2) / math.tan(math.radians(hfov_deg / 2))
    K = np.array([[f, 0, W / 2], [0, f, Hh / 2], [0, 0, 1.0]])
    rng = np.random.default_rng(seed)
    yaw = math.radians(2.0)
    Rz = np.array([[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]])
    R = cv2.Rodrigues(np.array([math.radians(3.0), math.radians(-2.0), 0.0]))[0] @ R0 @ Rz.T
    t = -R @ np.array([0.05, -0.03, H])
    xs, ys = 0.68 * H * W / 2 / f, 0.55 * H * Hh / 2 / f
    spots = [(-xs, -ys), (0, -ys), (xs, -ys), (-xs, ys), (0, ys), (xs, ys)]
    floor = {str(i): [round(float(x + rng.normal(0, 0.02)), 3), round(float(y + rng.normal(0, 0.02)), 3), float(rng.uniform(-20, 20))]
             for i, (x, y) in zip(floor_ids, spots)}
    return K, R, t, {"floor_size_m": floor_size, "floor": floor}, size


def marker_quad(x: float, y: float, yaw: float, h: float, size: float, tilt_deg: float = 0.0) -> np.ndarray:
    """機体のマーカーの 4 隅（床の座標）。tilt_deg は前の向きを軸に横へ倒した角度（転倒の真似）。"""
    r = size / 2
    loc = np.array([(r, r, 0), (r, -r, 0), (-r, -r, 0), (-r, r, 0)], float)   # 左上・右上・右下・左下（前 = 上、左 = +y の局所）
    a = math.radians(tilt_deg)
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    c, s = math.cos(yaw), math.sin(yaw)
    Rz = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    return (loc @ Rx.T) @ Rz.T + np.array([x, y, h])
