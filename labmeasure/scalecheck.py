"""縮尺の確かめ: 校正の板（ChArUco）を床に平らに置いて写し、配置（layout）で床の座標に直した板の大きさを、板の実寸と比べる。

メジャーや定規で床の距離を測らずに、配置の縮尺（カメラの高さと床のマーカーの位置）が合っているかを確かめる（2026-12-24）。
本番の測定（experiments/real/20261224_board_floor/board_scale.py、12/24）と同じ計算を、研究室版に写したもの。

  python -m labmeasure scalecheck 板の動画 --calib calib.json --layout layout.json [--board-h 0.0] [--print-scale 1.0]

- 板は床に平らに置き、範囲の何か所か（真ん中・四隅の近く）に 2〜3 秒ずつ止めて置き直す。止まった区間ごとに 1 つの値を出す。
- --board-h: 板の上の面の床からの高さ [m]（板を厚い台紙に貼ったらその厚み。紙だけなら 0）。
- --print-scale: 印刷の縮み（実物 ÷ PDF の大きさ）。床のマーカーと同じ印刷機で刷ったなら、床のマーカーの縮みと同じ値にする。
  そうすると、この確かめは「床のマーカーと板の比べ」になり、縮みの値そのものにはよらない。
- 出力: 区間ごとの「縮尺の誤差 = 測った板の大きさ ÷ 板の実寸 − 1」と当てはめの残り、全体の平均 ± 標準偏差、
  配置をどの倍率で直せば合うか（f*）。f* は layout の apply_tape_scale と同じ向き（距離とカメラの高さに掛ける）。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

from labmeasure.core import ARUCO, CH_SQ, camera_pose_from_layout, charuco_board, ray_plane


def board_detector() -> "cv2.aruco.CharucoDetector":
    """小さく写った板でも隅が取れる設定（12/24 の実物で決めた。既定の設定では 0 個だった）。画像は 2 倍に拡大して渡す。"""
    p = ARUCO.DetectorParameters()
    p.minMarkerPerimeterRate = 0.005
    p.cornerRefinementMethod = ARUCO.CORNER_REFINE_SUBPIX
    p.adaptiveThreshWinSizeMin, p.adaptiveThreshWinSizeMax, p.adaptiveThreshWinSizeStep = 3, 53, 4
    cp = ARUCO.CharucoParameters()
    cp.minMarkers = 1
    return ARUCO.CharucoDetector(charuco_board(), cp, p)


def detect_board(gray, det=None, upscale: int = 2) -> tuple[np.ndarray, np.ndarray]:
    """→ (隅の ID (N,), 画素 (N, 2))。見つからなければ空。"""
    g = cv2.resize(gray, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_CUBIC) if upscale > 1 else gray
    cc, ci, _, _ = (det or board_detector()).detectBoard(g)
    if ci is None or len(ci) == 0:
        return np.zeros(0, int), np.zeros((0, 2))
    return ci.ravel().astype(int), cc.reshape(-1, 2) / upscale


def similarity_fit(A: np.ndarray, B: np.ndarray) -> tuple[float, float, float]:
    """B ≈ s R A + t（2 次元、回転だけ。鏡映は許さない）→ (s, 回転 [rad], 残りの RMS)。"""
    ca, cb = A.mean(0), B.mean(0)
    A0, B0 = A - ca, B - cb
    U, S, Vt = np.linalg.svd(A0.T @ B0)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1.0, d])
    R = Vt.T @ D @ U.T
    s = float(np.trace(np.diag(S) @ D) / np.sum(A0 ** 2))
    res = B0 - s * A0 @ R.T
    return s, math.atan2(R[1, 0], R[0, 0]), float(np.sqrt(np.mean(np.sum(res ** 2, 1))))


def frame_scale(ids, px, K, dist, R, t, board_h: float, print_scale: float) -> dict | None:
    """1 枚の画像の板 → {s: 縮尺（測った ÷ 実寸）, res_mm, center, n}。板の座標の向き（y の上下）は残りの小さい方を取る。"""
    if len(ids) < 6:
        return None
    obj = charuco_board().getChessboardCorners()[ids][:, :2] * print_scale
    P = ray_plane(px, K, dist, R, t, board_h)[:, :2]
    best = None
    for flip in (1.0, -1.0):
        s, rot, res = similarity_fit(obj * np.array([1.0, flip]), P)
        if s > 0 and (best is None or res < best[2]):
            best = (s, rot, res)
    s, rot, res = best
    return {"s": s, "res_mm": res * 1000, "center": P.mean(0).tolist(), "n": int(len(ids)), "rot_deg": math.degrees(rot)}


def still_groups(rows: list[dict], move_m: float = 0.01, min_frames: int = 5, merge_m: float = 0.03) -> list[list[dict]]:
    """板の中心が move_m より動かない続きのフレームをまとめる（置き直しの間を分ける）。中心が merge_m 以内の続きの区間は 1 つにする。"""
    groups, cur = [], []
    for r in rows:
        if cur and np.linalg.norm(np.array(r["center"]) - np.array(cur[-1]["center"])) > move_m:
            groups.append(cur)
            cur = []
        cur.append(r)
    if cur:
        groups.append(cur)
    merged: list[list[dict]] = []   # 手で触れたなどで割れた、同じ場所の続きの区間はまとめる
    for g in groups:
        c = np.mean([r["center"] for r in g], 0)
        if merged and np.linalg.norm(c - np.mean([r["center"] for r in merged[-1]], 0)) < merge_m:
            merged[-1].extend(g)
        else:
            merged.append(list(g))
    return [g for g in merged if len(g) >= min_frames]


def analyze(frames, calib: dict, layout: dict, board_h: float = 0.0, print_scale: float = 1.0, every: int = 1) -> dict:
    """frames: (時刻, グレーの画像) の列。"""
    K, dist = np.array(calib["K"]), np.array(calib["dist"])
    R, t = camera_pose_from_layout(layout)
    det = board_detector()
    rows = []
    for k, (tm, g) in enumerate(frames):
        if k % every:
            continue
        ids, px = detect_board(g, det)
        r = frame_scale(ids, px, K, dist, R, t, board_h, print_scale)
        if r is not None:
            r["t"] = float(tm)
            rows.append(r)
    places = []
    for g in still_groups(rows):
        s = np.array([r["s"] for r in g])
        places.append({"t0": g[0]["t"], "t1": g[-1]["t"], "frames": len(g), "center_m": np.round(np.mean([r["center"] for r in g], 0), 3).tolist(),
                       "scale_err_pct": round(float((np.median(s) - 1) * 100), 3), "frame_sd_pct": round(float(np.std(s) * 100), 3),
                       "res_mm": round(float(np.median([r["res_mm"] for r in g])), 2), "corners": int(np.median([r["n"] for r in g]))})
    out = {"board_h_m": board_h, "print_scale": print_scale, "square_m": CH_SQ * print_scale, "frames_with_board": len(rows), "places": places}
    if places:
        e = np.array([p["scale_err_pct"] for p in places])
        out["scale_err_pct_mean"] = round(float(e.mean()), 3)
        out["scale_err_pct_sd"] = round(float(e.std(ddof=1)), 3) if len(e) > 1 else None
        out["layout_factor"] = round(float(1 / (1 + e.mean() / 100)), 5)
    return out


def text(res: dict) -> str:
    L = [f"板の高さ {res['board_h_m'] * 1000:.1f} mm、印刷の縮み {res['print_scale']:.4f}（1 マス {res['square_m'] * 1000:.2f} mm）、"
         f"板が写ったフレーム {res['frames_with_board']}"]
    if not res["places"]:
        return "\n".join(L + ["止まった区間が見つからない（板を 2〜3 秒ずつ止めて置く）"])
    L.append("")
    L.append("| 区間 | 時刻 [s] | 中心 x, y [m] | 縮尺の誤差 [%] | フレームの揺れ [%] | 当てはめの残り [mm] | 隅の数 |")
    L.append("|---|---|---|---|---|---|---|")
    for i, p in enumerate(res["places"], 1):
        L.append(f"| {i} | {p['t0']:.1f}〜{p['t1']:.1f} | {p['center_m'][0]:+.2f}, {p['center_m'][1]:+.2f} | {p['scale_err_pct']:+.2f} | "
                 f"{p['frame_sd_pct']:.2f} | {p['res_mm']:.1f} | {p['corners']} |")
    L.append("")
    sd = res.get("scale_err_pct_sd")
    L.append(f"縮尺の誤差 {res['scale_err_pct_mean']:+.2f} %" + (f" ± {sd:.2f} %（区間の間の標準偏差）" if sd is not None else "")
             + f"。配置を {res['layout_factor']:.5f} 倍にすると板の大きさが合う（距離とカメラの高さに掛ける）。")
    L.append("正なら、この配置は距離を長く出している。区間の間の違いが大きいときは、場所による違い（レンズのゆがみの残り・床のうねり）を疑う。")
    return "\n".join(L)


def run(video: Path, calib_path: Path, layout_path: Path, board_h: float, print_scale: float, every: int = 1) -> tuple[dict, str]:
    from labmeasure.sources import video_frames  # 読み込みは sources に任せる（時刻の CSV があれば使う）
    calib = json.loads(Path(calib_path).read_text())
    layout = json.loads(Path(layout_path).read_text())
    frames = ((t, cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img) for t, img in video_frames(Path(video)))
    res = analyze(frames, calib, layout, board_h, print_scale, every)
    return res, text(res)


# ---- 合成画像（selftest 用） -------------------------------------------------------------------------------
def render_board(K, R, t, size, center_xy, yaw_deg: float, h: float, print_scale: float = 1.0, floor_gray: int = 170, px_per_sq: int = 120):
    """校正の板を床の z = h に置いた合成の画像。"""
    W, H = size
    nx, ny = charuco_board().getChessboardSize()
    img_b = charuco_board().generateImage((nx * px_per_sq, ny * px_per_sq), marginSize=0)
    bw, bh = nx * CH_SQ * print_scale, ny * CH_SQ * print_scale
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    loc = np.array([[-bw / 2, bh / 2], [bw / 2, bh / 2], [bw / 2, -bh / 2], [-bw / 2, -bh / 2]])   # 画像の左上・右上・右下・左下（画像の上 = 床の +y）
    P = np.c_[loc @ np.array([[c, s], [-s, c]]) + np.array(center_xy), np.full(4, h)]
    rv, _ = cv2.Rodrigues(R)
    px, _ = cv2.projectPoints(P.astype(np.float64), rv, t, K, None)
    e0, e1, e2 = -0.5, img_b.shape[1] - 0.5, img_b.shape[0] - 0.5
    M = cv2.getPerspectiveTransform(np.float32([[e0, e0], [e1, e0], [e1, e2], [e0, e2]]), px.reshape(4, 2).astype(np.float32))
    out = np.full((H, W), floor_gray, np.uint8)
    warped = cv2.warpPerspective(img_b, M, (W, H), flags=cv2.INTER_AREA, borderValue=0)
    mask = cv2.warpPerspective(np.full(img_b.shape, 255, np.uint8), M, (W, H), flags=cv2.INTER_NEAREST) > 0
    out[mask] = warped[mask]
    return out
