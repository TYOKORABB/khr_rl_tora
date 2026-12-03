"""12/4 のゼミの「シミュ（左）と実機（右）」を横に並べた動画を作る（2026-12-03）。

本人の指示（12/3）:「右側に実機の映像、左側には実機の映像と同じような視点でのシミュ側の映像を置いてほしい。
これは４脚、起き上がり、一つの方策全てにおいて」。

シミュは、実機と同じ方策・同じ始めの姿勢（実機の記録の関節角と重力の向き）・同じ指令の列で動かし、
実機の動画と時刻をそろえて並べる。カメラは実機の動画の撮り方に合わせる。

  python docs/tools/make_seminar_20261204_simreal.py walk      # 四脚歩行: 10/13 の実機の歩行 2（v31 シード 2）。横・低い位置から
  python docs/tools/make_seminar_20261204_simreal.py getup     # 起き上がり: 11/10 の仰向け（getup12-real-s3、固定あり）。横・やや上から
  python docs/tools/make_seminar_20261204_simreal.py unified   # 1 つの方策: 11/25 の 6 回目（押されて仰向けに転び、起きて歩き直す）。斜め上から

- カメラの `set_pose` には必ず `up=(0, 0, 1)` を渡す（渡さないと前のカメラの傾きを引き継ぎ、床が斜めに写る）。
- 各場面は 2 回動かす。1 回目はカメラなしで胴体の軌跡を取り、2 回目にその軌跡から実機と同じ向きのカメラを決めて描く。
  個体差（ドメインランダム化）と観測のノイズは切ってあり（比例ゲインと、ずれの上限は実機に合わせた値）、2 回とも同じ動きになる。
- 時刻合わせ:
  - 歩行: 実機の動画（`media/videos/real_log_v31_1.mp4`）は 0.5〜6.5 秒に動きがなく、7.0 秒から 16.5 秒間動き、速さが段々上がる。
    長さと速さの変わり方が歩行 2（足踏み 2 s → 前進 0.1・0.2・0.3 m/s 各 4 s → 足踏み 2 s、計 16 s）と合うので、
    方策の開始を動画の 7.0 秒とした（`experiments/real/20261013_walk/README.md` では「歩行 3〜5 と考えられる」としていたが、これは歩行 2）。
  - 起き上がり: `experiments/real/20261110_getup_r2/video_align.json` のずれ 6.56 秒（動画の時刻 = 記録の時刻 + 6.56）。
  - 1 つの方策: 撮り始めは方策の開始の 6 秒前（`experiments/real/20261125_unified/README.md` §3b）。
- 1 つの方策の押し: 実機は 11〜13 秒に人の手で押して仰向けに倒した。シミュは 11.0 秒に胴体の水平の速さを足す（学習の押しと同じ足し方）。
  向きと強さは、16 通りを動かして「仰向けまで倒れて、起き上がって歩き直す」ものを選ぶ（選んだ値は JSON に残す）。
出力は media/videos/seminar_20261204/clips/（git に入れない）。
"""

from __future__ import annotations

import argparse
import copy
import importlib
import json
import math
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from khr_common.paths import LOG_ROOT, REPO_ROOT, chdir_repo_root  # noqa: E402

OUT = REPO_ROOT / "media" / "videos" / "seminar_20261204" / "clips"
TMP = OUT / "_simreal"
FONT_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
PW, PH, GAP, HEAD, FOOT = 960, 544, 16, 48, 48     # 1 枚の絵・間・上の見出し・下の説明（どれも 16 の倍数になる組）
FPS = 25                                            # シミュは 50 Hz の 2 周期に 1 枚
DT = 0.02
N = 22

WALK_SCHED = [(2.0, 0.0), (4.0, 0.1), (4.0, 0.2), (4.0, 0.3), (2.0, 0.0)]     # 歩行 2（秒, 前進の指令 m/s）

SCENES = {
    "walk": dict(real="media/videos/real_log_v31_1.mp4", t_policy=7.0, pre=1.0, post=1.0,
                 head=("シミュレーション（同じ方策・同じ指令）", "実機（側方から撮影）")),
    "getup": dict(real="media/mp4/IMG_0051.MOV", t_policy=3.07 + 6.56, pre=1.0, run=8.0, end_video=17.8,
                  raw="real/data/raw/getup_trial/getup_trial_supine_v12_fz_demo_20261110_182205.npz",
                  exp="getup12-real-s3", ckpt=5997, kp=7.0, n_freeze=5,
                  head=("シミュレーション（実機と同じ初期姿勢）", "実機（仰向けから）")),
    "unified": dict(real="media/11_25/IMG_8971.MOV", t_policy=6.0, pre=0.5, run=21.0,
                    raw="real/data/raw/unified_trial/unified_trial_prone_walk_push_20261125_182455.npz",
                    exp="unified1b-head-s2", ckpt=3999, kp=7.0, t_push=11.0,
                    head=("シミュレーション（同じ方策・同じ指令、11秒で外乱）", "実機（手で押して転倒）")),
}


# ---------------------------------------------------------------- 共通
def quat_fwd(q):
    """胴体の z 軸（四脚の姿勢での前）を水平に投影した向き [rad]。q = (w, x, y, z)。"""
    w, x, y, z = (float(v) for v in q)
    fx, fy = 2 * (x * z + w * y), 2 * (y * z - w * x)
    return math.atan2(fy, fx)


def policy_rows(raw):
    z = np.load(raw, allow_pickle=False)
    r = z["rows"]
    return r[r[:, 1] == 2]


def put_pose(env, q0, down, B):
    """eval_freeze.put_starts / real_pose_sim と同じ置き方（推定の高さ + 3 mm から落とす）。"""
    import torch
    from khr_common.height_est import HeightEstimator
    lo, hi = env.q_lo.reshape(-1, N)[0].cpu().numpy(), env.q_hi.reshape(-1, N)[0].cpu().numpy()
    qc = np.clip(q0, lo, hi)
    h = HeightEstimator()(qc, down)[0]
    ax = np.cross(down, [0, 0, -1.0]); s = np.linalg.norm(ax); th = math.atan2(s, float(down @ np.array([0, 0, -1.0])))
    ax = ax / s if s > 1e-9 else np.array([1.0, 0, 0])
    dev = env.bank["pos"].device
    for k in range(B):
        env.bank["pos"][k] = torch.tensor([0.0, 0.0, h + 0.003], device=dev)
        env.bank["quat"][k] = torch.tensor([math.cos(th / 2), *(ax * math.sin(th / 2))], dtype=env.bank["quat"].dtype, device=dev)
        env.bank["q"][k] = torch.tensor(qc, dtype=env.bank["q"].dtype, device=dev)
        env.bank["u0"][k] = float(down[0])


def no_dr(cfg):
    for k in ("torque_scale", "power_budget", "protection", "obs_stale", "kp_range", "kp_per_joint", "weak_mix", "weak_full_frac",
              "weak_ramp_iters", "power_model"):
        cfg["dr"].pop(k, None)
    cfg["dr"].update(friction_ratio=(1.0, 1.0), mass_kg=(0.0, 0.0), com_m=(0.0, 0.0), trim_rad=(0.0, 0.0), imu_deg=0.0)


def cam_pose(kind, traj, cam_extra=None):
    """1 回目の軌跡から、実機の撮り方に合わせたカメラの位置と注視点。"""
    P = np.asarray(traj["pos"])
    if kind == "walk":
        # 実機: 機体の右側の真横から（前 = +x が画面の右）。シミュは実機より速く進むので、真横のまま前後だけ機体を追う。
        # 床の板の端と背景が写らないよう、実機より少し高い位置から見下ろす（縦の画角 40° の上端が水平より下）
        return {"follow_x": True, "y": float(np.median(P[:, 1])), "d": 1.15, "h": 0.58, "look_z": 0.12}
    if kind == "getup":
        # 実機: 機体の左側の真横、床の高さ近くから。立ったときの前が画面の左
        psi = traj["yaw_end"]
        lx, ly = -math.sin(psi), math.cos(psi)
        c = P.mean(0)
        d = 0.82
        return (c[0] + d * lx, c[1] + d * ly, 0.44), (c[0], c[1], 0.10)
    # unified: 実機は斜め上から（離れたところに立って撮影）。シミュは歩く向きの斜め後ろ・右の上から、向きを変えずに機体を追う
    i0, i1 = int(5.5 / DT), int(10.5 / DT)
    f = P[i1, :2] - P[i0, :2]
    f = f / (np.linalg.norm(f) + 1e-9)
    l = np.array([-f[1], f[0]])
    off = -1.05 * f - 0.55 * l
    return {"follow": True, "off": [float(off[0]), float(off[1]), 0.95], "look_z": 0.08}


# ---------------------------------------------------------------- 歩行
def run_walk(cam, out_mp4, out_json):
    import genesis as gs
    import torch
    from rsl_rl.runners import OnPolicyRunner
    from khr_quad_env21 import KHRQuadEnv
    gs.init(backend=gs.cpu, precision="32", logging_level="warning", seed=0, performance_mode=False)
    exp = "khr-quadruped31-s2"
    env_cfg, obs_cfg, reward_cfg, command_cfg, train_cfg = pickle.load(open(LOG_ROOT / exp / "cfgs.pkl", "rb"))
    reward_cfg["reward_scales"] = {}
    obs_cfg["add_noise"] = False
    for k in ("randomize_friction", "randomize_base_mass", "randomize_com", "randomize_kp", "randomize_joint_offset"):
        env_cfg[k] = False
    env_cfg["max_push_vel_xy"] = 0.0
    env_cfg["episode_length_s"] = 60.0
    env = KHRQuadEnv(1, env_cfg, obs_cfg, reward_cfg, command_cfg, show_viewer=False, add_camera=cam is not None,
                     camera_res=(PW, PH))
    rn = OnPolicyRunner(env, copy.deepcopy(train_cfg), None, device=gs.device)
    rn.load(str(LOG_ROOT / exp / "model_3999.pt"), map_location="cpu")
    pol = rn.get_inference_policy(device=gs.device)
    sched = []
    for sec, vx in WALK_SCHED:
        sched += [vx] * int(round(sec / DT))
    obs = env.reset()
    pos, frames = [], []
    writer = None
    xs = None
    if cam is not None:
        import imageio.v2 as iio
        writer = iio.get_writer(out_mp4, fps=FPS, codec="libx264", quality=9, macro_block_size=16)
    with torch.no_grad():
        for i, vx in enumerate(sched):
            c = torch.tensor([vx, 0.0, 0.0], dtype=gs.tc_float, device=gs.device)
            env.commands_limits = (c, c)
            env.commands[:] = c
            obs, _, _, _ = env.step(pol(obs))
            pos.append(env.base_pos[0].cpu().numpy().tolist())
            if writer is not None:
                x = pos[-1][0]
                xs = x if xs is None else 0.95 * xs + 0.05 * x
                env.cam.set_pose(pos=(xs, cam["y"] - cam["d"], cam["h"]), lookat=(xs, cam["y"], cam["look_z"]), up=(0.0, 0.0, 1.0))
                if i % 2 == 1:
                    writer.append_data(env.cam.render()[0])
    if writer is not None:
        writer.close()
    P = np.asarray(pos)
    Path(out_json).write_text(json.dumps({"pos": pos, "dist_x": float(P[-1, 0] - P[0, 0])}) + "\n")


# ---------------------------------------------------------------- 起き上がり・1 つの方策
def make_getup_like(kind, B, cam):
    import genesis as gs
    import torch  # noqa: F401
    from rsl_rl.runners import OnPolicyRunner
    sc = SCENES[kind]
    env_cfg0, obs_cfg, reward_cfg, train_cfg = pickle.load(open(LOG_ROOT / sc["exp"] / "cfgs.pkl", "rb"))[:4]
    cfg = copy.deepcopy(env_cfg0)
    gap = float(cfg["action"].get("gap") or 0.08)
    cfg.update(episode_length_s=sc["run"] + 0.5, kp=sc["kp"])
    cfg["action"] = dict(cfg["action"], gap=gap)
    no_dr(cfg)
    obs_cfg = copy.deepcopy(obs_cfg)
    obs_cfg["add_noise"] = False
    mod = importlib.import_module(cfg["env_module"])
    top = len(cfg["curriculum"]["levels"]) - 1
    kw = {"eval_mode": True, "level": top}
    if cam is not None:
        kw["camera_res"] = (PW, PH)
    if kind == "unified":
        cfg["walk"].update({"lin_vel_x_range": [0.0, 0.0], "lin_vel_y_range": [0.0, 0.0], "ang_vel_range": [0.0, 0.0],
                            "push": False, "terminate_on_fall": False, "init": "bank"})
        if "unified2" in cfg:
            cfg["unified2"] = dict(cfg["unified2"], foot_ref="first_step")
        env = mod.UnifiedEnv(B, cfg, obs_cfg, copy.deepcopy(reward_cfg), **kw)
    else:
        env = mod.GetupEnv(B, cfg, obs_cfg, copy.deepcopy(reward_cfg), **kw)
    rn = OnPolicyRunner(env, copy.deepcopy(train_cfg), None, device=gs.device)
    rn.load(str(LOG_ROOT / sc["exp"] / f"model_{sc['ckpt']}.pt"), map_location="cpu")
    return env, rn.get_inference_policy(device=gs.device), top, cfg


def run_getup_like(kind, cam, out_mp4, out_json, pushes=None):
    """pushes: 体ごとの押し [(vx, vy) を「前・左」の向きで]。None は押しなし（起き上がり）。"""
    import genesis as gs
    import torch
    gs.init(backend=gs.cpu, precision="32", logging_level="warning", seed=0, performance_mode=False)
    sc = SCENES[kind]
    B = 1 if pushes is None else len(pushes)
    env, pol, top, cfg = make_getup_like(kind, B, cam)
    rows = policy_rows(sc["raw"])
    q0 = rows[0, 3:3 + N]
    down = rows[0, 6 + N:9 + N] / np.linalg.norm(rows[0, 6 + N:9 + N])
    put_pose(env, q0, down, B)
    T = int(round(sc["run"] / DT))
    if kind == "unified":
        cmd = rows[:, 9 + 2 * N:12 + 2 * N]
        CMD = np.repeat(cmd[-1:], T + 1, axis=0)
        m = min(len(cmd), T + 1)
        CMD[:m] = cmd[:m]
        CMD_t = torch.as_tensor(CMD, device=gs.device, dtype=gs.tc_float)

        def resample(mask):
            step = env.episode_length_buf.clamp(max=T)
            env.commands[:] = CMD_t[step]
        env._resample_commands = resample
    obs = env.force_reset(torch.zeros(B, dtype=torch.long, device=gs.device), top)
    if kind == "unified":
        resample(None)
    s = cfg["success"]
    frozen = torch.zeros(B, dtype=torch.bool, device=gs.device)
    run = torch.zeros(B, dtype=torch.long, device=gs.device)
    if kind == "getup":
        env.post.frozen = None
    pos, quat, U, AL, t_frozen = [], [], [], [], None
    writer = None
    follow = isinstance(cam, dict)
    tgt = None
    if cam is not None:
        import imageio.v2 as iio
        writer = iio.get_writer(out_mp4, fps=FPS, codec="libx264", quality=9, macro_block_size=16)
        if not follow:
            env.cam.set_pose(pos=cam[0], lookat=cam[1], up=(0.0, 0.0, 1.0))   # up を渡さないと前の傾きを引き継ぐ
    i_push = int(round(sc.get("t_push", 1e9) / DT))
    with torch.no_grad():
        for i in range(T):
            if pushes is not None and i == i_push:
                v = env.robot.get_dofs_velocity(env.base_xy_dofs)
                kick = []
                for b, (pf, pl) in enumerate(pushes):
                    psi = quat_fwd(env.base_quat[b].cpu().numpy())
                    kick.append([pf * math.cos(psi) - pl * math.sin(psi), pf * math.sin(psi) + pl * math.cos(psi)])
                env.robot.set_dofs_velocity(v + torch.tensor(kick, dtype=gs.tc_float, device=gs.device), env.base_xy_dofs)
            obs, _, _, _ = env.step(pol(obs))
            if kind == "getup":
                shape = (env.u > s["u_min"]) & ((env.q - env.q_nom).abs() < s["delta_rad"]).all(1) & (env.h_base >= s["h_thr"])
                run = torch.where(shape & (env.base_ang_vel.norm(dim=1) < s["omega_max"]), run + 1, torch.zeros_like(run))
                new = (run >= sc["n_freeze"]) & ~frozen
                if bool(new[0]) and t_frozen is None:
                    t_frozen = round((i + 1) * DT, 2)
                frozen |= new
                env.post.frozen = frozen
            pos.append(env.base_pos.cpu().numpy().tolist())
            quat.append(env.base_quat.cpu().numpy().tolist())
            U.append(env.u.cpu().numpy().tolist())
            if kind == "unified":
                AL.append(env.alpha.cpu().numpy().tolist())
            if writer is not None:
                if follow:
                    p = np.asarray(pos[-1][0])
                    tgt = p.copy() if tgt is None else 0.95 * tgt + 0.05 * p
                    o = cam["off"]
                    env.cam.set_pose(pos=(tgt[0] + o[0], tgt[1] + o[1], o[2]), lookat=(tgt[0], tgt[1], cam["look_z"]), up=(0.0, 0.0, 1.0))
                if i % 2 == 1:
                    writer.append_data(env.cam.render()[0])
    if writer is not None:
        writer.close()
    P = np.asarray(pos)        # [周期, 体, 3]
    res = {"pos": P[:, 0].tolist(), "yaw_end": quat_fwd(quat[-1][0]), "t_frozen": t_frozen,
           "u": np.asarray(U)[:, 0].tolist()}
    if kind == "unified":
        res["alpha"] = np.asarray(AL)[:, 0].tolist()
        if pushes is not None and len(pushes) > 1:
            Ua, Aa = np.asarray(U), np.asarray(AL)
            res["search"] = []
            for b, pv in enumerate(pushes):
                after = slice(i_push, None)
                u_min = float(Ua[after, b].min())
                j = None
                a = Aa[:, b]
                mv = np.convolve(a, np.ones(50) / 50, mode="valid")
                hit = [k + 49 for k in np.nonzero(mv >= 0.9)[0] if k + 49 > i_push + 25 and Ua[i_push:k + 49, b].min() < 0.3]
                j = None if not hit else round(hit[0] * DT, 2)
                res["search"].append({"push_fwd_left": pv, "u_min_after": round(u_min, 3), "t_recovered": j,
                                      "alpha_last2s": round(float(a[-100:].mean()), 3),
                                      "dist_after": round(float(np.linalg.norm(P[-1, b, :2] - P[i_push, b, :2])), 3)})
    Path(out_json).write_text(json.dumps(res) + "\n")


# ---------------------------------------------------------------- 並べる
def real_frames(path, t0, dur):
    import imageio_ffmpeg
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [ff, "-loglevel", "error", "-ss", f"{t0:.3f}", "-i", path, "-t", f"{dur:.3f}",
           "-vf", f"fps={FPS},scale={PW}:{PH}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, PH, PW, 3)


def compose(kind, sim_mp4, info, out_mp4):
    import imageio.v2 as iio
    from PIL import Image, ImageDraw, ImageFont
    sc = SCENES[kind]
    sim = [f for f in iio.get_reader(sim_mp4)]
    pre = int(round(sc["pre"] * FPS))
    post = int(round(sc.get("post", 0.0) * FPS))
    n_run = len(sim)
    n = pre + n_run + post
    real = real_frames(sc["real"], sc["t_policy"] - sc["pre"], n / FPS + 0.2)
    n = min(n, len(real))
    fb = ImageFont.truetype(FONT_B, 26, index=0)
    fr = ImageFont.truetype(FONT, 24, index=0)
    W, H = 2 * PW + GAP, HEAD + PH + FOOT
    writer = iio.get_writer(out_mp4, fps=FPS, codec="libx264", quality=8, macro_block_size=16)
    poster = None
    for k in range(n):
        j = min(max(k - pre, 0), n_run - 1)
        t = (k - pre) / FPS                      # 方策を動かし始めてからの秒
        img = Image.new("RGB", (W, H), (255, 255, 255))
        img.paste(Image.fromarray(sim[j]), (0, HEAD))
        img.paste(Image.fromarray(real[k]), (PW + GAP, HEAD))
        d = ImageDraw.Draw(img)
        for x0, s in ((0, sc["head"][0]), (PW + GAP, sc["head"][1])):
            d.text((x0 + 8, 8), s, font=fb, fill=(20, 20, 20))
        foot = footer(kind, t, info)
        d.text((12, HEAD + PH + 10), foot, font=fr, fill=(40, 40, 40))
        if kind == "unified" and 0 <= t - sc["t_push"] < 1.0:
            d.text((PW - 150, HEAD + 10), "外乱", font=fb, fill=(200, 0, 0))
        arr = np.asarray(img)
        writer.append_data(arr)
        if poster is None and t >= info.get("poster_t", 0.0):
            poster = img.copy()
    writer.close()
    (poster or img).save(str(out_mp4).replace(".mp4", ".png"))
    return n / FPS


def footer(kind, t, info):
    if t < 0:
        return "方策の実行前"
    if kind == "walk":
        acc = 0.0
        vx = 0.0
        for sec, v in WALK_SCHED:
            if t < acc + sec:
                vx = v
                break
            acc += sec
        else:
            return f"実行時間 {t:4.1f}秒   指令：足踏み（終了）"
        cmd = "足踏み（速度0）" if vx == 0 else f"前進{vx:.1f} m/s"
        return f"実行時間 {t:4.1f}秒   指令：{cmd}   （両者とも同じ指令）"
    if kind == "getup":
        ts, tr = info.get("t_frozen"), 4.26
        s = f"実行時間 {t:4.1f}秒"
        s += "   シミュレーション：" + (f"{ts:.1f}秒で四脚の姿勢→目標関節角を固定" if ts and t >= ts else "起き上がり中")
        s += "   実機：" + ("4.3秒で四脚の姿勢→目標関節角を固定" if t >= tr else "起き上がり中")
        return s
    cmd = "停止" if t < 5.0 else "前進0.3 m/s"
    return f"実行時間 {t:4.1f}秒   指令：{cmd}   （実機は11〜13秒に手で押して仰向けに転倒させた）"


# ---------------------------------------------------------------- main
def sub(*args):
    subprocess.run([sys.executable, str(Path(__file__).resolve()), *map(str, args)], check=True, cwd=REPO_ROOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=list(SCENES))
    ap.add_argument("--pass", dest="pas", default=None, help="（中で使う）traj / render / search")
    ap.add_argument("--cam", default=None)
    ap.add_argument("--push", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--recompose", action="store_true",
                    help="シミュの映像は作り直さず、見出しと説明だけ付け直す（_simreal/<kind>_sim.mp4 と SR_<kind>.json を使う。12/4 に見出しから日付を外したときに足した。同日、本人「文章が全体的に AI っぽい」を受けて文字を卒論の用語にそろえて付け直した）")
    a = ap.parse_args()
    chdir_repo_root()
    if a.recompose:
        info = json.loads((OUT / f"SR_{a.kind}.json").read_text())
        out = OUT / f"SR_{a.kind}.mp4"
        info["duration_s"] = round(compose(a.kind, TMP / f"{a.kind}_sim.mp4", info, out), 2)
        (OUT / f"SR_{a.kind}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print("→", out, "（付け直し）")
        return
    if a.pas:
        cam = json.loads(a.cam) if a.cam else None
        pushes = json.loads(a.push) if a.push else None
        if a.kind == "walk":
            return run_walk(cam, a.out, a.json)
        return run_getup_like(a.kind, cam, a.out, a.json, pushes)
    TMP.mkdir(parents=True, exist_ok=True)
    k = a.kind
    info = {}
    push = None
    if k == "unified":
        cand = [[f, l] for (f, l) in ((-1, 0), (0, 1), (0, -1), (1, 0)) for _ in range(1)]
        mags = (0.8, 1.2, 1.6, 2.0)
        pushes = [[f * m, l * m] for (f, l) in cand for m in mags]
        if not (TMP / f"{k}_search.json").exists():      # 押しの探索は時間がかかるので、前の結果があれば使う
            sub(k, "--pass", "search", "--push", json.dumps(pushes), "--json", TMP / f"{k}_search.json")
        sr = json.loads((TMP / f"{k}_search.json").read_text())["search"]
        for r in sr:
            print(r)
        ok = [r for r in sr if r["t_recovered"] is not None and r["u_min_after"] < -0.3 and r["alpha_last2s"] > 0.9]
        if not ok:
            raise SystemExit("仰向けまで倒れて起き直す押しが無い（強さを見直す）")
        best = min(ok, key=lambda r: (r["u_min_after"], r["t_recovered"]))
        push = [best["push_fwd_left"]]
        info["push"] = best
    sub(k, "--pass", "traj", *(["--push", json.dumps(push)] if push else []), "--json", TMP / f"{k}_traj.json")
    traj = json.loads((TMP / f"{k}_traj.json").read_text())
    cam = cam_pose(k, traj)
    info.update(cam=cam, t_frozen=traj.get("t_frozen"))
    sim_mp4 = TMP / f"{k}_sim.mp4"
    sub(k, "--pass", "render", "--cam", json.dumps(cam), *(["--push", json.dumps(push)] if push else []), "--out", sim_mp4,
        "--json", TMP / f"{k}_render.json")
    rend = json.loads((TMP / f"{k}_render.json").read_text())
    info["t_frozen"] = rend.get("t_frozen")
    info["same_as_traj_m"] = float(np.abs(np.asarray(rend["pos"]) - np.asarray(traj["pos"])).max())
    info["poster_t"] = {"walk": 9.0, "getup": 2.0, "unified": 3.0}[k]
    out = OUT / f"SR_{k}.mp4"
    dur = compose(k, sim_mp4, info, out)
    info["duration_s"] = round(dur, 2)
    (OUT / f"SR_{k}.json").write_text(json.dumps(info, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("→", out, json.dumps({kk: v for kk, v in info.items() if kk != "cam"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
