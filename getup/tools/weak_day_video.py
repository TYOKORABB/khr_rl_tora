"""サーボの剛性が低い条件の比較動画（12/4 のゼミの V5、2026-12-03。12/3 夜に本人の指摘で「サーボが弱い日」を「剛性が低い条件」と言い換え、12/4 に見出しから日付を外した）。

同じ実機の仰向けの始めの姿勢から、3 つを横に並べて 8 秒動かす（シミュ、CPU）:
  左: 今の方策（11/10 の実機で使った getup12-real-s3 model_5997）・比例ゲイン 7（普段の剛性）
  中: 今の方策・比例ゲイン 5（剛性が低い条件。v13 の物差し M1 と同じ条件）
  右: 次の実機の候補（getup13-kpjk-long-s6 model_8995）・比例ゲイン 5

  python -m getup.tools.weak_day_video          # → media/videos/seminar_20261204/V5_weak_day.mp4 と .json（git に入れない）
  python -m getup.tools.weak_day_video --kind kp   # → V6_kp.mp4 と .json（下の「--kind kp」）

--kind kp（12/4、本人「スライド 19 について、比例ゲインによる差を示す映像を作成し切り替えてほしい」）:
  実機で起き上がれなかった原因（比例ゲイン）と対処（目標関節角の範囲）の比較。11/9 の実機と同じ方策
  getup11b-weak-s1 model_4498 を、実機のうつ伏せの初期姿勢（experiments/getup/eval/r3/starts_prone.txt の先頭）から 8 秒:
  左: 比例ゲイン 25・範囲 ±0.05 rad（学習の値。シミュレーションの予測）
  中: 比例ゲイン 7・±0.05 rad（実機の剛性に合わせた値。実機の 11/9 の失敗と同じ形）
  右: 比例ゲイン 7・±0.08 rad（対処。実機は 8/8 で四脚の姿勢）
  条件は run_r3_fit.py（v12_fit_results.md の表）と同じ。数えるのは「8 秒後に四脚の姿勢」（u・全関節 0.3 rad 以内・胴体高。
  接地と角速度は実機で使わないので入れない）で、スライドのグラフと同じ見方。
  12/4 本人「文章が全体的に AI っぽい」を受けて、動画の文字も卒論の用語（シミュレーション・初期姿勢・実行）にし、数字と日本語の間の空白を外した（V5 も作り直した）。

- 始めの姿勢は、結果を見る前に「`experiments/getup/eval/v13/starts_supine_all.txt` の一覧の最初の 1 個」と決めた
  （うまくいく姿勢を選ばないため）。置き方は eval_v13.put_starts と同じ（関節角と重力の向き、推定の高さ + 3 mm）。
- 条件は eval_v13 の M1 と同じ: 全関節で同じ比例ゲイン、ずれの上限は学習の値（0.08 rad）、個体差は学習と同じもの
  （弱さの個体差は入れない）、genesis の乱数の種 0、8 秒。
- 動画は 1 回の例なので、同じ姿勢で 8 回（個体差の乱数が回ごとに違う）動かした成功の数も測り、動画の下に出す。
- カメラは体の斜め前から、胴体の位置だけ追う。CPU で 1 つのプロセスにカメラつきの場面を何度も作ると OpenGL の文脈が
  切れるので、列ごとに別のプロセスで描く（unified/tools/make_reference.py と同じ）。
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
from khr_common.paths import EXPERIMENT_ROOT, LOG_ROOT, REPO_ROOT, chdir_repo_root  # noqa: E402

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
FONT_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
VW, VH, HEAD, FOOT = 640, 360, 96, 48      # 1 列の絵・見出し・下の説明（高さはどれも 8 の倍数）
FPS = 50
SECONDS = 8.0
HOLD_S = 1.5                               # 終わりの絵を止めて見せる長さ
REPS = 8                                   # 成功の数を数える回数（M1 の 1 姿勢あたりの回数と同じ）
OUT = REPO_ROOT / "media" / "videos" / "seminar_20261204"

# 列: (見出し 1 行目, 見出し 2 行目, 実験名, チェックポイント, 比例ゲイン, 目標関節角の範囲 [rad]（None は学習の値）, 2 行目を橙にするか)
KINDS = {
    "weak": dict(
        name="V5_weak_day", tmp="_v5", starts=EXPERIMENT_ROOT / "getup" / "eval" / "v13" / "starts_supine_all.txt", n_starts=17, pose="仰向け",
        columns=[("現在の方策（実機で使用中）", "比例ゲイン7（通常の剛性）", "getup12-real-s3", 5997, 7.0, None, False),
                 ("現在の方策（実機で使用中）", "比例ゲイン5（剛性が低い条件）", "getup12-real-s3", 5997, 5.0, None, True),
                 ("改良した方策", "比例ゲイン5（剛性が低い条件）", "getup13-kpjk-long-s6", 8995, 5.0, None, True)]),
    "kp": dict(
        name="V6_kp", tmp="_v6", starts=EXPERIMENT_ROOT / "getup" / "eval" / "r3" / "starts_prone.txt", n_starts=20, pose="うつ伏せ",
        columns=[("学習時の比例ゲイン", "比例ゲイン25・範囲±0.05 rad", "getup11b-weak-s1", 4498, 25.0, 0.05, False),
                 ("実機の剛性に合わせた比例ゲイン", "比例ゲイン7・範囲±0.05 rad", "getup11b-weak-s1", 4498, 7.0, 0.05, True),
                 ("対処：目標関節角の範囲を拡大", "比例ゲイン7・範囲±0.08 rad", "getup11b-weak-s1", 4498, 7.0, 0.08, True)]),
}


def first_start(kind, n):
    f = KINDS[kind]["starts"].read_text(encoding="utf-8").split()[0]
    r = np.load(Path("real/data/raw/getup_trial") / f)["rows"]
    return f, r[0, 3:3 + n], r[0, 6 + n:9 + n] / np.linalg.norm(r[0, 6 + n:9 + n])


def make_env(kind, col, B, camera):
    """eval_v13.make（kp は run_r3_fit.py）と同じ条件の環境と方策。"""
    import genesis as gs
    from rsl_rl.runners import OnPolicyRunner
    _, _, exp, ck, kp, gap_c, _ = KINDS[kind]["columns"][col]
    env_cfg0, obs_cfg, reward_cfg, train_cfg = pickle.load(open(LOG_ROOT / exp / "cfgs.pkl", "rb"))[:4]
    gap = float(gap_c if gap_c is not None else (env_cfg0["action"].get("gap") or 0.08))
    # 録画は 8 秒の最後の周期で時間切れのリセットが起きないよう少し長くする（数えるほうは eval_v13 と同じ 8 秒）
    cfg = dict(env_cfg0, episode_length_s=SECONDS + (0.1 if camera else 0.0), kp=kp, dr=dict(env_cfg0["dr"]), action=dict(env_cfg0["action"], gap=gap))
    for k in ("torque_scale", "power_budget", "protection", "obs_stale", "kp_range", "weak_mix", "weak_full_frac", "weak_ramp_iters", "power_model"):
        cfg["dr"].pop(k, None)
    Env = importlib.import_module(env_cfg0["env_module"]).GetupEnv
    top = len(env_cfg0["curriculum"]["levels"]) - 1
    kw = {"camera_res": (VW, VH)} if camera else {}
    env = Env(B, cfg, obs_cfg, copy.deepcopy(reward_cfg), eval_mode=True, level=top, **kw)
    rn = OnPolicyRunner(env, copy.deepcopy(train_cfg), None, device=gs.device)
    rn.load(str(LOG_ROOT / exp / f"model_{ck}.pt"), map_location="cpu")
    return env, rn.get_inference_policy(device=gs.device), top, gap


def put_start(kind, env, B):
    """eval_v13.put_starts と同じ置き方で、一覧の最初の姿勢を体 0〜B−1 に置く。"""
    import torch
    from khr_common.height_est import HeightEstimator
    n = env.q_lo.reshape(-1, 22).shape[1]
    f, q0, down = first_start(kind, n)
    lo, hi = env.q_lo.reshape(-1, n)[0].cpu().numpy(), env.q_hi.reshape(-1, n)[0].cpu().numpy()
    qc = np.clip(q0, lo, hi); h = HeightEstimator()(qc, down)[0]
    ax = np.cross(down, [0, 0, -1.0]); s = np.linalg.norm(ax); th = math.atan2(s, float(down @ np.array([0, 0, -1.0])))
    ax = ax / s if s > 1e-9 else np.array([1.0, 0, 0])
    for k in range(B):
        env.bank["pos"][k] = torch.tensor([0.0, 0.0, h + 0.003]); env.bank["quat"][k] = torch.tensor([math.cos(th / 2), *(ax * math.sin(th / 2))], dtype=torch.float32)
        env.bank["q"][k] = torch.tensor(qc, dtype=torch.float32); env.bank["u0"][k] = float(down[0])
    return f, float(down[0])


def end_pose(env):
    """四脚の姿勢の条件（u・全関節 0.3 rad 以内・胴体高。real_repro_sweep の end_pose と同じ）。"""
    s = env.env_cfg["success"]
    return ((env.u > s["u_min"]) & ((env.q - env.q_nom).abs() < s["delta_rad"]).all(1) & (env.h_base >= s["h_thr"])).cpu()


def run_stats(kind, col, out_json):
    chdir_repo_root()
    import genesis as gs
    import torch
    gs.init(backend=gs.cpu, precision="32", logging_level="warning", seed=0, performance_mode=False)
    env, pol, top, gap = make_env(kind, col, REPS, camera=False)
    f, u0 = put_start(kind, env, REPS)
    obs = env.force_reset(torch.arange(REPS, device=gs.device), top)
    succ = torch.zeros(REPS, dtype=torch.bool)
    t_up = [None] * REPS
    with torch.no_grad():
        for i in range(env.max_episode_length - 1):
            obs, _, _, _ = env.step(pol(obs))
            succ |= env.ep_success.cpu()
            for b in range(REPS):
                if t_up[b] is None and float(env.u[b]) > env.env_cfg["success"]["u_min"]:
                    t_up[b] = round((i + 1) * env.dt, 2)
    Path(out_json).write_text(json.dumps({"col": col, "start_file": f, "u0": round(u0, 3), "gap": gap, "reps": REPS,
                                          "success": int(succ.sum()), "end_pose": int(end_pose(env).sum()), "t_up": t_up}, ensure_ascii=False) + "\n", encoding="utf-8")


def run_render(kind, col, out_mp4, out_json):
    chdir_repo_root()
    import genesis as gs
    import torch
    from PIL import Image, ImageDraw, ImageFont
    gs.init(backend=gs.cpu, precision="32", logging_level="warning", seed=0, performance_mode=False)
    env, pol, top, gap = make_env(kind, col, 1, camera=True)
    put_start(kind, env, 1)
    obs = env.force_reset(torch.zeros(1, dtype=torch.long, device=gs.device), top)
    t1, t2, _, _, kp, _, warn = KINDS[kind]["columns"][col]
    fb = ImageFont.truetype(FONT_B, 22, index=0)
    fr = ImageFont.truetype(FONT, 19, index=0)
    import imageio.v2 as iio
    writer = iio.get_writer(out_mp4, fps=FPS, codec="libx264", quality=8, macro_block_size=8)
    u_min = env.env_cfg["success"]["u_min"]
    c_s, t_up, t_ok, t_pose = None, None, None, None
    last = None
    steps = int(round(SECONDS / env.dt))
    with torch.no_grad():
        for i in range(steps + int(round(HOLD_S / env.dt))):
            if i < steps:
                obs, _, _, _ = env.step(pol(obs))
                t = (i + 1) * env.dt
                if t_up is None and float(env.u[0]) > u_min:
                    t_up = t
                if t_ok is None and bool(env.ep_success[0]):
                    t_ok = t
                if t_pose is None and bool(end_pose(env)[0]):
                    t_pose = t
                p = env.base_pos[0].cpu().numpy().astype(float)
                c_s = p.copy() if c_s is None else 0.9 * c_s + 0.1 * p
                env.cam.set_pose(pos=(c_s[0] + 0.62, c_s[1] - 0.62, 0.36), lookat=(c_s[0], c_s[1], 0.08))
                view = Image.fromarray(env.cam.render()[0]).convert("RGB")
                last = view
            else:
                view = last
            fr_img = Image.new("RGB", (VW, HEAD + VH), (250, 250, 248))
            fr_img.paste(view, (0, HEAD))
            d = ImageDraw.Draw(fr_img)
            d.text((14, 6), t1, font=fb, fill=(30, 30, 30))
            d.text((14, 36), t2, font=fr, fill=(190, 80, 20) if warn else (60, 60, 60))
            tt = min(i + 1, steps) * env.dt
            if kind == "weak":
                st = f"{tt:4.1f}秒   寝返り " + (f"{t_up:.1f}秒" if t_up else "－") + "   成功 " + (f"{t_ok:.1f}秒" if t_ok else ("失敗" if i >= steps else "－"))
                ok = t_ok
            else:
                st = f"{tt:4.1f}秒   四脚の姿勢 " + (f"{t_pose:.1f}秒" if t_pose else ("到達せず" if i >= steps else "－"))
                ok = t_pose
            d.text((14, 64), st, font=fr, fill=(20, 120, 50) if ok else ((180, 40, 40) if i >= steps else (60, 60, 60)))
            writer.append_data(np.asarray(fr_img))
    writer.close()
    Path(out_json).write_text(json.dumps({"col": col, "t_up": t_up, "t_success": t_ok, "t_pose": t_pose}, ensure_ascii=False) + "\n", encoding="utf-8")


def compose(kind, parts, stats, renders, out_mp4, start_file):
    """3 列を横につなぎ、下に説明（同じ姿勢で 8 回の成功の数）を足す。"""
    import imageio.v2 as iio
    from PIL import Image, ImageDraw, ImageFont
    readers = [iio.get_reader(p) for p in parts]
    fr = ImageFont.truetype(FONT, 18, index=0)
    K = KINDS[kind]
    key, what = ("success", "成功") if kind == "weak" else ("end_pose", "8秒後に四脚の姿勢")
    cap = (f"シミュレーション。実機で記録した{K['pose']}の初期姿勢（{K['n_starts']}個の一覧の先頭）から8秒。"
           f"同じ初期姿勢で{REPS}回実行し、{what}: 左 {stats[0][key]}/{REPS}、中 {stats[1][key]}/{REPS}、右 {stats[2][key]}/{REPS}")
    writer = iio.get_writer(out_mp4, fps=FPS, codec="libx264", quality=8, macro_block_size=8)
    for frames in zip(*readers):
        img = Image.new("RGB", (3 * VW, HEAD + VH + FOOT), (250, 250, 248))
        for k, f in enumerate(frames):
            img.paste(Image.fromarray(f), (k * VW, 0))
        d = ImageDraw.Draw(img)
        for k in (1, 2):
            d.line([(k * VW, 0), (k * VW, HEAD + VH)], fill=(200, 200, 200), width=2)
        d.text((14, HEAD + VH + 12), cap, font=fr, fill=(40, 40, 40))
        writer.append_data(np.asarray(img))
    writer.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", type=int, default=None, help="（中で使う）列 k の成功の数を数える")
    ap.add_argument("--render", type=int, default=None, help="（中で使う）列 k を描く")
    ap.add_argument("--out", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--kind", choices=sorted(KINDS), default="weak", help="weak = V5（剛性が低い条件）、kp = V6（比例ゲインと目標関節角の範囲）")
    a = ap.parse_args()
    if a.stats is not None:
        return run_stats(a.kind, a.stats, a.json)
    if a.render is not None:
        return run_render(a.kind, a.render, a.out, a.json)
    chdir_repo_root()
    K = KINDS[a.kind]
    COLUMNS = K["columns"]
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / K["tmp"]; tmp.mkdir(exist_ok=True)
    py = [sys.executable, "-m", "getup.tools.weak_day_video", "--kind", a.kind]
    procs = []
    for k in range(len(COLUMNS)):
        procs.append(subprocess.Popen(py + ["--stats", str(k), "--json", str(tmp / f"stats{k}.json")]))
        procs.append(subprocess.Popen(py + ["--render", str(k), "--out", str(tmp / f"col{k}.mp4"), "--json", str(tmp / f"render{k}.json")]))
    for p in procs:
        if p.wait() != 0:
            raise SystemExit(f"失敗: {p.args}")
    stats = [json.loads((tmp / f"stats{k}.json").read_text(encoding="utf-8")) for k in range(len(COLUMNS))]
    renders = [json.loads((tmp / f"render{k}.json").read_text(encoding="utf-8")) for k in range(len(COLUMNS))]
    out = OUT / f"{K['name']}.mp4"
    compose(a.kind, [tmp / f"col{k}.mp4" for k in range(len(COLUMNS))], stats, renders, str(out), stats[0]["start_file"])
    summary = {"start_file": stats[0]["start_file"], "u0": stats[0]["u0"], "seconds": SECONDS,
               "columns": [{"title": f"{c[0]}・{c[1]}", "exp": c[2], "ckpt": c[3], "kp": c[4], "gap": s["gap"], "video": r, "stats": s}
                           for c, r, s in zip(COLUMNS, renders, stats)]}
    (OUT / f"{K['name']}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("→", out)


if __name__ == "__main__":
    main()
