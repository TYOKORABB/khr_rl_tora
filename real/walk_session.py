"""四脚歩行の方策（既定 v31-s2）を実機で動かす、画面なしの実行ツール。コンソール（Meridian_consoleS_quad*.py）の代わり。

  python -m real.walk_session serve &                 # 1) 今の関節角から 3 秒かけて四脚の初期姿勢へ動かし、保持する（裏で動かし続ける）
  python -m real.walk_session go --schedule 0:2,0.1:5,0.2:5,0.3:5,0:2   # 2) 方策を動かす（前進速度 m/s : 秒 の列）
  python -m real.walk_session status                  #    状態
  python -m real.walk_session stop                    # 3) 全サーボ脱力して終える
  python -m real.walk_session abort                   #    歩いている途中なら止めて初期姿勢へ戻す（脱力しない。12/9）
  python -m real.walk_session replay-check            #    実機なし: Genesis の学習環境と観測を突き合わせる

指令の列は「vx:秒」か「vx/vy/wz:秒」（例 0.1/0/0.3:4）。学習時の範囲（vx ±0.3, vy ±0.15, wz ±0.5）を超えると受け付けない。

観測は学習時（khr_quad_env21.py の step）と同じ順・同じ作り方にする:
  角速度（base 座標, rad/s）×0.25、重力（base 座標の単位ベクトル）、指令×(2,2,0.25)、関節角−初期姿勢、関節速度×0.05、
  今の行動、cos/sin(歩容の位相)、1 つ前の行動、1 つ前の関節速度×0.05、累積ヘディング誤差×5（v25 以降）。
  - 関節速度は方策の周期（20 ms）の差分。行動は「今」と「1 つ前」を正しく分ける（コンソールの版は 10 ms ごとに上書きしていた）。
  - 重力と角速度は、改造ファームの重力ベクトル [8..10] とジャイロを、IMU の取り付け回転（real/calib/imu_mount.json）で
    base 座標に直して使う（Euler 角は四脚姿勢で特異点に近い）。
  - 累積ヘディング誤差: heading ← heading·(1−0.002) + (loco_wz − 指令wz)·0.02、loco_wz = −(base の x 軸まわりの角速度)。
  - 行動はそのまま当てる（学習時は 1 ステップ遅らせていた。実機は通信と処理の遅れが約 20 ms ある）。

安全:
  - 四脚の向きから 45° 以上傾いた状態が 0.3 s 続いたら（転倒）、すぐ全サーボ脱力して終える。
  - どれかの関節の指令と実測の差が 30° を 0.5 s 超えたら（引っかかり・負け）、全サーボ脱力して終える。
  - 12/21: 直近 2 秒で目標が 4° 以上動いたのに実測が 1.5° 未満（腰と首のヨーは 1.0° 未満）の関節があるか、直近 2 秒の平均の
    ずれが 10° を超えたら、全サーボ脱力して終える（real/track_watch.py。12/17 の左肘のように、ずれが小さいまま動かない関節）。
  - ESP32 からの受信が 0.3 s 途絶えたら脱力して終える。指令の列は合計 40 秒まで（go --long のときだけ 120 秒まで。2026-10-28、
    60 秒以上の連続歩行の試験のため）。--max-minutes で必ず終える。
  - 指令の列が終わったら 1 秒かけて初期姿勢に戻して保持する（stop で脱力）。
  - このプロセスが落ちても、改造ファームは 0.2 s で保持・1.2 s で全サーボ脱力に入る。
外から渡す指令（12/9、測定の自動化。real/auto_measure.py が使う）:
  request.json に {"live": true} を書くと、指令の列の代わりに live_cmd.json（{"id", "t": time.monotonic(), "cmd": [vx, vy, wz], "end"}）を
  毎周期読んで歩く。指令は学習時の範囲に切り詰める。0.3 s より古ければ指令 0、1.0 s より古いか end なら終えて初期姿勢へ戻す。
  abort ファイルがあれば、指令の列でも外からの指令でも、その場で終えて初期姿勢へ戻す（脱力しない）。
  done_<id>.json に go の始まりと終わりの時刻（time.monotonic、カメラの時刻と同じ時計）と終わった理由を書く。
記録: real/data/raw/walk_<時刻>.npz（方策の周期ごとの関節角・目標・IMU・指令・行動）、要約 experiments/real/<日付>_walk/walk_<時刻>.json。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import torch

from khr_common import gravity as gv
from khr_common.paths import REPO_ROOT
from real.fw_check import RECV_PORT, SEND_PORT, Link, esp_ip_from_board_txt
from real.pose_session import SLOTS as HOLD_SLOTS
from real.pose_session import echo_rtt_ms, hold_packet, write_json
from real.track_watch import TelWatch, TrackWatch

RUN_DIR = REPO_ROOT / "real" / "data" / "raw" / "walk_session"
LOG_ROOT = REPO_ROOT / "logs"
SUMMARY_ROOT = REPO_ROOT / "experiments" / "real"   # 要約の置き場（selftest は一時フォルダに差し替える）
POLICY_ROOT = REPO_ROOT / "real" / "policies"   # 実機に載せた方策の凍結コピー（logs/ が無い PC でも動かせるように）


def policy_files(exp: str, ckpt: int):
    """方策の (cfgs.pkl, model.pt)。logs/<exp>/ にあればそれを、無ければ real/policies/<exp>_ckpt<ckpt>/ の凍結コピーを使う。"""
    log = LOG_ROOT / exp
    if (log / f"model_{ckpt}.pt").exists():
        return log / "cfgs.pkl", log / f"model_{ckpt}.pt"
    frozen = POLICY_ROOT / f"{exp}_ckpt{ckpt}"
    if (frozen / f"model_{ckpt}.pt").exists():
        return frozen / "cfgs.pkl", frozen / f"model_{ckpt}.pt"
    raise FileNotFoundError(f"方策が見つかりません: {log}/model_{ckpt}.pt も {frozen}/ も無い")
# 学習時の関節名 → Meridim の電源フラグの位置（角度はその次）。コンソールの JOINT2MERIDIM（角度の位置）−1
JOINT2SLOT = {
    "c_head_yaw": 20, "l_shoulder_pitch": 22, "l_shoulder_roll": 24, "l_elbow_yaw": 26, "l_elbow_pitch": 28,
    "l_hip_yaw": 30, "l_hip_roll": 32, "l_hip_pitch": 34, "l_knee_pitch": 36, "l_ankle_pitch": 38, "l_ankle_roll": 40,
    "c_chest_yaw": 50, "r_shoulder_pitch": 52, "r_shoulder_roll": 54, "r_elbow_yaw": 56, "r_elbow_pitch": 58,
    "r_hip_yaw": 60, "r_hip_roll": 62, "r_hip_pitch": 64, "r_knee_pitch": 66, "r_ankle_pitch": 68, "r_ankle_roll": 70,
}
CMD_LIMITS = (0.3, 0.15, 0.5)
# 行動の制限は学習時と同じ（clip_actions = 100、実質なし）。コンソールの ±2 は v31 では 98% の方策ステップで効いてしまう
# （膝の行動は最大 8 ＝ 初期姿勢から 69°）。代わりに目標角を URDF の可動域の内側 LIMIT_MARGIN までに収める
# （学習時は物理の関節制限で止まっていた。実機のサーボは機構の端を押し続けないようにする）。
URDF = REPO_ROOT.parent / "assets" / "khr3hv" / "urdf" / "khr3hv_symhip.urdf"
LIMIT_MARGIN = 0.03        # rad（計画書の可動域の余裕と同じ）
FALL_DEG, FALL_HOLD_S = 45.0, 0.3
ERR_DEG, ERR_HOLD_S = 30.0, 0.5
# 初期姿勢へ動かす途中と保持中のずれ（12/17: 左股ピッチが動かないのに気づかず 2 分半通電し続けたので足した）。
# 正常な回は最大 1〜4°。15° が 0.5 秒続いたら脱力し、5° を超えていたら go を受けない
STANCE_ERR_DEG, STANCE_ERR_HOLD_S, GO_MAX_ERR_DEG = 15.0, 0.5, 5.0
MAX_SCHEDULE_S = 40.0
LIVE_STALE_S, LIVE_END_S = 0.3, 1.0   # 外からの指令: これより古ければ 0、さらに古ければ終える（12/9）
LONG_SCHEDULE_S = 120.0    # go --long のときの上限（連続歩行の試験、2026-10-28）
NOMINAL_DOWN = np.array([1.0, 0.0, 0.0])   # 四脚の公称姿勢で base 座標に見える重力


# ---- 方策 ---------------------------------------------------------------------------------------
class _PolicyStub:
    """OnPolicyRunner が方策を組み立てるのに使う最小の環境（観測の次元と行動の数だけ）。"""

    def __init__(self, num_obs: int, num_priv: int, num_actions: int, env_cfg: dict):
        from tensordict import TensorDict
        self._td = TensorDict({"policy": torch.zeros(1, num_obs), "privileged": torch.zeros(1, num_priv)}, batch_size=[1])
        self.num_envs, self.num_actions, self.cfg, self.device = 1, num_actions, env_cfg, "cpu"

    def get_observations(self):
        return self._td


def load_policy(exp: str, ckpt: int):
    from rsl_rl.runners import OnPolicyRunner
    cfgs_path, model_path = policy_files(exp, ckpt)
    env_cfg, obs_cfg, reward_cfg, command_cfg, train_cfg = pickle.load(open(cfgs_path, "rb"))
    num_obs = obs_cfg["num_obs"]
    num_priv = 80 + (1 if num_obs >= 122 else 0)   # v25 以降は critic に heading_err が 1 つ増える
    runner = OnPolicyRunner(_PolicyStub(num_obs, num_priv, env_cfg["num_actions"], env_cfg), train_cfg, None, device="cpu")
    runner.load(str(model_path), map_location="cpu")
    return runner.get_inference_policy(device="cpu"), env_cfg, obs_cfg, reward_cfg


class ObsBuilder:
    """学習時（khr_quad_env21.step）と同じ観測を、実機の値から作る。"""

    def __init__(self, env_cfg: dict, obs_cfg: dict, reward_cfg: dict):
        self.names = list(env_cfg["joint_names"])
        self.default = np.array([env_cfg["default_joint_angles"][n] for n in self.names])
        self.sc = obs_cfg["obs_scales"]
        self.num_obs = obs_cfg["num_obs"]
        self.cmd_scale = np.array([self.sc["lin_vel"], self.sc["lin_vel"], self.sc["ang_vel"]])
        self.period = env_cfg.get("gait_period", 0.5)
        self.decay = reward_cfg.get("heading_err_decay", 0.002)
        self.dt = 0.02
        self.reset(self.default)

    def reset(self, q_now: np.ndarray):
        n = len(self.names)
        self.q_prev = q_now.copy()
        self.dof_vel = np.zeros(n)
        self.last_dof_vel = np.zeros(n)
        self.act = np.zeros(n)        # 今の行動（直前に方策が出した）
        self.last_act = np.zeros(n)   # 1 つ前の行動
        self.heading = 0.0
        self.ep = 0

    def build(self, q: np.ndarray, ang_vel_base: np.ndarray, down_base: np.ndarray, cmd: np.ndarray) -> np.ndarray:
        """方策の周期ごとに 1 回呼ぶ。q [rad]（学習時の関節順）、ang_vel_base [rad/s]、down_base（単位ベクトル）、cmd (vx,vy,wz)。"""
        self.last_dof_vel = self.dof_vel
        self.dof_vel = (q - self.q_prev) / self.dt
        self.q_prev = q.copy()
        self.ep += 1
        phase = (self.ep * self.dt) % self.period / self.period
        loco_wz = -float(ang_vel_base[0])   # loco = R(base_init_quat: y 軸まわり +90°)·base → z 成分 = −base の x
        self.heading = self.heading * (1.0 - self.decay) + (loco_wz - float(cmd[2])) * self.dt
        parts = [ang_vel_base * self.sc["ang_vel"], down_base, cmd * self.cmd_scale, (q - self.default) * self.sc["dof_pos"],
                 self.dof_vel * self.sc["dof_vel"], self.act, [math.cos(2 * math.pi * phase)], [math.sin(2 * math.pi * phase)],
                 self.last_act, self.last_dof_vel * self.sc["dof_vel"]]
        if self.num_obs >= 122:
            parts.append([self.heading * self.sc.get("heading_err", 5.0)])
        obs = np.concatenate([np.asarray(p, dtype=np.float64).ravel() for p in parts])
        assert obs.shape == (self.num_obs,), obs.shape
        return obs

    def push_action(self, a: np.ndarray):
        self.last_act = self.act
        self.act = a.copy()


def joint_limits(names: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """学習に使った URDF の可動域 [rad] を、内側に LIMIT_MARGIN 寄せて返す。"""
    import xml.etree.ElementTree as ET
    lim = {}
    for j in ET.parse(URDF).getroot().findall("joint"):
        l = j.find("limit")
        if l is not None:
            lim[j.get("name")] = (float(l.get("lower")), float(l.get("upper")))
    lo = np.array([lim[n][0] + LIMIT_MARGIN for n in names])
    hi = np.array([lim[n][1] - LIMIT_MARGIN for n in names])
    return lo, hi


def read_meridim(m, slots: list[int], R: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """受信した Meridim（int16 の 90 要素）→ 関節角 [rad]（学習時の関節順）、base 座標の角速度 [rad/s]、base 座標の重力（下向き単位ベクトル）。
    real/obs_check.py（P0-3 の単体テスト）も同じ関数を通す。"""
    q = np.radians(np.array([m[s + 1] for s in slots], dtype=np.float64) / 100.0)
    gyro = np.radians(np.asarray(m[5:8], dtype=np.float64) / 100.0)
    down = gv.gravity_base(gv.gravity_sensor(m), R)
    return q, R @ gyro, down


def run_policy(policy, obs: np.ndarray) -> np.ndarray:
    """rsl-rl 5 の方策は TensorDict（観測の組の名前 → テンソル）を受け取る。actor が使うのは "policy" の組だけ。"""
    from tensordict import TensorDict
    td = TensorDict({"policy": torch.as_tensor(obs, dtype=torch.float32).unsqueeze(0)}, batch_size=[1])
    with torch.no_grad():
        return policy(td).numpy()[0].astype(np.float64)


def parse_schedule(text: str, max_s: float = MAX_SCHEDULE_S) -> list[tuple[np.ndarray, float]]:
    out = []
    for item in text.split(","):
        cmd, sec = item.split(":")
        v = [float(x) for x in cmd.split("/")] + [0.0, 0.0]
        v = np.array(v[:3])
        if any(abs(v[i]) > CMD_LIMITS[i] + 1e-9 for i in range(3)):
            raise SystemExit(f"[error] 指令 {v.tolist()} が学習時の範囲 ±{CMD_LIMITS} を超えています")
        out.append((v, float(sec)))
    if sum(s for _, s in out) > min(max_s, LONG_SCHEDULE_S):
        raise SystemExit(f"[error] 指令の列は合計 {min(max_s, LONG_SCHEDULE_S)} 秒まで（40 秒を超えるときは go --long）")
    return out


# ---- serve ---------------------------------------------------------------------------------------
def go_summary(watch, tel, extra: dict) -> dict:
    """go ごとの機体の点検の要約（12/21）: 初期姿勢のずれ、関節の追従（track）、肩と肘の電流・温度（tel）。"""
    return {"go_check": {**extra, "track": None if watch is None else watch.summary(), "tel": tel.summary()}}


def cmd_serve(a) -> int:
    esp_ip = a.esp_ip or esp_ip_from_board_txt()
    if not esp_ip:
        sys.exit("[error] ESP32 の IP が分かりません（--esp-ip）")
    mount_p = REPO_ROOT / "real" / "calib" / "imu_mount.json"
    mount = json.loads(mount_p.read_text())
    if not mount.get("pass"):
        sys.exit("[error] IMU の取り付け回転が未校正です（real/calib/imu_mount.json が合格でない）")
    R = np.array(mount["r_mount"])
    policy, env_cfg, obs_cfg, reward_cfg = load_policy(a.exp, a.ckpt)
    ob = ObsBuilder(env_cfg, obs_cfg, reward_cfg)
    names = ob.names
    slots = [JOINT2SLOT[n] for n in names]
    scale = env_cfg["action_scale"]
    clip_a = float(env_cfg.get("clip_actions", 100.0))
    lim_lo, lim_hi = joint_limits(names)
    print(f"[info] 方策 {a.exp} model_{a.ckpt}（観測 {obs_cfg['num_obs']}、関節 {len(names)}）", flush=True)

    RUN_DIR.mkdir(parents=True, exist_ok=True)
    for f in RUN_DIR.glob("*.json"):
        f.unlink()
    (RUN_DIR / "stop").unlink(missing_ok=True)
    auto_go = getattr(a, "auto_go", None)
    if auto_go:
        parse_schedule(auto_go)                                       # 指令の列の誤りは待つ前に知らせる
    wait_file = Path(a.wait_file) if getattr(a, "wait_file", None) else None
    if wait_file is not None:
        # 11/10: 起き上がりのあとすぐ引き継ぐため、方策の読み込みまで済ませてから合図のファイルを待つ。
        # 待っている間は受信のポートを開かず、何も送らない（起き上がりの道具と同時に動かせる）。
        write_json(RUN_DIR / "server.json", {"phase": "waiting", "pid": os.getpid(), "exp": a.exp})
        print(f"[info] 合図 {wait_file} を待つ（受信のポートはまだ開かない）", flush=True)
        t_w = time.monotonic()
        while not wait_file.exists():
            if (RUN_DIR / "stop").exists() or time.monotonic() - t_w > a.max_minutes * 60:
                write_json(RUN_DIR / "server.json", {"phase": "stopped", "pid": os.getpid(), "exp": a.exp, "reason": "合図の前に止めた"})
                print("[ok  ] 合図の前に止めた（何も送っていない）", flush=True)
                return 0
            time.sleep(0.005)
    link = Link(a.recv_port, esp_ip=esp_ip, send_port=a.send_port)
    tx, log = [], []
    log_t, go_marks = [], []        # 12/9: 方策の周期ごとの time.monotonic（カメラと同じ時計）と、go ごとの始まりと終わり
    seq = echo = 0
    t_start = time.monotonic()
    reason = "?"
    target = None
    state = {"phase": "starting"}
    stats = {"limit_clamp_steps": 0, "max_err_deg": 0.0, "max_tilt_deg": 0.0, "policy_steps": 0}
    watch = TrackWatch(names) if not getattr(a, "no_track_watch", False) else None   # 12/21: 追従しない関節の見張り
    tel = TelWatch()                                                  # 12/21: 肩と肘のピッチの電流・温度（khr-getup.5）
    go_extra = {}                                                     # go ごとの見張りの要約（done と止まったときの状態に書く）

    def send(tgt_rad):
        nonlocal seq, echo
        echo += 1
        # hold_packet は SLOTS（L0..L10, R0..R10 の順）を使うので、学習時の関節順から並べ替えて渡す
        if tgt_rad is None:
            pk = hold_packet(seq, echo, None)
        else:
            deg = np.zeros(22)
            for s_, v in zip(slots, np.degrees(tgt_rad)):
                deg[HOLD_SLOTS.index(s_)] = v
            pk = hold_packet(seq, echo, deg)
        link.sock.sendto(pk, link.esp)
        tx.append((time.monotonic(), echo % 30000, tgt_rad is not None))
        seq += 1

    def read_state(m):
        return read_meridim(m, slots, R)

    def status(**kw):
        write_json(RUN_DIR / "server.json", {**state, "pid": os.getpid(), "exp": a.exp, "elapsed_s": round(time.monotonic() - t_start, 1),
                                             **stats, **kw})

    def tick(nxt):
        nxt += 0.01
        time.sleep(max(0.0, nxt - time.monotonic()))
        return nxt

    try:
        status()
        # 1) 脱力パケット（既定 1 s）: DISARMED/LIMP を解き、今の関節角を読む
        t0 = time.monotonic()
        nxt = t0
        limp_s = min(1.0, max(0.5, float(getattr(a, "limp_s", 1.0))))   # 受信の確認に 0.4 s 分のパケットが要る
        while time.monotonic() - t0 < limp_s:
            send(None)
            nxt = tick(nxt)
        rx = link.since(t0 + limp_s - 0.4)
        if len(rx) < 20:
            raise RuntimeError(f"ESP32 から受信できません（0.4 s で {len(rx)} パケット）")
        st = gv.decode_status(int(rx[-1][1][gv.MRD_STATUS]))
        if not st.patched or st.wdg_state != "OK":
            raise RuntimeError(f"改造ファームの通信監視が OK になりません（{st}）")
        q0 = np.median([read_state(m)[0] for _, m in rx], axis=0)

        # 2) 今の角度から a.ramp_s 秒かけて四脚の初期姿勢へ → 保持（go を待つ）
        state["phase"] = "to_stance"
        t1 = time.monotonic()
        nxt = t1
        last_status = 0.0
        err_since = None
        sched = None
        cmd = np.zeros(3)      # 歩き出したのと同じ周期に状態を書くと、まだ指令が無い（11/10 に --auto-go で表に出た）
        while True:
            now = time.monotonic()
            if (RUN_DIR / "stop").exists():
                reason = "stop が指示された"
                break
            if now - t_start > a.max_minutes * 60:
                reason = f"{a.max_minutes} 分たった"
                break
            last = link.latest()
            if last is None or now - last[0] > 0.3:
                reason = "ESP32 からの受信が 0.3 s 途絶えた"
                break
            m = last[1].astype(np.int64)
            q, w, down = read_state(m)
            tilt = math.degrees(math.acos(max(-1.0, min(1.0, float(down @ NOMINAL_DOWN)))))

            if state["phase"] in ("to_stance", "stance", "to_stance_after"):
                if state["phase"] == "to_stance":
                    frac = min(1.0, (now - t1) / a.ramp_s)
                    target = q0 + (ob.default - q0) * (0.5 - 0.5 * math.cos(math.pi * frac))
                    if frac >= 1.0:
                        state["phase"] = "stance"
                elif state["phase"] == "to_stance_after":
                    frac = min(1.0, (now - t_back) / 1.0)
                    target = back_from + (ob.default - back_from) * (0.5 - 0.5 * math.cos(math.pi * frac))
                    if frac >= 1.0:
                        state["phase"] = "stance"
                else:
                    target = ob.default
                rq = RUN_DIR / "request.json"
                if state["phase"] == "stance" and (rq.exists() or auto_go):
                    if rq.exists():
                        req = json.loads(rq.read_text())
                        rq.unlink()
                    else:                                             # 初めて初期姿勢に着いたら、指定の列をすぐ始める（1 回だけ）
                        req, auto_go = {"id": "auto", "schedule": auto_go}, None
                    (RUN_DIR / "abort").unlink(missing_ok=True)       # 前の回の中止の合図が残っていても今の回は止めない
                    live = bool(req.get("live"))
                    max_go_s = min(float(req.get("max_s", MAX_SCHEDULE_S)), LONG_SCHEDULE_S)
                    sched = None if live else parse_schedule(req["schedule"], max_go_s)
                    ob.reset(q)
                    t_go = now
                    if watch is not None:
                        watch.reset(now)
                    tel.reset()
                    go_extra = {"stance_err_deg": stats.get("stance_err_deg"), "stance_err_joint": stats.get("stance_err_joint"),
                                "stance_err_top": stats.get("stance_err_top")}
                    last_k = None
                    state.update(phase="walking", schedule="live" if live else req["schedule"], go_id=req["id"])
                    print(f"[info] 歩行開始: {'外からの指令' if live else req['schedule']}", flush=True)
                send(target)
                if state["phase"] != "walking":                        # 動かない関節があれば、通電し続けずに脱力する
                    e = np.degrees(np.abs(q - target))
                    k_e = int(e.argmax())
                    stats.update(stance_err_deg=round(float(e[k_e]), 1), stance_err_joint=names[k_e],
                                 stance_err_top=[[names[j], round(float(e[j]), 1)] for j in np.argsort(-e)[:3]])
                    err_since = (err_since or now) if e[k_e] > STANCE_ERR_DEG else None
                    if err_since and now - err_since > STANCE_ERR_HOLD_S:
                        reason = f"初期姿勢で {names[k_e]} が動かない（目標とのずれ {e[k_e]:.0f}° が {STANCE_ERR_HOLD_S} s 続いた）"
                        break
                else:
                    err_since = None
            elif state["phase"] == "walking":
                # 方策は 20 ms ごと（ループ 2 回に 1 回）
                k = int(round((now - t_go) / 0.01))
                elapsed = now - t_go
                acc, cmd = 0.0, np.zeros(3)
                end_reason = None
                if sched is not None:
                    for c, sec in sched:
                        if elapsed < acc + sec:
                            cmd = c
                            break
                        acc += sec
                    else:
                        end_reason = "指令の列が終わった"
                else:                                                 # 外からの指令（12/9）
                    lc = None
                    try:
                        lc = json.loads((RUN_DIR / "live_cmd.json").read_text())
                    except (FileNotFoundError, json.JSONDecodeError):
                        pass
                    if lc is not None and lc.get("id") != state["go_id"]:
                        lc = None                                     # 前の回の書き残し
                    age = math.inf if lc is None else now - float(lc["t"])
                    if lc is not None and lc.get("end"):
                        end_reason = "外からの指令が終わりを知らせた"
                    elif elapsed > max_go_s:
                        end_reason = f"外からの指令が {max_go_s:.0f} 秒を超えた"
                    elif age > LIVE_END_S and elapsed > LIVE_END_S:
                        end_reason = f"外からの指令が {LIVE_END_S} s 途絶えた"
                    elif age <= LIVE_STALE_S:
                        cmd = np.clip(np.asarray(lc["cmd"], dtype=np.float64)[:3], -np.array(CMD_LIMITS), np.array(CMD_LIMITS))
                if end_reason is None and (RUN_DIR / "abort").exists():
                    (RUN_DIR / "abort").unlink(missing_ok=True)
                    end_reason = "中止が指示された"
                if end_reason is not None:
                    cmd = None
                    state["phase"] = "to_stance_after"
                    back_from = target.copy()
                    t_back = now
                    print(f"[info] {end_reason}ので初期姿勢へ戻す", flush=True)
                    go_marks.append({"id": state["go_id"], "t_go_mono": t_go, "t_end_mono": now, "reason": end_reason})
                    write_json(RUN_DIR / f"done_{state['go_id']}.json", {"ok": True, "reason": end_reason, "t_go_mono": t_go,
                                                                         "t_end_mono": now, **stats, **go_summary(watch, tel, go_extra)})
                    send(target)
                    nxt = tick(nxt)
                    continue
                if last_k is None or k - last_k >= 2:
                    last_k = k
                    obs = ob.build(q, w, down, cmd)
                    act = np.clip(run_policy(policy, obs), -clip_a, clip_a)
                    ob.push_action(act)       # 観測に入れる行動は方策の出力そのもの（学習時と同じ）
                    raw_target = ob.default + act * scale
                    target = np.clip(raw_target, lim_lo, lim_hi)
                    if np.any(target != raw_target):
                        stats["limit_clamp_steps"] += 1
                    stats["policy_steps"] += 1
                    log.append(np.concatenate([[now - t_go], q, target, w, down, cmd, act, [ob.heading, tilt]]))
                    log_t.append(now)
                    why = None if watch is None else watch.push(now, q, target)
                    if why:
                        reason = why
                        break
                send(target)
                tel.push(m)
                # 安全: 転倒・関節の引っかかり
                err = np.degrees(np.abs(q - target))
                stats["max_err_deg"] = max(stats["max_err_deg"], float(err.max()))
                stats["max_tilt_deg"] = max(stats["max_tilt_deg"], tilt)
                state.setdefault("_fall_since", None)
                if tilt > FALL_DEG:
                    state["_fall_since"] = state["_fall_since"] or now
                    if now - state["_fall_since"] > FALL_HOLD_S:
                        reason = f"転倒（四脚の向きから {tilt:.0f}° 傾いた状態が {FALL_HOLD_S} s 続いた）"
                        break
                else:
                    state["_fall_since"] = None
                state.setdefault("_err_since", None)
                if err.max() > ERR_DEG:
                    state["_err_since"] = state["_err_since"] or now
                    if now - state["_err_since"] > ERR_HOLD_S:
                        reason = f"{names[int(err.argmax())]} の指令とのずれ {err.max():.0f}° が {ERR_HOLD_S} s 続いた"
                        break
                else:
                    state["_err_since"] = None
            if now - last_status > 0.5:
                # 傾きの向き（10/19 追加。四脚姿勢で胴体に当てた水準器と比べる）: 左が下 = 重力の base の y 成分、頭が下 = z 成分
                status(tilt_deg=round(tilt, 1), left_down_deg=round(math.degrees(math.asin(max(-1.0, min(1.0, float(down[1]))))), 2),
                       head_down_deg=round(math.degrees(math.asin(max(-1.0, min(1.0, float(down[2]))))), 2),
                       cmd=None if state["phase"] != "walking" else cmd.tolist(),
                       heading=round(ob.heading, 3), wdg=gv.decode_status(int(m[gv.MRD_STATUS])).wdg_state)
                last_status = now
            nxt = tick(nxt)
    except (Exception, KeyboardInterrupt) as e:   # 想定外の例外でも必ず下の脱力に進む
        reason = f"{type(e).__name__}: {e}"
    finally:
        t2 = time.monotonic()
        nxt = t2
        while time.monotonic() - t2 < 1.0:
            try:
                send(None)
            except Exception as e:
                print(f"[error] 脱力パケットを送れません: {e}", flush=True)
                break
            nxt = tick(nxt)
        time.sleep(0.2)
        rx_all = link.since(t_start)
        link.close()
        print(f"[stop] {reason} → 全サーボ脱力", flush=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        raw = RUN_DIR.parent / f"walk_{stamp}.npz"
        np.savez_compressed(raw, policy_log=np.array(log), joint_names=np.array(names),
                            t_rx=np.array([t for t, _ in rx_all]) - t_start, meridim=np.array([m for _, m in rx_all]),
                            tx=np.array(tx, dtype=np.float64) - [t_start, 0, 0] if tx else np.zeros((0, 3)),
                            policy_t_mono=np.array(log_t), t_start_mono=t_start,
                            go_marks=json.dumps(go_marks + ([{"id": state.get("go_id"), "t_go_mono": t_go, "t_end_mono": time.monotonic(),
                                                              "reason": reason}] if state.get("phase") == "walking" else []), ensure_ascii=False))
        rtt = echo_rtt_ms(tx, rx_all)
        summary = {"exp": a.exp, "ckpt": a.ckpt, "reason": reason, "schedule": state.get("schedule"), "n_go": len(go_marks), **stats,
                   "echo_rtt_ms": None if not len(rtt) else {"p50": round(float(np.median(rtt)), 1), "p99": round(float(np.percentile(rtt, 99)), 1)},
                   "raw": str(raw.relative_to(REPO_ROOT)) if raw.is_relative_to(REPO_ROOT) else str(raw), "time": dt.datetime.now().isoformat(timespec="seconds")}
        if log:
            L = np.array(log)
            n = len(names)
            summary["walk_seconds"] = round(float(L[-1, 0]), 2)
            summary["mean_abs_action"] = round(float(np.abs(L[:, 1 + 2 * n + 9:1 + 3 * n + 9]).mean()), 3)
            summary["mean_tilt_deg"] = round(float(L[:, -1].mean()), 1)
        out = SUMMARY_ROOT / f"{dt.date.today():%Y%m%d}_walk" / f"walk_{stamp}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
        was_walking = state.get("phase") == "walking"
        state["phase"] = "stopped"
        if was_walking:
            state.update(go_summary(watch, tel, go_extra))
        status(reason=reason, summary=str(out.relative_to(REPO_ROOT)) if out.is_relative_to(REPO_ROOT) else str(out))
    return 0


# ---- 実機なしの確認: 学習環境と観測を突き合わせる ------------------------------------------------------
def cmd_replay_check(a) -> int:
    """Genesis の学習環境（CPU・1 体・ノイズと個体差なし）で方策を歩かせ、その生の状態（関節角・角速度・重力・指令）から
    ObsBuilder で作った観測が、学習環境自身の観測と一致するかを確かめる。関節速度は差分なので近似（別に表示）。"""
    import copy
    import importlib
    import genesis as gs
    gs.init(backend=gs.cpu, seed=0, logging_level="warning")
    from rsl_rl.runners import OnPolicyRunner
    cfgs_path, model_path = policy_files(a.exp, a.ckpt)
    env_cfg, obs_cfg, reward_cfg, command_cfg, train_cfg = pickle.load(open(cfgs_path, "rb"))
    reward_cfg["reward_scales"] = {}
    obs_cfg["add_noise"] = False
    for k in ("randomize_friction", "randomize_base_mass", "randomize_com", "randomize_kp", "randomize_joint_offset", "Mode_push_vel"):
        env_cfg[k] = False
    env_mod = a.env_module
    env = getattr(importlib.import_module(env_mod), "KHRQuadEnv")(1, env_cfg, obs_cfg, reward_cfg, command_cfg, show_viewer=False)
    zero = torch.zeros(3, dtype=gs.tc_float, device=gs.device)
    env.commands_limits = (zero, zero)
    runner = OnPolicyRunner(env, copy.deepcopy(train_cfg), None, device=gs.device)
    runner.load(str(model_path))
    pol_env = runner.get_inference_policy(device=gs.device)
    pol_me, _, _, _ = load_policy(a.exp, a.ckpt)
    ob = ObsBuilder(env_cfg, obs_cfg, reward_cfg)
    cmd = np.array([float(x) for x in a.command.split(",")])
    cmd_t = torch.tensor([cmd.tolist()], dtype=gs.tc_float, device=gs.device)
    obs = env.reset()
    env.commands[:] = cmd_t
    ob.reset(env.dof_pos[0].cpu().numpy().astype(np.float64))
    n = len(ob.names)
    # 観測の並び: 角速度3 重力3 指令3 | 関節角 n | 関節速度 n | 今の行動 n | cos sin | 1 つ前の行動 n | 1 つ前の関節速度 n | heading 1
    groups = {"角速度・重力・指令": slice(0, 9), "関節角": slice(9, 9 + n), "今の行動": slice(9 + 2 * n, 9 + 3 * n),
              "位相": slice(9 + 3 * n, 11 + 3 * n), "1 つ前の行動": slice(11 + 3 * n, 11 + 4 * n)}
    if ob.num_obs >= 122:
        groups["累積ヘディング誤差"] = slice(11 + 5 * n, 12 + 5 * n)
    vel = {"関節速度（差分で近似）": slice(9 + n, 9 + 2 * n), "1 つ前の関節速度": slice(11 + 4 * n, 11 + 5 * n)}
    worst = {k: 0.0 for k in list(groups) + list(vel)}
    act_diff = 0.0
    x0 = env.base_pos[0].cpu().numpy().copy()
    mine = None
    acts = []
    clamped_steps = 0
    scale = env_cfg["action_scale"]
    lim_lo, lim_hi = joint_limits(ob.names)
    with torch.no_grad():
        for i in range(a.steps):
            # --closed-loop: 2 歩目からは「こちらで作った観測」で方策を動かす（実機と同じく関節速度は差分）
            if a.closed_loop and mine is not None:
                act = run_policy(pol_me, mine)
                # 実機と同じく、目標角を可動域の内側に収めた行動を当てる（観測に入れる行動は収める前のもの）
                applied = (np.clip(ob.default + act * scale, lim_lo, lim_hi) - ob.default) / scale
                clamped_steps += int(np.any(np.abs(applied - act) > 1e-9))
            else:
                act = pol_env(obs).cpu().numpy()[0].astype(np.float64)
            acts.append(act)
            env.commands[:] = cmd_t
            to_env = applied if (a.closed_loop and mine is not None) else act
            obs, _, dones, _ = env.step(torch.as_tensor(to_env, dtype=gs.tc_float, device=gs.device).unsqueeze(0))
            env.commands[:] = cmd_t
            if bool(dones[0]):
                print(f"[warn] {i} ステップ目で学習環境がリセットした（転倒）")
                break
            ob.push_action(act)
            mine = ob.build(env.dof_pos[0].cpu().numpy().astype(np.float64), env.base_ang_vel[0].cpu().numpy().astype(np.float64),
                            env.projected_gravity[0].cpu().numpy().astype(np.float64), cmd)
            ref = obs["policy"][0].cpu().numpy().astype(np.float64)
            for k, sl in {**groups, **vel}.items():
                worst[k] = max(worst[k], float(np.abs(mine[sl] - ref[sl]).max()))
            a_me = run_policy(pol_me, mine)
            a_ref = pol_env(obs).cpu().numpy()[0]
            act_diff = max(act_diff, float(np.abs(a_me - a_ref).max()))
    dist = float(np.linalg.norm(env.base_pos[0].cpu().numpy()[:2] - x0[:2]))
    pos = env.base_pos[0].cpu().numpy()
    print(f"学習環境で {i + 1} ステップ（{(i + 1) * 0.02:.1f} 秒）、指令 {cmd.tolist()}、"
          f"{'こちらの観測で方策を動かした' if a.closed_loop else '学習環境の観測で方策を動かした'}: "
          f"移動 {dist:.2f} m（x {pos[0] - x0[0]:+.2f}, y {pos[1] - x0[1]:+.2f}）")
    ok = True
    for k, v in worst.items():
        exact = k in groups
        good = v < 1e-4 if exact else True
        ok &= good
        print(f"  {k:24s} 最大差 {v:.2e}  {'一致' if exact and good else ('ずれ' if exact else '（参考）')}")
    print(f"  行動（同じ方策に両方の観測を入れた差） 最大 {act_diff:.3f}")
    A = np.abs(np.array(acts))
    print(f"  行動の大きさ: 最大 {A.max():.2f}、99%点 {np.percentile(A, 99):.2f}、"
          f"目標角が可動域の内側 {LIMIT_MARGIN} rad を超えた方策ステップ "
          f"{np.mean(np.any((ob.default + np.array(acts) * scale < lim_lo) | (ob.default + np.array(acts) * scale > lim_hi), axis=1)) * 100:.1f}%"
          f"（関節ごとの最大: {dict(zip(ob.names, np.round(A.max(axis=0), 2)))}）")
    print(f"[{'OK' if ok else 'NG'}] 関節速度以外の観測が学習環境と一致{'した' if ok else 'しない'}")
    return 0 if ok else 1


# ---- クライアント ----------------------------------------------------------------------------------
def server_status() -> dict | None:
    p = RUN_DIR / "server.json"
    return json.loads(p.read_text()) if p.exists() else None


def cmd_go(a) -> int:
    max_s = LONG_SCHEDULE_S if a.long else MAX_SCHEDULE_S
    sched = parse_schedule(a.schedule, max_s)
    s = server_status()
    if not s or s["phase"] != "stance":
        sys.exit(f"[error] serve が初期姿勢で保持中ではありません（{None if not s else s['phase']}）")
    if s.get("stance_err_deg", 0.0) > GO_MAX_ERR_DEG:
        sys.exit(f"[error] {s['stance_err_joint']} が目標から {s['stance_err_deg']}° ずれています（上限 {GO_MAX_ERR_DEG}°）。歩行は始めません")
    rid = dt.datetime.now().strftime("%H%M%S%f")
    write_json(RUN_DIR / "request.json", {"id": rid, "schedule": a.schedule, "max_s": max_s})
    total = sum(sec for _, sec in sched)
    t_end = time.monotonic() + total + 5
    while time.monotonic() < t_end:
        d = RUN_DIR / f"done_{rid}.json"
        if d.exists():
            print(f"[ok  ] 歩行終了: {json.loads(d.read_text())}")
            return 0
        s = server_status()
        if s and s["phase"] == "stopped":
            print(f"[stop] 歩行中に止まりました: {s.get('reason')}")
            return 1
        time.sleep(0.2)
    print("[warn] 終了の知らせが来ません")
    return 1


def cmd_status(a) -> int:
    s = server_status()
    print(json.dumps(s, ensure_ascii=False) if s else "serve は動いていません")
    return 0 if s else 1


def cmd_stop(a) -> int:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / "stop").touch()
    t_end = time.monotonic() + 5
    while time.monotonic() < t_end:
        s = server_status()
        if s and s["phase"] == "stopped":
            print(f"[ok  ] 脱力して終了: {s.get('reason')}  要約 {s.get('summary')}")
            return 0
        time.sleep(0.1)
    print("[warn] serve の終了を確認できません（改造ファームは 1.2 s で全サーボ脱力に入る）")
    return 1


def cmd_abort(a) -> int:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    (RUN_DIR / "abort").touch()
    print("[ok  ] 中止を指示した（歩いていれば初期姿勢へ戻す。脱力はしない）")
    return 0


# ---- 別のプロセスから serve を使うための部品（12/9、測定の自動化 real/auto_measure.py） ------------------------------
def request_go(schedule: str | None = None, live: bool = False, max_s: float = MAX_SCHEDULE_S) -> str:
    """初期姿勢で保持中の serve に 1 回の歩行を頼み、その番号を返す。live なら send_live で指令を渡す。"""
    s = server_status()
    if not s or s["phase"] != "stance":
        raise RuntimeError(f"serve が初期姿勢で保持中ではありません（{None if not s else s['phase']}）")
    req = {"id": dt.datetime.now().strftime("%H%M%S%f"), "max_s": float(max_s)}
    if live:
        req["live"] = True
    else:
        parse_schedule(schedule, max_s)
        req["schedule"] = schedule
    write_json(RUN_DIR / "request.json", req)
    return req["id"]


def send_live(rid: str, cmd, end: bool = False) -> None:
    write_json(RUN_DIR / "live_cmd.json", {"id": rid, "t": time.monotonic(), "cmd": [float(v) for v in cmd], "end": bool(end)})


def request_abort() -> None:
    (RUN_DIR / "abort").touch()


def wait_done(rid: str, timeout: float) -> dict:
    """go の終わりを待つ。{"ok": True, "reason", "t_go_mono", "t_end_mono", ...} か、serve が止まったら {"ok": False, "reason"}。"""
    t_end = time.monotonic() + timeout
    while time.monotonic() < t_end:
        d = RUN_DIR / f"done_{rid}.json"
        if d.exists():
            return json.loads(d.read_text())
        s = server_status()
        if s and s["phase"] == "stopped":
            return {"ok": False, "reason": s.get("reason"), "server_stopped": True}
        time.sleep(0.02)
    return {"ok": False, "reason": "終わりの知らせが来ない"}


def wait_phase(phase: str, timeout: float) -> bool:
    t_end = time.monotonic() + timeout
    while time.monotonic() < t_end:
        s = server_status()
        if s and s["phase"] == phase:
            return True
        if s and s["phase"] == "stopped":
            return False
        time.sleep(0.02)
    return False


# ---- 実機なしの確かめ: 偽の ESP32 で、指令の列・外からの指令・途絶え・中止を通す（12/9） ------------------------------
def cmd_selftest(a) -> int:
    import tempfile
    import threading

    import real.step_response as sr
    from khr_common.joint_map import JOINT2MERIDIM
    global RUN_DIR, SUMMARY_ROOT
    keep = RUN_DIR, SUMMARY_ROOT
    R = np.array(json.loads((REPO_ROOT / "real" / "calib" / "imu_mount.json").read_text())["r_mount"])
    ok_all = True

    def check(name, cond, info=""):
        nonlocal ok_all
        ok_all &= bool(cond)
        print(f"  {'OK' if cond else 'NG'} {name} {info}", flush=True)

    with tempfile.TemporaryDirectory() as tmp:
        RUN_DIR, SUMMARY_ROOT = Path(tmp) / "walk_session", Path(tmp) / "summary"
        pc_port, esp_port = 43262, 43264
        fake = sr.FakeServoEsp(pc_port, esp_port)
        fake.grav = tuple(int(v) for v in np.round(-R.T @ NOMINAL_DOWN * 981))   # 四脚の公称姿勢の重力（傾き 0）
        fake.start()
        ns = argparse.Namespace(esp_ip="127.0.0.1", exp=a.exp, ckpt=a.ckpt, ramp_s=1.0, max_minutes=3.0, wait_file=None, limp_s=1.0,
                                auto_go=None, recv_port=pc_port, send_port=esp_port)
        th = threading.Thread(target=cmd_serve, args=(ns,), daemon=True)
        th.start()
        try:
            check("初期姿勢で保持", wait_phase("stance", 30.0))
            # 1) 指令の列
            rid = request_go("0:0.5,0.2:0.5")
            d1 = wait_done(rid, 10.0)
            check("指令の列が終わる", d1.get("reason") == "指令の列が終わった", d1.get("reason"))
            check("1.0 s で終わる", abs(d1.get("t_end_mono", 0) - d1.get("t_go_mono", 0) - 1.0) < 0.05,
                  f"{d1.get('t_end_mono', 0) - d1.get('t_go_mono', 0):.3f} s")
            # 2) 外からの指令（範囲を超える指令は切り詰める）→ 終わりの知らせ
            wait_phase("stance", 5.0)
            rid = request_go(live=True, max_s=20.0)
            wait_phase("walking", 2.0)
            t0 = time.monotonic()
            while time.monotonic() - t0 < 1.0:
                send_live(rid, (0.1, 0.0, 0.2) if time.monotonic() - t0 < 0.5 else (0.5, -0.5, 0.9))
                time.sleep(0.05)
            send_live(rid, (0, 0, 0), end=True)
            d2 = wait_done(rid, 5.0)
            check("外からの指令が終わりの知らせで終わる", d2.get("reason") == "外からの指令が終わりを知らせた", d2.get("reason"))
            # 3) 外からの指令が途絶える
            wait_phase("stance", 5.0)
            rid = request_go(live=True, max_s=20.0)
            wait_phase("walking", 2.0)
            t0 = time.monotonic()
            while time.monotonic() - t0 < 0.5:
                send_live(rid, (0.0, 0.1, 0.0))
                time.sleep(0.05)
            t_last = time.monotonic()
            d3 = wait_done(rid, 5.0)
            check("途絶えたら終える", str(d3.get("reason", "")).endswith("途絶えた"), d3.get("reason"))
            check("途絶えて約 1.0 s で終える", 0.9 < d3.get("t_end_mono", 0) - t_last < 1.2, f"{d3.get('t_end_mono', 0) - t_last:.3f} s")
            # 4) 指令の列の途中で中止
            wait_phase("stance", 5.0)
            rid = request_go("0.2:10")
            wait_phase("walking", 2.0)
            time.sleep(1.0)
            request_abort()
            d4 = wait_done(rid, 5.0)
            check("中止で終わる", d4.get("reason") == "中止が指示された", d4.get("reason"))
            check("中止のあと初期姿勢で保持（脱力しない）", wait_phase("stance", 3.0))
            gc = d4.get("go_check") or {}
            check("go ごとの点検の要約を残す", "track" in gc and "stance_err_deg" in gc and gc["track"].get("n_checks", -1) >= 0,
                  str({k: gc.get(k) for k in ("stance_err_deg", "stance_err_joint")}))
            d1c = (d1.get("go_check") or {}).get("track") or {}
            check("正常な go では見張りが止めない", d1c.get("fired") is None)
        finally:
            (RUN_DIR / "stop").touch()
            th.join(10.0)
            fake.stop()
        st = json.loads((RUN_DIR / "server.json").read_text())
        check("stop で脱力して終える", st.get("phase") == "stopped" and st.get("reason") == "stop が指示された", st.get("reason"))
        raw = sorted(RUN_DIR.parent.glob("walk_*.npz"))
        z = np.load(raw[-1])
        L, tm = z["policy_log"], z["policy_t_mono"]
        marks = json.loads(str(z["go_marks"]))
        n = len(z["joint_names"])
        cmd = L[:, 1 + 2 * n + 6:1 + 2 * n + 9]
        check("go の記録が 4 回", len(marks) == 4, str([m["reason"] for m in marks]))
        check("方策の周期ごとの時刻がそろう", len(tm) == len(L))
        g2 = (tm >= marks[1]["t_go_mono"]) & (tm <= marks[1]["t_end_mono"])
        c2 = cmd[g2]
        check("外からの指令が観測に入る（0.1, 0, 0.2）", np.any(np.all(np.isclose(c2, [0.1, 0.0, 0.2]), axis=1)))
        check("範囲を超える指令は切り詰める（0.3, −0.15, 0.5）", np.any(np.all(np.isclose(c2, [0.3, -0.15, 0.5]), axis=1))
              and np.abs(c2).max(0).tolist() <= [0.3 + 1e-9, 0.15 + 1e-9, 0.5 + 1e-9])
        g3 = (tm >= marks[2]["t_go_mono"]) & (tm <= marks[2]["t_end_mono"])
        stale = tm[g3] > t_last + LIVE_STALE_S + 0.05
        check("途絶えて 0.3 s のあとは指令 0", stale.any() and np.allclose(cmd[g3][stale], 0.0))
        # 5) 動かない関節（12/17）: 左股ピッチだけ電源が入っても動かない機体では、四脚の形にする途中で脱力して終える
        (RUN_DIR / "stop").unlink(missing_ok=True)
        fake = sr.FakeServoEsp(pc_port, esp_port)
        fake.grav = tuple(int(v) for v in np.round(-R.T @ NOMINAL_DOWN * 981))
        fake.dead_slots = (JOINT2MERIDIM["l_hip_pitch"] - 1,)
        fake.start()
        t0 = time.monotonic()
        th = threading.Thread(target=cmd_serve, args=(ns,), daemon=True)
        th.start()
        th.join(40.0)
        fake.stop()
        st = json.loads((RUN_DIR / "server.json").read_text())
        check("動かない関節があれば脱力して終える", not th.is_alive() and "l_hip_pitch が動かない" in str(st.get("reason")), st.get("reason"))
        # 6) 歩行の途中で動かなくなる関節（12/17 の左肘のピッチ）: ずれは小さいままでも、見張りが数秒で止めて脱力する。
        #    偽の機体は床に触れないので肘の目標が 3° ほどしか動かない。よく動く左膝で確かめる（実機の肘は記録で確かめた）
        (RUN_DIR / "stop").unlink(missing_ok=True)
        (RUN_DIR / "server.json").unlink(missing_ok=True)                 # 前の回の「stopped」を読まないように
        fake = sr.FakeServoEsp(pc_port, esp_port)
        fake.grav = tuple(int(v) for v in np.round(-R.T @ NOMINAL_DOWN * 981))
        fake.start()
        th = threading.Thread(target=cmd_serve, args=(ns,), daemon=True)
        th.start()
        try:
            check("（6）初期姿勢で保持", wait_phase("stance", 30.0))
            fake.dead_slots = (JOINT2MERIDIM["l_knee_pitch"] - 1,)
            rid = request_go("0:8")
            t0 = time.monotonic()
            d6 = wait_done(rid, 12.0)
            t6 = time.monotonic() - t0
        finally:
            (RUN_DIR / "stop").touch()
            th.join(10.0)
            fake.stop()
        st = json.loads((RUN_DIR / "server.json").read_text())
        check("歩行中に動かなくなった関節で止まって脱力する", not th.is_alive() and "l_knee_pitch が目標に追従しない" in str(st.get("reason"))
              and t6 < 4.0, f"{t6:.1f} s: {st.get('reason')}")
        tr6 = ((st.get("go_check") or {}).get("track") or {})
        check("止まったときの状態に見張りの要約がある", tr6.get("fired") is not None and "l_knee_pitch" in (tr6.get("ratio_min") or {}),
              str((tr6.get("worst") or {})))
    RUN_DIR, SUMMARY_ROOT = keep
    print(f"walk_session selftest: {'OK' if ok_all else 'NG'}")
    return 0 if ok_all else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--exp", default="khr-quadruped31-s2")
    s.add_argument("--ckpt", type=int, default=3999)
    s.add_argument("--esp-ip", default=None)
    s.add_argument("--ramp-s", type=float, default=3.0, help="今の角度から四脚の初期姿勢へ動かす秒数")
    s.add_argument("--max-minutes", type=float, default=15.0)
    s.add_argument("--wait-file", default=None, help="方策を読み込んだあと、このファイルができるまで待ってから始める（受信のポートも開かない）")
    s.add_argument("--limp-s", type=float, default=1.0, help="始めの脱力パケットの秒数（0.5〜1.0）")
    s.add_argument("--auto-go", default=None, help="初期姿勢に着いたらすぐ始める指令の列（go と同じ書き方、1 回だけ）")
    s.add_argument("--no-track-watch", action="store_true", help="追従しない関節の見張り（12/21）を切る。原因を調べるときだけ")
    s.add_argument("--recv-port", type=int, default=RECV_PORT, help=argparse.SUPPRESS)
    s.add_argument("--send-port", type=int, default=SEND_PORT, help=argparse.SUPPRESS)
    s = sub.add_parser("go")
    s.add_argument("--schedule", required=True)
    s.add_argument("--long", action="store_true", help="指令の列を 120 秒まで許す（連続歩行の試験）")
    sub.add_parser("status")
    sub.add_parser("stop")
    sub.add_parser("abort")
    s = sub.add_parser("selftest", help="実機なし: 偽の ESP32 で指令の列・外からの指令・途絶え・中止を通す")
    s.add_argument("--exp", default="khr-quadruped31-s2")
    s.add_argument("--ckpt", type=int, default=3999)
    s = sub.add_parser("replay-check")
    s.add_argument("--exp", default="khr-quadruped31-s2")
    s.add_argument("--ckpt", type=int, default=3999)
    s.add_argument("--env-module", default="khr_quad_env21")
    s.add_argument("--command", default="0.3,0,0", help="vx,vy,wz")
    s.add_argument("--steps", type=int, default=150)
    s.add_argument("--closed-loop", action="store_true", help="こちらで作った観測（関節速度は差分）で方策を動かして歩けるか見る")
    a = p.parse_args(argv)
    return {"serve": cmd_serve, "go": cmd_go, "status": cmd_status, "stop": cmd_stop, "abort": cmd_abort, "selftest": cmd_selftest,
            "replay-check": cmd_replay_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
