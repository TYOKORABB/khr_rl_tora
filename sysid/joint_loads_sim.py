"""実機で緩くなる関節（股の根本＝股のヨー・股のロール、腰＝胸のヨー）に、どの動作でどんな負荷がかかるかをシミュで見る（2026-12-11、本人の依頼）。

  python -m sysid.joint_loads_sim run                 # → experiments/sysid/joint_loads/loads.json と npz
  python -m sysid.joint_loads_sim getup               # 起き上がり（実機で動かした 2 つの方策）→ getup_loads.json
  python -m sysid.joint_loads_sim biped               # 二足歩行の方策（12 関節のモデル）→ biped_loads.json
  python -m sysid.joint_loads_sim summary             # 場面ごとの注目の関節の値と順位 → summary.json（起き上がりは起きる間と後に分ける）
  python -m sysid.joint_loads_sim plot                # 図 media/joint_loads/joint_loads.png（summary.json から）
  python -m sysid.joint_loads_sim real                # 実機の歩行の記録の追従のずれ（軸まわりのトルクに比例）→ real_tracking.json
  python -m sysid.joint_loads_sim report              # 全関節の表を出す（loads.json から）
  python -m sysid.joint_loads_sim selftest            # 与えたトルクと計算の一致を確かめる

場面（どれも 1 体ごとに条件を少し変えた 4 体: 乱数化なし・摩擦 0.6 倍・摩擦 1.4 倍・胴体 +0.1 kg）:
  hold_biped   直立（関節角 0 の人型の姿勢）を PD で保持する。研究室のほかの人の使い方（人型）の静的な負荷の目安
  hold_quad    四脚の公称姿勢を PD で保持する（方策なし）
  walk         実機に載せた v31 シード 2 で、実機の測定と同じ 6 方向の指令の列を続けて歩く（間に 2 s ずつ止まる）。
               比例ゲイン 25（学習）と 7（実機の硬さに近い、11/9 の起き上がり）の 2 通り
  getup        実機で動かした起き上がりの方策（getup12-real-s3 model_5997: 11/10・11/13、unified1b-head-s2 model_3999: 11/25）を、
               実機の試行の始めの姿勢（うつ伏せ・仰向け、unified/tools/eval_getup_u.py と同じ置き方）から比例ゲイン 7 で 8 s 動かす
  biped        二足歩行の方策 2 つ（上流の khr_rl_sample の logs/kataoka model_10000 が本命、参考に biped/ の eureka-walk-long
               model_799）。12 関節のモデル（腕・胸・頭は固定で胴体に入っている）で前・後・左・旋回・指令 0 を各 1 体、10 s。
               比例ゲイン 25。胸のヨーは固定なので測れない。人型での使い方の動的な負荷の目安

関節ごとの量（sysid/joint_loads.py）:
  tau   リンクへ伝わる軸まわりのモーメント（出力軸・ホーンを回す向き）
  servo サーボが出すトルク（tau ＋ 回転子の慣性の分）
  bend  軸に垂直なモーメント（出力軸の軸受け・ホーン・取り付けのネジを曲げる向き）
  f_ax・f_sh  軸の向きの力・軸に垂直な力
集計: 平均・二乗平均・99 % 点・向きの反転の回数（±0.05 Nm のヒステリシス）/ s・振れ幅（95 % 点 − 5 % 点）・目標角の 1 ステップの変化。
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

from khr_common.paths import REPO_ROOT, chdir_repo_root

OUT = REPO_ROOT / "experiments" / "sysid" / "joint_loads"
EXP, CKPT = "khr-quadruped31-s2", 3999
DT = 0.02
FOCUS = ("l_hip_yaw", "r_hip_yaw", "l_hip_roll", "r_hip_roll", "c_chest_yaw")
HYST = 0.05          # 反転の数え方のヒステリシス [Nm]
SKIP_S = 0.5         # 指令が変わった直後に除く時間 [s]

# 実機の測定と同じ 6 方向（experiments/real/session7_plan.md）。間に 2 s 止まる
DIRS = [("stand", (0.0, 0.0, 0.0), 2.0), ("fwd", (0.3, 0.0, 0.0), 7.0), ("stand", (0.0, 0.0, 0.0), 2.0),
        ("back", (-0.3, 0.0, 0.0), 7.0), ("stand", (0.0, 0.0, 0.0), 2.0), ("left", (0.0, 0.15, 0.0), 8.0),
        ("stand", (0.0, 0.0, 0.0), 2.0), ("right", (0.0, -0.15, 0.0), 8.0), ("stand", (0.0, 0.0, 0.0), 2.0),
        ("turnL", (0.0, 0.0, 0.5), 6.0), ("stand", (0.0, 0.0, 0.0), 2.0), ("turnR", (0.0, 0.0, -0.5), 6.0),
        ("stand", (0.0, 0.0, 0.0), 2.0)]


def conds():
    from sysid.closed_loop import Cond
    return [Cond("nominal"), Cond("fric0.6", friction=0.6), Cond("fric1.4", friction=1.4), Cond("mass+0.1", mass_kg=0.1)]


KEYS = ("tau", "servo", "bend", "f_ax", "f_sh")


def _collect(probe, store):
    m = probe.measure()
    for k in KEYS:
        store.setdefault(k, []).append(m[k])


def run_walk(kp: float) -> dict:
    from sysid.closed_loop import run
    from sysid.joint_loads import JointLoadProbe
    st, store = {}, {}

    def on_step(env, t):
        if "p" not in st:
            st["p"] = JointLoadProbe(env.robot, list(env.env_cfg["joint_names"]))
        _collect(st["p"], store)

    sched = [(np.array(c), s) for _, c, s in DIRS]
    r = run(sched, conds(), exp=EXP, ckpt=CKPT, kp_scale=kp / 25.0, on_step=on_step)
    names = r["names"]
    n = len(names)
    target = r["rows"][:, :, 1 + n:1 + 2 * n]               # (B, T, 22) 送った目標角
    q = r["rows"][:, :, 1:1 + n]
    out = {k: np.stack(v, axis=1) for k, v in store.items()}   # (B, T, 22)
    out.update(target=target, q=q, fell_t=r["fell_t"], names=names)
    lab = []
    for name, _, s in DIRS:
        lab += [name] * int(round(s / DT))
    out["label"] = np.array(lab)
    return out


def _static_env():
    from sysid.closed_loop import make_env
    gs, env, env_cfg, *_ = make_env(len(conds()), EXP)
    return gs, env, env_cfg


def run_hold(env, gs, names, pose: np.ndarray, upright: bool, kp: float, seconds: float = 3.0) -> dict:
    """姿勢 pose を PD（比例ゲイン kp）で保持する。env.step は四脚の向きで転倒判定するので使わず、直接 scene.step する。"""
    import torch
    from sysid.joint_loads import JointLoadProbe
    from sysid.closed_loop import Cond
    t_ = lambda x: torch.as_tensor(np.asarray(x), dtype=gs.tc_float, device=gs.device)
    r = env.robot
    idx = env.motors_dof_idx
    B = env.num_envs
    cs = conds()
    nl = r.n_links
    env.ground.set_friction(0.01)
    r.set_friction_ratio(t_([[c.friction] * nl for c in cs]), range(nl), None)
    r.set_mass_shift(t_([[c.mass_kg] for c in cs]), [env.baselink_id], None)
    r.set_dofs_kp([kp] * len(names), idx)
    env.reset()
    quat = np.array([1.0, 0.0, 0.0, 0.0]) if upright else env.init_base_quat.cpu().numpy()
    r.set_quat(t_(np.repeat(quat[None], B, 0)), zero_velocity=True)
    r.set_dofs_position(t_(np.repeat(pose[None], B, 0)), idx, zero_velocity=True)
    # 一番低い点が床から 2 mm 上になる高さに置く
    zmin = min(float(l.get_AABB()[..., 0, 2].min()) for l in r.links)
    p0 = r.get_pos().cpu().numpy()
    p0[:, 2] += 0.002 - zmin
    r.set_pos(t_(p0), zero_velocity=True)
    probe = JointLoadProbe(r, names)
    tgt = t_(np.repeat(pose[None], B, 0))
    store = {}
    for i in range(int(round(seconds / DT))):
        r.control_dofs_position(tgt, idx)
        env.scene.step()
        if i * DT >= 1.0:              # 落ち着くまでの 1 s は除く
            _collect(probe, store)
    out = {k: np.stack(v, axis=1) for k, v in store.items()}
    quat_end = r.get_quat().cpu().numpy()
    out["upright_cos"] = np.abs(quat_end[:, 0])        # 立ったまま（1 に近い）か
    out["base_z"] = r.get_pos().cpu().numpy()[:, 2]
    return out


def reversals(x: np.ndarray, h: float = HYST) -> int:
    s, n = 0, 0
    for v in x:
        if v > h and s <= 0:
            n += s < 0
            s = 1
        elif v < -h and s >= 0:
            n += s > 0
            s = -1
    return n


def stats(d: dict, names: list[str], mask: np.ndarray | None = None) -> dict:
    """d[k]: (B, T, J)。mask: (T,) の使う時刻。"""
    res = {}
    for j, nm in enumerate(names):
        e = {}
        for k in KEYS:
            x = d[k][:, :, j] if mask is None else d[k][:, mask, j]
            a = np.abs(x)
            e[k] = {"mean_abs": float(a.mean()), "rms": float(np.sqrt((x ** 2).mean())), "p99_abs": float(np.percentile(a, 99)),
                    "range_p5_p95": float(np.mean([np.percentile(xb, 95) - np.percentile(xb, 5) for xb in x]))}
        for k in ("tau", "servo"):
            x = d[k][:, :, j] if mask is None else d[k][:, mask, j]
            T = x.shape[1] * DT
            e[k]["reversals_per_s"] = float(np.mean([reversals(xb) for xb in x]) / T)
        if "target" in d:
            tg = d["target"][:, :, j] if mask is None else d["target"][:, mask, j]
            e["target_step_rms_deg"] = float(np.degrees(np.sqrt((np.diff(tg, axis=1) ** 2).mean())))
        res[nm] = e
    return res


def cmd_run(a) -> int:
    chdir_repo_root()
    OUT.mkdir(parents=True, exist_ok=True)
    result = {"exp": EXP, "ckpt": CKPT, "conds": [c.name for c in conds()], "dt": DT, "hyst_nm": HYST, "scenes": {}}
    gs, env, env_cfg = _static_env()
    names = list(env_cfg["joint_names"])
    default = env.default_dof_pos.cpu().numpy().reshape(-1)
    for kp in a.kp:
        for scene, pose, up in (("hold_biped", np.zeros(len(names)), True), ("hold_quad", default, False)):
            d = run_hold(env, gs, names, pose, up, kp)
            key = f"{scene}_kp{kp:g}"
            result["scenes"][key] = {"stats": stats(d, names), "upright_cos": d["upright_cos"].tolist(), "base_z": d["base_z"].tolist()}
            np.savez_compressed(OUT / f"{key}.npz", **{k: d[k].astype(np.float32) for k in KEYS})
            print(f"[hold] {key} upright_cos={np.round(d['upright_cos'], 3)} base_z={np.round(d['base_z'], 3)}", flush=True)
    for kp in a.kp:
        d = run_walk(kp)
        names = d["names"]
        lab = d["label"]
        # 指令が変わった直後の SKIP_S を除く
        keep = np.ones(len(lab), bool)
        ch = np.nonzero(lab[1:] != lab[:-1])[0] + 1
        for c in np.r_[0, ch]:
            keep[c:c + int(SKIP_S / DT)] = False
        key = f"walk_kp{kp:g}"
        sc = {"fell_t": [None if math.isnan(v) else float(v) for v in d["fell_t"]], "by_dir": {}}
        moving = keep & (lab != "stand")
        sc["stats_moving"] = stats(d, names, moving)
        for nm in dict.fromkeys(lab):
            sc["by_dir"][nm] = stats(d, names, keep & (lab == nm))
        result["scenes"][key] = sc
        np.savez_compressed(OUT / f"{key}.npz", label=lab, names=np.array(names),
                            **{k: d[k].astype(np.float32) for k in KEYS + ("target", "q")})
        print(f"[walk] {key} fell={sc['fell_t']}", flush=True)
    result["names"] = names
    (OUT / "loads.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print("→", OUT / "loads.json")
    return cmd_report(a)


GETUP_POLICIES = (("getup12", "getup12-real-s3", 5997), ("unified_C", "unified1b-head-s2", 3999))


def cmd_getup(a) -> int:
    """起き上がりの方策を実機の始めの姿勢から動かし、関節の負荷を集める（GPU が使えれば GPU）。"""
    import copy
    import importlib
    import pickle
    import genesis as gs
    import torch
    from rsl_rl.runners import OnPolicyRunner
    from khr_common.joint_map import JOINT_NAMES
    from khr_common.paths import LOG_ROOT
    from sysid.joint_loads import JointLoadProbe
    import unified.tools.eval_getup_u as eu
    chdir_repo_root()
    OUT.mkdir(parents=True, exist_ok=True)
    gs.init(backend=gs.cpu, precision="32", logging_level="warning", seed=0)
    names = list(JOINT_NAMES)
    n = len(names)
    from khr_common.height_est import HeightEstimator
    est = HeightEstimator()

    def starts_from(listfile):
        res = []
        for f in listfile.read_text(encoding="utf-8").split():
            r = np.load(REPO_ROOT / "real" / "data" / "raw" / "getup_trial" / f)["rows"]
            res.append((r[0, 3:3 + n], r[0, 6 + n:9 + n] / np.linalg.norm(r[0, 6 + n:9 + n])))
        return res

    starts = {"prone": starts_from(eu.R3 / "starts_prone.txt"), "supine": starts_from(eu.V13 / "starts_supine_all.txt")}
    result = {"kp": a.kp, "seconds": a.seconds, "reps": a.reps, "names": names, "scenes": {}}
    for tag, exp, ck in GETUP_POLICIES:
        env_cfg0, obs_cfg, reward_cfg, train_cfg = pickle.load(open(LOG_ROOT / exp / "cfgs.pkl", "rb"))[:4]
        unified = "walk" in env_cfg0
        mod = importlib.import_module(env_cfg0["env_module"])
        Env = mod.UnifiedEnv if unified else mod.GetupEnv
        top = len(env_cfg0["curriculum"]["levels"]) - 1
        gap = float(env_cfg0["action"].get("gap") or 0.08)
        for side, st in starts.items():
            cfg = copy.deepcopy(env_cfg0)
            cfg.update(episode_length_s=a.seconds, kp=a.kp)
            cfg["action"] = dict(cfg["action"], gap=gap)
            for k in ("torque_scale", "power_budget", "protection", "obs_stale", "kp_range", "weak_mix", "weak_full_frac", "weak_ramp_iters", "power_model"):
                cfg["dr"].pop(k, None)
            if unified:
                cfg["walk"].update({"lin_vel_x_range": [0.0, 0.0], "lin_vel_y_range": [0.0, 0.0], "ang_vel_range": [0.0, 0.0],
                                    "push": False, "terminate_on_fall": False, "init": "bank"})
            if "unified2" in cfg:
                cfg["unified2"] = dict(cfg["unified2"], foot_ref="first_step")
            B = a.reps * len(st)
            env = Env(B, cfg, copy.deepcopy(obs_cfg), copy.deepcopy(reward_cfg), eval_mode=True, level=top)
            rn = OnPolicyRunner(env, copy.deepcopy(train_cfg), None, device=gs.device)
            rn.load(str(LOG_ROOT / exp / f"model_{ck}.pt"), map_location=str(gs.device))
            pol = rn.get_inference_policy(device=gs.device)
            # 置き方は eval_getup_u.put_starts と同じ（関節角と重力の向き、推定の高さ + 3 mm）
            lo, hi = env.q_lo.reshape(-1, n)[0].cpu().numpy(), env.q_hi.reshape(-1, n)[0].cpu().numpy()
            for k, (q0, down) in enumerate(st):
                qc = np.clip(q0, lo, hi)
                h = est(qc, down)[0]
                ax = np.cross(down, [0, 0, -1.0])
                sn = np.linalg.norm(ax)
                th = math.atan2(sn, float(down @ np.array([0, 0, -1.0])))
                ax = ax / sn if sn > 1e-9 else np.array([1.0, 0, 0])
                env.bank["pos"][k] = torch.tensor([0.0, 0.0, h + 0.003], device=env.bank["pos"].device)
                env.bank["quat"][k] = torch.tensor([math.cos(th / 2), *(ax * math.sin(th / 2))], dtype=env.bank["quat"].dtype, device=env.bank["quat"].device)
                env.bank["q"][k] = torch.tensor(qc, dtype=env.bank["q"].dtype, device=env.bank["q"].device)
                env.bank["u0"][k] = float(down[0])
            obs = env.force_reset(torch.as_tensor(np.arange(len(st)).repeat(a.reps), device=gs.device), top)
            probe = JointLoadProbe(env.robot, names)
            store, tgt = {}, []
            s_cfg = env_cfg0["success"]
            t_up = np.full(B, np.nan)
            with torch.no_grad():
                for i in range(env.max_episode_length - 1):
                    obs, _, _, _ = env.step(pol(obs))
                    _collect(probe, store)
                    up = ((env.u > s_cfg["u_min"]) & (env.h_base >= s_cfg["h_thr"])).cpu().numpy()
                    t_up[np.isnan(t_up) & up] = (i + 1) * env.dt
            d = {k: np.stack(v, axis=1) for k, v in store.items()}
            key = f"{tag}_{side}_kp{a.kp:g}"
            result["scenes"][key] = {"exp": exp, "ckpt": ck, "gap": gap, "n": B, "t_up_s": [None if np.isnan(x) else float(x) for x in t_up],
                                     "stats": stats(d, names)}
            np.savez_compressed(OUT / f"{key}.npz", t_up=t_up, **{k: d[k].astype(np.float32) for k in KEYS})
            print(f"[getup] {key} n={B} 四脚に届いた {np.isfinite(t_up).sum()}/{B}", flush=True)
            del env, rn, pol
    (OUT / "getup_loads.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print("→", OUT / "getup_loads.json")
    return 0


BIPEDS = (  # (名前, ログのフォルダ, チェックポイント, 環境のファイル)
    ("sample", REPO_ROOT.parent / "khr_rl_sample" / "logs" / "kataoka", 10000, REPO_ROOT.parent / "khr_rl_sample" / "khr_env.py"),
    ("eureka", REPO_ROOT / "logs" / "eureka-walk-long", 799, REPO_ROOT / "biped" / "khr_env.py"),
)
BIPED_CMDS = (("fwd", (0.2, 0.0, 0.0)), ("back", (-0.2, 0.0, 0.0)), ("left", (0.0, 0.2, 0.0)), ("turnL", (0.0, 0.0, 0.5)), ("stand", (0.0, 0.0, 0.0)))


def _load_env_class(path: Path):
    import importlib.util
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location(f"khr_env_{path.parent.name}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    return mod.KHREnv


def cmd_biped(a) -> int:
    import copy
    import pickle
    import genesis as gs
    import torch
    from rsl_rl.runners import OnPolicyRunner
    from sysid.joint_loads import JointLoadProbe
    chdir_repo_root()
    gs.init(backend=gs.cpu, logging_level="warning", seed=0)
    result = {"seconds": a.seconds, "cmds": {nm: list(c) for nm, c in BIPED_CMDS}, "policies": {}}
    for tag, log, ck, env_file in BIPEDS:
        if not (log / f"model_{ck}.pt").exists():
            print(f"[biped] {tag}: {log}/model_{ck}.pt が無いので飛ばす")
            continue
        KHREnv = _load_env_class(env_file)
        env_cfg, obs_cfg, reward_cfg, command_cfg, train_cfg = pickle.load(open(log / "cfgs.pkl", "rb"))
        reward_cfg = dict(reward_cfg, reward_scales={})
        for k in list(env_cfg):
            if k.startswith("randomize_"):
                env_cfg[k] = False
        env_cfg.update(resampling_time_s=1000.0, episode_length_s=1000.0)
        obs_cfg = dict(obs_cfg, add_noise=False)
        cmds = np.array([c for _, c in BIPED_CMDS])
        B = len(cmds)
        env = KHREnv(num_envs=B, env_cfg=env_cfg, obs_cfg=obs_cfg, reward_cfg=reward_cfg, command_cfg=command_cfg, show_viewer=False)
        rn = OnPolicyRunner(env, copy.deepcopy(train_cfg), None, device=gs.device)
        rn.load(str(log / f"model_{ck}.pt"), map_location="cpu")
        pol = rn.get_inference_policy(device=gs.device)
        obs = env.reset()
        ct = torch.as_tensor(cmds, dtype=gs.tc_float, device=gs.device)
        env.commands[:] = ct
        names = list(env_cfg["joint_names"])
        probe = JointLoadProbe(env.robot, names)
        store = {}
        p0 = env.base_pos.cpu().numpy().copy()
        resets = np.zeros(B, int)
        with torch.no_grad():
            for i in range(int(round(a.seconds / DT))):
                env.commands[:] = ct
                obs, _, dones, _ = env.step(pol(obs))
                env.commands[:] = ct
                resets += dones.cpu().numpy().astype(int)
                if i * DT >= 1.0:
                    _collect(probe, store)
        disp = env.base_pos.cpu().numpy() - p0
        d = {k: np.stack(v, axis=1) for k, v in store.items()}
        result["policies"][tag] = {"log": str(log.relative_to(REPO_ROOT.parent)), "ckpt": ck, "kp": env_cfg["kp"], "names": names,
                                   "resets": resets.tolist(), "disp_xy": disp[:, :2].round(3).tolist(), "stats": stats(d, names),
                                   "by_cmd": {nm: stats({k: d[k][b:b + 1] for k in KEYS}, names) for b, (nm, _) in enumerate(BIPED_CMDS)}}
        np.savez_compressed(OUT / f"biped_{tag}_kp{env_cfg['kp']:g}.npz", names=np.array(names), **{k: d[k].astype(np.float32) for k in KEYS})
        print(f"[biped] {tag} resets {resets.tolist()} disp {disp[:, :2].round(2).tolist()}", flush=True)
        del env, rn, pol
    (OUT / "biped_loads.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print("→", OUT / "biped_loads.json")
    return 0


def stats_masked(d: dict, names: list[str], M: np.ndarray) -> dict:
    """体ごとに違う時刻の窓 M (B, T) で集計する（起き上がりの「起きている間」と「起きたあと」）。"""
    res = {}
    T_tot = M.sum() * DT
    for j, nm in enumerate(names):
        e = {}
        for k in KEYS:
            x = d[k][:, :, j][M]
            a = np.abs(x)
            e[k] = {"mean_abs": float(a.mean()), "rms": float(np.sqrt((x ** 2).mean())), "p99_abs": float(np.percentile(a, 99))}
        for k in ("tau", "servo"):
            n_rev = sum(reversals(d[k][b, M[b], j]) for b in range(M.shape[0]) if M[b].any())
            e[k]["reversals_per_s"] = float(n_rev / max(T_tot, 1e-9))
        res[nm] = e
    return res


def cmd_summary(a) -> int:
    """場面ごとに注目の関節の値と順位を 1 つの表にする → summary.json"""
    R = json.loads((OUT / "loads.json").read_text())
    names = R["names"]
    rows = {}

    def put(key, st, nm_list):
        rk_b = sorted(nm_list, key=lambda j: -st[j]["bend"]["p99_abs"])
        rk_t = sorted(nm_list, key=lambda j: -st[j]["tau"]["rms"])
        rows[key] = {"n_joints": len(nm_list), "top_bend_p99": rk_b[:6], "top_tau_rms": rk_t[:6], "joints": {}}
        for j in FOCUS + ("l_knee_pitch", "l_hip_pitch", "l_shoulder_pitch"):
            if j not in st:
                continue
            e = st[j]
            rows[key]["joints"][j] = {"tau_rms": e["tau"]["rms"], "tau_p99": e["tau"]["p99_abs"], "servo_rms": e["servo"]["rms"],
                                      "bend_rms": e["bend"]["rms"], "bend_p99": e["bend"]["p99_abs"],
                                      "rev_per_s": e["tau"].get("reversals_per_s", 0.0), "fsh_p99": e["f_sh"]["p99_abs"],
                                      "rank_bend_p99": rk_b.index(j) + 1, "rank_tau_rms": rk_t.index(j) + 1}

    for key, sc in R["scenes"].items():
        put(key, sc.get("stats") or sc.get("stats_moving"), names)
    G = json.loads((OUT / "getup_loads.json").read_text()) if (OUT / "getup_loads.json").exists() else None
    if G:
        for key, sc in G["scenes"].items():
            z = np.load(OUT / f"{key}.npz")
            d = {k: z[k] for k in KEYS}
            t_up = z["t_up"]
            B, T, _ = d["tau"].shape
            t = (np.arange(T) + 1) * DT
            up = np.where(np.isfinite(t_up), t_up, np.inf)
            put(f"{key}_rising", stats_masked(d, G["names"], t[None] < up[:, None]), G["names"])
            put(f"{key}_after", stats_masked(d, G["names"], t[None] >= up[:, None] + SKIP_S), G["names"])
            rows[f"{key}_rising"]["t_up_median_s"] = float(np.nanmedian(t_up))
    if (OUT / "biped_loads.json").exists():
        Bp = json.loads((OUT / "biped_loads.json").read_text())
        for tag, pz in Bp["policies"].items():
            put(f"biped_{tag}_kp{pz['kp']:g}", pz["stats"], pz["names"])
    (OUT / "summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    for key, r in rows.items():
        print(f"\n== {key}  曲げ99%の上位: {', '.join(r['top_bend_p99'][:4])}  軸トルクの上位: {', '.join(r['top_tau_rms'][:4])}")
        for j, e in r["joints"].items():
            print("  %-16s tau rms %.3f p99 %.3f | bend rms %.3f p99 %.3f (順位 %2d/%d) | 反転 %.1f/s" % (
                j, e["tau_rms"], e["tau_p99"], e["bend_rms"], e["bend_p99"], e["rank_bend_p99"], r["n_joints"], e["rev_per_s"]))
    print("→", OUT / "summary.json")
    return 0


FIG = REPO_ROOT / "media" / "joint_loads" / "joint_loads.png"


def cmd_plot(a) -> int:
    """summary.json から、股のヨー・股のロール・胸のヨーの曲げ（99 % 点）と軸まわりのトルク（二乗平均）を場面ごとに並べる。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in ("/usr/share/fonts/opentype/ipaexfont-gothic/ipaexg.ttf",):
        if Path(f).exists():
            font_manager.fontManager.addfont(f)
    plt.rcParams.update({"font.family": "IPAexGothic", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    S = json.loads((OUT / "summary.json").read_text())
    scenes = [("hold_biped_kp25", "人型で\n直立"), ("hold_quad_kp25", "四脚で\n静止"), ("biped_sample_kp25", "二足歩行\n(サンプル)"),
              ("walk_kp25", "四脚歩行\nkp 25"), ("walk_kp7", "四脚歩行\nkp 7"),
              ("getup12_prone_kp7_rising", "起き上がり\nうつ伏せ"), ("getup12_supine_kp7_rising", "起き上がり\n仰向け")]
    groups = [(("l_hip_yaw", "r_hip_yaw"), "股のヨー（左右の平均）", "#2a78d6"), (("l_hip_roll", "r_hip_roll"), "股のロール（左右の平均）", "#eb6834"),
              (("c_chest_yaw",), "腰（胸のヨー）", "#1baf7a")]
    INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
    fig, axes = plt.subplots(2, 1, figsize=(8.6, 6.2), sharex=True)
    x = np.arange(len(scenes))
    w = 0.26
    for ax, (q, title) in zip(axes, (("bend_p99", "軸に垂直な曲げのモーメント（99 % 点）[N·m]  ホーン・軸受け・取り付けのねじが受ける"),
                                      ("tau_rms", "軸まわりのトルク（二乗平均）[N·m]  出力軸を回す向き。向きが変わるたびにねじを揺する"))):
        for gi, (js, lab, col) in enumerate(groups):
            vals = []
            for key, _ in scenes:
                jj = S.get(key, {}).get("joints", {})
                v = [jj[j][q] for j in js if j in jj]
                vals.append(np.mean(v) if v else np.nan)
            pos = x + (gi - 1) * w
            ax.bar(pos, np.nan_to_num(vals), w - 0.03, color=col, label=lab, zorder=2)
            for xp, v in zip(pos, vals):
                if np.isnan(v):
                    ax.text(xp, 0.02, "なし", ha="center", va="bottom", fontsize=7, color=INK2, rotation=90)
        ax.set_title(title, loc="left", fontsize=9, color=INK)
        ax.grid(axis="y", color=GRID, zorder=0)
        ax.tick_params(colors=INK2)
    axes[0].axhline(1.373, color=INK2, lw=0.8, ls="--", zorder=1)
    axes[0].text(len(scenes) - 0.5, 1.373, "参考: サーボのトルクの上限 1.37 N·m", ha="right", va="bottom", fontsize=7.5, color=INK2)
    axes[0].set_ylim(0, 1.95)
    axes[0].legend(frameon=False, ncol=3, loc="upper left", fontsize=8)
    axes[1].set_xticks(x, [lab for _, lab in scenes])
    fig.text(0.01, 0.005, "シミュ（Genesis）。二足歩行は 12 関節のモデルで胸のヨーが固定のため「なし」。起き上がりは getup12-real-s3、起きるまでの間。"
             "sysid/joint_loads_sim.py", fontsize=7, color=INK2)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG, dpi=150)
    print("→", FIG)
    return 0


def cmd_real(a) -> int:
    """実機の歩行の記録（real/data/raw/walk_*.npz、git に入れない）で、歩いている間の関節ごとの（目標角 − 実際の角度）の二乗平均を出す。
    サーボは位置の P 制御なので、このずれはサーボが出している軸まわりのトルクに比例する（曲げは見えない）→ real_tracking.json"""
    import glob
    from khr_common.joint_map import JOINT_NAMES
    n = len(JOINT_NAMES)
    res = {}
    for f in sorted(glob.glob(str(REPO_ROOT / "real" / "data" / "raw" / "walk_2026*.npz"))):
        d = np.load(f, allow_pickle=False)
        pl = d["policy_log"]
        if len(pl) < 500:
            continue
        names = [str(x) for x in d["joint_names"]]
        q, tg = pl[:, 1:1 + n], pl[:, 1 + n:1 + 2 * n]
        cmd = pl[:, 1 + 2 * n + 6:1 + 2 * n + 9]          # 列: t | q | target | w 3 | down 3 | cmd 3 | ...
        mv = np.abs(cmd).sum(1) > 0
        e = np.degrees(tg - q)[mv]
        res[Path(f).name] = {"moving_s": float(mv.sum() * DT),
                             "err_rms_deg": {nm: float(np.sqrt((e[:, names.index(nm)] ** 2).mean())) for nm in JOINT_NAMES}}
    (OUT / "real_tracking.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    show = FOCUS + ("l_knee_pitch", "r_knee_pitch", "l_hip_pitch")
    print("%-26s %6s " % ("記録", "秒") + " ".join("%8s" % j.replace("_pitch", "P").replace("_roll", "R").replace("_yaw", "Y") for j in show))
    for k, v in res.items():
        print("%-26s %6.0f " % (k, v["moving_s"]) + " ".join("%8.1f" % v["err_rms_deg"][j] for j in show))
    print("→", OUT / "real_tracking.json")
    return 0


def cmd_report(a) -> int:
    R = json.loads((OUT / "loads.json").read_text())
    names = R["names"]
    for key, sc in R["scenes"].items():
        st = sc.get("stats") or sc.get("stats_moving")
        print(f"\n== {key}")
        print("%-17s %7s %7s %7s %7s %7s %7s %6s %6s" % ("joint", "tau_rms", "tau_p99", "srv_rms", "srv_p99", "bend_rm", "bend99", "rev/s", "fsh99"))
        for nm in names:
            e = st[nm]
            mark = " *" if nm in FOCUS else ""
            print("%-17s %7.3f %7.3f %7.3f %7.3f %7.3f %7.3f %6.2f %6.2f%s" % (
                nm, e["tau"]["rms"], e["tau"]["p99_abs"], e["servo"]["rms"], e["servo"]["p99_abs"], e["bend"]["rms"],
                e["bend"]["p99_abs"], e["tau"]["reversals_per_s"], e["f_sh"]["p99_abs"], mark))
    return 0


def cmd_selftest(a) -> int:
    """与えたトルク u とプローブの servo（tau ＋ armature × qdd）が合うか（四脚の姿勢で、弱い PD ＋ ノイズのトルク制御）。"""
    import torch
    from sysid.joint_loads import JointLoadProbe
    chdir_repo_root()
    gs, env, env_cfg = _static_env()
    names = list(env_cfg["joint_names"])
    env.reset()
    r, idx = env.robot, env.motors_dof_idx
    probe = JointLoadProbe(r, names)
    default = env.default_dof_pos.cpu().numpy().reshape(-1)
    rng = np.random.default_rng(0)
    U, S = [], []
    for i in range(60):
        q = r.get_dofs_position(idx).cpu().numpy()
        qd = r.get_dofs_velocity(idx).cpu().numpy()
        u = np.clip(4 * (default - q) - 0.06 * qd + rng.normal(0, 0.1, q.shape), -1.3, 1.3)
        r.control_dofs_force(torch.as_tensor(u, dtype=gs.tc_float, device=gs.device), idx)
        env.scene.step()
        if i >= 5:
            U.append(u)
            S.append(probe.measure()["servo"])
    U, S = np.array(U), np.array(S)
    err = float(np.sqrt(((U - S) ** 2).mean()))
    rms = float(np.sqrt((U ** 2).mean()))
    ok = err < 0.005
    print(f"selftest: rms(u)={rms:.3f} Nm, rms(u − servo)={err:.4f} Nm → {'OK' if ok else 'NG'}")
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sp = p.add_subparsers(dest="cmd", required=True)
    q = sp.add_parser("run")
    q.add_argument("--kp", type=float, nargs="+", default=[25.0, 7.0])
    g = sp.add_parser("getup")
    g.add_argument("--kp", type=float, default=7.0)
    g.add_argument("--seconds", type=float, default=8.0)
    g.add_argument("--reps", type=int, default=2)
    b = sp.add_parser("biped")
    b.add_argument("--seconds", type=float, default=11.0)
    sp.add_parser("summary")
    sp.add_parser("plot")
    sp.add_parser("real")
    sp.add_parser("report")
    sp.add_parser("selftest")
    a = p.parse_args(argv)
    return {"run": cmd_run, "getup": cmd_getup, "biped": cmd_biped, "summary": cmd_summary, "plot": cmd_plot, "real": cmd_real, "report": cmd_report,
            "selftest": cmd_selftest}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
