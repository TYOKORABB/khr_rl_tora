"""合成の画像で、真上のカメラの「手で持った板での校正 → 床のマーカーの配置の推定 → 機体の移動量」を通して確かめる（カメラ・実機なし）。

真のカメラは 12/9 の写真（TC-MC100 を台に付け、床のマーカー 150 mm を 6 枚）から当てはめた値。レンズの高さは本人の値 1.5 m に固定
（真上からだと焦点距離と高さはほとんど区別できない）。そのとき f 761.6 px、ゆがみ k1 −0.0282・k2 −0.0015、傾き 2.1°、横の画角 106°
（販売店の仕様は 112°）。床のマーカーの位置もその写真の当てはめ（中心で囲んだ範囲 約 3.5 × 1.7 m）。

  python -m real.overhead_cam_sim [--views 60] [--seed 0] [--robot-h 0.20] [--out experiments/real/auto_measure/overhead_sim_check.json]

見るもの:
  1. 校正: 板を画面全体に通した場合と真ん中だけの場合、ゆがみの係数 5 つ（既定）と k3 を固定した場合で、光線のずれを床の上の mm で
  2. 配置の推定: マーカーの位置の残り、カメラの高さ
  3. 移動量: 前進 1.2 m（真ん中・上の縁・下の縁）、横 0.6 m、その場の旋回 90°（真ん中・隅）の、前・横・向きの誤差
  4. 歩いている間の背中のマーカー（80 mm、ぶれ・傾き・上下の揺れあり）の検出の割合と位置の誤差
  5. 背中のマーカーの高さを定規で 5 mm 間違えたときの移動量の誤差
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np

from khr_common.paths import REPO_ROOT
from real.marker_track import ARUCO, CH_SQ, CH_SQUARES, DICT, ROBOT_ID, calibrate, charuco_board
from real.overhead_cam import R0, PoseEstimator, apply_tape_scale, estimate_layout

W, H = 1920, 1080
# 12/9 の写真（snap_20261209_190725）から当てはめた値（real/data/raw は git に入れないので値だけ残す）
TRUE = {"h": 1.5, "f": 761.6, "k": (-0.0282, -0.0015), "tilt_deg": (0.02, -2.11)}
FLOOR_1209 = {"10": (1.914, -0.744, -1.1), "11": (-1.598, -0.689, -5.8), "12": (1.893, 0.986, -0.1),
              "13": (-1.570, 0.932, 6.5), "14": (0.057, 0.877, 3.6), "15": (0.085, -0.496, -0.1)}
FLOOR_SIZE, ROBOT_SIZE = 0.15, 0.08
TERM = (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 100, 1e-12)


class TrueCam:
    """ゆがみのある真のカメラ。描くときは、ゆがみのない大きめの仮の画面に透視で描いてから、ゆがみの写像で引き直す。"""

    def __init__(self, f=TRUE["f"], k=TRUE["k"], h=TRUE["h"], tilt_deg=TRUE["tilt_deg"]):
        self.K = np.array([[f, 0, (W - 1) / 2], [0, f, (H - 1) / 2], [0, 0, 1.0]])
        self.dist = np.array([k[0], k[1], 0, 0, 0.0])
        self.R = cv2.Rodrigues(np.radians([tilt_deg[0], tilt_deg[1], 0.0]))[0] @ R0
        self.C = np.array([0.0, 0.0, h])
        self.t = -self.R @ self.C
        uv = np.stack(np.meshgrid(np.arange(W, dtype=np.float64), np.arange(H, dtype=np.float64)), -1).reshape(-1, 1, 2)
        xn = cv2.undistortPointsIter(uv, self.K, self.dist, None, None, TERM).reshape(H, W, 2)
        m = np.abs(xn).reshape(-1, 2).max(0) * f + 8
        self.Wv, self.Hv = int(2 * math.ceil(m[0])), int(2 * math.ceil(m[1]))
        self.Kv = np.array([[f, 0, self.Wv / 2], [0, f, self.Hv / 2], [0, 0, 1.0]])
        self.mapx = (xn[..., 0] * f + self.Wv / 2).astype(np.float32)
        self.mapy = (xn[..., 1] * f + self.Hv / 2).astype(np.float32)

    def proj_v(self, Pw: np.ndarray) -> np.ndarray:
        q = (Pw - self.C) @ self.R.T
        return (q[:, :2] / q[:, 2:3]) * self.Kv[0, 0] + self.Kv[:2, 2]

    def render(self, items, rng, bg=80, blur_sigma=0.7, noise=2.0, jpeg_q=85, motion_px=0.0, motion_dir=0.0) -> np.ndarray:
        """items: (濃淡の画像, その画像の外側の 4 隅の世界の座標 (4, 3)、左上・右上・右下・左下) の列。奥から順に描く。"""
        img = np.full((self.Hv, self.Wv), bg, np.float32)
        low = cv2.GaussianBlur(rng.normal(0, 6, (self.Hv // 8 + 1, self.Wv // 8 + 1)).astype(np.float32), (0, 0), 3)    # 床のむら
        img += cv2.resize(low, (self.Wv, self.Hv), interpolation=cv2.INTER_LINEAR)
        for tex, Pw in items:
            h, w = tex.shape
            src = np.float32([[-0.5, -0.5], [w - 0.5, -0.5], [w - 0.5, h - 0.5], [-0.5, h - 0.5]])
            M = cv2.getPerspectiveTransform(src, self.proj_v(Pw).astype(np.float32))
            warped = cv2.warpPerspective(tex.astype(np.float32), M, (self.Wv, self.Hv), flags=cv2.INTER_AREA)
            mask = cv2.warpPerspective(np.ones((h, w), np.float32), M, (self.Wv, self.Hv), flags=cv2.INTER_LINEAR)
            img = img * (1 - mask) + warped * mask
        out = cv2.remap(img, self.mapx, self.mapy, cv2.INTER_LINEAR)
        if motion_px > 0.5:
            n = int(math.ceil(motion_px)) * 2 + 1
            ker = np.zeros((n, n), np.float32)
            c = n // 2
            for s in np.linspace(-motion_px / 2, motion_px / 2, 4 * n):
                ker[int(round(c + s * math.sin(motion_dir))), int(round(c + s * math.cos(motion_dir)))] += 1
            out = cv2.filter2D(out, -1, ker / ker.sum())
        out = cv2.GaussianBlur(out, (0, 0), blur_sigma) + rng.normal(0, noise, out.shape)
        out = np.clip(out, 0, 255).astype(np.uint8)
        return cv2.imdecode(cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, jpeg_q])[1], cv2.IMREAD_GRAYSCALE)


def paper(marker_img: np.ndarray, pad_frac: float) -> np.ndarray:
    n = marker_img.shape[0]
    p = int(round(n * pad_frac))
    out = np.full((n + 2 * p, n + 2 * p), 235, np.uint8)
    out[p:p + n, p:p + n] = np.where(marker_img > 127, 235, 25)
    return out


def quad(center, yaw, size_x, size_y, z=0.0, tilt=(0.0, 0.0)) -> np.ndarray:
    """床の座標で、中心・向き・大きさの長方形の 4 隅（左上・右上・右下・左下、上 = 向きの左）。tilt は前後・左右の傾き [rad]。"""
    loc = np.array([(-size_x / 2, size_y / 2, 0), (size_x / 2, size_y / 2, 0), (size_x / 2, -size_y / 2, 0), (-size_x / 2, -size_y / 2, 0)])
    Rt = cv2.Rodrigues(np.array([tilt[0], tilt[1], 0.0]))[0]
    c, s = math.cos(yaw), math.sin(yaw)
    Rz = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    return (loc @ Rt.T) @ Rz.T + np.array([center[0], center[1], z])


def floor_items(floor=FLOOR_1209):
    items = []
    for i, (x, y, th) in floor.items():
        tex = paper(ARUCO.generateImageMarker(DICT, int(i), 120), 0.4)
        s = FLOOR_SIZE * tex.shape[0] / 120
        items.append((tex, quad((x, y), math.radians(th), s, s)))
    return items


ROBOT_TEX = paper(ARUCO.generateImageMarker(DICT, ROBOT_ID, 96), 0.15)


def robot_items(x, y, yaw, h, tilt=(0.0, 0.0)):
    """機体: 胴の暗い長方形（背中より 2 cm 下）と、背中の 80 mm のマーカー（白いふち 12 mm）。マーカーの上の辺が頭の向き。"""
    body = (np.full((8, 8), 45, np.uint8), quad((x, y), yaw + math.pi / 2, 0.20, 0.32, h - 0.02, tilt))
    s = ROBOT_SIZE * ROBOT_TEX.shape[0] / 96
    return [body, (ROBOT_TEX, quad((x, y), yaw - math.pi / 2, s, s, h, tilt))]          # quad の上の辺は向き 0 で +y なので −90°


def board_views(cam: TrueCam, n: int, coverage: str, rng) -> list:
    """手で持った校正の板。画面のどこに写すかを一様に選び、カメラから 0.5〜1.0 m、カメラにほぼ向けて ±30° 傾け、面内は自由に回す。"""
    b = charuco_board()
    sq_px = 60
    tex = b.generateImage((CH_SQUARES[0] * sq_px, CH_SQUARES[1] * sq_px), marginSize=0)
    m = int(0.012 / CH_SQ * sq_px)                                         # 紙の白いふち 12 mm
    tex = np.pad(tex, m, constant_values=255)
    tex = np.where(tex > 127, 235, 25).astype(np.uint8)
    bw, bh = CH_SQUARES[0] * CH_SQ + 0.024, CH_SQUARES[1] * CH_SQ + 0.024
    lo, hi = (0.06, 0.94) if coverage == "full" else (0.28, 0.72)
    frames = []
    for k in range(n):
        u, v = rng.uniform(lo, hi) * W, rng.uniform(lo, hi) * H
        xn = cv2.undistortPointsIter(np.array([[[u, v]]]), cam.K, cam.dist, None, None, TERM).ravel()
        ray = np.array([xn[0], xn[1], 1.0]); ray /= np.linalg.norm(ray)
        d = rng.uniform(0.5, 1.0)
        Cc = ray * d                                                        # カメラの座標の板の中心
        Rb = cv2.Rodrigues(np.array([rng.uniform(-0.52, 0.52), rng.uniform(-0.52, 0.52), 0.0]))[0] @ \
            cv2.Rodrigues(np.array([0.0, 0.0, rng.uniform(-math.pi, math.pi)]))[0]
        loc = np.array([(-bw / 2, -bh / 2, 0), (bw / 2, -bh / 2, 0), (bw / 2, bh / 2, 0), (-bw / 2, bh / 2, 0)])
        Pc = loc @ Rb.T + Cc                                                # 板の x = 画面の右、y = 画面の下（裏返らない）
        Pw = (Pc - cam.t) @ cam.R                                           # カメラ → 床（R は直交）
        g = cam.render([(tex, Pw)], rng, motion_px=rng.uniform(0, 2), motion_dir=rng.uniform(0, math.pi))
        frames.append((k, g))
    return frames


def ray_error_mm(cam: TrueCam, K, dist, region: str) -> dict:
    """真のカメラと校正の値で、同じ画素の光線が床（1.5 m 先）で何 mm ずれるか。全体の倍率（焦点距離）の違いは配置の推定で
    高さに吸収されるので、倍率を合わせてから比べる。region: center = 歩く範囲（床のマーカーの内側）、edge = 床のマーカーのあたり、corner = 画面の 4 隅。"""
    uv = np.stack(np.meshgrid(np.linspace(0, W - 1, 49), np.linspace(0, H - 1, 28)), -1).reshape(-1, 1, 2)
    a = cv2.undistortPointsIter(uv, cam.K, cam.dist, None, None, TERM).reshape(-1, 2)
    b = cv2.undistortPointsIter(uv, np.asarray(K), np.asarray(dist), None, None, TERM).reshape(-1, 2)
    s = float((a * b).sum() / (b * b).sum())
    e = np.linalg.norm(a - s * b, axis=1) * cam.C[2] * 1000
    r = np.abs(uv.reshape(-1, 2) - [(W - 1) / 2, (H - 1) / 2]) / [W / 2, H / 2]
    sel = {"center": (r[:, 0] < 0.75) & (r[:, 1] < 0.7), "edge": ((r[:, 0] >= 0.75) | (r[:, 1] >= 0.7)) & ~((r[:, 0] > 0.9) & (r[:, 1] > 0.9)),
           "corner": (r[:, 0] > 0.9) & (r[:, 1] > 0.9)}
    return {k: round(float(e[v].max()), 2) for k, v in sel.items()} | {"scale": round(s, 5)}


def align2d(A: np.ndarray, B: np.ndarray):
    """A（推定の床）→ B（本当の床）の回転と平行移動"""
    Ac, Bc = A - A.mean(0), B - B.mean(0)
    U, _, Vt = np.linalg.svd(Ac.T @ Bc)
    Rr = (U @ Vt).T
    if np.linalg.det(Rr) < 0:
        Vt[-1] *= -1; Rr = (U @ Vt).T
    return Rr, B.mean(0) - Rr @ A.mean(0)


def run(a) -> dict:
    rng = np.random.default_rng(a.seed)
    cam = TrueCam()
    out = {"true_camera": {"h_m": TRUE["h"], "f_px": TRUE["f"], "k": TRUE["k"], "tilt_deg": TRUE["tilt_deg"]}, "calib": {}}
    calibs = {}
    for cov in ("full", "center"):
        frames = board_views(cam, a.views, cov, rng)
        for name, flags in (("5", 0), ("fixk3", cv2.CALIB_FIX_K3)):
            try:
                c = calibrate(frames, every=1, flags=flags)
            except SystemExit as e:
                out["calib"][f"{cov}_{name}"] = {"error": str(e)}
                continue
            err = ray_error_mm(cam, c["K"], c["dist"], "")
            out["calib"][f"{cov}_{name}"] = {"rms_px": c["rms_px"], "frames": c["frames"], "f": round(c["K"][0][0], 1),
                                             "dist": [round(v, 4) for v in c["dist"]], "ray_err_mm": err}
            calibs[f"{cov}_{name}"] = c
            print(f"[calib] 板を{'画面全体' if cov == 'full' else '真ん中だけ'}・{'係数 5 つ' if name == '5' else 'k3 固定'}: 再投影 {c['rms_px']} px（{c['frames']} 枚）、"
                  f"f {c['K'][0][0]:.1f}（真 {TRUE['f']}）、光線のずれ 歩く範囲 {err['center']} mm・床のマーカーのあたり {err['edge']} mm・画面の隅 {err['corner']} mm", flush=True)

    # 配置の推定と移動量（板を画面全体に通した既定の校正、と真ん中だけの校正で）
    fl = floor_items()
    lay_frames = [cam.render(fl, rng) for _ in range(15)]
    xs = [v[0] for v in FLOOR_1209.values()]; ys = [v[1] for v in FLOOR_1209.values()]
    m = 0.15
    x0, x1, y0, y1 = min(xs) + m, max(xs) - m, min(ys) + m, max(ys) - m
    yc = (y0 + y1) / 2
    cases = [("前進 1.2 m・真ん中", (x0 + 0.1, yc, 0.0), (x0 + 1.3, yc + 0.03, math.radians(-4))),
             ("前進 1.2 m・上の縁", (x0 + 0.1, y1 - 0.05, 0.0), (x0 + 1.3, y1 - 0.05, 0.0)),
             ("前進 1.2 m・下の縁", (x1 - 1.3, y0 + 0.05, 0.0), (x1 - 0.1, y0 + 0.05, 0.0)),
             ("後退 1.0 m・右寄り", (x1 - 0.1, yc, 0.0), (x1 - 1.1, yc - 0.05, math.radians(3))),
             ("左へ 0.6 m（頭は +y）", (0.3, yc, math.pi / 2), (-0.3, yc + 0.04, math.pi / 2 + 0.05)),
             ("旋回 90°・真ん中", (0.0, yc, 0.0), (0.02, yc - 0.01, math.pi / 2)),
             ("旋回 90°・右上の隅", (x1 - 0.1, y1 - 0.1, 0.0), (x1 - 0.12, y1 - 0.08, math.pi / 2))]

    def still_pose(est, p, h, n=8):
        ps = []
        for _ in range(n):
            g = cam.render(fl + robot_items(p[0], p[1], p[2], h), rng)
            r = est(g)
            if r["pose"] is not None:
                ps.append(r["pose"])
        if not ps:
            return None
        ps = np.array(ps)
        yaw = math.atan2(np.sin(ps[:, 2]).mean(), np.cos(ps[:, 2]).mean())
        return np.array([np.median(ps[:, 0]), np.median(ps[:, 1]), yaw])

    def qty(p0, p1):
        f = np.array([math.cos(p0[2]), math.sin(p0[2])]); left = np.array([-f[1], f[0]])
        d = np.array(p1[:2]) - np.array(p0[:2])
        dy = (math.degrees(p1[2] - p0[2]) + 180) % 360 - 180
        return float(d @ f), float(d @ left), dy

    out["moves"] = {}
    true_d = lambda i, j: float(np.hypot(FLOOR_1209[i][0] - FLOOR_1209[j][0], FLOOR_1209[i][1] - FLOOR_1209[j][1]))
    tape = [("11", "10", round(true_d("11", "10") + rng.normal(0, 0.002), 3)), ("13", "12", round(true_d("13", "12") + rng.normal(0, 0.002), 3))]
    out["tape"] = tape
    for cname in ("full_fixk3", "full_5", "center_fixk3", "center_5"):
        if cname not in calibs:
            continue
        c = calibs[cname]
        K, dist = np.array(c["K"]), np.array(c["dist"])
        for scale in ("tape", "print"):
            lay = estimate_layout(lay_frames, K, dist, FLOOR_SIZE)
            if scale == "tape":
                apply_tape_scale(lay, tape)
            ids = sorted(lay["floor"])
            A_ = np.array([lay["floor"][i][:2] for i in ids]); B_ = np.array([FLOOR_1209[i][:2] for i in ids])
            Rr, tr = align2d(A_, B_)
            res_mm = np.linalg.norm(A_ @ Rr.T + tr - B_, axis=1) * 1000
            key = f"{cname}+{scale}"
            rec = {"layout_fit_rms_px": lay["fit_rms_px"], "layout_res_max_mm": round(float(res_mm.max()), 2),
                   "cam_height_m": lay["camera"]["height_m"], "cam_tilt_deg": lay["camera"]["tilt_deg"], "cases": {}}
            variants = [("ruler_ok", a.robot_h)] + ([("ruler_+5mm", a.robot_h + 0.005)] if key == "full_fixk3+tape" else [])
            for vname, h_used in variants:
                est = PoseEstimator({"K": K.tolist(), "dist": dist.tolist(), "size": [W, H]}, dict(lay, robot_size_m=ROBOT_SIZE, robot_height_m=h_used))
                worst = [0.0, 0.0, 0.0]
                for name, p0, p1 in cases:
                    m0, m1 = still_pose(est, p0, a.robot_h), still_pose(est, p1, a.robot_h)
                    if m0 is None or m1 is None:
                        rec["cases"][f"{vname}:{name}"] = "見えない"
                        worst = [float("inf")] * 3
                        continue
                    tq, mq = qty(p0, p1), qty(m0, m1)
                    e = [round((mq[0] - tq[0]) * 1000, 1), round((mq[1] - tq[1]) * 1000, 1), round(mq[2] - tq[2], 2)]
                    worst = [max(worst[0], abs(e[0])), max(worst[1], abs(e[1])), max(worst[2], abs(e[2]))]
                    rec["cases"][f"{vname}:{name}"] = {"true": [round(v, 4) for v in tq], "err_along_mm": e[0], "err_lateral_mm": e[1], "err_heading_deg": e[2]}
                    if a.verbose:
                        print(f"    {vname} {name}: 前 {e[0]:+.1f} mm、横 {e[1]:+.1f} mm、向き {e[2]:+.2f}°")
                rec[f"worst_{vname}"] = {"along_mm": worst[0], "lateral_mm": worst[1], "heading_deg": worst[2]}
                fw = rec["cases"].get(f"{vname}:前進 1.2 m・真ん中", {})
                lab = {"full": "板が画面全体", "center": "板が真ん中だけ"}[cname.split("_")[0]] + "・" + ("係数 5 つ" if cname.endswith("_5") else "k3 固定") + \
                    "・縮尺 " + ("メジャー" if scale == "tape" else "印刷の大きさ") + ("" if vname == "ruler_ok" else "・背中の高さを +5 mm 間違え")
                print(f"[move] {lab}: 配置の残り {rec['layout_res_max_mm']} mm、カメラの高さ {rec['cam_height_m']:.4f} m｜"
                      f"7 通りの最大の誤差 前 {worst[0]:.1f} mm・横 {worst[1]:.1f} mm・向き {worst[2]:.2f}°"
                      + (f"（前進 1.2 m・真ん中 {fw['err_along_mm']:+.1f} mm）" if isinstance(fw, dict) and fw else ""), flush=True)
            out["moves"][key] = rec

    # 歩いている間の背中のマーカー: ぶれ（0.3 m/s × 8.3 ms ≈ 2.5 mm、揺れを足して最大 4 px）、前後・左右の傾き ±8°、上下の揺れ ±1 cm
    c = calibs.get("full_fixk3")
    if c is not None:
        K, dist = np.array(c["K"]), np.array(c["dist"])
        lay = apply_tape_scale(estimate_layout(lay_frames, K, dist, FLOOR_SIZE), tape)
        ids = sorted(lay["floor"])
        Rr, tr = align2d(np.array([lay["floor"][i][:2] for i in ids]), np.array([FLOOR_1209[i][:2] for i in ids]))
        est = PoseEstimator({"K": K.tolist(), "dist": dist.tolist(), "size": [W, H]}, dict(lay, robot_size_m=ROBOT_SIZE, robot_height_m=a.robot_h))
        n_ok, errs, yerrs = 0, [], []
        for k in range(a.walk_frames):
            x, y, yaw = rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(-math.pi, math.pi)
            dh = rng.uniform(-0.01, 0.01)
            g = cam.render(fl + robot_items(x, y, yaw, a.robot_h + dh, tuple(rng.uniform(-0.14, 0.14, 2))), rng,
                           motion_px=rng.uniform(0, 4), motion_dir=rng.uniform(0, math.pi))
            r = est(g)
            if r["pose"] is None:
                continue
            n_ok += 1
            pm = Rr @ np.array(r["pose"][:2]) + tr
            errs.append(np.linalg.norm(pm - [x, y]) * 1000)
            dyaw = r["pose"][2] + math.atan2(Rr[1, 0], Rr[0, 0]) - yaw
            yerrs.append(abs((math.degrees(dyaw) + 180) % 360 - 180))
        errs, yerrs = np.array(errs), np.array(yerrs)
        out["walking"] = {"frames": a.walk_frames, "detected": n_ok, "pos_err_mm_p50": round(float(np.median(errs)), 1),
                          "pos_err_mm_p95": round(float(np.percentile(errs, 95)), 1), "yaw_err_deg_p95": round(float(np.percentile(yerrs, 95)), 2)}
        print(f"[walking] 背中のマーカーの検出 {n_ok}/{a.walk_frames}、位置の誤差 中央 {out['walking']['pos_err_mm_p50']} mm・95 % {out['walking']['pos_err_mm_p95']} mm"
              f"（上下の揺れ ±1 cm を含む）、向きの誤差 95 % {out['walking']['yaw_err_deg_p95']}°", flush=True)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--views", type=int, default=60, help="校正の板のフレームの数（本番は 30 秒から 60 枚ほど選ぶ）")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--robot-h", type=float, default=0.20, help="背中のマーカーの床からの高さ [m]（本番は定規で測る）")
    ap.add_argument("--walk-frames", type=int, default=300)
    ap.add_argument("--verbose", action="store_true", help="移動量の 7 通りを 1 つずつ出す")
    ap.add_argument("--out", default=str(REPO_ROOT / "experiments" / "real" / "auto_measure" / "overhead_sim_check.json"))
    a = ap.parse_args(argv)
    out = run(a)
    out["args"] = {k: v for k, v in vars(a).items() if k != "out"}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"[ok  ] {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
