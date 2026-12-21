"""映像の入力: その場の USB カメラ、録画した動画、合成画像（selftest）。どれも (時刻 [s], BGR の画像) を順に返す。

時刻はその場のカメラなら time.monotonic、動画なら横に置いた frame_times.csv（その場で録ったとき）か、フレーム番号 ÷ fps。
"""
from __future__ import annotations

import csv
import re
import subprocess
import threading
import time
from pathlib import Path

import cv2
import numpy as np


def v4l2(dev: str, *args: str) -> str:
    try:
        return subprocess.run(["v4l2-ctl", "-d", dev, *args], capture_output=True, text=True, timeout=10).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def v4l2_controls(dev: str) -> dict:
    out = {}
    for line in v4l2(dev, "--list-ctrls").splitlines():
        m = re.match(r"\s*(\w+)\s+0x[0-9a-f]+\s+\((\w+)\)\s*:(.*)", line)
        if m:
            out[m.group(1)] = {k: int(v) for k, v in re.findall(r"(\w+)=(-?\d+)", m.group(3))}
    return out


def fix_camera(dev: str, powerline_hz: int = 60, exposure_100us: int | None = None, gain: int | None = None) -> dict:
    """自動の露出・ピント・白のつり合いを切って固定する（Linux の v4l2-ctl、パッケージ v4l-utils）。露出の既定は照明のちらつきの
    半周期（60 Hz の地域 8.3 ms、50 Hz の地域 10 ms）。0.3 m/s で 2.5〜3 mm のぶれ。暗くてマーカーが見えなければ照明を足すか
    gain を上げる（露出を長くするとぶれる）。ピントは自動で合ったところで止める。名前はカメラとカーネルの版で違うので両方を試す。
    v4l2-ctl が無い・対応しないカメラなら何もしない（{} を返す）。"""
    if not str(dev).startswith("/dev/"):
        return {}
    c = v4l2_controls(dev)
    applied = {}

    def put(name, val):
        if name in c and val is not None:
            v4l2(dev, "-c", f"{name}={int(val)}")
            applied[name] = int(val)
    exp = exposure_100us if exposure_100us is not None else round(1e4 / (2 * powerline_hz))
    if "power_line_frequency" in c:
        put("power_line_frequency", 2 if powerline_hz == 60 else 1)
    for n in ("focus_automatic_continuous", "focus_auto"):
        if n in c:
            put(n, 1)
            time.sleep(2.0)
            put(n, 0)
    for n in ("auto_exposure", "exposure_auto"):
        put(n, 1)
    for n in ("exposure_time_absolute", "exposure_absolute"):
        put(n, exp)
    for n in ("white_balance_automatic", "white_balance_temperature_auto"):
        put(n, 0)
    for n in ("exposure_dynamic_framerate", "exposure_auto_priority"):
        put(n, 0)
    put("gain", gain)
    return applied


class LiveCamera:
    """USB のカメラを別の流れで読み続ける。record_dir を渡すと video.mp4 と frame_times.csv を残す（あとで video で測り直せる）。
    latest() は (時刻, BGR, 通し番号)。frames() は新しいフレームを順に返す（取りこぼしたフレームは飛ばす）。"""

    def __init__(self, dev="/dev/video0", size=(1920, 1080), fps: int = 30, record_dir: Path | None = None, fix: dict | None = None):
        self.dev, self.size, self.fps, self.record_dir, self.fix = dev, size, fps, record_dir, fix
        self.applied = {}
        self._lock = threading.Lock()
        self._latest = None
        self._stop = False
        self.n = 0

    def start(self):
        dev = int(self.dev) if str(self.dev).isdigit() else self.dev
        cap = cv2.VideoCapture(dev, cv2.CAP_V4L2) if isinstance(dev, str) and dev.startswith("/dev/") else cv2.VideoCapture(dev)
        if not cap.isOpened():
            raise RuntimeError(f"カメラ {self.dev} を開けない")
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.size[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.size[1])
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        if self.fix is not None:
            self.applied = fix_camera(str(self.dev), **self.fix)
            print(f"[info] カメラの設定を固定: {self.applied or '（v4l2-ctl が無いか、対応しないカメラ。自動のまま）'}", flush=True)
        ok, fr = cap.read()
        if not ok:
            raise RuntimeError("カメラから読めない")
        self.size = (fr.shape[1], fr.shape[0])
        self.cap = cap
        self.writer = self.tfile = None
        if self.record_dir is not None:
            self.record_dir.mkdir(parents=True, exist_ok=True)
            self.writer = cv2.VideoWriter(str(self.record_dir / "video.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), self.fps, self.size)
            self.tfile = open(self.record_dir / "frame_times.csv", "w")
            self.tfile.write("frame,t\n")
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
            with self._lock:
                self._latest = (t, fr, self.n)
            if self.writer is not None:
                self.writer.write(fr)
                self.tfile.write(f"{self.n},{t:.6f}\n")
            self.n += 1

    def latest(self):
        with self._lock:
            return self._latest

    def frames(self, seconds: float | None = None, stop_flag=None):
        t_end = None if seconds is None else time.monotonic() + seconds
        last = -1
        while (t_end is None or time.monotonic() < t_end) and not (stop_flag and stop_flag()):
            lt = self.latest()
            if lt is None or lt[2] == last:
                time.sleep(0.003)
                continue
            last = lt[2]
            yield lt[0], lt[1]

    def stop(self):
        self._stop = True
        self.th.join(2.0)
        self.cap.release()
        if self.writer is not None:
            self.writer.release()
            self.tfile.close()


def video_frames(path: str | Path, times_csv: str | Path | None = None, every: int = 1):
    """録画した動画のフレームを (時刻, BGR) で返す。times_csv（frame,t）があればその時刻、無ければ番号 ÷ fps。"""
    path = Path(path)
    if times_csv is None and (path.parent / "frame_times.csv").exists():
        times_csv = path.parent / "frame_times.csv"
    times = None
    if times_csv is not None:
        with open(times_csv) as f:
            times = {int(r["frame"]): float(r["t"]) for r in csv.DictReader(f)}
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"動画 {path} を開けない")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    i = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i % every == 0:
            yield (times[i] if times and i in times else i / fps), fr
        i += 1
    cap.release()


class SyntheticScene:
    """合成画像（selftest 用）: 床のマーカーと、pose_fn(t) が返す機体のマーカー（(x, y, 向き, 高さ, 傾き) か None）と、
    extra_fn(t, img) が描き足すもの（足のシールなど）。時刻は 0, 1/fps, … で、待たずに返す。"""

    def __init__(self, K, R, t, layout, marker_size, pose_fn, size, fps: float = 25.0, noise: float = 2.0, extra_fn=None, seed: int = 0,
                 robot_id: int = 0):
        from labmeasure.core import DICT, floor_points
        self.K, self.R, self.t, self.size, self.fps = K, R, t, size, fps
        self.pose_fn, self.extra_fn, self.noise, self.ms = pose_fn, extra_fn, noise, marker_size
        self.fp = floor_points(layout)
        self.mk = {i: cv2.aruco.generateImageMarker(DICT, i, 240) for i in list(self.fp) + [robot_id]}
        self.robot_id = robot_id
        self.rng = np.random.default_rng(seed)

    def image(self, tt: float) -> np.ndarray:
        from labmeasure.core import marker_quad, render
        quads = [(self.mk[i], self.fp[i]) for i in self.fp]
        p = self.pose_fn(tt)
        if p is not None:
            x, y, yaw, h, tilt = (list(p) + [0.0])[:5]
            quads.append((self.mk[self.robot_id], marker_quad(x, y, yaw, h, self.ms, tilt)))
        g = render(self.K, self.R, self.t, quads, self.size)
        img = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        if self.extra_fn is not None:
            self.extra_fn(tt, img)
        if self.noise:
            img = np.clip(img + self.rng.normal(0, self.noise, img.shape), 0, 255).astype(np.uint8)
        return img

    def frames(self, seconds: float):
        n = int(round(seconds * self.fps))
        for i in range(n):
            tt = i / self.fps
            yield tt, self.image(tt)
