"""track_live の録画に、機体の軌跡・向き・移動量のグラフを重ねた動画を作る（2026-12-17）。

  python -m real.track_video real/data/raw/auto_measure/walk_170555 --walk real/data/raw/walk_20261217_170824.npz

左に真上の映像（色を自然に直し、マーカーの軌跡と向きの矢印を重ねる）、右に 軌跡・移動量・向き のグラフ。
位置は録画の 1 フレームごとに測り直すので、映像とずれない（track_live の pose.csv とは別に計算し、終わりの移動量を比べて表示する）。
--walk を付けると、同じ時計で記録した指令の区間と、ジャイロを鉛直まわりに積分した向きも出す。
出力（既定は同じフォルダの track.mp4）は研究室が写るので git に入れない。--shots でこまを png に書く。
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from khr_common.joint_map import JOINT2MERIDIM
from khr_common.paths import REPO_ROOT
from real.marker_track import segment_runs
from real.overhead_cam import PoseEstimator
from real.track_live import CALIB

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
VW, VH, PW = 1280, 720, 640                                  # 映像と右のグラフの大きさ
BG, INK, INK2, GRID = (252, 252, 251), (11, 11, 11), (82, 81, 78), (228, 227, 222)          # RGB
BLUE, ORANGE, AQUA, BAND = (42, 120, 214), (235, 104, 52), (27, 175, 122), (240, 239, 235)


def color_lut():
    p = REPO_ROOT / "real" / "calib" / "overhead_cam_color.json"
    return np.array(json.loads(p.read_text())["coef"], np.float32) if p.exists() else None


def fix_color(im, C):
    if C is None:
        return im
    x = im.reshape(-1, 3).astype(np.float32) / 255
    B, G, R = x.T
    y = np.stack([np.ones_like(B), B, G, R, B * B, G * G, R * R, B * G, G * R, B * R], 1) @ C
    return (y.clip(0, 1) * 255).astype(np.uint8).reshape(im.shape)


def measure(d: Path, est: PoseEstimator):
    """録画の全フレームの (時刻, x, y, 向き deg 連続)。見えないフレームは nan"""
    tm = np.loadtxt(d / "cam_t.csv", delimiter=",", skiprows=1)[:, 1]
    cap = cv2.VideoCapture(str(d / "cam.mp4"))
    rows, last = [], None
    while True:
        ok, im = cap.read()
        if not ok or len(rows) >= len(tm):
            break
        p = est(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))["pose"]
        if p is None:
            rows.append([tm[len(rows)], np.nan, np.nan, np.nan])
            continue
        y = math.degrees(p[2])
        last = y if last is None else last + (y - last + 180) % 360 - 180
        rows.append([tm[len(rows)], p[0], p[1], last])
    return np.array(rows)


def walk_info(npz: Path, t_a: float, t_b: float):
    """録画と重なる go を探し、(開始の時刻, 指令の区間 [(始め, 終わり, 名前)], ジャイロの向き (t, deg)) を返す"""
    from real.walk_session import parse_schedule, read_meridim
    d = np.load(npz, allow_pickle=True)
    t0 = float(d["t_start_mono"])
    g = [g for g in json.loads(str(d["go_marks"])) if t_a < g["t_go_mono"] < t_b]
    if not g:
        raise SystemExit("[error] この録画のあいだに歩いた記録が npz に無い")
    g = g[0]
    L, tm = d["policy_log"], d["policy_t_mono"]
    n = len(d["joint_names"])
    m = (tm >= g["t_go_mono"]) & (tm <= g["t_end_mono"])
    cmd, tc = L[m, 1 + 2 * n + 6:1 + 2 * n + 9], tm[m] - g["t_go_mono"]
    segs, i = [], 0
    while i < len(cmd):
        j = i
        while j + 1 < len(cmd) and np.allclose(cmd[j + 1], cmd[i]):
            j += 1
        segs.append((float(tc[i]), float(tc[j] if j + 1 == len(cmd) else tc[j + 1]), cmd_name(cmd[i])))
        i = j + 1
    R = np.array(json.loads((REPO_ROOT / "real" / "calib" / "imu_mount.json").read_text())["r_mount"])
    slots = [JOINT2MERIDIM[str(k)] - 1 for k in d["joint_names"]]
    tr = d["t_rx"] + t0
    k = (tr > t_a) & (tr < t_b)
    w = []
    for x in d["meridim"][k].astype(np.int64):
        _, om, dn = read_meridim(x, slots, R)
        w.append(-float(om @ dn) / float(np.linalg.norm(dn)))            # 鉛直（上向き）まわりの角速度
    yaw = np.degrees(np.cumsum(np.array(w) * np.diff(tr[k], prepend=tr[k][0])))
    return g["t_go_mono"], segs, (tr[k], yaw)


def cmd_name(c) -> str:
    vx, vy, wz = (float(v) for v in c)
    out = []
    if abs(vx) > 1e-6:
        out.append(f"{'前進' if vx > 0 else '後退'} {abs(vx):g} m/s")
    if abs(vy) > 1e-6:
        out.append(f"{'左' if vy > 0 else '右'} {abs(vy):g} m/s")
    if abs(wz) > 1e-6:
        out.append(f"{'左' if wz > 0 else '右'}旋回 {abs(wz):g} rad/s")
    return "・".join(out) or "足踏み"


class Plot:
    """軸の範囲が決まった小さいグラフ。下地は 1 回だけ描き、線はこまごとに伸ばす"""

    def __init__(self, box, xr, yr, title, unit, segs=(), equal=False):
        self.x0, self.y0, self.x1, self.y1 = box
        if equal:                                                      # 縦横の縮尺をそろえる
            s = max((xr[1] - xr[0]) / (self.x1 - self.x0), (yr[1] - yr[0]) / (self.y1 - self.y0))
            cx, cy, w, h = sum(xr) / 2, sum(yr) / 2, s * (self.x1 - self.x0) / 2, s * (self.y1 - self.y0) / 2
            xr, yr = (cx - w, cx + w), (cy - h, cy + h)
        self.xr, self.yr, self.title, self.unit, self.segs = xr, yr, title, unit, segs

    def px(self, x, y):
        return (self.x0 + (np.asarray(x, float) - self.xr[0]) / (self.xr[1] - self.xr[0]) * (self.x1 - self.x0),
                self.y1 - (np.asarray(y, float) - self.yr[0]) / (self.yr[1] - self.yr[0]) * (self.y1 - self.y0))

    @staticmethod
    def ticks(a, b, n):
        s = 10 ** math.floor(math.log10((b - a) / n))
        s *= next(k for k in (1, 2, 5, 10) if (b - a) / (s * k) <= n)
        return [v for v in np.arange(math.ceil(a / s) * s, b + s * 1e-6, s)]

    def base(self, dr, f, fs, xunit):
        dr.text((self.x0, self.y0 - 34), self.title, font=f, fill=INK)
        for a, b, name in self.segs:
            if name != "足踏み":
                xa, xb = float(self.px(a, 0)[0]), float(self.px(b, 0)[0])
                dr.rectangle([xa, self.y0, xb, self.y1], fill=BAND)
                low = self.yr[0] + self.yr[1] < 0                        # 線が上にあるグラフでは名前を下に書く
                dr.text(((xa + xb) / 2, self.y1 - 5 if low else self.y0 + 3), name, font=fs, fill=INK2, anchor="ms" if low else "ma")
        for v in self.ticks(*self.yr, 5):
            y = float(self.px(0, v)[1])
            dr.line([self.x0, y, self.x1, y], fill=INK2 if abs(v) < 1e-9 else GRID, width=1)
            dr.text((self.x0 - 8, y), f"{v:g}", font=fs, fill=INK2, anchor="rm")
        for v in self.ticks(*self.xr, 7):
            x = float(self.px(v, 0)[0])
            if x > self.x1 - 40:                                       # 右端は単位を書くところ
                continue
            dr.text((x, self.y1 + 4), f"{v:g}", font=fs, fill=INK2, anchor="ma")
        dr.text((self.x1, self.y1 + 4), xunit, font=fs, fill=INK2, anchor="ra")

    def line(self, im, x, y, col, w=2):
        ok = np.isfinite(x) & np.isfinite(y)
        if ok.sum() > 1:
            a, b = self.px(np.asarray(x)[ok], np.asarray(y)[ok])
            cv2.polylines(im, [np.c_[a, b].round().astype(np.int32).reshape(-1, 1, 2)], False, col, w, cv2.LINE_AA)


def make(d: Path, walk: Path | None, out: Path, shots=()) -> dict:
    calib = json.loads(CALIB.read_text())
    est = PoseEstimator(calib, json.loads((d / "layout.json").read_text()))
    P = measure(d, est)
    run = max(segment_runs({"rows": [[r[0] - P[0, 0]] + ([None] * 3 if np.isnan(r[1]) else list(r[1:])) for r in P]}),
              key=lambda r: r["t_end_s"] - r["t_start_s"], default=None)
    if run is None:
        raise SystemExit("[error] 動いた区間が見つからない")
    t_go, segs, gyro = walk_info(walk, P[0, 0], P[-1, 0]) if walk else (P[0, 0] + run["t_start_s"], (), None)
    pre = P[:, 0] < P[0, 0] + run["t_start_s"]
    p0 = np.nanmedian(P[pre, 1:], 0)
    t = P[:, 0] - t_go
    c, s = math.cos(math.radians(p0[2])), math.sin(math.radians(p0[2]))
    fwd, left = 100 * (c * (P[:, 1] - p0[0]) + s * (P[:, 2] - p0[1])), 100 * (-s * (P[:, 1] - p0[0]) + c * (P[:, 2] - p0[1]))
    yaw = P[:, 3] - p0[2]
    gy = None
    if gyro is not None:
        i = np.interp(P[:, 0], *gyro)
        gy = i - np.median(i[pre])
    t_lo, t_hi = max(t[0], -1.5), min(t[-1], run["t_end_s"] + P[0, 0] - t_go + 2.0)
    use = (t >= t_lo) & (t <= t_hi)
    f, fs, fb = (ImageFont.truetype(FONT, k) for k in (19, 15, 24))

    def rng(*v, pad, least):
        v = np.concatenate([x[use & np.isfinite(x)] for x in v])
        a, b = min(v.min(), 0), max(v.max(), 0)
        m = max(least - (b - a), 0) / 2
        return a - m - pad, b + m + pad
    L, R_ = 70, PW - 24
    A = Plot((L, 50, R_, 235), rng(fwd, pad=4, least=30), rng(left, pad=4, least=12), "真上から見た軌跡（右が前、上が左）[cm]", "cm", equal=True)
    B = Plot((L, 305, R_, 455), (t_lo, t_hi), rng(fwd, left, pad=4, least=20), "移動量 [cm]", "cm", segs)
    H = Plot((L, 525, R_, 675), (t_lo, t_hi), rng(yaw, *([] if gy is None else [gy]), pad=4, least=20), "向きの変化 [°]（左回りが正）", "°", segs)
    base = Image.new("RGB", (PW, VH), BG)
    dr = ImageDraw.Draw(base)
    A.base(dr, f, fs, "前")
    B.base(dr, f, fs, "秒")
    H.base(dr, f, fs, "秒")

    def legend(y, items):
        x = R_
        for name, col in reversed(items):
            w = dr.textlength(name, font=fs)
            dr.text((x - w, y), name, font=fs, fill=INK)
            dr.line([x - w - 24, y + 11, x - w - 6, y + 11], fill=col, width=3)
            x -= w + 38
    legend(B.y0 - 30, [("前", BLUE), ("左", ORANGE)])
    legend(H.y0 - 30, [("カメラ", BLUE)] + ([] if gy is None else [("ジャイロ", AQUA)]))
    base = np.array(base)
    # 映像の中の軌跡（カメラの式で画像へ写す）
    rv = cv2.Rodrigues(est.R)[0]

    def to_img(x, y):
        q = cv2.projectPoints(np.array([[x, y, est.h]], float), rv, est.t, est.K, est.dist)[0].ravel()
        return q * np.array([VW / est.size[0], VH / est.size[1]])
    Q = np.array([to_img(r[1], r[2]) if np.isfinite(r[1]) else [np.nan] * 2 for r in P])
    C = color_lut()
    cap = cv2.VideoCapture(str(d / "cam.mp4"))
    fps = round(1 / float(np.median(np.diff(P[:, 0]))), 2)
    ff = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{VW + PW}x{VH}", "-r", str(fps), "-i", "-",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    shots = sorted(shots)
    for k in range(len(P)):
        ok, im = cap.read()
        if not ok:
            break
        if not use[k]:
            continue
        v = cv2.cvtColor(fix_color(cv2.resize(im, (VW, VH), interpolation=cv2.INTER_AREA), C), cv2.COLOR_BGR2RGB)
        j = use & (np.arange(len(P)) <= k) & np.isfinite(Q[:, 0])
        if j.sum() > 1:
            pts = Q[j].round().astype(np.int32).reshape(-1, 1, 2)
            cv2.polylines(v, [pts], False, (255, 255, 255), 6, cv2.LINE_AA)
            cv2.polylines(v, [pts], False, ORANGE, 3, cv2.LINE_AA)
        a0 = to_img(p0[0], p0[1])
        cv2.circle(v, tuple(int(q) for q in a0), 8, (255, 255, 255), 5, cv2.LINE_AA)
        cv2.circle(v, tuple(int(q) for q in a0), 8, BLUE, 3, cv2.LINE_AA)
        if np.isfinite(yaw[k]):
            e = to_img(P[k, 1] + 0.16 * math.cos(math.radians(P[k, 3])), P[k, 2] + 0.16 * math.sin(math.radians(P[k, 3])))
            for col, w in (((255, 255, 255), 7), (BLUE, 4)):
                cv2.arrowedLine(v, tuple(int(q) for q in Q[k]), tuple(int(q) for q in e), col, w, cv2.LINE_AA, tipLength=0.28)
        g = base.copy()
        A.line(g, fwd[j], left[j], ORANGE, 3)
        B.line(g, t[j], fwd[j], BLUE, 3)
        B.line(g, t[j], left[j], ORANGE, 3)
        if gy is not None:
            H.line(g, t[j], gy[j], AQUA, 3)
        H.line(g, t[j], yaw[j], BLUE, 3)
        im2 = Image.fromarray(np.hstack([v, g]))
        dr = ImageDraw.Draw(im2)
        name = next((n for a, b, n in segs if a <= t[k] < b), "停止" if segs else "")
        txt = f"{t[k]:+5.1f} 秒  {name}\n" + ("マーカーが見えない" if not np.isfinite(yaw[k]) else f"前 {fwd[k]:+.1f} cm  左 {left[k]:+.1f} cm  向き {yaw[k]:+.1f}°")
        dr.rectangle([0, VH - 84, 500, VH], fill=(20, 20, 20))
        dr.multiline_text((16, VH - 78), txt, font=fb, fill=(255, 255, 255), spacing=4)
        fr = np.asarray(im2)
        ff.stdin.write(fr.tobytes())
        while shots and t[k] >= shots[0]:
            im2.save(out.with_name(f"{out.stem}_{shots[0]:g}s.png"))
            shots = shots[1:]
    ff.stdin.close()
    ff.wait()
    info = {"fps": fps, "detect_rate": round(float(np.isfinite(P[:, 1]).mean()), 4), "run": run}
    rj = d / "runs.json"
    if rj.exists() and json.loads(rj.read_text())["runs"]:
        a = json.loads(rj.read_text())["runs"][0]
        info["その場の測定との差"] = {"前 mm": round(1000 * (run["along_m"] - a["along_m"]), 1), "左 mm": round(1000 * (run["lateral_m"] - a["lateral_m"]), 1),
                            "向き deg": round(run["heading_change_deg"] - a["heading_change_deg"], 2)}
    if segs:                                                          # 指令の区間ごと（足踏み・指令・止まるとき）
        info["区間"] = []
        for a, b, n in list(segs) + [(segs[-1][1], t_hi, "停止（初期姿勢へ戻す）")]:
            q = [np.nanmedian(np.c_[fwd, left, yaw, np.full(len(t), np.nan) if gy is None else gy][np.abs(t - z) < 0.06], 0) for z in (a, b - 0.06 if b == t_hi else b)]
            dlt = q[1] - q[0]
            info["区間"].append({"区間": n, "秒": round(b - a, 2), "前 cm": round(dlt[0], 1), "左 cm": round(dlt[1], 1), "向き deg": round(dlt[2], 1),
                               "向き（ジャイロ）deg": round(float(dlt[3]), 1)})
    return info


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dir")
    p.add_argument("--walk", default=None, help="同じ時間に動かした walk_session の生の記録（npz）")
    p.add_argument("--out", default=None)
    p.add_argument("--shots", type=float, nargs="*", default=[], help="この時刻（秒）のこまを png に書く")
    a = p.parse_args(argv)
    d = Path(a.dir)
    out = Path(a.out) if a.out else d / "track.mp4"
    info = make(d, Path(a.walk) if a.walk else None, out, a.shots)
    print(json.dumps(info, ensure_ascii=False, indent=1))
    print(f"[ok  ] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
