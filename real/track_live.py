"""真上の USB カメラで、機体の背中のマーカーをその場で追い、止まっている区間で区切って 1 回ごとの移動量を出す（2026-12-17）。

機体の動かし方は問わない（walk_session・コンソール・手で動かす）。指令は一切送らない。

  python -m real.track_live run --robot-height 0.30 --seconds 60            # 床のマーカーの配置を始めに測り、60 秒追う（Ctrl+C で早く終わる）
  python -m real.track_live run --layout LAYOUT.json --seconds 60           # 測っておいた配置（real.overhead_cam layout）を使う
  python -m real.track_live selftest                                        # 偽のカメラで、決めた移動を測れるか

出力（既定 real/data/raw/auto_measure/track_<時刻>/、git に入れない）: cam.mp4・cam_t.csv（録画と時刻）、layout.json、
pose.csv（t_s, x_m, y_m, yaw_deg）、runs.json（1 回ごとの量、marker_track.segment_runs と同じ決まり）、path.jpg（軌跡を重ねた画像）。
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from khr_common.paths import REPO_ROOT
from real.auto_measure import PoseTracker
from real.marker_track import segment_runs
from real.overhead_cam import RAW, Camera, FakeCamera, PoseEstimator, apply_from_calib, estimate_layout, grab, synthetic_setup

CALIB = REPO_ROOT / "real" / "calib" / "overhead_cam.json"


def follow(cam, est: PoseEstimator, seconds: float, every_s: float = 1.0):
    """seconds 秒追う。(行 [t, x, y, 向き deg], カメラのずれ mm の列) を返す"""
    tr = PoseTracker(cam, est).start()
    t0, shown, shift = time.monotonic(), 0.0, []
    try:
        while time.monotonic() - t0 < seconds:
            time.sleep(0.05)
            if time.monotonic() - shown >= every_s:
                shown = time.monotonic()
                lt = cam.latest()
                s = est.cam_shift_mm(est.detect(lt[1])) if lt else None
                if s is not None:
                    shift.append(s)
                r = tr.latest(0.3)
                print(f"[track] {shown - t0:5.1f} s  " + ("見えない" if r is None else f"x {r[1]:+.3f} m  y {r[2]:+.3f} m  向き {math.degrees(r[3]):+7.1f}°")
                      + ("" if s is None else f"  カメラのずれ {s:.1f} mm"), flush=True)
    except KeyboardInterrupt:
        print("[info] 止めた")
    finally:
        tr.stop()
    w = np.array(tr.rows).reshape(-1, 5)
    rows = [[round(float(r[0] - t0), 4)] + ([None] * 3 if math.isnan(r[1]) else [float(r[1]), float(r[2]), math.degrees(r[3])]) for r in w]
    return rows, shift


def summarize(rows, shift) -> dict:
    ok = np.array([r[1] is not None for r in rows])
    t = np.array([r[0] for r in rows])
    gap = float(np.max(np.diff(np.r_[t[0], t[ok], t[-1]]))) if ok.any() else None
    return {"frames": len(rows), "fps": round((len(rows) - 1) / max(t[-1] - t[0], 1e-6), 1), "detect_rate": round(float(ok.mean()), 4),
            "longest_gap_s": None if gap is None else round(gap, 3), "cam_shift_mm_max": round(max(shift), 2) if shift else None,
            # 止まっているときの向きの揺れ（±0.3° ほど）で切れた区間は、動いていないので除く
            "runs": [r for r in (segment_runs({"rows": rows}) if ok.sum() > 20 else []) if r["distance_m"] > 0.02 or abs(r["heading_change_deg"]) > 2.0]}


def show(s: dict):
    print(f"[ok  ] {s['frames']} フレーム（{s['fps']} fps）、検出 {s['detect_rate'] * 100:.1f} %、途切れの最長 {s['longest_gap_s']} s、カメラのずれの最大 {s['cam_shift_mm_max']} mm")
    for k, r in enumerate(s["runs"], 1):
        print(f"[run {k}] {r['t_start_s']}〜{r['t_end_s']} s  前 {r['along_m']:+.3f} m・左 {r['lateral_m']:+.3f} m・向き {r['heading_change_deg']:+.1f}°"
              + ("" if r["steady_speed_mps"] is None else f"・一定の速さ {r['steady_speed_mps']:.3f} m/s") + ("" if r["valid_by_track"] else "（追跡が途切れた）"))
    if not s["runs"]:
        print("[info] 止まった区間にはさまれた動きは無かった")


def draw_path(gray, est: PoseEstimator, rows, path: Path):
    im = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    rv = cv2.Rodrigues(est.R)[0]
    P = np.array([[r[1], r[2], est.h] for r in rows if r[1] is not None])
    if len(P):
        q = cv2.projectPoints(P, rv, est.t, est.K, est.dist)[0].reshape(-1, 1, 2).round().astype(np.int32)
        cv2.polylines(im, [q], False, (0, 200, 255), 2, cv2.LINE_AA)
        for p, col in ((q[0, 0], (0, 255, 0)), (q[-1, 0], (0, 0, 255))):                # 始め 緑、終わり 赤
            cv2.circle(im, (int(p[0]), int(p[1])), 9, col, 2, cv2.LINE_AA)
    cv2.imwrite(str(path), im)


def cmd_run(a) -> int:
    calib = json.loads(Path(a.calib).read_text())
    out = Path(a.out) if a.out else RAW / f"track_{dt.datetime.now():%Y%m%d_%H%M%S}"
    if out.exists():
        raise SystemExit(f"[error] {out} はもうある")
    apply_from_calib(a.dev, calib)
    cam = Camera(a.dev, tuple(calib["size"]), a.fps, record_dir=out).start()
    try:
        time.sleep(1.0)
        if a.layout:
            lay = json.loads(Path(a.layout).read_text())
        else:
            if a.robot_height is None:
                raise SystemExit("[error] --layout か --robot-height（背中のマーカーの高さ m）を書いてください")
            lay = estimate_layout(grab(cam, 2.0), np.array(calib["K"]), np.array(calib["dist"]), a.floor_size)
        if a.robot_height is not None:
            lay["robot_height_m"] = a.robot_height
        lay.setdefault("robot_size_m", 0.057)
        (out / "layout.json").write_text(json.dumps(lay, indent=1, ensure_ascii=False))
        est = PoseEstimator(calib, lay)
        print(f"[info] カメラの高さ {lay['camera']['height_m']:.3f} m、床のマーカー {sorted(lay['floor'])}。追い始めた", flush=True)
        rows, shift = follow(cam, est, a.seconds)
        last = cam.latest()[1]
    finally:
        cam.stop()
    with open(out / "pose.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "x_m", "y_m", "yaw_deg"])
        w.writerows([r[0]] + ["" if v is None else round(v, 5) for v in r[1:]] for r in rows)
    s = summarize(rows, shift)
    (out / "runs.json").write_text(json.dumps(s, indent=1, ensure_ascii=False))
    draw_path(last, est, rows, out / "path.jpg")
    show(s)
    print(f"[ok  ] {out}")
    return 0


def cmd_selftest(a) -> int:
    """止まる 2 s → 前 0.5 m・右 0.1 m・右へ 5° を 3 s → 止まる 2 s → その場で左へ 90° を 3 s → 止まる 2 s"""
    K, R, t, lay, size = synthetic_setup()
    K2 = K.copy(); K2[:2] *= 2 / 3                                                   # 1280×720 で描く（速さのため）
    sz = (1280, 720)
    t0 = time.monotonic() + 0.5
    knots = [(0, -0.2, 0.1, 0.0), (2, -0.2, 0.1, 0.0), (5, 0.3, 0.0, -5.0), (7, 0.3, 0.0, -5.0), (10, 0.3, 0.0, 85.0), (12, 0.3, 0.0, 85.0)]
    T = [k[0] for k in knots]

    def pose():
        s = time.monotonic() - t0
        return (float(np.interp(s, T, [k[1] for k in knots])), float(np.interp(s, T, [k[2] for k in knots])),
                math.radians(float(np.interp(s, T, [k[3] for k in knots]))))
    cam = FakeCamera(K2, R, t, lay, pose, size=sz, fps=15).start()
    time.sleep(0.5)

    class Est(PoseEstimator):                                                      # 合成のカメラは真の姿勢を使う（配置の推定は overhead_cam selftest）
        def __init__(self):
            super().__init__({"K": K2.tolist(), "dist": [0] * 5, "size": list(sz)}, dict(lay, camera={"height_m": 1.6, "tilt_deg": [0, 0]}))
            self.R, self.t = R, t
    try:
        rows, shift = follow(cam, Est(), 12.0, every_s=3.0)
    finally:
        cam.stop()
    s = summarize(rows, shift)
    show(s)
    ok = len(s["runs"]) == 2
    if ok:
        r1, r2 = s["runs"]
        ok = (abs(r1["along_m"] - 0.5) < 0.005 and abs(r1["lateral_m"] + 0.1) < 0.005 and abs(r1["heading_change_deg"] + 5) < 0.6
              and r2["distance_m"] < 0.005 and abs(r2["heading_change_deg"] - 90) < 0.6)
    print("[selftest] " + ("OK" if ok else "NG"))
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("run")
    s.add_argument("--calib", default=str(CALIB))
    s.add_argument("--layout", default=None, help="real.overhead_cam layout の出力。無ければ始めの 2 秒で床のマーカーの配置を測る（縮尺は印刷の大きさ）")
    s.add_argument("--robot-height", type=float, default=None, help="背中のマーカーの床からの高さ [m]")
    s.add_argument("--floor-size", type=float, default=0.143)
    s.add_argument("--seconds", type=float, default=60.0)
    s.add_argument("--dev", default="/dev/video0")
    s.add_argument("--fps", type=int, default=25)
    s.add_argument("--out", default=None)
    sp.add_parser("selftest")
    a = p.parse_args(argv)
    return {"run": cmd_run, "selftest": cmd_selftest}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
