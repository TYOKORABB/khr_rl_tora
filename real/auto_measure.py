"""歩行の測り直しを自動で進める（2026-12-09）。計画は experiments/real/auto_measure/PLAN.md、読み方の決まりは session7_plan.md。

本人の依頼（12/9）「測定の進行は完全自動化したい。自分が手動で初期位置に置くと、若干のずれが発生する可能性があるので、
マーカーの位置等に合わせて自分で初期位置に移動する感じにしたい」。

  python -m real.auto_measure run --calib real/calib/overhead_cam.json --layout L.json [--rounds 5] [--rest-s 60]
      # walk_session serve を子プロセスで立ち上げ、6 方向 × 5 巡を通す。1 回ごとに、真上のカメラで見ながら始めの位置へ自分で歩き
      # （real/auto_return.py）、初期姿勢で止まって始めの位置を記録 → 指令の列 → 止まって終わりの位置を記録。
      # 転倒・見失い・通信の途絶では音で知らせ、本人が起こして Enter（または session の resume ファイル）で続ける。
  python -m real.auto_measure report experiments/real/<日付>_auto     # 表・軌跡の図・README の下書き
  python -m real.auto_measure selftest                                # 実機なし: 偽の機体と偽のカメラで通す（転倒・範囲の外・見失いも入れる）

1 回の量（session7 と同じ）: 前と後に初期姿勢で止まっている 0.5 秒の位置と向きの中央値の差。進んだ距離は始めの向きに沿った成分、
横のずれはそれに直角な成分（左が正）、向きの変化は終わり − 始め（左回りが正）、一定の速さは道に沿った距離の 20〜80 % の傾き。
12/17 から、指令の区間ごとの変化（止まるときに付く数度を歩行と分ける）と、指令の区間の速さ（旋回は °/s）も残す（real/run_quant.py）。
逆向きの巡（--flip-rounds、既定は 2 と 4）: 同じ指令を、床に対して 180° 逆の向きから始める。横へずれる原因が床の傾きやコードの引き
（部屋に固定）なら機体から見たずれの向きが逆になり、機体の側の原因なら同じになるので、report で 2 つに分ける。
自動の判定: 追跡が 0.5 秒より長く途切れた・範囲の外へ出そうで中止した・通信や安全装置で止まった回は無効の候補。転倒は無効にせず
結果として数える（距離の平均には入れない）。人や物が触れたかは本人が動画で決める（report のあとで runs.jsonl の valid_by_person）。
機体の点検（12/21）: walk_session が go ごとに、初期姿勢のずれ・関節の追従（real/track_watch.py）・肩と肘のピッチの電流と温度を
返すので runs に残す（go_check、要約は robot_check）。go の前の初期姿勢のずれが 5° を超える、歩行中に追従しない関節で止まった、
温度の中央値が 70 度（目安）を超えた、のどれかなら「機体の異常」として声で知らせ、通しを止める（機体を確かめてから始め直す）。
記録: experiments/real/<日付>_auto/（runs.jsonl・session.json・layout.json、git に入れる）、real/data/raw/auto_measure/<時刻>/（動画・
フレームの時刻・位置の履歴、git に入れない）。walk_session の記録（npz・要約）もいつもどおり残る。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

from khr_common.paths import REPO_ROOT
from real import walk_session as ws
from real.auto_return import ReturnCfg, ReturnCtrl, unwrap_step, wrap
from real import run_quant as rq
from real.track_watch import ja_name, tel_alarm
from real.overhead_cam import RAW, Camera, FakeCamera, PoseEstimator, apply_from_calib, say_ja, synthetic_setup, visible_area

# 方向: (指令の列, 始めの向き [deg], 見込みの移動（前, 左）[m], 名前)。見込みは 11/10 の目視とシミュから。2 回目からは前の回の平均を使う
DIRS = {
    "forward": ("0:2,0.3:7,0:2", 0.0, (1.2, -0.4), "前進"),
    "backward": ("0:2,-0.3:7,0:2", 0.0, (-1.0, -0.5), "後退"),
    "left": ("0:2,0/0.15:8,0:2", 90.0, (0.24, 0.94), "左"),
    "right": ("0:2,0/-0.15:8,0:2", 90.0, (0.24, -0.94), "右"),
    "turn_left": ("0:2,0/0/0.5:6,0:2", 0.0, (0.0, 0.0), "左旋回"),
    "turn_right": ("0:2,0/0/-0.5:6,0:2", 0.0, (0.0, 0.0), "右旋回"),
}
CAM_SHIFT_WARN_MM = 10.0             # これより動いて見えたら声で知らせ、report にも出す（止めはしない）。動いていない録画の読みは最大 4.5 mm、台が動いたときは 18.8 mm（12/17）
ORDER = ["forward", "backward", "left", "right", "turn_left", "turn_right"]
FAULT_WORDS = ("が目標に追従しない", "が目標から平均", "初期姿勢で")   # walk_session の止まった理由のうち、機体の異常とするもの（12/21）


def robot_fault(reason) -> bool:
    return any(w in str(reason or "") for w in FAULT_WORDS)


def fault_say(reason: str) -> str:
    """止まった理由の読み上げ用（関節名を日本語に、かっこの中は読まない）。"""
    r = str(reason).split("（")[0]
    for n in ws.JOINT2SLOT:
        r = r.replace(n + " ", ja_name(n)).replace(n, ja_name(n))
    return r


def robot_check(go_check: dict | None) -> dict | None:
    """go_check（walk_session）から runs に並べる要約: 初期姿勢のずれ、追従の比のいちばん低い関節、温度・電流の最大。"""
    if not go_check:
        return None
    tr, tel = go_check.get("track") or {}, go_check.get("tel") or {}
    w = tr.get("worst") or {}
    tmed = {k: v for k, v in (tel.get("tmp_med_C") or {}).items() if v is not None}
    cmax = {k: v for k, v in (tel.get("cur_max_A") or {}).items() if v is not None}
    return {"stance_err_deg": go_check.get("stance_err_deg"), "stance_err_joint": go_check.get("stance_err_joint"),
            "follow_worst_joint": w.get("joint"), "follow_ratio_min": w.get("ratio_min"), "follow_ratio_med": w.get("ratio_med"),
            "track_fired": tr.get("fired"), "tmp_med_max_C": max(tmed.values(), default=None),
            "tmp_joint": max(tmed, key=tmed.get) if tmed else None, "cur_max_A": max(cmax.values(), default=None)}


def say(text: str, quiet: bool = False):
    say_ja(text, quiet)                                                  # openjtalk があればそれで読む（overhead_cam）


# ---- 位置の履歴 -----------------------------------------------------------------------------------------
class PoseTracker:
    """カメラの新しいフレームごとに機体の位置と向きを出し、時刻付きで持つ。向きはセッションを通して巻き戻した連続の角度。"""

    def __init__(self, cam, est: PoseEstimator):
        self.cam, self.est = cam, est
        self.rows: list[tuple] = []          # (t, x, y, ψ連続, 端までの画素) / 見えないときは (t, nan, nan, nan, nan)
        self.psi_u = None
        self._lock = threading.Lock()
        self._stop = False

    def start(self):
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()
        return self

    def _loop(self):
        last = -1
        while not self._stop:
            lt = self.cam.latest()
            if lt is None or lt[2] == last:
                time.sleep(0.003)
                continue
            last = lt[2]
            r = self.est(lt[1])
            with self._lock:
                if r["pose"] is None:
                    self.rows.append((lt[0], math.nan, math.nan, math.nan, math.nan))
                else:
                    x, y, yaw = r["pose"]
                    self.psi_u = unwrap_step(self.psi_u, yaw)
                    self.rows.append((lt[0], x, y, self.psi_u, r["edge_px"]))

    def stop(self):
        self._stop = True
        self.th.join(2.0)

    def latest(self, max_age: float = 0.3):
        with self._lock:
            for r in reversed(self.rows[-5:]):
                if time.monotonic() - r[0] > max_age:
                    return None
                if not math.isnan(r[1]):
                    return r
        return None

    def window(self, t0: float, t1: float) -> np.ndarray:
        with self._lock:
            return np.array([r for r in self.rows if t0 <= r[0] <= t1]).reshape(-1, 5)

    def still_pose(self, seconds: float = 0.5):
        """今から seconds 秒の中央値（止まっている機体の位置と向き）"""
        t0 = time.monotonic()
        time.sleep(seconds)
        w = self.window(t0, time.monotonic())
        ok = w[~np.isnan(w[:, 1])] if len(w) else w
        if len(ok) < 3:
            return None
        return tuple(float(v) for v in np.median(ok[:, 1:4], axis=0))


# ---- 機体（本物と偽物が同じ形） -------------------------------------------------------------------------------
def _pid_alive(pid) -> bool:
    import os
    try:
        os.kill(int(pid), 0)
        return True
    except (TypeError, ValueError, ProcessLookupError, PermissionError):
        return False


class WalkSessionRobot:
    """本物: walk_session serve を子プロセスで動かし、ファイルでやり取りする。"""

    def __init__(self, log_path: Path, exp: str, ckpt: int, max_minutes: float, esp_ip: str | None = None):
        self.log_path, self.exp, self.ckpt, self.max_minutes = log_path, exp, ckpt, max_minutes
        self.ip_args = ["--esp-ip", esp_ip] if esp_ip else []
        self.proc = None

    def start(self) -> bool:
        s = ws.server_status()
        if s and s["phase"] != "stopped" and self.proc is None and _pid_alive(s.get("pid")):
            raise RuntimeError(f"walk_session serve がもう動いています（{s['phase']}、pid {s.get('pid')}）")
        (ws.RUN_DIR / "server.json").unlink(missing_ok=True)     # 前の回の「stopped」を読まないように
        log = open(self.log_path, "a")
        self.proc = subprocess.Popen([sys.executable, "-m", "real.walk_session", "serve", "--exp", self.exp, "--ckpt", str(self.ckpt),
                                      "--max-minutes", str(self.max_minutes), *self.ip_args], cwd=REPO_ROOT, stdout=log, stderr=subprocess.STDOUT)
        return ws.wait_phase("stance", 60.0)

    def go(self, schedule=None, live=False, max_s=ws.MAX_SCHEDULE_S) -> str:
        return ws.request_go(schedule, live, max_s)

    def send_live(self, rid, cmd, end=False):
        ws.send_live(rid, cmd, end)

    def poll_done(self, rid):
        d = ws.RUN_DIR / f"done_{rid}.json"
        if d.exists():
            return json.loads(d.read_text())
        s = ws.server_status()
        if s and s["phase"] == "stopped":
            return {"ok": False, "reason": s.get("reason"), "server_stopped": True, "go_check": s.get("go_check")}
        return None

    def status(self) -> dict:
        return ws.server_status() or {}

    def wait_stance(self, timeout: float) -> bool:
        return ws.wait_phase("stance", timeout)

    def abort(self):
        ws.request_abort()

    def alive(self) -> bool:
        s = ws.server_status()
        return bool(s) and s["phase"] != "stopped"

    def shutdown(self):
        ws.RUN_DIR.mkdir(parents=True, exist_ok=True)
        (ws.RUN_DIR / "stop").touch()
        if self.proc is not None:
            try:
                self.proc.wait(15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None

    def limp(self):
        """休みのあいだ脱力する（--rest-limp、12/21）。serve を終え、start で立ち上げ直す（今の角度から初期姿勢へ 3 秒）。"""
        self.shutdown()


class FakeRobot:
    """実機なしの試験用の機体: 指令に一次遅れで追いつく速度で床を動く（実機に寄せて前は遅く、前後とも右へずれる）。
    walk_session と同じ決まり（外からの指令の途絶え・終わりの知らせ・中止、終わったら 1 秒で初期姿勢へ）。初期姿勢へ戻すとき
    数 cm・数度ずれる（学習環境の return_sim で見えたもの）。faults = {測る回の番号: "fall" / "runaway" / "hide" / "stuck"（歩き始めて
2 秒で追従しない関節で止まる）/ "stance"（その回の前の初期姿勢のずれが 7°）/ "hot"（その回の温度の中央値が 72 度）}。"""

    def __init__(self, pose=(0.0, 0.0, 0.0), faults: dict | None = None, seed: int = 0):
        self.p = np.array(pose, dtype=float)
        self.v = np.zeros(3)
        self.phase = "stance"
        self.faults = faults or {}
        self.rng = np.random.default_rng(seed)
        self.done: dict = {}
        self.n_go = 0
        self.n_run = 0              # 測る回（指令の列）の数。faults はこの番号
        self.reason = None
        self.hidden_until = 0.0
        self._lock = threading.Lock()
        self._stop = False
        self.gain = np.array([0.55, 0.8, 0.9])
        self.n_limp = 0
        self.stop_check = None
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()

    def visible_pose(self):
        with self._lock:
            return None if time.monotonic() < self.hidden_until else tuple(self.p)

    def start(self) -> bool:
        with self._lock:
            if self.phase == "limp":                                  # 脱力から立ち上がると数 cm・数度ずれる
                self.p += np.r_[self.rng.normal(0, 0.015, 2), self.rng.normal(0, math.radians(3.0))]
            self.phase, self.reason, self.v[:] = "stance", None, 0.0
        return True

    def limp(self):
        with self._lock:
            self.phase, self.reason = "limp", "休み（脱力）"
            self.n_limp += 1

    def status(self) -> dict:
        nxt = self.faults.get(self.n_run + 1)
        return {"phase": "stopped" if self.phase == "limp" else self.phase, "reason": self.reason,
                "stance_err_deg": 7.0 if nxt == "stance" else 1.2, "stance_err_joint": "l_elbow_pitch" if nxt == "stance" else "l_ankle_pitch"}

    def _go_check(self, f) -> dict:
        tmp = {n: 43.0 for n in ("l_shoulder_pitch", "l_elbow_pitch", "r_shoulder_pitch", "r_elbow_pitch")}
        if f == "hot":
            tmp["r_elbow_pitch"] = 72.0
        return {"stance_err_deg": 1.2, "stance_err_joint": "l_ankle_pitch",
                "track": {"n_checks": 20, "fired": self.reason if f == "stuck" else None,
                          "worst": {"joint": "l_elbow_pitch", "ratio_min": 0.1, "ratio_med": 0.1} if f == "stuck" else
                          {"joint": "c_chest_yaw", "ratio_min": 0.45, "ratio_med": 0.6}},
                "tel": {"tmp_med_C": tmp, "cur_max_A": {n: 0.5 for n in tmp}}}

    def go(self, schedule=None, live=False, max_s=40.0) -> str:
        with self._lock:
            if self.phase != "stance":
                raise RuntimeError(f"初期姿勢で保持中ではない（{self.phase}）")
            self.n_go += 1
            self.n_run += 0 if live else 1
            rid = f"g{self.n_go}"
            self.cur = {"id": rid, "sched": None if live else ws.parse_schedule(schedule, max_s), "t_go": time.monotonic(),
                        "max_s": max_s, "fault": None if live else self.faults.get(self.n_run), "live": None, "abort": False}
            self.phase = "walking"
            return rid

    def send_live(self, rid, cmd, end=False):
        with self._lock:
            if getattr(self, "cur", None) and self.cur["id"] == rid:
                self.cur["live"] = (time.monotonic(), np.asarray(cmd, float), end)

    def poll_done(self, rid):
        with self._lock:
            if rid in self.done:
                return self.done[rid]
            if self.phase in ("stopped", "limp"):
                return {"ok": False, "reason": self.reason, "server_stopped": True, "go_check": self.stop_check}
        return None

    def wait_stance(self, timeout: float) -> bool:
        t_end = time.monotonic() + timeout
        while time.monotonic() < t_end:
            if self.phase == "stance":
                return True
            if self.phase in ("stopped", "limp"):
                return False
            time.sleep(0.01)
        return False

    def abort(self):
        with self._lock:
            if getattr(self, "cur", None):
                self.cur["abort"] = True

    def alive(self) -> bool:
        return self.phase not in ("stopped", "limp")

    def shutdown(self):
        self._stop = True

    def _loop(self):
        dt_, tau = 0.01, 0.3
        while not self._stop:
            time.sleep(dt_)
            now = time.monotonic()
            with self._lock:
                if self.phase == "walking":
                    c = self.cur
                    el = now - c["t_go"]
                    cmd, end = np.zeros(3), None
                    if c["sched"] is not None:
                        acc = 0.0
                        for cc, sec in c["sched"]:
                            if el < acc + sec:
                                cmd = cc
                                break
                            acc += sec
                        else:
                            end = "指令の列が終わった"
                    else:
                        lv = c["live"]
                        age = math.inf if lv is None else now - lv[0]
                        if lv is not None and lv[2]:
                            end = "外からの指令が終わりを知らせた"
                        elif age > 1.0 and el > 1.0:
                            end = "外からの指令が 1.0 s 途絶えた"
                        elif age <= 0.3:
                            cmd = np.clip(lv[1], -0.3 * np.array([1, 0.5, 5 / 3]), 0.3 * np.array([1, 0.5, 5 / 3]))
                    if c["abort"] and end is None:
                        end = "中止が指示された"
                    f = c["fault"]
                    if f == "fall" and el > 2.0:
                        self.phase, self.reason = "stopped", "転倒（四脚の向きから 60° 傾いた状態が 0.3 s 続いた）"
                        continue
                    if f == "stuck" and el > 2.0:
                        self.phase = "stopped"
                        self.reason = "l_elbow_pitch が目標に追従しない（直近 2 秒で目標は 6.0° 動いたが実測は 0.3°、go から 2.00 秒）"
                        self.stop_check = self._go_check(f)
                        continue
                    if f == "hide" and 2.0 < el < 2.1:
                        self.hidden_until = now + 0.8
                    if end is not None:
                        self.done[c["id"]] = {"ok": True, "reason": end, "t_go_mono": c["t_go"], "t_end_mono": now, "go_check": self._go_check(f)}
                        self.phase, self.t_back = "to_stance_after", now
                        self.settle = np.r_[self.rng.normal(0, 0.012, 2), self.rng.normal(0, math.radians(2.0))]
                        continue
                    g = self.gain * (3.0 if f == "runaway" else 1.0)
                    tgt = np.where(np.abs(cmd) < np.array([0.02, 0.02, 0.06]), 0.0, cmd * g)
                    self.v += (tgt - self.v) * dt_ / tau
                    vx, vy, wz = self.v
                    vy += -0.3 * abs(vx)                                  # 前後とも右へずれる（11/10 の実機）
                    wz += -0.05 * abs(vx) / 0.3
                    c_, s_ = math.cos(self.p[2]), math.sin(self.p[2])
                    self.p += np.array([c_ * vx - s_ * vy, s_ * vx + c_ * vy, wz]) * dt_
                elif self.phase == "to_stance_after":
                    self.v[:] = 0.0
                    self.p += self.settle * dt_                            # 1 秒で数 cm・数度ずれる
                    if now - self.t_back >= 1.0:
                        self.phase = "stance"


# ---- 進行 -----------------------------------------------------------------------------------------------
class Campaign:
    def __init__(self, robot, tracker: PoseTracker, est: PoseEstimator, a, out_dir: Path, raw_dir: Path, wait_user):
        self.robot, self.tr, self.est, self.a = robot, tracker, est, a
        self.out_dir, self.raw_dir, self.wait_user = out_dir, raw_dir, wait_user
        self.cfg = ReturnCfg(timeout_s=a.return_timeout_s)
        self.sched = dict(DIRS)
        if getattr(a, "schedules", None):
            for k, v in a.schedules.items():
                self.sched[k] = (v, *DIRS[k][1:])
        poly = np.array(visible_area(est, a.area_margin_m))           # 左上・右上・右下・左下（画面）
        rect = [max(poly[0, 0], poly[3, 0]), min(poly[1, 0], poly[2, 0]), max(poly[2, 1], poly[3, 1]), min(poly[0, 1], poly[1, 1])]
        # 12/9: 歩く範囲は床のマーカーで囲んだ内側（マーカーの中心の外接の長方形から area_margin_m 内側）にも限る。
        # 画面の縁には台の足や机が写ることがある（12/9 の研究室の写真）
        fc = np.array([v[:2] for v in est.layout["floor"].values()])
        self.fence = None                                              # 測る回の途中でここから出たら中止（マーカーの中心の外接の長方形）
        if len(fc) >= 3:
            m = a.area_margin_m
            rect = [max(rect[0], fc[:, 0].min() + m), min(rect[1], fc[:, 0].max() - m),
                    max(rect[2], fc[:, 1].min() + m), min(rect[3], fc[:, 1].max() - m)]
            self.fence = (fc[:, 0].min(), fc[:, 0].max(), fc[:, 1].min(), fc[:, 1].max())
        self.rect = tuple(rect)
        self.edge_px = a.edge_margin_m * est.px_per_m()
        self.records: list[dict] = []
        self.k = 0
        self.runs_path = out_dir / "runs.jsonl"
        self.stop_reason = None                                        # 通しを途中で止めた理由（機体の異常など、12/21）

    def quiet_say(self, text):
        say(text, self.a.quiet)

    # 始めの位置: 走路（見込みの移動）が範囲の真ん中を通るように
    def outside_fence(self, x: float, y: float) -> bool:
        f = self.fence
        return f is not None and not (f[0] <= x <= f[1] and f[2] <= y <= f[3])

    def start_heading(self, d: str, flip: bool) -> float:
        """始めの向き（連続の角度）。同じ向きでも 360° 違う選び方があるので、電源のコードのねじれ（連続の角度の絶対値）が、始めと
        終わりのどちらでも小さい方を選ぶ。同じなら今の向きに近い方。例: 逆向きの左旋回は −180° から、右旋回は +180° から。"""
        sched, deg, _, _ = self.sched[d]
        turn = sum(math.degrees(c[2]) * sec for c, sec in ws.parse_schedule(sched))
        r = self.tr.latest(5.0)
        now = 0.0 if r is None else math.degrees(r[3])
        base = deg + (180.0 if flip else 0.0)
        return math.radians(min((base + 360.0 * k for k in (-2, -1, 0, 1)), key=lambda h: (round(max(abs(h), abs(h + turn))), abs(h - now))))

    def start_for(self, d: str, flip: bool = False):
        _, _, nominal, _ = self.sched[d]
        prev = [(r["along_m"], r["lateral_m"]) for r in self.records if r["dir"] == d and r["result"] == "有効"]
        along, lat = np.mean(prev, axis=0) if prev else nominal
        psi = self.start_heading(d, flip)
        D = np.array([math.cos(psi) * along - math.sin(psi) * lat, math.sin(psi) * along + math.cos(psi) * lat])
        x0, x1, y0, y1 = self.rect
        c = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
        s = c - D / 2
        s = np.array([min(max(s[0], x0), x1), min(max(s[1], y0), y1)])
        return float(s[0]), float(s[1]), psi

    def reposition(self, goal) -> dict:
        log = []
        for k in range(self.a.reposition_rounds):
            ctrl = ReturnCtrl(goal, self.cfg)
            rid = self.robot.go(live=True, max_s=self.cfg.timeout_s + 5.0)
            t0 = time.monotonic()
            while True:
                r = self.tr.latest(0.3)
                cmd = ctrl.update(time.monotonic() - t0, None if r is None else r[1:4])
                if ctrl.status != "running":
                    self.robot.send_live(rid, (0, 0, 0), end=True)
                    break
                self.robot.send_live(rid, cmd)
                if not self.robot.alive():
                    break
                time.sleep(1 / 15)
            d = self._wait_done(rid, 5.0)
            if not d.get("ok"):
                log.append({"round": k + 1, "status": "停止", "reason": d.get("reason")})
                return {"ok": False, "reason": d.get("reason"), "server_stopped": d.get("server_stopped", False), "rounds": log}
            self.robot.wait_stance(5.0)
            time.sleep(0.3)
            p = self.tr.still_pose(0.5)
            ex, ey, ep = ctrl.error(p) if p else (math.nan, math.nan, math.nan)
            err_m, err_deg = math.hypot(ex, ey), math.degrees(ep)
            log.append({"round": k + 1, "status": ctrl.status, "t_s": round(time.monotonic() - t0, 2),
                        "err_mm": round(err_m * 1000, 1), "err_deg": round(err_deg, 2)})
            if ctrl.status != "done":
                return {"ok": False, "reason": {"lost": "マーカーを見失った", "timeout": "時間内に戻れない"}.get(ctrl.status, ctrl.status),
                        "rounds": log}
            if err_m <= self.a.final_tol_mm / 1000 and abs(err_deg) <= self.a.final_tol_deg:
                return {"ok": True, "rounds": log}
        return {"ok": True, "off_tolerance": True, "rounds": log}       # 3 回で入らなくても、始めの位置は測るので進める

    def _wait_done(self, rid, timeout):
        t_end = time.monotonic() + timeout
        while time.monotonic() < t_end:
            d = self.robot.poll_done(rid)
            if d is not None:
                return d
            time.sleep(0.02)
        return {"ok": False, "reason": "終わりの知らせが来ない"}

    def recover(self, why: str) -> bool:
        """転倒・見失い・通信の途絶のあと: 音で知らせ、本人の合図を待ち、serve を立ち上げ直す"""
        self.quiet_say(f"{why}。機体を範囲の真ん中に置いて、エンターを押してください")
        if not self.wait_user(why):
            return False
        if not self.robot.alive():
            if not isinstance(self.robot, FakeRobot):
                self.robot.shutdown()                                     # 止まった serve の後始末（子プロセスを待つ）
            if not self.robot.start():
                self.quiet_say("初期姿勢になりません。止めます")
                return False
        return True

    def measure(self, d: str, attempt: int, flip: bool = False) -> dict:
        sched, _, _, name = self.sched[d]
        self.k += 1
        rec = {"k": self.k, "dir": d, "name": name, "flip": flip, "attempt": attempt, "schedule": sched, "time": dt.datetime.now().isoformat(timespec="seconds")}
        st = self.robot.status()
        if st.get("phase") == "stopped":                              # 休みのあいだや回の間に serve が止まっていた
            rec.update(result="機体の異常" if robot_fault(st.get("reason")) else "無効", reason=st.get("reason"))
            return rec
        goal = self.start_for(d, flip)
        rec["start_goal"] = [round(goal[0], 3), round(goal[1], 3), round(math.degrees(goal[2]), 1)]
        print(f"[{self.k:2d}] {name}（{attempt} 回目{'、逆向き' if flip else ''}）: 始めの位置 {rec['start_goal']} へ", flush=True)
        rp = self.reposition(goal)
        rec["reposition"] = rp
        if not rp["ok"]:
            rec.update(result="機体の異常" if robot_fault(rp["reason"]) else "戻れない", reason=rp["reason"])
            return rec
        p0 = self.tr.still_pose(0.5)
        if p0 is None:
            rec.update(result="戻れない", reason="止まった位置が見えない")
            return rec
        # 12/17: 台に触れてカメラが動くと縮尺と位置が変わる。止まっているあいだに、床のマーカーで見たカメラの位置のずれを残す
        fr = self.tr.cam.latest()
        sh = None if fr is None else self.est.cam_shift_mm(self.est.detect(fr[1]))
        rec["cam_shift_mm"] = None if sh is None else round(sh, 1)
        if sh is not None and sh > CAM_SHIFT_WARN_MM:
            self.quiet_say(f"カメラが {sh:.0f} ミリ動いています")
        # 12/21: go の前の初期姿勢のずれ（walk_session の go の関所と同じ 5°）。18:31 は 3.2° で通り、歩き出してから肘が止まった
        st = self.robot.status()
        rec["stance_err_deg"], rec["stance_err_joint"] = st.get("stance_err_deg"), st.get("stance_err_joint")
        if (rec["stance_err_deg"] or 0.0) > ws.GO_MAX_ERR_DEG:
            rec.update(result="機体の異常", reason=f"初期姿勢で {rec['stance_err_joint']} が {rec['stance_err_deg']}° ずれている（上限 {ws.GO_MAX_ERR_DEG:.0f}°）")
            return rec
        rid = self.robot.go(sched)
        flags, t_go = [], time.monotonic()
        while True:
            dn = self.robot.poll_done(rid)
            if dn is not None:
                break
            r = self.tr.latest(0.3)
            if r is not None and "範囲の外" not in flags and (r[4] < self.edge_px or self.outside_fence(r[1], r[2])):
                self.robot.abort()
                flags.append("範囲の外")
            time.sleep(0.02)
        rec["go_check"] = dn.get("go_check")
        rec["robot_check"] = robot_check(dn.get("go_check"))
        if dn.get("server_stopped"):
            fell = "転倒" in str(dn.get("reason"))
            rec.update(result="転倒" if fell else "機体の異常" if robot_fault(dn.get("reason")) else "無効", reason=dn.get("reason"),
                       t_go_mono=t_go, t_end_mono=time.monotonic())
            return rec
        rec["alarm"], rec["warn"] = tel_alarm((dn.get("go_check") or {}).get("tel"))
        t_go, t_end = dn["t_go_mono"], dn["t_end_mono"]
        self.robot.wait_stance(5.0)
        time.sleep(0.3)
        p1 = self.tr.still_pose(0.5)
        w = self.tr.window(t_go, t_end)
        # 追跡の途切れ: 走っている間に、見えたフレームの間がいちばん空いたところ（始めと終わりの端も含める）
        tv = np.r_[t_go, w[~np.isnan(w[:, 1]), 0], t_end] if len(w) else np.array([t_go, t_end])
        gap = float(np.diff(np.sort(tv)).max())
        if gap > 0.5:
            flags.append("追跡の途切れ")
        if dn.get("reason") == "中止が指示された" and "範囲の外" not in flags:
            flags.append("中止")
        rec.update(t_go_mono=t_go, t_end_mono=t_end, end_reason=dn.get("reason"), max_gap_s=round(gap, 3), flags=flags)
        if p1 is None:
            rec.update(result="無効", reason="止まった位置が見えない")
            return rec
        rec.update(self.quantities(p0, p1, t_go, t_end))
        if not flags and len(rec["traj"]) > 10:
            parsed = ws.parse_schedule(sched)
            rec["phases"] = rq.phase_table(self.full_traj, parsed, (rec["along_m"], rec["lateral_m"], rec["heading_change_deg"]))
            rec["rate"] = rq.command_rate(self.full_traj, parsed)
        rec["result"] = "無効" if flags else "有効"
        rec["reason"] = "・".join(flags) if flags else None
        return rec

    def quantities(self, p0, p1, t_go, t_end) -> dict:
        h0 = p0[2]
        f = np.array([math.cos(h0), math.sin(h0)])
        left = np.array([-f[1], f[0]])
        dxy = np.array(p1[:2]) - np.array(p0[:2])
        w = self.tr.window(t_go - 0.5, t_end + 1.5)
        w = w[~np.isnan(w[:, 1])]
        rel = np.c_[w[:, 0] - t_go, (w[:, 1:3] - p0[:2]) @ f, (w[:, 1:3] - p0[:2]) @ left, np.degrees(w[:, 3] - h0)]
        self.full_traj = rel
        tot = float(np.linalg.norm(dxy))
        v = None
        if tot > 0.1:
            u = dxy / tot
            s = (w[:, 1:3] - p0[:2]) @ u
            sel = (w[:, 0] >= t_go) & (w[:, 0] <= t_end) & (s >= 0.2 * tot) & (s <= 0.8 * tot)
            if sel.sum() > 5:
                v = float(np.polyfit(w[sel, 0], s[sel], 1)[0])
        # 軌跡は 10 Hz に間引いて残す（図と、シミュとの重ね合わせ用）
        keep = np.r_[True, np.diff(np.floor(rel[:, 0] * 10)) > 0] if len(rel) else np.array([], bool)
        return {"p0": [round(v_, 4) for v_ in p0], "p1": [round(v_, 4) for v_ in p1],
                "along_m": round(float(dxy @ f), 4), "lateral_m": round(float(dxy @ left), 4), "distance_m": round(tot, 4),
                "heading_change_deg": round(math.degrees(p1[2] - p0[2]), 2), "steady_speed_mps": None if v is None else round(v, 4),
                "traj": rel[keep].round(4).tolist()}

    def save(self, rec: dict):
        self.records.append(rec)
        with open(self.runs_path, "a") as fp:
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
        q = "" if rec["result"] not in ("有効", "無効") or "along_m" not in rec else \
            f"  前 {rec['along_m']:+.3f} m・左 {rec['lateral_m']:+.3f} m・向き {rec['heading_change_deg']:+.1f}°"
        print(f"[{rec['k']:2d}] {rec['name']}: {rec['result']}{'（' + str(rec.get('reason')) + '）' if rec.get('reason') else ''}{q}", flush=True)

    def one(self, d: str, flip: bool = False) -> bool:
        attempt = 1 + sum(r["dir"] == d for r in self.records)
        rec = self.measure(d, attempt, flip)
        self.save(rec)
        if rec["result"] == "機体の異常" or rec.get("alarm"):          # 12/21: 機体を確かめるまで続けない
            why = rec["reason"] if rec["result"] == "機体の異常" else rec["alarm"]
            self.stop_reason = f"機体の異常: {why}"
            print(f"[stop] {self.stop_reason}。通しを止めます", flush=True)
            self.quiet_say(f"{fault_say(why)}。通しを止めます。機体を確かめてください")
            return False
        if rec.get("warn"):
            self.quiet_say(rec["warn"])
        if rec["result"] == "有効":
            if d in ("turn_left", "turn_right"):
                self.quiet_say(f"{rec['name']}、{abs(rec['heading_change_deg']):.0f} 度")
            else:
                v = rec["along_m"] if d in ("forward", "backward") else rec["lateral_m"]
                self.quiet_say(f"{rec['name']}、{abs(v):.2f} メートル")
        if rec["result"] in ("転倒", "戻れない") or (rec["result"] == "無効" and not self.robot.alive()):
            return self.recover({"転倒": "転倒しました", "戻れない": f"始めの位置へ戻れません、{rec.get('reason')}"}.get(rec["result"], "止まりました"))
        return True

    def run(self) -> None:
        a = self.a
        order = [d for d in ORDER if d in a.dirs]
        for rnd in range(1, a.rounds + 1):
            flip = rnd in a.flip_rounds
            self.quiet_say(f"{rnd} 巡目" + ("、逆向き" if flip else ""))
            for d in order:
                if not self.one(d, flip):
                    return
            if rnd < a.rounds and a.rest_s > 0:
                if getattr(a, "rest_limp", False):                     # 12/21: 力を抜いて休む（実機で試すまで既定は切）
                    self.quiet_say(f"{a.rest_s:.0f} 秒、力を抜いて休みます")
                    self.robot.limp()
                    time.sleep(a.rest_s)
                    self.quiet_say("初期姿勢へ動かします")
                    if not self.robot.start():
                        self.stop_reason = "休みのあと初期姿勢になりません"
                        self.quiet_say(f"{self.stop_reason}。止めます")
                        return
                else:
                    self.quiet_say(f"{a.rest_s:.0f} 秒休みます")
                    time.sleep(a.rest_s)
        # 有効な回が足りない方向を足す（1 方向で最大 max_attempts 回）
        plan = {f: sum((k in a.flip_rounds) == f for k in range(1, a.rounds + 1)) for f in (False, True)}
        for d in order:
            while sum(r["dir"] == d for r in self.records) < a.max_attempts:
                n = {f: sum(r["dir"] == d and r["flip"] == f and r["result"] == "有効" for r in self.records) for f in (False, True)}
                # 普通と逆のどちらも、予定の回数か 2 回の少ない方まではそろえる（分けて比べるため）
                short = [f for f in (False, True) if n[f] < min(plan[f], 2)]
                if not short and sum(n.values()) >= a.min_valid:
                    break
                flip = short[0] if short else plan[True] - n[True] > plan[False] - n[False]
                self.quiet_say(f"{DIRS[d][3]}を足します")
                if not self.one(d, flip):
                    return
        self.quiet_say("終わりました")


def wait_user_factory(session_dir: Path):
    """Enter（端末のとき）か、session の resume ファイルで続ける。stop ファイルで止める。"""
    def wait(why: str) -> bool:
        res, stop = session_dir / "resume", session_dir / "stop"
        res.unlink(missing_ok=True)
        print(f"[待つ] {why}: 機体を置いたら Enter（または {res} を作る）。止めるなら {stop} を作る", flush=True)
        got = {"v": None}
        if sys.stdin.isatty():
            threading.Thread(target=lambda: (sys.stdin.readline(), got.update(v=True)), daemon=True).start()
        while got["v"] is None:
            if res.exists():
                res.unlink()
                return True
            if stop.exists():
                return False
            time.sleep(0.1)
        return True
    return wait


def run_campaign(a, robot, cam, est, out_dir: Path, raw_dir: Path) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)
    tr = PoseTracker(cam, est).start()
    camp = Campaign(robot, tr, est, a, out_dir, raw_dir, wait_user_factory(out_dir))
    meta = {"started": dt.datetime.now().isoformat(timespec="seconds"), "args": {k: v for k, v in vars(a).items() if k not in ("func", "esp_ip")},
            "rect_inner_m": [round(v, 3) for v in camp.rect], "edge_margin_px": round(camp.edge_px, 1), "raw_dir": str(raw_dir),
            "ctrl": camp.cfg.__dict__, "dirs": {k: list(v) for k, v in camp.sched.items()}}
    (out_dir / "session.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str) + "\n")
    print(f"[info] 範囲（背中の高さ、内側 {a.area_margin_m} m）x {camp.rect[0]:.2f}〜{camp.rect[1]:.2f}・y {camp.rect[2]:.2f}〜{camp.rect[3]:.2f} m", flush=True)
    try:
        t = time.monotonic()
        while tr.latest(0.5) is None:
            if time.monotonic() - t > 5.0:
                raise RuntimeError("機体のマーカーが見えません")
            time.sleep(0.05)
        camp.run()
    finally:
        rows = tr.window(-math.inf, math.inf)
        np.savez_compressed(raw_dir / "poses.npz", rows=rows)
        tr.stop()
        meta["ended"] = dt.datetime.now().isoformat(timespec="seconds")
        meta["n_records"] = len(camp.records)
        meta["stop_reason"] = camp.stop_reason
        (out_dir / "session.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str) + "\n")
    return camp.records


def cmd_run(a) -> int:
    calib = json.loads(Path(a.calib).read_text())
    layout = json.loads(Path(a.layout).read_text())
    if a.marker_yaw_deg is not None:                                   # 12/21: 背中のマーカーの貼り付けの角度（layout の値より優先）
        layout["robot_yaw_offset_deg"] = a.marker_yaw_deg
    print(f"[info] 背中のマーカーの貼り付けの角度 {layout.get('robot_yaw_offset_deg', 0.0)}°（向きから引く）", flush=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(a.out) if a.out else REPO_ROOT / "experiments" / "real" / f"{dt.date.today():%Y%m%d}_auto"
    raw_dir = RAW / stamp
    (out_dir).mkdir(parents=True, exist_ok=True)
    (out_dir / "layout.json").write_text(json.dumps(layout, ensure_ascii=False, indent=1) + "\n")
    est = PoseEstimator(calib, layout)
    apply_from_calib(a.dev, calib)
    cam = Camera(a.dev, tuple(calib["size"]), a.fps, record_dir=raw_dir).start()
    robot = WalkSessionRobot(raw_dir / "serve.log", a.exp, a.ckpt, a.max_minutes, a.esp_ip)
    try:
        say("初期姿勢へ動かします", a.quiet)
        if not robot.start():
            raise RuntimeError("serve が初期姿勢になりません（serve.log を見る）")
        run_campaign(a, robot, cam, est, out_dir, raw_dir)
    finally:
        robot.shutdown()
        cam.stop()
    print(f"[ok  ] {out_dir}（次は python -m real.auto_measure report {out_dir}）")
    return 0


# ---- まとめ -----------------------------------------------------------------------------------------------
def load_runs(session: Path) -> list[dict]:
    return [json.loads(l) for l in (session / "runs.jsonl").read_text().splitlines() if l.strip()]


KPS = (25, 15, 10, 7)
PHASES = ("歩き始めの足踏み", "指令", "歩き終わりの足踏み", "止まるとき")
AXIS = {"forward_mps": ("前へ", "m/s", 3), "left_mps": ("左へ", "m/s", 3), "yaw_dps": ("左回り", "°/s", 1)}


def sim_run(d: str, kp: int) -> dict | None:
    """シミュの 1 体の道（背中のマーカーの位置に直したもの）と、実機と同じ計算の量"""
    p = REPO_ROOT / "experiments" / "real" / "auto_measure" / "sim_traj" / f"{d}_kp{kp}.json"
    if not p.exists():
        return None
    j = json.loads(p.read_text())
    tj, sched = rq.base_to_marker(j["xy_t"]), ws.parse_schedule(j["schedule"])
    ph = rq.phase_table(tj, sched)
    return {"traj": tj, "schedule": j["schedule"], "phases": ph, "walk": rq.walk_total(ph), "rate": rq.command_rate(tj, sched)}


def fmt_v(v, nd: int = 1) -> str:
    return "―" if v is None else f"{v:.{nd}f}"


def fmt(v, nd: int = 3, unit: str = "") -> str:
    """平均 ± 標準偏差（1 回だけなら値だけ）"""
    v = [float(x) for x in v if x is not None]
    if not v:
        return "―"
    return f"{np.mean(v):+.{nd}f}" + (f" ± {np.std(v, ddof=1):.{nd}f}" if len(v) > 1 else "") + unit


def table(head: list[str], rows: list[list[str]]) -> str:
    return "\n".join(["| " + " | ".join(r) + " |" for r in (head, ["---"] * len(head), *rows)])


def load_robot_side(session: Path, runs: list[dict], raw: Path) -> dict:
    """機体側の量。生の記録（git に入れない）から計算したら session/robot_side.json に残し、次からはそれを使う"""
    f = session / "robot_side.json"
    out = json.loads(f.read_text()) if f.exists() else {}
    for r in runs:
        if str(r["k"]) in out or "traj" not in r:
            continue
        p = rq.find_raw(r["t_go_mono"], raw, r.get("time")) if raw.is_dir() else None
        if p is not None:
            out[str(r["k"])] = rq.robot_side(p, r["t_go_mono"], r["t_end_mono"])
    if out:
        f.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    return out


def cmd_report(a) -> int:
    session = Path(a.session)
    runs = load_runs(session)
    # 本人が動画で決めた無効（runs.jsonl に valid_by_person: false を足す）を反映
    for r in runs:
        if r.get("valid_by_person") is False and r["result"] == "有効":
            r["result"], r["reason"] = "無効", (r.get("reason") or "") + "本人の判断"
    side = load_robot_side(session, runs, Path(a.raw_walk))
    dirs = [d for d in ORDER if any(r["dir"] == d for r in runs)]
    ok = {d: [r for r in runs if r["dir"] == d and r["result"] == "有効"] for d in dirs}
    cnt, rate, walk, phase, flip, body = [], [], [], [], [], []
    for d in dirs:
        name, rr, v = DIRS[d][3], [r for r in runs if r["dir"] == d], ok[d]
        cnt.append([name, f"{len(v)}（うち逆向き {sum(r.get('flip', False) for r in v)}）", str(sum(r["result"] == "転倒" for r in rr)),
                    str(sum(r["result"] in ("無効", "戻れない") for r in rr)), fmt([r["along_m"] for r in v]), fmt([r["lateral_m"] for r in v]),
                    fmt([r["heading_change_deg"] for r in v], 1)])
        w = [r for r in v if "phases" in r]
        if not w:
            continue
        # シミュは指令の列が同じときだけ比べる
        sims = {kp: s if (s := sim_run(d, kp)) and s["schedule"] == w[0]["schedule"] else None for kp in KPS}
        ax = w[0]["rate"]["axis"]
        lab, unit, nd = AXIS[ax]
        rate.append([name, f"{w[0]['rate']['command']:+.3g} {unit}", fmt([r["rate"][ax] for r in w], nd),
                     f"{100 * np.mean([r['rate']['ratio'] for r in w]):.0f} %",
                     *("―" if s is None else f"{s['rate'][ax]:+.{nd}f}（{100 * s['rate']['ratio']:.0f} %）" for s in sims.values())])
        tot = [rq.walk_total(r["phases"]) for r in w]
        for key, lab2, n2 in (("along_m", "前 [m]", 3), ("lateral_m", "左 [m]", 3), ("heading_deg", "向き [°]", 1)):
            walk.append([name, lab2, fmt([t[key] for t in tot], n2), *("―" if s is None else f"{s['walk'][key]:+.{n2}f}" for s in sims.values())])
            q = [[rq.walk_total(r["phases"])[key] for r in w if r.get("flip", False) == f] for f in (False, True)]
            sp = rq.flip_split(*q)
            if sp:
                flip.append([name, lab2, fmt(q[0], n2), fmt(q[1], n2), f"{sp['body']:+.{n2}f}", f"{sp['room']:+.{n2}f}",
                             "―" if sp["se"] is None else f"{sp['se']:.{n2}f}"])
        for i, ph in enumerate(PHASES):
            q = [r["phases"][i] for r in w if len(r["phases"]) == 4]
            if q:
                phase.append([name, ph, fmt([100 * x["along_m"] for x in q], 1), fmt([100 * x["lateral_m"] for x in q], 1), fmt([x["heading_deg"] for x in q], 1)])
        b = [(r, side[str(r["k"])]) for r in w if str(r["k"]) in side]
        if b:
            g = lambda key, nd=1: fmt([x.get(key) for _, x in b], nd)
            amp = [max((c["max"] for c in x.get("current_A", {}).values()), default=None) for _, x in b]
            tmp = [max(x.get("temp_C", {}).values(), default=None) for _, x in b]
            amp, tmp = [x for x in amp if x is not None], [x for x in tmp if x is not None]
            body.append([name, g("roll_mean_deg"), g("pitch_mean_deg"), g("joint_err_mean_deg", 2), g("joint_err_p95_deg", 2), g("gait_freq_hz", 2),
                         f"{max(amp):.1f}" if amp else "―", f"{max(tmp):.0f}" if tmp else "―",
                         fmt([r["heading_change_deg"] - x["gyro_heading_deg"] for r, x in b if x.get("gyro_heading_deg") is not None], 1)])
    simh = [f"シミュ 比例ゲイン {kp}" for kp in KPS]
    parts = [("回数と、始めから終わりまでの量", "止まっている前と後の差。止まるときに付く分も入る。平均 ± 標準偏差（有効な回だけ）。",
              table(["方向", "有効", "転倒", "無効", "前 [m]", "左 [m]", "向きの変化 [°]"], cnt))]
    if rate:
        parts += [("指令の区間の速さ", "指令が変わって 0.5 秒後から区間の終わりまで。その時の機体の向きから見た速さ。かっこは指令に対する割合。",
                   table(["方向", "指令", "実機", "指令に対する割合", *simh], rate)),
                  ("歩いているあいだの移動（シミュとの比べ）", "歩き始めから指令の列の終わりまで。シミュには止まる動作がないので、止まるときの分は除く。シミュは背中のマーカーの位置に直した。",
                   table(["方向", "量", "実機", *simh], walk)),
                  ("区間ごとの内訳（実機）", "", table(["方向", "区間", "前 [cm]", "左 [cm]", "向き [°]"], phase))]
    if flip:
        parts.append(("ずれの原因の切り分け（普通の向きと 180° 逆の向き）",
                      "機体の側 =（普通 + 逆）/ 2、部屋の側 =（普通 − 逆）/ 2。部屋の側は床の傾きやコードの引きなど、機体の側は方策・サーボ・マーカーの貼り付けの角度など。"
                      "部屋の側の大きさが標準誤差の 2 倍より小さいときは、部屋の側の影響は見えないと読む。",
                      table(["方向", "量", "普通の向き", "逆の向き", "機体の側", "部屋の側", "標準誤差"], flip)))
    if body:
        parts.append(("機体側の記録", "指令の区間の値。電流と温度は肩と肘のピッチの 4 個のうちの最大（換算は目安）。",
                      table(["方向", "横の傾き [°]", "前後の傾き [°]", "関節の追従誤差 [°]", "追従誤差の 95 % 点 [°]", "歩容の周波数 [Hz]", "電流の最大 [A]",
                             "温度の最大 [℃]", "向き カメラ − ジャイロ [°]"], body)))
    chk = [[str(r["k"]), DIRS[r["dir"]][3], r["result"], fmt_v(r.get("stance_err_deg"), 1) + (f"（{ja_name(r['stance_err_joint'])}）" if r.get("stance_err_joint") else ""),
            "―" if not (c := r.get("robot_check") or {}).get("follow_worst_joint") else f"{ja_name(c['follow_worst_joint'])} {c['follow_ratio_min']:.2f}",
            fmt_v(c.get("tmp_med_max_C"), 0) + (f"（{ja_name(c['tmp_joint'])}）" if c.get("tmp_joint") else ""), fmt_v(c.get("cur_max_A"), 1)]
           for r in runs if r.get("robot_check") or r["result"] == "機体の異常"]
    if chk:
        parts.append(("機体の点検（1 回ごと）", "初期姿勢のずれは go の直前の最大の関節。追従の比は、目標が 2 秒で 4° 以上動いた窓の「実測の幅 ÷ 目標の幅」の最小"
                      "（real/track_watch.py、正常な記録では 0.45 以上、腰のヨーは機体 B で 0.2 程度まで）。温度は肩と肘のピッチの go 中の中央値の最大（換算は目安）。",
                      table(["回", "方向", "結果", "初期姿勢のずれ [°]", "追従の比の最小", "温度 [℃]", "電流の最大 [A]"], chk)))
    if meta_stop := (json.loads((session / "session.json").read_text()).get("stop_reason") if (session / "session.json").exists() else None):
        parts.append(("通しを止めた理由", "", meta_stop))
    figs = plots(session, runs, dirs)
    n = {k: sum(r["result"] in v for r in runs) for k, v in (("有効", ("有効",)), ("転倒", ("転倒",)), ("無効と戻れない", ("無効", "戻れない")),
                                                            ("機体の異常", ("機体の異常",)))}
    meta = json.loads((session / "session.json").read_text()) if (session / "session.json").exists() else {}
    text = "\n\n".join(f"## {h}\n" + (f"\n{note}\n" if note else "") + f"\n{t}" for h, note, t in parts)
    (session / "README_draft.md").write_text(f"""# 歩行の測り直し（自動で進めた回、下書き）

`python -m real.auto_measure report` が書いた下書き。無効の候補（人や物が触れたか）を動画で確かめ、`runs.jsonl` の該当の行に
`"valid_by_person": false` を足してから、もう一度 report を回す。

- 機体: {meta.get('args', {}).get('robot', '―')}
- 回数: {len(runs)} 回（{'、'.join(f'{k} {v}' for k, v in n.items())}）
- カメラの動き（床のマーカーから、最大）: {max((r['cam_shift_mm'] for r in runs if r.get('cam_shift_mm') is not None), default='―')} mm（{CAM_SHIFT_WARN_MM:.0f} mm を超えたら、配置を求め直して測り直すか考える）
- 量の計算: `real/run_quant.py`。シミュは同じ指令の列を 1 体で動かしたもの（乱数化なし、`experiments/real/auto_measure/sim_traj/`）

{text}

## 図

- 軌跡: `{figs[0].name}`
- 時間の変化: `{figs[1].name}`
- 速さの時間変化: `{figs[2].name}`
""")
    print(text)
    print(f"[ok  ] {session / 'README_draft.md'}、{'、'.join(f.name for f in figs)}")
    return 0


def plots(session: Path, runs: list[dict], dirs: list[str]) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.lines import Line2D
    for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",):
        if Path(f).exists():
            font_manager.fontManager.addfont(f)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
    ink, orange, gray = "#0b0b0b", "#eb6834", "#b8b7b0"
    blues = dict(zip(KPS, ("#104281", "#256abf", "#5598e7", "#9ec5f4")))          # 比例ゲインの大きい順に濃く
    out = []
    for kind, fname in (("path", "trajectories.png"), ("time", "time_series.png"), ("speed", "speed_series.png")):
        fig, axes = plt.subplots(2, 3, figsize=(13, 8.6))
        for ax in axes.ravel()[len(dirs):]:
            ax.axis("off")
        for ax, d in zip(axes.ravel(), dirs):
            rr = [r for r in runs if r["dir"] == d and r.get("traj")]
            turn = d.startswith("turn")
            # 時間の図の縦軸: 前進・後退は前、左・右は左、旋回は向き
            col, yl = (3, "向き [°]") if turn else (1, "前 [m]") if d in ("forward", "backward") else (2, "左 [m]")
            if kind == "speed":                                        # 12/21: 速さの時間変化（run_quant.speed_series、指令の区間の速さと同じ式）
                col, yl = (2, "左回りの速さ [°/s]") if turn else (0, "前への速さ [m/s]") if d in ("forward", "backward") else (1, "左への速さ [m/s]")
                if rr:
                    sch = ws.parse_schedule(rr[0]["schedule"])
                    tt, cc = [0.0], []
                    for c_, sec in sch:
                        tt.append(tt[-1] + sec)
                        cc.append(c_[col] * (180 / math.pi if turn else 1.0))
                    ax.step(tt, cc + [cc[-1]], where="post", color=gray, lw=1.2, ls=":")
                    a_, b_, _ = rq.main_segment(sch)
                    ax.axvspan(a_ + rq.SETTLE_S, b_ - rq.GAIT_S / 2, color="#f2f1ec", zorder=0)

            def xy(t):
                if kind == "path":
                    return t[:, 1], t[:, 2]
                if kind == "time":
                    return t[:, 0], t[:, col]
                ts, vs = rq.speed_series(t, t[0, 0] + rq.GAIT_S / 2, t[-1, 0] - rq.GAIT_S / 2)
                return ts, vs[:, col] if len(vs) else vs
            for kp in KPS:
                s = sim_run(d, kp)
                if s is not None and rr and s["schedule"] == rr[0]["schedule"]:
                    ax.plot(*xy(np.asarray(s["traj"], float)), color=blues[kp], lw=2)
            for r in rr:
                t = np.array(r["traj"])
                good = r["result"] == "有効"
                c = gray if not good else orange if r.get("flip") else ink
                ax.plot(*xy(t), color=c, lw=1.1, ls="-" if good else "--")
            ax.set_title(f"{DIRS[d][3]}（有効 {sum(r['result'] == '有効' for r in rr)} 回）")
            ax.grid(True, color="#e4e3de")
            ax.spines[["top", "right"]].set_visible(False)
            if kind == "path":
                ax.plot(0, 0, "o", color=ink, ms=5)
                ax.set(xlabel="前 [m]", ylabel="左 [m]")
                ax.set_aspect("equal", adjustable="datalim")
            else:
                ax.set(xlabel="歩き始めからの時間 [s]", ylabel=yl)
        h = [Line2D([], [], color=ink), Line2D([], [], color=orange), Line2D([], [], color=gray, ls="--")] + [Line2D([], [], color=blues[k], lw=2) for k in KPS]
        lab = ["実機 普通の向き", "実機 逆の向き", "実機 無効"] + [f"シミュ 比例ゲイン {k}" for k in KPS]
        if kind == "speed":
            h.append(Line2D([], [], color=gray, ls=":"))
            lab.append("指令")
        fig.legend(h, lab, ncol=len(h), loc="lower center", frameon=False)
        fig.suptitle({"path": "機体から見た背中のマーカーの軌跡（始めの位置と向きが原点）", "time": "時間の変化",
                      "speed": f"速さの時間変化（{rq.GAIT_S} 秒の幅でならした位置の差分、その時の機体の向きから見た速さ。薄い帯は指令の区間の速さを読む範囲）"}[kind])
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        out.append(session / fname)
        fig.savefig(out[-1], dpi=110)
        plt.close(fig)
    return out


# ---- 実機なしの通し試験 ---------------------------------------------------------------------------------------
def cmd_selftest(a) -> int:
    import tempfile
    K, R, t, layout, size = synthetic_setup(size=(1280, 720))
    from real.overhead_cam import estimate_layout
    robot = FakeRobot(pose=(0.1, 0.05, math.radians(10)), faults={4: "runaway", 6: "hide", 9: "fall"})
    cam = FakeCamera(K, R, t, layout, robot.visible_pose, size=size, fps=15.0)
    lay = estimate_layout([cam.frame(None) for _ in range(8)], K, np.zeros(5), 0.15)       # 配置は合成画像から求めたものを使う
    lay.update(robot_size_m=0.08, robot_height_m=layout["robot_height_m"])
    # 偽の機体は「本当の床の座標」で動き、測るのは「推定の床の座標」。両者のずれは移動量に関係しない（差で測る）
    est = PoseEstimator({"K": K.tolist(), "dist": [0] * 5, "size": list(size)}, lay)
    cam.start()
    short = {"forward": "0:0.5,0.3:4,0:0.5", "backward": "0:0.5,-0.3:3,0:0.5", "left": "0:0.5,0/0.15:4,0:0.5",
             "right": "0:0.5,0/-0.15:4,0:0.5", "turn_left": "0:0.5,0/0/0.5:3,0:0.5", "turn_right": "0:0.5,0/0/-0.5:3,0:0.5"}
    ns = argparse.Namespace(rounds=2, flip_rounds=[2], robot="偽", dirs=ORDER, rest_s=0.0, min_valid=2, max_attempts=4, final_tol_mm=50.0, final_tol_deg=5.0,
                            reposition_rounds=3, return_timeout_s=40.0, area_margin_m=0.12, edge_margin_m=0.06, quiet=True,
                            schedules=short)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(a.out) if a.out else Path(tmp) / "session"
        out.mkdir(parents=True, exist_ok=True)
        (out / "runs.jsonl").unlink(missing_ok=True)
        # 転倒のあとの「本人が起こして Enter」は、2 秒後に resume ファイルを作って代わりにする
        def resumer():
            while not getattr(resumer, "stop", False):
                if robot.phase == "stopped":
                    time.sleep(2.0)
                    (out / "resume").touch()
                    time.sleep(1.0)
                time.sleep(0.1)
        th = threading.Thread(target=resumer, daemon=True)
        th.start()
        t0 = time.monotonic()
        try:
            recs = run_campaign(ns, robot, cam, est, out, Path(tmp) / "raw")
        finally:
            resumer.stop = True
            cam.stop()
            robot.shutdown()
        el = time.monotonic() - t0
        res = [r["result"] for r in recs]
        print(f"[selftest] {len(recs)} 回、{el:.0f} 秒: {res}")
        rp = [r["reposition"] for r in recs if "reposition" in r]
        errs = [x["rounds"][-1].get("err_mm") for x in rp if x.get("ok")]
        print(f"[selftest] 始めの位置への戻り: 止まったあとの誤差 最大 {max(errs):.0f} mm、直しの回数 {[len(x['rounds']) for x in rp]}")
        by = {r["k"]: r for r in recs}
        ok = True

        def check(name, cond):
            nonlocal ok
            ok &= bool(cond)
            print(f"  {'OK' if cond else 'NG'} {name}")
        check("4 回目（暴走）は範囲の外で中止して無効", by.get(4, {}).get("result") == "無効" and "範囲の外" in by[4].get("flags", []))
        check("6 回目（0.8 秒見えない）は追跡の途切れで無効", by.get(6, {}).get("result") == "無効" and "追跡の途切れ" in by[6].get("flags", []))
        fall = [r for r in recs if r["result"] == "転倒"]
        check("転倒を数え、本人の合図のあと続けた", len(fall) == 1 and fall[0]["k"] < len(recs))
        for d in ORDER:
            check(f"{DIRS[d][3]}: 有効が {ns.min_valid} 回以上", sum(r["dir"] == d and r["result"] == "有効" for r in recs) >= ns.min_valid)
        # 移動量の正しさ: 偽の機体の本当の動き（前の回の終わり → 次の回の始めの間は戻り）と比べる代わりに、
        # 前進の量が見込み（0.3 × 0.55 × 4 s ≈ 0.66 m 前後）に近く、旋回の向きの変化が 0.5 × 0.9 × 3 s ≈ 77° 前後か
        fw = [r["along_m"] for r in recs if r["dir"] == "forward" and r["result"] == "有効"]
        tl = [r["heading_change_deg"] for r in recs if r["dir"] == "turn_left" and r["result"] == "有効"]
        check(f"前進の量がもっともらしい {np.round(fw, 3).tolist()}", all(0.5 < v < 0.8 for v in fw))
        check(f"左旋回の向きの変化がもっともらしい {np.round(tl, 1).tolist()}", all(60 < v < 95 for v in tl))
        check("戻りは 5 cm 以内", max(errs) <= 50.0)
        fl = [r for r in recs if r["flip"]]
        check("2 巡目は逆向きから始まる（床に対する始めの向きが 180° 違う）",
              all(abs(wrap(math.radians(r["start_goal"][2] - DIRS[r["dir"]][1] - 180.0))) < 1e-3 for r in fl) and len(fl) >= 6)
        worst = max(abs(math.degrees(v)) for r in recs if "p0" in r for v in (r["p0"][2], r["p1"][2]))
        check(f"コードのねじれ（連続の角度）は最大 {worst:.0f}°", worst < 215)
        sp = rq.flip_split(*[[r["lateral_m"] for r in recs if r["dir"] == "forward" and r["result"] == "有効" and r["flip"] == f] for f in (False, True)])
        check(f"偽の機体の右へのずれ（機体の側）を分けられる: 機体 {sp['body']:+.3f} m・部屋 {sp['room']:+.3f} m", sp["body"] < -0.1 and abs(sp["room"]) < 0.04)
        tr_ = [r["rate"]["yaw_dps"] for r in recs if r["dir"] == "turn_left" and r["result"] == "有効"]
        check(f"左旋回の速さ {np.round(tr_, 1).tolist()} °/s（偽の機体は 25.8）", all(abs(v - 25.8) < 1.5 for v in tr_))
        check("有効な回に機体の点検の要約がある", all(r.get("robot_check") for r in recs if r["result"] == "有効"))
        cmd_report(argparse.Namespace(session=str(out), raw_walk=str(Path(tmp) / "none")))

        # 12/21: 機体の異常で通しを止める・力を抜いて休む（前進と左旋回の 2 巡の短い通し）
        def mini(name, faults, **kw):
            rb = FakeRobot(pose=(0.1, 0.05, math.radians(10)), faults=faults, seed=1)
            cm = FakeCamera(K, R, t, layout, rb.visible_pose, size=size, fps=15.0)
            cm.start()
            ns2 = argparse.Namespace(**{**vars(ns), "rounds": 2, "flip_rounds": [], "dirs": ["forward", "turn_left"], "min_valid": 1,
                                        "max_attempts": 2, **kw})
            o = Path(tmp) / name
            try:
                rr = run_campaign(ns2, rb, cm, est, o, Path(tmp) / f"raw_{name}")
            finally:
                cm.stop()
                rb.shutdown()
            meta = json.loads((o / "session.json").read_text())
            print(f"[selftest] {name}: {[r['result'] for r in rr]}、止めた理由 {meta.get('stop_reason')}")
            return rb, rr, meta
        rb, rr, meta = mini("rest_limp", {}, rest_s=1.0, rest_limp=True)
        check("休みのあいだ脱力し、立ち上げ直して続ける", rb.n_limp == 1 and [r["result"] for r in rr] == ["有効"] * 4 and meta["stop_reason"] is None)
        rb, rr, meta = mini("stuck", {2: "stuck"})
        check("歩行中に追従しない関節で止まったら、機体の異常として通しを止める",
              len(rr) == 2 and rr[-1]["result"] == "機体の異常" and "追従しない" in str(meta["stop_reason"])
              and (rr[-1].get("robot_check") or {}).get("follow_worst_joint") == "l_elbow_pitch")
        rb, rr, meta = mini("stance", {1: "stance"})
        check("go の前の初期姿勢のずれが 5° を超えたら歩かずに止める", len(rr) == 1 and rr[0]["result"] == "機体の異常" and "初期姿勢で" in rr[0]["reason"]
              and rb.n_run == 0)
        rb, rr, meta = mini("hot", {1: "hot"})
        check("温度の中央値が 70 度を超えたら、その回は残して通しを止める", len(rr) == 1 and rr[0]["result"] == "有効" and "温度" in str(rr[0].get("alarm")))
        check("読み上げは関節名を日本語にする", fault_say("l_elbow_pitch が目標に追従しない（直近 2 秒）") == "左肘のピッチが目標に追従しない")
    print(f"auto_measure selftest: {'OK' if ok else 'NG'}")
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("run")
    s.add_argument("--calib", required=True)
    s.add_argument("--layout", required=True, help="real.overhead_cam layout の出力（robot_height_m は定規の値）")
    s.add_argument("--marker-yaw-deg", type=float, default=None,
                   help="背中のマーカーの貼り付けの角度 [deg]（左回りが正、overhead_cam marker-yaw で求める）。layout の robot_yaw_offset_deg より優先")
    s.add_argument("--dev", default="/dev/video0")
    s.add_argument("--fps", type=int, default=30)
    s.add_argument("--out", default=None, help="既定 experiments/real/<日付>_auto")
    s.add_argument("--exp", default="khr-quadruped31-s2")
    s.add_argument("--ckpt", type=int, default=3999)
    s.add_argument("--rounds", type=int, default=5)
    s.add_argument("--flip-rounds", type=int, nargs="*", default=[2, 4], help="180° 逆の向きから始める巡（既定は 2 と 4。付けて何も書かなければ無し）")
    s.add_argument("--robot", default="B", help="機体の名前（記録に残すだけ）")
    s.add_argument("--esp-ip", default=None, help="機体の ESP32 のアドレス（既定は board_ip.txt。記録には残さない）")
    s.add_argument("--dirs", nargs="+", default=ORDER, choices=ORDER)
    s.add_argument("--rest-s", type=float, default=60.0, help="1 巡ごとの休み（初期姿勢で保持）")
    s.add_argument("--rest-limp", action="store_true",
                   help="休みのあいだ脱力する（serve を終えて立ち上げ直す。今の角度から初期姿勢へ 3 秒）。12/21: 実機で試すまで使わない")
    s.add_argument("--min-valid", type=int, default=3)
    s.add_argument("--max-attempts", type=int, default=8)
    s.add_argument("--final-tol-mm", type=float, default=50.0)
    s.add_argument("--final-tol-deg", type=float, default=5.0)
    s.add_argument("--reposition-rounds", type=int, default=3)
    s.add_argument("--return-timeout-s", type=float, default=40.0)
    s.add_argument("--area-margin-m", type=float, default=0.15, help="始めの位置と見込みの道を、画面の端からこれだけ内側に")
    s.add_argument("--edge-margin-m", type=float, default=0.10, help="測る回の途中で、マーカーが画面の端にこれより近づくか、床のマーカーの中心で囲んだ範囲から出たら中止")
    s.add_argument("--max-minutes", type=float, default=120.0)
    s.add_argument("--quiet", action="store_true", help="声を出さない")
    s = sp.add_parser("report")
    s.add_argument("session")
    s.add_argument("--raw-walk", default=str(ws.RUN_DIR.parent), help="walk_session の生の記録（walk_*.npz）のフォルダ")
    s = sp.add_parser("selftest")
    s.add_argument("--out", default=None, help="記録と図を残すフォルダ（既定は一時フォルダ）")
    a = p.parse_args(argv)
    return {"run": cmd_run, "report": cmd_report, "selftest": cmd_selftest}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
