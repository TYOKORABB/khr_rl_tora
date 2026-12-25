"""電源ケーブルが歩行に関わったかを、真上の録画から調べる（2026-12-24、本人「電源ケーブルが関係あるかもね。一部の動作で若干踏んでたり、
押してる時があった。一応映像から証明できるか確かめてほしい」）。

ケーブルは緑の床の上の細い暗い線なので、緑の成分のブラックハット（11 px）で切り出す。回ごとに go の 0.5 秒前の画像を基準にし、
5 fps で次を数える（ケーブルは床の上、高さ 0。1 px は床で約 2.3 mm）:
  - 遠く: 機体の今の位置と始めの位置のどちらからも 0.40 m より離れた所で、ケーブルが基準から動いた量（引きずり・張り）
  - 近く: 機体の今の位置から 0.20〜0.40 m の輪の中で動いた量（脚で押す・踏む。機体の体が通っただけの所は始めの位置で除く）
  - 動いた量は、動いた画素の面積をケーブルの太さ（約 4 px）で割った「動いたケーブルの長さ」[cm] にする（目安）
go の前の 5 枚の間でちらつく画素（照明の反射の縁など）は数えない。

  python experiments/real/20261224_cable/cable_motion.py [--fps 5] [--json out.json] [--figs DIR]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from real.overhead_cam import PoseEstimator  # noqa: E402

AUTO = ROOT / "experiments/real/20261223_auto"
ASCII = {"本体": "main"}
SESSIONS = [("本体", AUTO), ("part2", AUTO / "part2"), ("part3", AUTO / "part3"), ("part4", AUTO / "part4_fwdflip"), ("part5", AUTO / "part5")]
KER = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
MM_PER_PX = 2.3
WIDTH_PX = 4.0


def cable_mask(img: np.ndarray) -> np.ndarray:
    g = img[:, :, 1]
    bh = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, KER)
    m = (bh > 25).astype(np.uint8)
    return cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))


def disc(shape, c, r) -> np.ndarray:
    m = np.zeros(shape, np.uint8)
    cv2.circle(m, (int(c[0]), int(c[1])), int(r), 1, -1)
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=float, default=5.0)
    ap.add_argument("--json", default=str(Path(__file__).with_name("cable_motion.json")))
    ap.add_argument("--figs", default=str(Path(__file__).with_name("figs")))
    a = ap.parse_args()
    calib = json.loads((ROOT / "real/calib/overhead_cam.json").read_text())
    est = PoseEstimator(calib, json.loads((AUTO / "layout.json").read_text()))
    rv = cv2.Rodrigues(est.R)[0]

    def px(xy):
        P = np.c_[np.atleast_2d(xy), np.full(len(np.atleast_2d(xy)), est.h)].astype(np.float64)
        return cv2.projectPoints(P, rv, est.t.astype(np.float64), est.K, est.dist)[0].reshape(-1, 2)

    r_ex, r_near = 0.20 / MM_PER_PX * 1000, 0.40 / MM_PER_PX * 1000
    figs = Path(a.figs)
    figs.mkdir(parents=True, exist_ok=True)
    out = []
    for name, sdir in SESSIONS:
        s = json.loads((sdir / "session.json").read_text())
        raw = Path(s["raw_dir"])
        T = np.loadtxt(raw / "cam_t.csv", delimiter=",", skiprows=1)
        P = np.load(raw / "poses.npz")["rows"]
        cap = cv2.VideoCapture(str(raw / "cam.mp4"))
        for line in open(sdir / "runs.jsonl"):
            r = json.loads(line)
            if r.get("t_go_mono") is None:
                continue
            t_go, t_end = r["t_go_mono"], r["t_end_mono"]
            fr = lambda t: int(np.clip(np.searchsorted(T[:, 1], t), 0, len(T) - 1))
            pose_at = lambda t: P[int(np.clip(np.searchsorted(P[:, 0], t), 0, len(P) - 1)), 1:3]
            # 基準とちらつき（go の前の 5 枚、0.1 秒おき）
            pre = []
            cap.set(cv2.CAP_PROP_POS_FRAMES, fr(t_go - 0.9))
            pos = fr(t_go - 0.9) - 1
            for k in range(5):
                f = fr(t_go - 0.9 + 0.1 * k)
                while pos < f - 1:
                    cap.grab()
                    pos += 1
                ok, img = cap.read()
                pos += 1
                pre.append(cable_mask(img))
            ref = pre[-1]
            flick = np.zeros_like(ref)
            for m in pre[:-1]:
                flick |= m ^ ref
            flick = cv2.dilate(flick, np.ones((7, 7), np.uint8))
            ref_tol = cv2.dilate(ref, np.ones((7, 7), np.uint8))
            c0 = px(pose_at(t_go - 0.5))[0]
            start_ex = disc(ref.shape, c0, r_near)
            series = []
            last_img = None
                                                         # 基準のあと順に読む（頭出しは遅い）
            for t in np.arange(t_go, t_end + 2.0, 1.0 / a.fps):
                f = fr(t)
                while pos < f - 1:
                    cap.grab()
                    pos += 1
                ok, img = cap.read()
                pos += 1
                if not ok:
                    break
                m = cable_mask(img)
                c = px(pose_at(t))[0]
                moved = (m & (1 - ref_tol)) | (ref & (1 - cv2.dilate(m, np.ones((7, 7), np.uint8))))
                moved &= (1 - flick)
                far = moved & (1 - disc(m.shape, c, r_near)) & (1 - start_ex)
                near = moved & disc(m.shape, c, r_near) & (1 - disc(m.shape, c, r_ex)) & (1 - start_ex)
                # 小さな点は数えない（30 px 未満のかたまり）
                def area(b):
                    n, lab, st, _ = cv2.connectedComponentsWithStats(b, connectivity=8)
                    return int(st[1:, cv2.CC_STAT_AREA][st[1:, cv2.CC_STAT_AREA] >= 30].sum()) if n > 1 else 0
                series.append((round(float(t - t_go), 2), area(far), area(near)))
                last_img, last_m, last_far = img, m, far
            far_cm = [f / 2 / WIDTH_PX * MM_PER_PX / 10 for _, f, _ in series]
            near_cm = [n / WIDTH_PX * MM_PER_PX / 10 for _, _, n in series]
            rec = {"sess": name, "k": r["k"], "dir": r["dir"], "flip": r["flip"], "result": r["result"], "heading": r.get("heading_change_deg"),
                   "lateral": r.get("lateral_m"), "rate": (r.get("rate") or {}).get((r.get("rate") or {}).get("axis", ""), None),
                   "far_end_cm": round(far_cm[-1], 1) if far_cm else None, "far_max_cm": round(max(far_cm), 1) if far_cm else None,
                   "near_max_cm": round(max(near_cm), 1) if near_cm else None, "near_sum_cm_s": round(sum(near_cm) / a.fps, 1),
                   "series": series}
            out.append(rec)
            print(f"{name:5s} {r['k']:2d} {r['dir']:10s} {'逆' if r['flip'] else '  '} 遠く 終わり {rec['far_end_cm']:6.1f} cm 最大 {rec['far_max_cm']:6.1f} cm  "
                  f"近く 最大 {rec['near_max_cm']:5.1f} cm  向き {rec['heading']}", flush=True)
            # 図: 基準（青）と終わり（赤）のケーブル、遠くで動いた所（黄）
            if last_img is not None:
                vis = (last_img * 0.6).astype(np.uint8)
                vis[ref > 0] = (255, 120, 0)
                vis[last_m > 0] = (0, 0, 255)
                vis[cv2.dilate(last_far, np.ones((3, 3), np.uint8)) > 0] = (0, 255, 255)
                cv2.putText(vis, f"{ASCII.get(name, name)} #{r['k']} {r['dir']}{' flip' if r['flip'] else ''}  blue=before go, red=end, yellow=far moved {rec['far_end_cm']} cm",
                            (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
                cv2.imwrite(str(figs / f"{name}_{r['k']:02d}_{r['dir']}.jpg"), cv2.resize(vis, None, fx=0.5, fy=0.5), [cv2.IMWRITE_JPEG_QUALITY, 80])
    Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
