"""「速度追従誤差」（env の _reward_drift）を前後・左右・旋回の成分に分けて測る（2026-12-23、卒論 v20 の指摘 C7）。

_reward_drift = vx_err² + vy_err² + yaw_drift_weight · wz_err²（khr_quad_env21.py、歩行座標系、瞬間の値）。
学習の記録には合計しか無いので、既存の方策を学習なしで動かし、方向ごとに各成分の平均を測る。
測定の条件は khr_quad_eval_metrics.py と同じ（観測ノイズとドメインランダム化を切り、関節の原点オフセットだけ体ごとに与える。
128 体・12 s のうち最初の 2 s を捨てる・測定の乱数種 0〜2 の 3 反復）。転倒でリセットされた体は、その周期の値をそのまま含む（転倒の数も出す）。

使い方（リポジトリの直下から）:
    python quad/khr_quad_drift_components.py -e khr-quadruped31-s1 -o experiments/thesis_review_v21/drift_components_v31_s1.json
"""

import argparse
import copy
import importlib
import json
import os
import pickle
import random

import numpy as np
import torch

DIRECTIONS = {  # 名前: (vx, vy, wz)。左右と旋回の正は左
    "fwd": (0.3, 0.0, 0.0),
    "back": (-0.3, 0.0, 0.0),
    "strafeL": (0.0, 0.15, 0.0),
    "strafeR": (0.0, -0.15, 0.0),
    "turnL": (0.0, 0.0, 0.5),
    "turnR": (0.0, 0.0, -0.5),
}


def measure(exp_name, env_module, ckpt, num_robots, seconds, warmup_s, cmd, rng_seed):
    import genesis as gs
    from rsl_rl.runners import OnPolicyRunner

    KHRQuadEnv = getattr(importlib.import_module(env_module), "KHRQuadEnv")
    log_dir = f"logs/{exp_name}"
    env_cfg, obs_cfg, reward_cfg, command_cfg, train_cfg = pickle.load(open(os.path.join(log_dir, "cfgs.pkl"), "rb"))
    yaw_w = float(reward_cfg.get("yaw_drift_weight", 1.0))
    drift_scale = float(reward_cfg["reward_scales"].get("drift", 0.0))  # dt を掛ける前の重み
    # 条件は khr_quad_eval_metrics.measure と同じ（個体差あり）
    reward_cfg["reward_scales"] = {}
    obs_cfg["add_noise"] = False
    for k in ("randomize_friction", "randomize_base_mass", "randomize_com", "randomize_kp"):
        env_cfg[k] = False
    env_cfg["randomize_joint_offset"] = True
    torch.manual_seed(rng_seed)
    torch.cuda.manual_seed_all(rng_seed)
    np.random.seed(rng_seed)
    random.seed(rng_seed)
    env = KHRQuadEnv(num_robots, env_cfg, obs_cfg, reward_cfg, command_cfg, show_viewer=False)
    zero = torch.zeros(3, dtype=gs.tc_float, device=gs.device)
    env.commands_limits = (zero, zero)
    runner = OnPolicyRunner(env, copy.deepcopy(train_cfg), log_dir, device=gs.device)
    runner.load(os.path.join(log_dir, f"model_{ckpt}.pt"))
    policy = runner.get_inference_policy(device=gs.device)

    cmd_t = torch.tensor([list(cmd)] * num_robots, dtype=gs.tc_float, device=gs.device)
    obs = env.reset()
    env.commands[:] = cmd_t
    n_steps = int(round(seconds / env.dt))
    n_warm = int(round(warmup_s / env.dt))
    acc = {k: torch.zeros((), dtype=torch.float64, device=gs.device) for k in ("vx2", "vy2", "wz2w")}
    falls = torch.zeros((), dtype=torch.long, device=gs.device)
    n = 0
    with torch.no_grad():
        for i in range(n_steps):
            env.commands[:] = cmd_t
            obs, _, dones, _ = env.step(policy(obs))
            env.commands[:] = cmd_t
            if i < n_warm:
                continue
            # _reward_drift と同じ式（commands は固定した指令）
            acc["vx2"] += ((env.loco_lin_vel[:, 0] - cmd_t[:, 0]) ** 2).mean()
            acc["vy2"] += ((env.loco_lin_vel[:, 1] - cmd_t[:, 1]) ** 2).mean()
            acc["wz2w"] += (yaw_w * (env.loco_ang_vel[:, 2] - cmd_t[:, 2]) ** 2).mean()
            falls += dones.sum()
            n += 1
    out = {k: float(v.item() / n) for k, v in acc.items()}
    out["total"] = out["vx2"] + out["vy2"] + out["wz2w"]
    out["falls"] = int(falls.item())
    out["yaw_drift_weight"] = yaw_w
    out["drift_scale"] = drift_scale
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-e", "--exp_name", required=True)
    ap.add_argument("--env", default="khr_quad_env21")
    ap.add_argument("--ckpt", type=int, default=3999)
    ap.add_argument("-n", "--num_robots", type=int, default=128)
    ap.add_argument("-t", "--seconds", type=float, default=12.0)
    ap.add_argument("--warmup", type=float, default=2.0)
    ap.add_argument("-r", "--repeats", type=int, default=3)
    ap.add_argument("--dirs", nargs="*", default=list(DIRECTIONS))
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args()

    import genesis as gs
    gs.init(backend=gs.gpu, seed=0)
    result = {"exp_name": args.exp_name, "env_module": args.env, "ckpt": args.ckpt, "num_robots": args.num_robots,
              "measure_seconds": args.seconds - args.warmup, "repeats": args.repeats, "condition": "with_offset",
              "formula": "drift = vx_err^2 + vy_err^2 + yaw_drift_weight * wz_err^2（歩行座標系、瞬間の値）", "dirs": {}}
    for d in args.dirs:
        runs = [measure(args.exp_name, args.env, args.ckpt, args.num_robots, args.seconds, args.warmup, DIRECTIONS[d], r)
                for r in range(args.repeats)]
        agg = {"command": list(DIRECTIONS[d])}
        for k in ("vx2", "vy2", "wz2w", "total", "falls"):
            vals = [r[k] for r in runs]
            agg[k] = float(np.mean(vals))
            agg[k + "__sd"] = float(np.std(vals))
            agg[k + "__runs"] = vals
        agg["yaw_drift_weight"] = runs[0]["yaw_drift_weight"]
        agg["drift_scale"] = runs[0]["drift_scale"]
        result["dirs"][d] = agg
        print(d, {k: round(agg[k], 5) for k in ("vx2", "vy2", "wz2w", "total", "falls")}, flush=True)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print("->", args.out)


if __name__ == "__main__":
    main()
