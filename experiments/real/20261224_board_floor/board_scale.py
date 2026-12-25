"""床に平らに置いた校正の ChArUco の板（5 × 7 マス、1 マス 35 mm、印刷の大きさ）で、真上のカメラの配置の縮尺を確かめる（2026-12-24）。

メジャーも定規も使わない（本人の方針 12/24）。板の内側の角を検出し、配置（layout.json）のカメラで床の高さ 0 の点に直して、
板の上の座標（印刷の値）と相似変換（回転・平行移動・縮尺）で重ねる。縮尺が 1 なら配置の縮尺は印刷と合う。
板は小さく写る（1 マス約 18 画素）ので、画像を 2 倍に拡大し、検出の設定を緩めてから検出する（既定の設定では 0 個だった）。
板は厚み 33.5 mm の木の板に貼ってある（本人 12/24）ので、床でなくその高さの面に直す（--board-h）。
縮尺 s は、配置全体（床のマーカーの位置とカメラの高さ）を f 倍したとき s(f) ∝ (H f − h) なので、s = 1 になる f* も出す。

  python experiments/real/20261224_board_floor/board_scale.py <録画のフォルダ> --layout L.json [--board-h 0.0335] [--json out.json]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from real.marker_track import CH_SQ, charuco_board, ray_plane  # noqa: E402
from real.overhead_cam import PoseEstimator  # noqa: E402


def similarity(A: np.ndarray, B: np.ndarray):
    """B ≈ s R A + t（2 次元）。返すのは s と残りの RMS [m]。"""
    ma, mb = A.mean(0), B.mean(0)
    a, b = A - ma, B - mb
    U, S, Vt = np.linalg.svd(b.T @ a)
    d = np.sign(np.linalg.det(U @ Vt))
    D = np.diag([1, d])
    R = U @ D @ Vt
    s = float(np.trace(np.diag(S) @ D) / (a ** 2).sum())
    res = b - s * (R @ a.T).T
    return s, float(np.sqrt((res ** 2).sum(1).mean()))


def scaled(lay: dict, k: float) -> dict:
    lay = copy.deepcopy(lay)
    lay["floor"] = {i: [v[0] * k, v[1] * k, *v[2:]] for i, v in lay["floor"].items()}
    lay["camera"]["height_m"] *= k
    lay["floor_size_m"] *= k
    return lay


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("rec")
    p.add_argument("--layout", required=True)
    p.add_argument("--calib", default="real/calib/overhead_cam.json")
    p.add_argument("--every", type=int, default=3)
    p.add_argument("--board-h", type=float, default=0.0335, help="板の面の床からの高さ [m]（木の板の厚み、本人 12/24）")
    p.add_argument("--json", default=None)
    a = p.parse_args()
    calib = json.loads(Path(a.calib).read_text())
    lay = json.loads(Path(a.layout).read_text())
    k = lay.get("tape_scale", {}).get("factor", 1.0)
    variants = {"今の配置（メジャーの補正あり）": lay, "印刷の大きさ（メジャーの補正なし）": scaled(lay, 1 / k)}
    ests = {n: PoseEstimator(calib, L) for n, L in variants.items()}
    board = charuco_board()
    dp = cv2.aruco.DetectorParameters()
    dp.minMarkerPerimeterRate = 0.005
    dp.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    dp.adaptiveThreshWinSizeMin, dp.adaptiveThreshWinSizeMax, dp.adaptiveThreshWinSizeStep = 3, 53, 4
    cp = cv2.aruco.CharucoParameters()
    cp.minMarkers = 1
    det = cv2.aruco.CharucoDetector(board, cp, dp)
    obj_all = board.getChessboardCorners()[:, :2] * np.array([1.0, -1.0])   # 板の座標は y が下・z が板の奥（床の座標と鏡の関係）なので y を反転
    rec = Path(a.rec)
    T = np.loadtxt(rec / "cam_t.csv", delimiter=",", skiprows=1)
    cap = cv2.VideoCapture(str(rec / "cam.mp4"))
    rows = []
    fi = -1
    while True:
        ok, img = cap.read()
        if not ok:
            break
        fi += 1
        if fi % a.every:
            continue
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        g2 = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        cc, ids, _, _ = det.detectBoard(g2)
        if ids is None or len(ids) < 8:
            continue
        px = cc.reshape(-1, 2) / 2.0
        obj = obj_all[ids.ravel()]
        out = {"frame": fi, "t": float(T[min(fi, len(T) - 1), 1]), "n": int(len(ids)), "center_px": px.mean(0).round(1).tolist()}
        for n, est in ests.items():
            P = ray_plane(px, est.K, est.dist, est.R, est.t, a.board_h)[:, :2]
            s, rms = similarity(obj, P)
            out[n] = {"scale": s, "rms_mm": rms * 1000, "center_m": P.mean(0).round(3).tolist()}
        rows.append(out)
    if not rows:
        print("板を検出できなかった")
        return 1
    # 止まっている区間（板の中心が 5 mm 以内）に分ける
    segs, cur = [], [rows[0]]
    n0 = next(iter(variants))
    for r in rows[1:]:
        if np.linalg.norm(np.subtract(r[n0]["center_m"], cur[-1][n0]["center_m"])) < 0.005 and r["frame"] - cur[-1]["frame"] <= 3 * a.every:
            cur.append(r)
        else:
            segs.append(cur)
            cur = [r]
    segs.append(cur)
    segs = [s for s in segs if len(s) >= 5]
    print(f"検出できたフレーム {len(rows)}、止まっていた区間 {len(segs)}（5 フレーム以上）")
    summ = {"n_frames": len(rows), "segments": []}
    for n in variants:
        print(f"\n## {n}")
        print("| 区間 | 板の中心 x・y [m] | フレーム | 角の数 | 縮尺 − 1 [%] | 重ねた残り [mm] |")
        print("|---|---|---|---|---|---|")
        sc = []
        for i, s in enumerate(segs):
            v = np.array([r[n]["scale"] for r in s])
            sc.append(float(np.median(v)))
            print(f"| {i + 1} | {s[len(s) // 2][n]['center_m'][0]:+.2f}・{s[len(s) // 2][n]['center_m'][1]:+.2f} | {len(s)} | "
                  f"{int(np.median([r['n'] for r in s]))} | {(np.median(v) - 1) * 100:+.2f} ± {np.std(v) * 100:.2f} | "
                  f"{np.median([r[n]['rms_mm'] for r in s]):.2f} |")
        print(f"区間の中央値の平均: 縮尺 − 1 = {(np.mean(sc) - 1) * 100:+.2f} %（区間どうしの標準偏差 {np.std(sc) * 100:.2f} %）")
        summ[n] = {"scale_minus1_pct_mean": (np.mean(sc) - 1) * 100, "scale_minus1_pct_sd": np.std(sc) * 100, "per_segment": sc,
                   "centers_m": [s_[len(s_) // 2][n]["center_m"] for s_ in segs]}
    # s = 1 になる配置の倍率 f*（印刷の大きさの配置を 1 とする）
    n1 = "印刷の大きさ（メジャーの補正なし）"
    H1 = variants[n1]["camera"]["height_m"]
    s1 = 1 + summ[n1]["scale_minus1_pct_mean"] / 100
    f_star = (a.board_h + (H1 - a.board_h) / s1) / H1
    summ["board_h_m"] = a.board_h
    summ["f_star_vs_print"] = f_star
    summ["f_tape_vs_print"] = k
    print(f"\n板の縮尺が 1 になる配置の倍率: 印刷の大きさの {f_star:.5f} 倍（メジャーの補正は {k:.5f} 倍）。"
          f"カメラの高さ {H1 * f_star:.4f} m（今の配置 {lay['camera']['height_m']:.4f} m）")
    if a.json:
        Path(a.json).write_text(json.dumps(summ, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
