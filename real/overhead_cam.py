"""測定の自動化（2026-12-09）: 真上の USB の Web カメラで、機体の背中のマーカーの位置と向きをその場で出す部品。

本人の依頼（12/9）「USB の Web カメラは研究室にあるので、これを PC と繋いでやりたい」。計画は experiments/real/auto_measure/PLAN.md。
マーカーの検出と床の座標への直し方は real/marker_track.py と同じ（ID 0 が機体、10〜15 が床、4×4_50 の辞書）。

  python -m real.overhead_cam check [--dev /dev/video0] [--preview]   # つないだカメラの型・形式・fps・明るさ・ピント・写ったマーカー
  python -m real.overhead_cam preview [--fix] [--scale 0.5]          # リアルタイムの映像（マーカーの枠・中心の十字・fps）。q か Esc で終わる
  python -m real.overhead_cam calib --out real/calib/overhead_cam.json  # 校正の板（ChArUco）を 30 秒ほど動かして写す → 内部パラメータ
  python -m real.overhead_cam layout --calib C --out L.json [--robot-height 0.215] [--check 10,12,2.000]
      # 床のマーカーの位置関係とカメラの高さ・傾きを 3 秒の動画から求める（メジャーの代わり。--check で 1 か所だけ確かめる）
  python -m real.overhead_cam marker-yaw --front-left-mm 12.0 --front-right-mm 10.5 --width-mm 50 [--layout L.json --write]
      # 背中のマーカーの貼り付けの角度（12/21）。定規で測ったすき間から求め、layout の robot_yaw_offset_deg に書く
  python -m real.overhead_cam selftest                                 # 合成画像で、配置の推定と移動量の誤差を確かめる

床の座標: カメラの真下が原点、画面の右が +x、画面の上が +y（z は上）。真上から撮るので、画面の長い辺（x）を前進の向きにそろえる。
時刻はすべて time.monotonic（walk_session の記録と同じ時計）。
背中のマーカーの貼り付けの角度（12/21）: マーカーの上（頭の向き）が機体の前から左回りに δ ずれて貼ってあると、向きは δ だけ
左回りに読め、前進 1.2 m で横に 1.2 × sin δ（1° で 2.1 cm）ずれて見える。逆向きから始めても機体と一緒に回るので分けられない。
layout の robot_yaw_offset_deg = δ を、PoseEstimator が向きから引く（位置はマーカーの中心なので変わらない）。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from khr_common.paths import REPO_ROOT
from real.marker_track import (ARUCO, DICT, FLOOR_IDS, ROBOT_ID, calibrate, charuco_board, detector, floor_points, marker_xy_yaw, ray_plane,
                               render)

RAW = REPO_ROOT / "real" / "data" / "raw" / "auto_measure"      # 録画・写真（git に入れない）
FFMPEG = str(Path.home() / ".local" / "bin" / "ffmpeg")
R0 = np.diag([1.0, -1.0, -1.0])     # 床 → カメラ（傾きなし）: カメラの x = 床の x、y = −床の y（画面の下）、z = −床の z（真下を見る）


# ---- V4L2 の設定（v4l-utils の v4l2-ctl） ----------------------------------------------------------------
def v4l2(dev: str, *args: str) -> str:
    try:
        return subprocess.run(["v4l2-ctl", "-d", dev, *args], capture_output=True, text=True, timeout=10).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def v4l2_controls(dev: str) -> dict:
    """{名前: {"value": 今の値, "min", "max", "default"}}"""
    out = {}
    for line in v4l2(dev, "--list-ctrls").splitlines():
        m = re.match(r"\s*(\w+)\s+0x[0-9a-f]+\s+\((\w+)\)\s*:(.*)", line)
        if not m:
            continue
        kv = dict(re.findall(r"(\w+)=(-?\d+)", m.group(3)))
        out[m.group(1)] = {k: int(v) for k, v in kv.items()} | {"type": m.group(2)}
    return out


def fix_settings(dev: str, exposure_100us: int | None = 83, gain: int | None = None, powerline_hz: int = 60) -> dict:
    """自動の露出・ピント・白のつり合いを切って固定する。露出の既定 8.3 ms は 60 Hz の照明のちらつき（1/120 s）にそろえた値
    （0.3 m/s で 2.5 mm のぶれ）。ピントは自動で合ったところで止める。名前はカメラとカーネルの版で違うので両方を試す。"""
    c = v4l2_controls(dev)
    applied = {}

    def put(name, val):
        if name in c and val is not None:
            v4l2(dev, "-c", f"{name}={int(val)}")
            applied[name] = int(val)
    if "power_line_frequency" in c:
        put("power_line_frequency", 2 if powerline_hz == 60 else 1)
    for n in ("focus_automatic_continuous", "focus_auto"):
        if n in c:
            put(n, 1)
            time.sleep(2.0)                         # 自動で合わせてから止める
            put(n, 0)
    for n, manual in (("auto_exposure", 1), ("exposure_auto", 1)):
        put(n, manual)
    for n in ("exposure_time_absolute", "exposure_absolute"):
        put(n, exposure_100us)
    for n in ("white_balance_automatic", "white_balance_temperature_auto"):
        put(n, 0)
    for n in ("exposure_dynamic_framerate", "exposure_auto_priority"):
        put(n, 0)                                   # 暗いときに fps を落とさない
    put("gain", gain)
    after = v4l2_controls(dev)
    return {"applied": applied, "now": {k: v.get("value") for k, v in after.items()}}


def apply_from_calib(dev: str, calib: dict) -> dict:
    """校正のときと同じ露出・ゲインに固定する（v4l2-ctl の設定はカメラを抜くと元に戻るので、使うたびに当て直す）"""
    v = calib.get("v4l2", {})
    return fix_settings(dev, v.get("exposure_100us", 83), v.get("gain"))


# ---- カメラ（本物と偽物が同じ形: start / stop / latest） ----------------------------------------------------
class Camera:
    """USB のカメラを別の流れで読み続け、最新のフレームを時刻付きで持つ。record_dir を渡すと録画し（H.264）、
    フレームごとの時刻を cam_t.csv に書く（あとで同じ動画から測り直せるように）。"""

    def __init__(self, dev: str = "/dev/video0", size=(1920, 1080), fps: int = 30, record_dir: Path | None = None):
        self.dev, self.size, self.fps, self.record_dir = dev, size, fps, record_dir
        self._lock = threading.Lock()
        self._latest = None
        self._stop = False
        self.n = 0
        self.t_first = None

    def start(self):
        cap = cv2.VideoCapture(self.dev, cv2.CAP_V4L2)
        if not cap.isOpened():
            raise RuntimeError(f"カメラ {self.dev} を開けません")
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.size[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.size[1])
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        ok, fr = cap.read()
        if not ok:
            raise RuntimeError("カメラから読めません")
        self.size = (fr.shape[1], fr.shape[0])
        self.cap = cap
        self.ff = self.tcsv = None
        if self.record_dir is not None:
            self.record_dir.mkdir(parents=True, exist_ok=True)
            self.ff = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s",
                                        f"{self.size[0]}x{self.size[1]}", "-r", str(self.fps), "-i", "-", "-c:v", "libx264",
                                        "-preset", "ultrafast", "-crf", "18", str(self.record_dir / "cam.mp4")], stdin=subprocess.PIPE)
            self.tcsv = open(self.record_dir / "cam_t.csv", "w")
            self.tcsv.write("frame,t_mono\n")
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()
        return self

    def _loop(self):
        while not self._stop:
            ok, fr = self.cap.read()
            t = time.monotonic()
            if not ok:
                time.sleep(0.005)
                continue
            g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
            with self._lock:
                self._latest = (t, g, self.n)
            if self.ff is not None:
                self.ff.stdin.write(fr.tobytes())
                self.tcsv.write(f"{self.n},{t:.6f}\n")
            self.t_first = self.t_first or t
            self.n += 1

    def latest(self):
        with self._lock:
            return self._latest

    def measured_fps(self) -> float:
        lt = self.latest()
        return 0.0 if lt is None or self.n < 2 else (self.n - 1) / max(lt[0] - self.t_first, 1e-6)

    def stop(self):
        self._stop = True
        self.th.join(2.0)
        self.cap.release()
        if self.ff is not None:
            self.ff.stdin.close()
            self.ff.wait()
            self.tcsv.close()


class FakeCamera:
    """実機なしの試験用: pose_fn() が返す本当の位置と向き (x, y, ψ) の機体のマーカーを、床のマーカーと一緒に合成画像に描く。"""

    def __init__(self, K, R, t, layout: dict, pose_fn, size=(1280, 720), fps: float = 15.0, noise: float = 3.0, seed: int = 0):
        self.K, self.R, self.t, self.layout, self.pose_fn, self.size, self.fps = K, R, t, layout, pose_fn, size, fps
        self.noise = noise
        self.rng = np.random.default_rng(seed)
        self.fp = floor_points(layout)
        self.mk = {i: ARUCO.generateImageMarker(DICT, i, 240) for i in list(self.fp) + [ROBOT_ID]}
        self._latest = None
        self._lock = threading.Lock()
        self._stop = False
        self.n = 0

    def frame(self, pose):
        quads = [(self.mk[i], self.fp[i]) for i in self.fp]
        if pose is not None:
            x, y, psi = pose
            r, h = self.layout["robot_size_m"] / 2, self.layout["robot_height_m"]
            c, s = math.cos(psi), math.sin(psi)
            loc = [(r, r), (r, -r), (-r, -r), (-r, r)]              # 左上・右上・右下・左下（上 = 前）
            quads.append((self.mk[ROBOT_ID], np.array([[x + c * f - s * l, y + s * f + c * l, h] for f, l in loc])))
        g = render(self.K, self.R, self.t, quads, self.size)
        return np.clip(g + self.rng.normal(0, self.noise, g.shape), 0, 255).astype(np.uint8)

    def start(self):
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()
        return self

    def _loop(self):
        nxt = time.monotonic()
        while not self._stop:
            t = time.monotonic()
            g = self.frame(self.pose_fn())
            with self._lock:
                self._latest = (t, g, self.n)
            self.n += 1
            nxt += 1.0 / self.fps
            time.sleep(max(0.0, nxt - time.monotonic()))

    def latest(self):
        with self._lock:
            return self._latest

    def stop(self):
        self._stop = True
        self.th.join(2.0)


def detect_all(gray, det=None) -> dict:
    """{ID: 4 隅 (4, 2)}"""
    corners, ids, _ = (det or detector()).detectMarkers(gray)
    return {} if ids is None else {int(i): c.reshape(4, 2) for c, i in zip(corners, ids.ravel())}


# ---- 位置と向き ----------------------------------------------------------------------------------------
class PoseEstimator:
    """フレーム → 機体のマーカーの (x, y, ψ)（床の座標、ψ は折り返しのある角度）。カメラの姿勢は layout の推定値で固定し、
    床のマーカーで時々確かめる（ずれていれば cam_shift_mm が大きくなる）。"""

    def __init__(self, calib: dict, layout: dict):
        self.K, self.dist = np.array(calib["K"]), np.array(calib["dist"])
        self.layout = layout
        self.fp = floor_points(layout)
        self.h = float(layout["robot_height_m"])
        self.yaw_off = math.radians(float(layout.get("robot_yaw_offset_deg", 0.0)))   # 背中のマーカーの貼り付けの角度（12/21）
        self.R, self.t = camera_pose_from_layout(layout)
        self.det = detector()
        self.size = tuple(calib.get("size", (1920, 1080)))

    def detect(self, gray):
        return detect_all(gray, self.det)

    def robot_pose(self, rc: np.ndarray, h: float | None = None):
        c, yaw = marker_xy_yaw(ray_plane(rc, self.K, self.dist, self.R, self.t, self.h if h is None else h)[:, :2])
        if self.yaw_off:
            yaw = (yaw - self.yaw_off + math.pi) % (2 * math.pi) - math.pi
        return float(c[0]), float(c[1]), yaw

    def cam_shift_mm(self, found: dict) -> float | None:
        obj = [self.fp[i] for i in found if i in self.fp]
        img = [found[i] for i in found if i in self.fp]
        if len(obj) < 2:
            return None
        ok, rv, tv = cv2.solvePnP(np.concatenate(obj), np.concatenate(img), self.K, self.dist, flags=cv2.SOLVEPNP_SQPNP)
        if not ok:
            return None
        R, _ = cv2.Rodrigues(rv)
        return float(np.linalg.norm((-R.T @ tv.ravel()) - (-self.R.T @ self.t)) * 1000)

    def edge_margin_px(self, rc: np.ndarray) -> float:
        """機体のマーカーの 4 隅から画面の端までの近さ（画素、いちばん近いもの）"""
        W, H = self.size
        return float(min(rc[:, 0].min(), W - 1 - rc[:, 0].max(), rc[:, 1].min(), H - 1 - rc[:, 1].max()))

    def px_per_m(self) -> float:
        """背中のマーカーの高さで、画面の真ん中の 1 m が何画素か（端の余裕を画素で決めるため）"""
        cz = (-self.R.T @ self.t)[2]
        return float(self.K[0, 0] / max(cz - self.h, 1e-3))

    def __call__(self, gray) -> dict:
        found = self.detect(gray)
        rc = found.get(ROBOT_ID)
        out = {"pose": None, "n_floor": sum(i in self.fp for i in found), "found": found}
        if rc is not None:
            out["pose"] = self.robot_pose(rc)
            out["edge_px"] = self.edge_margin_px(rc)
        return out


def camera_pose_from_layout(layout: dict) -> tuple[np.ndarray, np.ndarray]:
    cam = layout["camera"]
    R = cv2.Rodrigues(np.array([math.radians(cam["tilt_deg"][0]), math.radians(cam["tilt_deg"][1]), 0.0]))[0] @ R0
    C = np.array([0.0, 0.0, cam["height_m"]])
    return R, -R @ C


# ---- 床のマーカーの配置を動画から求める（メジャーの代わり） ------------------------------------------------------
def estimate_layout(frames, K, dist, floor_size: float, ids=FLOOR_IDS, min_frac: float = 0.5) -> dict:
    """カメラを固定して写した数秒のフレームから、床のマーカーの (x, y, 向き) とカメラの高さ・傾きを同時に求める。
    未知数: カメラの高さ H と傾き 2 つ、床のマーカーごとの x・y・向き。原点はカメラの真下、x は画面の右の向き（床の面内の
    3 つの自由度はこれで決める）。大きさは印刷したマーカーの一辺で決まるので、印刷の一辺を定規で確かめておく。
    観測は、フレームごとに検出した 4 隅の中央値（固定のカメラ）を、ゆがみを除いた正規化の座標に直したもの。
    12/17: 電源のコードがマーカーの上を横切ると、その近くの隅だけ検出が最大 4 画素ずれた（カメラの高さが 9 mm、マーカーの間の
    距離が 8 mm 変わった）。フレームの間で 1 画素より揺れる隅と、当てはめの残りが 1 画素を超える隅は外して当てはめ直す。"""
    from scipy.optimize import least_squares
    det = detector()
    obs: dict[int, list] = {}
    n = 0
    for g in frames:
        n += 1
        corners, fid, _ = det.detectMarkers(g)
        if fid is None:
            continue
        for c, i in zip(corners, fid.ravel()):
            if int(i) in ids:
                obs.setdefault(int(i), []).append(c.reshape(4, 2))
    keep = {i: np.array(v) for i, v in obs.items() if len(v) >= min_frac * n}
    if len(keep) < 3:
        raise RuntimeError(f"床のマーカーが {len(keep)} 個しか安定して写っていない（3 個以上要る）: {sorted(obs)}")
    med = {i: np.median(v, axis=0) for i, v in keep.items()}
    jitter_px = float(np.median([np.median(np.linalg.norm(v - med[i], axis=2)) for i, v in keep.items()]))
    nrm = {i: cv2.undistortPoints(m.reshape(-1, 1, 2).astype(np.float64), K, dist).reshape(4, 2) for i, m in med.items()}
    order = sorted(nrm)
    s = floor_size / 2
    loc = np.array([(-s, s), (s, s), (s, -s), (-s, -s)])
    # 初期値: 傾きなし、高さはマーカーの見かけの一辺から
    side = [np.mean([np.linalg.norm(nrm[i][k] - nrm[i][(k + 1) % 4]) for k in range(4)]) for i in order]
    H0 = float(np.median([floor_size / sd for sd in side]))
    x0 = [H0, 0.0, 0.0]
    for i in order:
        c = nrm[i].mean(0)
        e = nrm[i][1] - nrm[i][0]                                       # 上の辺（左 → 右）、画面の下が +v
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
    # 隅ごとに使うかどうか。1 枚につき 2 隅は残す（一辺の長さが分かっているので、2 隅で位置と向きが決まる）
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
        use[k, c] = False                                              # いちばん外れた隅を 1 つずつ外す
    rms_px = float(np.sqrt(np.mean(sol.fun ** 2)) * K[0, 0])
    dropped = {str(i): [int(c) for c in np.flatnonzero(~use[k])] for k, i in enumerate(order) if not use[k].all()}
    floor = {str(i): [round(float(p[3 + 3 * k]), 4), round(float(p[4 + 3 * k]), 4), round(math.degrees(float(p[5 + 3 * k])), 2)]
             for k, i in enumerate(order)}
    H = float(p[0])
    return {"floor_size_m": floor_size, "floor": floor,
            "camera": {"height_m": round(H, 4), "tilt_deg": [round(math.degrees(float(p[1])), 3), round(math.degrees(float(p[2])), 3)]},
            "fit_rms_px": round(rms_px, 3), "dropped_corners": dropped, "frames": n, "jitter_px": round(jitter_px, 3),
            "jitter_mm": round(jitter_px / K[0, 0] * H * 1000, 2),
            "frame": "カメラの真下が原点、画面の右が +x、画面の上が +y（m、向きは deg）"}


def robot_height_from_image(est: PoseEstimator, rcs: list[np.ndarray], size_m: float) -> float | None:
    """止まっている機体のマーカーの 4 隅（何フレームか）から、一辺が実寸になる高さ。参考の値（定規の値を使う）。"""
    if not rcs:
        return None
    rc = np.median(np.array(rcs), axis=0)
    lo, hi = 0.0, 0.6
    for _ in range(40):
        mid = (lo + hi) / 2
        P4 = ray_plane(rc, est.K, est.dist, est.R, est.t, mid)[:, :2]
        sd = np.mean([np.linalg.norm(P4[i] - P4[(i + 1) % 4]) for i in range(4)])
        lo, hi = (mid, hi) if sd > size_m else (lo, mid)
    return (lo + hi) / 2


def visible_area(est: PoseEstimator, margin_m: float = 0.0) -> list[list[float]]:
    """背中のマーカーの高さで画面に入る床の範囲の 4 隅（床の座標）。margin_m だけ内側。"""
    W, H = est.size
    m = margin_m * est.px_per_m()
    px = np.array([[m, m], [W - 1 - m, m], [W - 1 - m, H - 1 - m], [m, H - 1 - m]])
    return ray_plane(px, est.K, est.dist, est.R, est.t, est.h)[:, :2].round(3).tolist()


# ---- コマンド -------------------------------------------------------------------------------------------
_OJT: list = []


def say_ja(text: str, quiet: bool = False):
    """日本語の声（speech-dispatcher に openjtalk があればそれを使う。espeak-ng は漢字を読めない）。待たない。"""
    print(f"[声] {text}", flush=True)
    if quiet:
        return
    if not _OJT:
        import shutil                                                     # 12/9: sd_openjtalk のモジュールはあっても、open_jtalk 本体がないと黙る
        _OJT.append(shutil.which("open_jtalk") is not None)
    subprocess.Popen(["spd-say", "-l", "ja"] + (["-o", "openjtalk"] if _OJT[0] else []) + [text],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _ring(ny: int, nx: int) -> np.ndarray:
    r = np.ones((ny, nx), bool); r[1:-1, 1:-1] = False
    return r


def _missing_sides(cov: np.ndarray, thr: float = 0.6) -> list[str]:
    ny, nx = cov.shape
    sides = {"上": cov[0, :], "下": cov[-1, :], "左": cov[:, 0], "右": cov[:, -1],
             "真ん中": cov[ny // 2 - 1:ny // 2 + 1, nx // 2 - 2:nx // 2 + 2].ravel()}
    return [k for k, v in sides.items() if v.mean() < thr]


def capture_calib(cam, min_s: float, max_s: float, say=say_ja, preview: bool = False, nx: int = 8, ny: int = 6,
                  outer_goal: float = 0.8):
    """校正の板を写しながら、角が入ったます目（nx × ny）を数える。min_s を過ぎて外周が outer_goal に届いたら終わる（max_s で打ち切り）。
    12 秒を過ぎたら 8 秒ごとに、まだ写っていない縁を声で言う（板を持つ人から画面が見えなくてもよいように）。
    返すのは、板が見えた（角 12 個以上）フレームとその角が入ったます目の組の列。数えた範囲と校正に使うフレームを一致させるため。"""
    chd = ARUCO.CharucoDetector(charuco_board())
    cov = np.zeros((ny, nx), bool)
    ring = _ring(ny, nx)
    hits, last, t0 = [], -1, time.monotonic()
    last_det, last_say = 0.0, t0
    win = "calib (q / Esc)"
    while True:
        now = time.monotonic()
        el = now - t0
        if (el >= min_s and cov[ring].mean() >= outer_goal and "真ん中" not in _missing_sides(cov)) or el >= max_s:
            break
        lt = cam.latest()
        if lt is None or lt[2] == last:
            time.sleep(0.003)
            continue
        last = lt[2]
        g = lt[1]
        cc = None
        if now - last_det >= 0.25:
            last_det = now
            cc, ci, _, _ = chd.detectBoard(g)
            if cc is not None and ci is not None and len(ci) >= 12:
                Hh, Ww = g.shape[:2]
                cells = {(min(ny - 1, int(v / Hh * ny)), min(nx - 1, int(u / Ww * nx))) for u, v in cc.reshape(-1, 2)}
                for rc in cells:
                    cov[rc] = True
                hits.append((g, cells))
            else:
                cc = None
        if el >= 12 and now - last_say >= 8:
            miss = _missing_sides(cov)
            if miss:
                say("まだ、" + "と".join(miss) + "です")
            last_say = now
        if preview:
            Hh, Ww = g.shape[:2]
            img = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
            over = img.copy()
            for r in range(ny):
                for c in range(nx):
                    if cov[r, c]:
                        cv2.rectangle(over, (c * Ww // nx, r * Hh // ny), ((c + 1) * Ww // nx, (r + 1) * Hh // ny), (0, 200, 0), -1)
            img = cv2.addWeighted(over, 0.3, img, 0.7, 0)
            for c in range(1, nx):
                cv2.line(img, (c * Ww // nx, 0), (c * Ww // nx, Hh), (0, 120, 0), 1)
            for r in range(1, ny):
                cv2.line(img, (0, r * Hh // ny), (Ww, r * Hh // ny), (0, 120, 0), 1)
            if cc is not None:
                for u, v in cc.reshape(-1, 2):
                    cv2.circle(img, (int(u), int(v)), 5, (0, 0, 255), -1)
            cv2.putText(img, f"{el:4.0f} s  outer {cov[ring].mean() * 100:3.0f} %", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 255), 3)
            cv2.imshow(win, cv2.resize(img, (Ww // 2, Hh // 2)))
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
    if preview:
        cv2.destroyWindow(win)
    return hits, cov, el


def select_calib_frames(hits: list, n: int = 60) -> list:
    """新しいます目を埋めるフレームを先に全部とり、残りは時間に沿って等間隔に足して n 枚にする（多すぎると当てはめが遅い）。"""
    seen, first, rest = set(), [], []
    for k, (g, cells) in enumerate(hits):
        (first if cells - seen else rest).append(k)
        seen |= cells
    extra = max(0, n - len(first))
    if extra and rest:
        first += [rest[int(i)] for i in np.linspace(0, len(rest) - 1, min(extra, len(rest)))]
    return [hits[k][0] for k in sorted(set(first))]


def board_coverage(frames, nx: int = 8, ny: int = 6) -> dict:
    """校正の板の角が画面のどこまで写ったか。nx × ny のます目のうち、角が入ったます目。外周のます目が埋まっているかが大事
    （12/9 の合成の試験: 板が真ん中だけだと、係数 5 つのゆがみの式は画面の縁で床の上 57 cm も外れた。k3 を固定しても 13 mm）。"""
    chd = ARUCO.CharucoDetector(charuco_board())
    Hh, Ww = frames[0].shape[:2]
    cov = np.zeros((ny, nx), bool)
    for g in frames:
        cc, ci, _, _ = chd.detectBoard(g)
        if cc is not None and ci is not None and len(ci) >= 12:
            for u, v in cc.reshape(-1, 2):
                cov[min(ny - 1, int(v / Hh * ny)), min(nx - 1, int(u / Ww * nx))] = True
    ring = np.ones_like(cov); ring[1:-1, 1:-1] = False
    sides = {"上": cov[0, :], "下": cov[-1, :], "左": cov[:, 0], "右": cov[:, -1]}
    return {"grid": cov.astype(int).tolist(), "cells": int(cov.sum()), "of": nx * ny,
            "outer_frac": round(float(cov[ring].mean()), 3),
            "missing_sides": [k for k, v in sides.items() if v.mean() < 0.6]}


def apply_tape_scale(lay: dict, checks: list[tuple[str, str, float]]) -> dict:
    """メジャーで測った床のマーカーの中心どうしの距離で、配置全体の縮尺を決め直す（カメラの高さ・床のマーカーの位置と大きさを同じ倍率で）。
    床の原点（カメラの真下）を中心にカメラごと拡大するので、写る画像は変わらない。背中のマーカーの高さ（定規）はそのまま。
    12/9 の合成の試験: 印刷の大きさだけで決めた縮尺は、画面の縁の校正の誤差でカメラの高さが 1 % 高めになり、前進 1.2 m が 6〜7 mm 長く出た。"""
    rat, rec = [], []
    for i, j, d in checks:
        img = float(np.linalg.norm(np.array(lay["floor"][i][:2]) - np.array(lay["floor"][j][:2])))
        rat.append(d / img)
        rec.append({"pair": [i, j], "tape_m": d, "image_m": round(img, 4), "diff_mm": round((img - d) * 1000, 1)})
    k = float(np.mean(rat))
    lay["floor"] = {i: [round(v[0] * k, 4), round(v[1] * k, 4), v[2]] for i, v in lay["floor"].items()}
    lay["camera"]["height_m"] = round(lay["camera"]["height_m"] * k, 4)
    lay["floor_size_printed_m"] = lay["floor_size_m"]
    lay["floor_size_m"] = round(lay["floor_size_m"] * k, 5)
    lay["tape_scale"] = {"factor": round(k, 5), "checks": rec, "spread": round(float(np.ptp(rat)), 5) if len(rat) > 1 else None}
    return lay


def grab(cam, seconds: float, every: int = 1) -> list[np.ndarray]:
    out, last, t0 = [], -1, time.monotonic()
    while time.monotonic() - t0 < seconds:
        lt = cam.latest()
        if lt is not None and lt[2] != last:
            last = lt[2]
            if lt[2] % every == 0:
                out.append(lt[1])
        time.sleep(0.003)
    return out


def cmd_check(a) -> int:
    print(v4l2(a.dev, "--info").strip() or "[warn] v4l2-ctl で情報を読めません")
    fmts = v4l2(a.dev, "--list-formats-ext")
    mj = re.findall(r"Size: Discrete (\d+)x(\d+)", fmts.split("'MJPG'")[1] if "'MJPG'" in fmts else "")
    print(f"[info] MJPG の大きさ: {sorted({(int(w), int(h)) for w, h in mj}, reverse=True)[:6]}")
    c = v4l2_controls(a.dev)
    print(f"[info] 設定できる項目: {', '.join(sorted(c))}")
    if a.fix:
        print(f"[info] 固定: {fix_settings(a.dev, a.exposure, a.gain)['applied']}")
    cam = Camera(a.dev, (a.width, a.height), a.fps).start()
    try:
        frames = grab(cam, 3.0)
        print(f"[info] 実際の大きさ {cam.size[0]}×{cam.size[1]}、fps {cam.measured_fps():.1f}")
        g = frames[-1]
        sharp = float(cv2.Laplacian(g, cv2.CV_64F).var())
        found = detect_all(g)
        print(f"[info] 明るさ（平均）{g.mean():.0f}/255、飽和 {np.mean(g >= 250) * 100:.1f} %、ピントの目安（ラプラシアンの分散）{sharp:.0f}")
        print(f"[info] 写ったマーカー: 床 {sorted(i for i in found if i in FLOOR_IDS)}、機体 {'あり' if ROBOT_ID in found else 'なし'}")
        RAW.mkdir(parents=True, exist_ok=True)
        snap = RAW / f"snap_{time.strftime('%Y%m%d_%H%M%S')}.png"
        cv2.imwrite(str(snap), g)
        print(f"[ok  ] 写真 {snap.relative_to(REPO_ROOT)}")
        if a.preview:
            print("[info] プレビュー（q で終わる）")
            while True:
                lt = cam.latest()
                img = cv2.cvtColor(lt[1], cv2.COLOR_GRAY2BGR)
                corners, ids, _ = detector().detectMarkers(lt[1])
                if ids is not None:
                    ARUCO.drawDetectedMarkers(img, corners, ids)
                cv2.imshow("overhead_cam", cv2.resize(img, (img.shape[1] // 2, img.shape[0] // 2)))
                if cv2.waitKey(30) & 0xFF == ord("q"):
                    break
            cv2.destroyAllWindows()
    finally:
        cam.stop()
    return 0


def cmd_preview(a) -> int:
    """リアルタイムの映像（台への取り付けと向きの調整用）。写ったマーカーの枠と ID、画面の中心の十字、fps を重ねる。q か Esc で終わる。"""
    if a.fix:
        fix_settings(a.dev, a.exposure, a.gain)
    cam = Camera(a.dev, (a.width, a.height), a.fps).start()
    det = detector()
    win = "overhead_cam preview (q / Esc)"
    t0 = time.monotonic()
    last = -1
    try:
        while a.seconds <= 0 or time.monotonic() - t0 < a.seconds:
            lt = cam.latest()
            if lt is None or lt[2] == last:
                if cv2.waitKey(5) & 0xFF in (ord("q"), 27):
                    break
                continue
            last = lt[2]
            img = cv2.cvtColor(lt[1], cv2.COLOR_GRAY2BGR)
            corners, ids, _ = det.detectMarkers(lt[1])
            if ids is not None:
                ARUCO.drawDetectedMarkers(img, corners, ids)
            H, W = img.shape[:2]
            cv2.line(img, (W // 2 - 60, H // 2), (W // 2 + 60, H // 2), (0, 0, 255), 2)
            cv2.line(img, (W // 2, H // 2 - 60), (W // 2, H // 2 + 60), (0, 0, 255), 2)
            ids_s = "-" if ids is None else ",".join(str(i) for i in sorted(ids.ravel().tolist()))
            cv2.putText(img, f"{cam.measured_fps():4.1f} fps  mean {lt[1].mean():.0f}  ids {ids_s}", (20, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 200, 0), 3)
            if a.scale != 1.0:
                img = cv2.resize(img, (int(W * a.scale), int(H * a.scale)))
            cv2.imshow(win, img)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
    finally:
        cam.stop()
        cv2.destroyAllWindows()
    return 0


CALIB_MODELS = {
    # 12/9 21:40 の 1 回目の校正（板が真ん中を通らなかった）で、制約なしの式は fx と fy が 1 % 違い、床のマーカーへの当てはまりが 1.1 px と悪かった。
    # 四角い画素（fx = fy）と接線のゆがみ 0 は Web カメラではまず成り立つ。12/9 22 時の比べ（2 回目の校正 60 枚・メジャー 4 本・床の写真）で、
    # 主点を中心に固定した式だけがメジャー 4 本と 0.3 % で合い、床のマーカーへの当てはまりも最良（0.41〜0.50 px）だったので、既定は k1k2_square_pc
    "k1k2_square": ("k1 k2、fx = fy、接線 0", cv2.CALIB_FIX_K3 | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_ZERO_TANGENT_DIST),
    "k1k2p_square": ("k1 k2 p1 p2、fx = fy", cv2.CALIB_FIX_K3 | cv2.CALIB_FIX_ASPECT_RATIO),
    "k1k2p_free": ("k1 k2 p1 p2、fx と fy は別", cv2.CALIB_FIX_K3),
    "k1k2k3p_free": ("k1 k2 k3 p1 p2、fx と fy は別", 0),
    "k1k2_square_pc": ("k1 k2、fx = fy、接線 0、主点は中心", cv2.CALIB_FIX_K3 | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_PRINCIPAL_POINT),
}


def floor_fit_rms(floor_img, K, dist) -> float | None:
    """床のマーカーの写真 1 枚に、校正の値で配置を当てはめたときの残り [px]。床のマーカーは画面の縁にあるので、縁の校正の確かめになる
    （正方形・同じ平面・一辺 150 mm を満たすはず）。カメラの位置は自由に当てはめるので、写真はカメラを付け直す前のものでもよい。"""
    if floor_img is None:
        return None
    try:
        return float(estimate_layout([floor_img], np.asarray(K), np.asarray(dist), 0.15)["fit_rms_px"])
    except Exception:
        return None


def fit_calib_models(frames, floor_image: str | None, k3: bool = False, choose: str | None = None) -> dict:
    """同じフレームに式をいくつか当てはめ、床のマーカーで確かめる。採るのは choose（なければ既定の k1k2_square、--k3 なら k1k2k3p_free）。"""
    fi = None
    if floor_image:
        fi = cv2.imread(str(floor_image), cv2.IMREAD_GRAYSCALE)
    else:
        snaps = sorted(RAW.glob("snap_*.png"))
        if snaps:
            floor_image, fi = str(snaps[-1]), cv2.imread(str(snaps[-1]), cv2.IMREAD_GRAYSCALE)
    pick = choose or ("k1k2k3p_free" if k3 else "k1k2_square_pc")
    out, table = None, {}
    for name, (label, flags) in CALIB_MODELS.items():
        c = calibrate([(k, g) for k, g in enumerate(frames)], every=1, flags=flags)
        fr = floor_fit_rms(fi, c["K"], c["dist"])
        W = c["size"][0]
        xn = cv2.undistortPoints(np.array([[[0.0, (c["size"][1] - 1) / 2]], [[W - 1.0, (c["size"][1] - 1) / 2]]]), np.array(c["K"]), np.array(c["dist"])).reshape(2, 2)
        hfov = math.degrees(math.atan(-xn[0, 0]) + math.atan(xn[1, 0]))
        table[name] = {"label": label, "rms_px": c["rms_px"], "floor_fit_px": None if fr is None else round(fr, 3),
                       "fx": round(c["K"][0][0], 1), "fy": round(c["K"][1][1], 1), "cx": round(c["K"][0][2], 1), "cy": round(c["K"][1][2], 1),
                       "dist": [round(v, 4) for v in c["dist"]], "hfov_deg": round(hfov, 1)}
        print(f"[fit ] {'→' if name == pick else ' '} {label:22s} 板 {c['rms_px']:.3f} px・床のマーカー {'-' if fr is None else f'{fr:.3f}'} px、"
              f"f {c['K'][0][0]:.1f}/{c['K'][1][1]:.1f}、主点 ({c['K'][0][2]:.0f}, {c['K'][1][2]:.0f})、k {np.round(c['dist'][:2], 4).tolist()}、横の画角 {hfov:.1f}°", flush=True)
        if name == pick:
            out = c
    out["model"] = CALIB_MODELS[pick][0]
    out["model_key"] = pick
    out["models"] = table
    out["floor_image"] = None if floor_image is None else Path(floor_image).name
    out["coverage"] = board_coverage(frames)
    return out


def cmd_calib_refit(a) -> int:
    """残したフレームで当てはめ直す（式を変える・床のマーカーで確かめ直す）"""
    fdir = Path(a.frames_dir)
    frames = [cv2.imread(str(f), cv2.IMREAD_GRAYSCALE) for f in sorted(fdir.glob("*.png"))]
    if a.add_dir:
        for d in a.add_dir:
            frames += [cv2.imread(str(f), cv2.IMREAD_GRAYSCALE) for f in sorted(Path(d).glob("*.png"))]
    c = fit_calib_models(frames, a.floor_image, choose=a.model)
    old = json.loads(Path(a.out).read_text()) if Path(a.out).exists() else {}
    for k in ("dev_info", "v4l2"):
        if k in old:
            c[k] = old[k]
    c["frames_dir"] = [str(fdir)] + list(a.add_dir or [])
    Path(a.out).write_text(json.dumps(c, indent=1, ensure_ascii=False))
    print(f"[ok  ] {c['model']} を採った → {a.out}")
    return 0


def cmd_calib(a) -> int:
    st = fix_settings(a.dev, a.exposure, a.gain)
    cam = Camera(a.dev, (a.width, a.height), a.fps).start()
    sayj = lambda t: say_ja(t, a.quiet)
    try:
        if a.wait_s > 0:
            sayj(f"{a.wait_s:.0f}秒後に始めます。板をカメラに向けて構えてください")
            time.sleep(a.wait_s)
        sayj("始めます。板を、真ん中と縁と隅に、近くと遠くで、傾けながら、ゆっくり動かしてください")
        print(f"[info] {a.seconds:.0f} 秒以上、外周のます目が 8 割うまるまで（{a.max_seconds:.0f} 秒で打ち切り）", flush=True)
        hits, cov_live, el = capture_calib(cam, a.seconds, a.max_seconds, sayj, a.preview)
        miss = _missing_sides(cov_live)
        sayj("終わりました。" + ("縁まで写りました" if cov_live[_ring(*cov_live.shape)].mean() >= 0.75 else "まだ、" + "と".join(miss or ["隅"]) + "が足りません"))
        print(f"[info] {el:.0f} 秒で終えた", flush=True)
    finally:
        cam.stop()
    if len(hits) < 10:
        raise SystemExit(f"[error] 板が写ったフレームが {len(hits)} 枚しかない（10 枚以上要る）。明るさと板の向きを確かめる")
    frames = select_calib_frames(hits, 60)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    fdir = RAW / f"calib_{stamp}"                                      # 写したフレームを残す（git に入れない）。calib-refit で当てはめ直せる
    fdir.mkdir(parents=True, exist_ok=True)
    for k, g in enumerate(frames):
        cv2.imwrite(str(fdir / f"{k:03d}.png"), g)
    print(f"[info] 校正に使うフレーム {len(frames)} 枚 → {fdir}", flush=True)
    c = fit_calib_models(frames, a.floor_image, a.k3)
    c["frames_dir"] = str(fdir.relative_to(REPO_ROOT)) if fdir.is_relative_to(REPO_ROOT) else str(fdir)
    cover = c["coverage"]
    c["dev_info"] = v4l2(a.dev, "--info").strip().splitlines()[:6]
    c["v4l2"] = {"exposure_100us": a.exposure, "gain": a.gain, "applied": st["applied"]}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(c, indent=1, ensure_ascii=False))
    W = c["size"][0]
    xn = cv2.undistortPoints(np.array([[[0.0, (c["size"][1] - 1) / 2]], [[W - 1.0, (c["size"][1] - 1) / 2]]]), np.array(c["K"]), np.array(c["dist"])).reshape(2, 2)
    fl = c["models"][c["model_key"]]["floor_fit_px"]
    print(f"[ok  ] {c['model']}: 再投影誤差 {c['rms_px']} px（{c['frames']} 枚）、床のマーカー {fl} px、横の画角 {math.degrees(math.atan(-xn[0, 0]) + math.atan(xn[1, 0])):.1f}°、"
          f"板が写ったます目 {cover['cells']}/{cover['of']}（外周 {cover['outer_frac'] * 100:.0f} %）→ {a.out}")
    if fl is not None and fl > 0.5:
        print("[warn] 床のマーカーへの当てはまりが 0.5 px より悪い。板を真ん中・縁・隅に、近く（レンズから 0.5 m）と遠く（1 m）で、±30〜45° 傾けて写し直す")
    for row in cover["grid"]:
        print("       " + " ".join("■" if v else "・" for v in row))
    if cover["outer_frac"] < 0.75:
        side = "・".join(cover["missing_sides"]) or "外周"
        print(f"[warn] 画面の縁（{side}）に板が写っていない。床のマーカーは画面の縁にあるので、縁も通るように動かしてやり直す")
    return 0


def marker_distances(lay: dict) -> list[tuple[str, str, float]]:
    """床のマーカーの中心どうしの距離 [m]、長い順"""
    from itertools import combinations
    f = {k: np.array(v[:2]) for k, v in lay["floor"].items()}
    return sorted(((i, j, float(np.linalg.norm(f[i] - f[j]))) for i, j in combinations(sorted(f), 2)), key=lambda r: -r[2])


def outer_corner_distance(lay: dict, i: str, j: str) -> float:
    """2 枚の黒い四角の、いちばん離れた角どうしの距離 [m]（メジャーは中心より角に当てやすい）"""
    h = lay["floor_size_m"] / 2
    P = []
    for k in (i, j):
        x, y, a = lay["floor"][k]
        c, sn = math.cos(math.radians(a)), math.sin(math.radians(a))
        P.append(np.array([[x + c * u - sn * v, y + sn * u + c * v] for u, v in ((-h, h), (h, h), (h, -h), (-h, -h))]))
    return float(np.linalg.norm(P[0][:, None] - P[1][None], axis=2).max())


def corner_to_center(lay: dict, checks: list[tuple[str, str, float]]) -> list[tuple[str, str, float]]:
    """外側の角どうしをメジャーで測った値を、同じ倍率になる中心どうしの距離に直す（全体が同じ倍率でずれているとして）"""
    d = {(i, j): v for i, j, v in marker_distances(lay)} | {(j, i): v for i, j, v in marker_distances(lay)}
    return [(i, j, d[i, j] * m / outer_corner_distance(lay, i, j)) for i, j, m in checks]


def print_dist(lay: dict):
    print("[info] 床のマーカーの中心どうしの距離（画像から、縮尺は印刷の一辺 " + f"{lay['floor_size_m'] * 1000:.0f} mm）: "
          + "、".join(f"{i}–{j} {d * 100:.1f} cm" for i, j, d in marker_distances(lay)))


def yaw_from_front_gaps(left_mm: float, right_mm: float, width_mm: float) -> float:
    """マーカーの台紙の前の辺（頭の側）から、その前にある機体の基準の線（前後の向きに直角、例えば胸の板の縁）までのすき間を、
    辺の左の端と右の端で定規で測る（2 点の間隔 width_mm）。返すのは貼り付けの角度 δ [deg]（左回りが正）。
    左のすき間が大きい = 左の端が後ろへ下がっている = 台紙が左回りに回っている。"""
    return math.degrees(math.asin(max(-1.0, min(1.0, (left_mm - right_mm) / width_mm))))


def yaw_from_left_gaps(front_mm: float, rear_mm: float, width_mm: float) -> float:
    """同じく、台紙の左の辺から、その左にある機体の基準の線（前後の向きに平行、例えば胴体の左の側面）までのすき間を、辺の前の端と
    後ろの端で測る。後ろのすき間が大きい = 前の端が左へ寄っている = 台紙が左回りに回っている。"""
    return math.degrees(math.asin(max(-1.0, min(1.0, (rear_mm - front_mm) / width_mm))))


def cmd_marker_yaw(a) -> int:
    if a.front_left_mm is not None and a.front_right_mm is not None:
        d = yaw_from_front_gaps(a.front_left_mm, a.front_right_mm, a.width_mm)
        how = f"前の辺: 左 {a.front_left_mm} mm・右 {a.front_right_mm} mm・間隔 {a.width_mm} mm"
    elif a.left_front_mm is not None and a.left_rear_mm is not None:
        d = yaw_from_left_gaps(a.left_front_mm, a.left_rear_mm, a.width_mm)
        how = f"左の辺: 前 {a.left_front_mm} mm・後ろ {a.left_rear_mm} mm・間隔 {a.width_mm} mm"
    else:
        sys.exit("[error] --front-left-mm と --front-right-mm、または --left-front-mm と --left-rear-mm を書く")
    print(f"[info] {how} → 貼り付けの角度 δ = {d:+.2f}°（左回りが正）。補正しないと、前進 1.2 m の横のずれ（左が正）が "
          f"{-1.2 * math.sin(math.radians(d)) * 100:+.1f} cm 余分に出る")
    if a.layout:
        lay = json.loads(Path(a.layout).read_text())
        old = lay.get("robot_yaw_offset_deg")
        if a.write:
            lay["robot_yaw_offset_deg"] = round(d, 2)
            lay["robot_yaw_offset_how"] = how
            Path(a.layout).write_text(json.dumps(lay, indent=1, ensure_ascii=False))
            print(f"[ok  ] {a.layout} の robot_yaw_offset_deg を {old} → {round(d, 2)} にした")
        else:
            print(f"[info] 今の {a.layout} の値は {old}。書き込むなら --write")
    return 0


def cmd_layout(a) -> int:
    calib = json.loads(Path(a.calib).read_text())
    K, dist = np.array(calib["K"]), np.array(calib["dist"])
    apply_from_calib(a.dev, calib)
    cam = Camera(a.dev, tuple(calib["size"]), a.fps).start()
    try:
        frames = grab(cam, a.seconds)
    finally:
        cam.stop()
    lay = estimate_layout(frames, K, dist, a.floor_size)
    lay["robot_size_m"] = a.robot_size
    lay["robot_height_m"] = a.robot_height
    lay["robot_yaw_offset_deg"] = a.marker_yaw_deg
    est = PoseEstimator(calib, lay)
    rcs = [f[ROBOT_ID] for f in (est.detect(g) for g in frames[::3]) if ROBOT_ID in f]
    h_img = robot_height_from_image(est, rcs, a.robot_size)
    lay["robot_height_from_image_m"] = None if h_img is None else round(h_img, 4)
    lay["visible_area_at_robot_height"] = visible_area(est)
    if a.check or a.check_corner:
        parse = lambda v: [(c.split(",")[0], c.split(",")[1], float(c.split(",")[2])) for c in v]
        checks = parse(a.check) + corner_to_center(lay, parse(a.check_corner))
        if a.no_tape_scale:
            lay["tape_check"] = [{"pair": [i, j], "tape_m": d, "image_m": round(float(np.linalg.norm(np.array(lay["floor"][i][:2]) - np.array(lay["floor"][j][:2]))), 4)}
                                 for i, j, d in checks]
        else:
            apply_tape_scale(lay, checks)
            est = PoseEstimator(calib, lay)                              # 縮尺を直した配置で見える範囲を出し直す
            h_img = robot_height_from_image(est, rcs, a.robot_size)
            lay["robot_height_from_image_m"] = None if h_img is None else round(h_img, 4)
            lay["visible_area_at_robot_height"] = visible_area(est)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(lay, indent=1, ensure_ascii=False))
    print(json.dumps({k: lay[k] for k in ("camera", "fit_rms_px", "jitter_mm", "robot_height_from_image_m")}, ensure_ascii=False))
    if lay["dropped_corners"]:
        print(f"[warn] 検出が揺れる隅を外した: {lay['dropped_corners']}。コードや物がマーカーに重なっていないか見る")
    print_dist(lay)
    for tc in lay.get("tape_check", []) + lay.get("tape_scale", {}).get("checks", []):
        print(f"[info] {tc['pair'][0]}–{tc['pair'][1]}: メジャー {tc['tape_m']:.3f} m・画像（印刷の大きさから）{tc['image_m']:.3f} m"
              f"（差 {(tc['image_m'] - tc['tape_m']) * 1000:+.1f} mm）")
    if "tape_scale" in lay:
        ts = lay["tape_scale"]
        print(f"[info] メジャーで縮尺を {ts['factor']:.5f} 倍に直した（カメラの高さ {lay['camera']['height_m']:.4f} m）"
              + ("" if ts["spread"] is None else f"。測った組どうしの倍率の幅 {ts['spread'] * 100:.2f} %（0.2 % を超えたら測り直す）"))
    print(f"[ok  ] {a.out}")
    return 0


def synthetic_setup(seed: int = 0, size=(1920, 1080), hfov_deg: float = 70.0, H: float = 1.62):
    """合成の配置: 高さ H のカメラを少し傾け（3°・−2°）、床の座標から 2° 回して置く。床のマーカー 150 mm を画面の縁の内側に 6 枚。"""
    W, Hh = size
    f = (W / 2) / math.tan(math.radians(hfov_deg / 2))
    K = np.array([[f, 0, W / 2], [0, f, Hh / 2], [0, 0, 1.0]])
    rng = np.random.default_rng(seed)
    yaw = math.radians(2.0)
    Rz = np.array([[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]])
    R = cv2.Rodrigues(np.array([math.radians(3.0), math.radians(-2.0), 0.0]))[0] @ R0 @ Rz.T
    C = np.array([0.05, -0.03, H])
    t = -R @ C
    xs, ys = 0.68 * H * W / 2 / f, 0.55 * H * Hh / 2 / f          # 画面の縁の少し内側（傾きと位置のずれの分を残す）
    floor = {str(10 + k): [round(float(x + rng.normal(0, 0.02)), 3), round(float(y + rng.normal(0, 0.02)), 3), float(rng.uniform(-20, 20))]
             for k, (x, y) in enumerate([(-xs, -ys), (0, -ys), (xs, -ys), (-xs, ys), (0, ys), (xs, ys)])}
    layout = {"floor_size_m": 0.15, "robot_size_m": 0.08, "robot_height_m": 0.215, "floor": floor}
    return K, R, t, layout, size


def cmd_selftest(a) -> int:
    K, R, t, true_layout, size = synthetic_setup()
    fake = FakeCamera(K, R, t, true_layout, lambda: None, size=size)
    frames = [fake.frame(None) for _ in range(15)]
    lay = estimate_layout(frames, K, np.zeros(5), 0.15)
    # 推定の床の座標と本当の床の座標を 2 次元の回転と平行移動で重ね、マーカーの位置の残りを見る
    ids = sorted(lay["floor"])
    A = np.array([lay["floor"][i][:2] for i in ids])
    B = np.array([true_layout["floor"][i][:2] for i in ids])
    Ac, Bc = A - A.mean(0), B - B.mean(0)
    U, _, Vt = np.linalg.svd(Ac.T @ Bc)
    Rr = (U @ Vt).T
    res_mm = np.linalg.norm((Ac @ Rr.T) - Bc, axis=1) * 1000
    cam_h_true = float((-R.T @ t)[2])
    print(f"[selftest] 配置: 当てはめ {lay['fit_rms_px']} px、マーカーの位置の残り 最大 {res_mm.max():.2f} mm、"
          f"カメラの高さ {lay['camera']['height_m']:.4f} m（真 {cam_h_true:.4f}）、傾き {lay['camera']['tilt_deg']}")
    # 推定した配置で、機体の移動量（前進 1.2 m・右 0.4 m・向き −8°、横 0.9 m、その場で 170°）を測る
    lay.update(robot_size_m=0.08, robot_height_m=0.215)
    est = PoseEstimator({"K": K.tolist(), "dist": [0] * 5, "size": list(size)}, lay)
    Rinv = Rr.T                                                      # 本当の床 → 推定の床の向き
    def meas(p_true):
        g = fake.frame(p_true)
        r = est(g)
        return r["pose"]
    cases = [((-0.6, 0.15, 0.0), (0.6, -0.25, math.radians(-8))), ((0.45, 0.0, math.pi / 2), (-0.45, 0.05, math.pi / 2 + 0.05)),
             ((0.0, 0.0, 0.0), (0.03, -0.02, math.radians(170)))]
    ok = res_mm.max() < 3.0 and abs(lay["camera"]["height_m"] - cam_h_true) < 0.01
    for p0, p1 in cases:
        m0, m1 = meas(p0), meas(p1)
        d_true = np.hypot(p1[0] - p0[0], p1[1] - p0[1])
        d_meas = np.hypot(m1[0] - m0[0], m1[1] - m0[1])
        dyaw = math.degrees((m1[2] - m0[2]) - (p1[2] - p0[2]))
        dyaw = (dyaw + 180) % 360 - 180
        print(f"[selftest] 移動 {d_true:.3f} m → 測った {d_meas:.4f} m（差 {(d_meas - d_true) * 1000:+.1f} mm）、向きの変化の差 {dyaw:+.2f}°")
        ok &= abs(d_meas - d_true) < 0.005 and abs(dyaw) < 0.5
    # 12/21: 背中のマーカーを左回りに 2° ずらして貼った機体が、床の上で真っすぐ 1.2 m 進む。補正なしでは向きが 2° 違って読め、
    # 始めの向きに沿った横のずれが 1.2 × sin 2° ≈ 4.2 cm 出る。robot_yaw_offset_deg = 2 で消える
    delta = math.radians(2.0)
    p0t, p1t = (-0.6, 0.0, 0.0), (0.6, 0.0, 0.0)                    # 本当の機体の向きは 0（推定の床の座標とは Rinv だけ回っている）
    def lateral(e, dlt):                                             # 5 フレームの平均（合成画像の雑音で 0.1° ほど揺れる）
        m0 = np.mean([e(fake.frame((p0t[0], p0t[1], p0t[2] + dlt)))["pose"] for _ in range(5)], axis=0)
        m1 = np.mean([e(fake.frame((p1t[0], p1t[1], p1t[2] + dlt)))["pose"] for _ in range(5)], axis=0)
        d = np.array(m1[:2]) - np.array(m0[:2])
        return float(-math.sin(m0[2]) * d[0] + math.cos(m0[2]) * d[1])
    lay_off = {**lay, "robot_yaw_offset_deg": 2.0}
    est_off = PoseEstimator({"K": K.tolist(), "dist": [0] * 5, "size": list(size)}, lay_off)
    lat_ref = lateral(est, 0.0)                                      # まっすぐ貼った機体（推定そのものの向きの誤差の分だけ残る）
    lat0, lat1 = lateral(est, delta), lateral(est_off, delta)
    print(f"[selftest] 貼り付け 2°: まっすぐ貼った機体の横のずれ {lat_ref * 100:+.2f} cm、2° で補正なし {lat0 * 100:+.2f} cm"
          f"（差 {(lat0 - lat_ref) * 100:+.2f}、見込み −4.19）→ 補正あり {lat1 * 100:+.2f} cm")
    ok &= abs((lat0 - lat_ref) * 100 + 4.19) < 0.3 and abs(lat1 - lat_ref) < 0.003       # 0.3 cm = 1.2 m で 0.15°（画像から読む向きの揺れ）
    # 定規のすき間からの角度: 台紙（一辺 60 mm）を δ 回したときのすき間を作図して戻す
    for dd in (-3.0, 1.5):
        r = math.radians(dd)
        cs, sn = math.cos(r), math.sin(r)
        corner = lambda u, v: (u * cs - v * sn, u * sn + v * cs)               # 台紙の座標（前 u、左 v）→ 機体の座標
        fl, fr = corner(0.03, 0.025), corner(0.03, -0.025)                     # 前の辺の、間隔 50 mm の 2 点
        lf, lr = corner(0.025, 0.03), corner(-0.025, 0.03)                     # 左の辺の、間隔 50 mm の 2 点
        g_front = yaw_from_front_gaps((0.05 - fl[0]) * 1000, (0.05 - fr[0]) * 1000, 50.0)
        g_left = yaw_from_left_gaps((0.05 - lf[1]) * 1000, (0.05 - lr[1]) * 1000, 50.0)
        print(f"[selftest] すき間から求めた貼り付けの角度（真 {dd:+.1f}°）: 前の辺 {g_front:+.3f}°・左の辺 {g_left:+.3f}°")
        ok &= abs(g_front - dd) < 0.01 and abs(g_left - dd) < 0.01
    area = visible_area(est)
    print(f"[selftest] 背中の高さで写る範囲（床の座標の 4 隅）: {area}")
    # 配置の推定の当てはめは高さ 1.62 m のマーカー 6 枚・15 フレーム。印刷の一辺が 1 % 違うと距離も 1 % 違う（定規で確かめる）
    print("[selftest] " + ("OK" if ok else "NG"))
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "preview", "calib", "calib-refit", "layout"):
        s = sp.add_parser(name)
        s.add_argument("--dev", default="/dev/video0")
        s.add_argument("--fps", type=int, default=30)
        if name != "layout":
            s.add_argument("--width", type=int, default=1920)
            s.add_argument("--height", type=int, default=1080)
    s = sp.choices["check"]
    s.add_argument("--preview", action="store_true")
    s.add_argument("--fix", action="store_true", help="自動の露出・ピント・白のつり合いを切って固定する")
    s.add_argument("--exposure", type=int, default=83, help="露出 [100 µs]（83 = 8.3 ms）")
    s.add_argument("--gain", type=int, default=None)
    s = sp.choices["preview"]
    s.add_argument("--scale", type=float, default=0.5, help="表示の大きさ（0.5 = 960×540）")
    s.add_argument("--seconds", type=float, default=0.0, help="この秒数で終わる（0 = q か Esc まで）")
    s.add_argument("--fix", action="store_true", help="露出などを固定してから映す（既定はカメラの自動のまま）")
    s.add_argument("--exposure", type=int, default=83)
    s.add_argument("--gain", type=int, default=None)
    s = sp.choices["calib"]
    s.add_argument("--out", required=True)
    s.add_argument("--k3", action="store_true", help="ゆがみの k3 も当てはめる（既定は 0 に固定）")
    s.add_argument("--max-seconds", type=float, default=90.0, help="外周がうまらなくても、この秒数で打ち切る")
    s.add_argument("--preview", action="store_true", help="写しながら、板の角が入ったます目を画面に出す")
    s.add_argument("--quiet", action="store_true", help="声を出さない")
    s.add_argument("--floor-image", default=None, help="確かめに使う床のマーカーの写真（既定は real/data/raw/auto_measure の最新の snap_*.png）")
    s.add_argument("--exposure", type=int, default=83, help="露出 [100 µs]（83 = 8.3 ms、60 Hz の照明のちらつきにそろえた値）。layout と run も同じ値を使う")
    s.add_argument("--wait-s", type=float, default=10.0, help="始める前に待つ秒数（板を構える時間）")
    s.add_argument("--gain", type=int, default=None)
    s.add_argument("--seconds", type=float, default=30.0)
    s = sp.choices["calib-refit"]
    s.add_argument("--frames-dir", required=True)
    s.add_argument("--add-dir", action="append", default=[], help="ほかの回のフレームも足す")
    s.add_argument("--out", required=True)
    s.add_argument("--model", default=None, choices=list(CALIB_MODELS))
    s.add_argument("--floor-image", default=None)
    s = sp.choices["layout"]
    s.add_argument("--calib", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--seconds", type=float, default=3.0)
    s.add_argument("--floor-size", type=float, default=0.143, help="床のマーカーの黒い四角の一辺 [m]（定規の値。12/9 の印刷は 95 %% で 143 mm）")
    s.add_argument("--robot-size", type=float, default=0.057, help="背中のマーカーの一辺 [m]（12/17 から 60 mm の方。印刷が 95 %% なら 57 mm。定規で確かめる）")
    s.add_argument("--robot-height", type=float, required=True, help="背中のマーカーの高さ [m]（四脚の初期姿勢で定規で測る）")
    s.add_argument("--check", action="append", default=[], help="メジャーで測った床のマーカーの中心どうしの距離 \"ID,ID,距離m\"（例 11,10,3.512）。"
                   "何回でも書ける。縮尺はこの値で決める（長い組を 2 つ、例えば下の左右と上の左右を測るのがよい）")
    s.add_argument("--check-corner", action="append", default=[], help="同じく \"ID,ID,距離m\"。黒い四角の、いちばん離れた角どうしを測った値（12/17 に本人が測った測り方）")
    s.add_argument("--no-tape-scale", action="store_true", help="メジャーの値は比べるだけにして、縮尺は印刷の大きさで決める")
    s.add_argument("--marker-yaw-deg", type=float, default=0.0, help="背中のマーカーの貼り付けの角度 [deg]（左回りが正。marker-yaw で求める）")
    s = sp.add_parser("marker-yaw", help="背中のマーカーの貼り付けの角度を、定規で測ったすき間から求める（12/21）")
    s.add_argument("--front-left-mm", type=float, default=None, help="台紙の前の辺の左の端から、前にある基準の線までのすき間")
    s.add_argument("--front-right-mm", type=float, default=None, help="同じく右の端")
    s.add_argument("--left-front-mm", type=float, default=None, help="（前の辺で測れないとき）台紙の左の辺の前の端から、左にある基準の線までのすき間")
    s.add_argument("--left-rear-mm", type=float, default=None, help="同じく後ろの端")
    s.add_argument("--width-mm", type=float, required=True, help="すき間を測った 2 点の間隔（台紙の辺に沿って）")
    s.add_argument("--layout", default=None, help="書き込む layout の JSON")
    s.add_argument("--write", action="store_true")
    sp.add_parser("selftest")
    a = p.parse_args(argv)
    return {"check": cmd_check, "preview": cmd_preview, "calib": cmd_calib, "calib-refit": cmd_calib_refit, "layout": cmd_layout,
            "marker-yaw": cmd_marker_yaw, "selftest": cmd_selftest}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
