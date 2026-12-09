"""測定の自動化（2026-12-09）: 機体が自分で始めの位置へ戻れるかを、学習環境で実機の方策（v31 シード 2）を閉ループで動かして確かめる。

本人の依頼（12/9）「マーカーの位置等に合わせて自分で初期位置に移動する感じにしたい」。戻る制御は real/auto_return.py の ReturnCtrl
（実機の進行でも同じものを使う）。カメラは遅れ・とびとびの更新・ノイズを入れて模す（--lat-s・--cam-hz・--noise-mm・--noise-deg）。
1 回の戻りの終わりは実機の serve と同じく、1 秒かけて初期姿勢へ戻して保持し、そのあとの位置と向きを「次の回の始めの位置」として測る。

  python -m sysid.return_sim sweep --kp 0.4 --out experiments/real/auto_measure/return_sim_kp10.json
      # 目標の 8 通り（長い戻り・短い直し・その場で 90°・旋回のあとの巻き戻しなど）を同時に動かす
  DISPLAY=:1 python -m sysid.return_sim video --kp 0.4 --out media/videos/auto_measure/return_sim_kp10.mp4
      # 上から見た動画（高さ 1.6 m のカメラ）: 始めの位置へ → 前進 → 戻る → 横向きへ → 左 → 戻る → 旋回の位置へ → 左旋回 → 戻る

座標: 世界の x が始めの前、y が左。向きは胴体の前（base の z 軸）の水平の向きで、連続の角度にして渡す。乱数化なし、CPU。
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np

from khr_common.paths import REPO_ROOT, chdir_repo_root

chdir_repo_root()
from real.auto_return import ReturnCfg, ReturnCtrl, unwrap_step  # noqa: E402
from real.walk_session import ObsBuilder, joint_limits, load_policy  # noqa: E402
from sysid.closed_loop import DT, BatchObs, make_env  # noqa: E402

EXP, CKPT = "khr-quadruped31-s2", 3999
KP_NOM = 25.0
FFMPEG = str(Path.home() / ".local" / "bin" / "ffmpeg")


def heading(quat: np.ndarray) -> np.ndarray:
    """(B, 4) の四元数 (w, x, y, z) → 胴体の前（base の z 軸）の水平の向き [rad]"""
    w, x, y, z = quat.T
    return np.arctan2(2 * (y * z - w * x), 2 * (x * z + w * y))


def parse_schedule(text: str) -> list[tuple[np.ndarray, float]]:
    out = []
    for item in text.split(","):
        c, s = item.split(":")
        v = [float(x) for x in c.split("/")] + [0.0, 0.0]
        out.append((np.array(v[:3]), float(s)))
    return out


class Sim:
    def __init__(self, B: int, kp_scale: float, a, camera: bool = False):
        import torch
        self.torch = torch
        kw = {"add_camera": True, "camera_res": (1280, 720)} if camera else None
        gs, env, env_cfg, obs_cfg, reward_cfg = make_env(B, EXP, env_kw=kw)
        self.gs, self.env, self.B = gs, env, B
        names = list(env_cfg["joint_names"])
        n = len(names)
        if kp_scale != 1.0:
            env.robot.set_dofs_kp([env_cfg["kp"] * kp_scale] * n, env.motors_dof_idx)
        self.t_ = lambda x: torch.as_tensor(np.asarray(x), dtype=gs.tc_float, device=gs.device)
        env.ground.set_friction(0.01)                     # closed_loop.run と同じ（機体の摩擦 0.5 で決める）
        nl = env.robot.n_links
        env.robot.set_friction_ratio(self.t_([[1.0] * nl] * B), range(nl), None)
        self.pol, _, _, _ = load_policy(EXP, CKPT)
        self.ob = ObsBuilder(env_cfg, obs_cfg, reward_cfg)
        self.bo = BatchObs(self.ob, B)
        self.lo, self.hi = joint_limits(names)
        self.scale = env_cfg["action_scale"]
        env.reset()
        self.t = 0.0
        self.k = 0
        self.psi_u = [None] * B
        self.true_hist: list[np.ndarray] = []            # (B, 3) 本当の位置と向き（カメラの遅れを模すため）
        self.obs_pose = None
        self.rng = np.random.default_rng(0)
        self.a = a
        self.fell = np.zeros(B, bool)
        self.target = np.repeat(self.ob.default[None], B, 0)
        self.frames: list[np.ndarray] = []
        self.on_frame = None
        self.bo.reset(self._sensed()[0])

    def _sensed(self):
        e = self.env
        q = e.dof_pos.cpu().numpy().astype(np.float64)
        w = e.base_ang_vel.cpu().numpy().astype(np.float64)
        d = e.projected_gravity.cpu().numpy().astype(np.float64)
        return q, w, d

    def true_pose(self) -> np.ndarray:
        p = self.env.base_pos.cpu().numpy().astype(np.float64)
        psi = heading(self.env.base_quat.cpu().numpy().astype(np.float64))
        for b in range(self.B):
            self.psi_u[b] = unwrap_step(self.psi_u[b], float(psi[b]))
        return np.column_stack([p[:, 0], p[:, 1], self.psi_u])

    def cam_pose(self) -> np.ndarray:
        """カメラで見た位置と向き: lat_s 遅れ、cam_hz で更新、ノイズ付き"""
        a = self.a
        every = max(1, int(round(1.0 / (a.cam_hz * DT))))
        lag = int(round(a.lat_s / DT))
        if self.obs_pose is None or self.k % every == 0:
            src = self.true_hist[max(0, len(self.true_hist) - 1 - lag)]
            noise = np.column_stack([self.rng.normal(0, a.noise_mm / 1000, (self.B, 2)),
                                     self.rng.normal(0, math.radians(a.noise_deg), self.B)])
            self.obs_pose = src + noise
        return self.obs_pose

    def _advance(self, applied: np.ndarray, cmd_b: np.ndarray):
        e = self.env
        e.commands[:] = self.t_(cmd_b)
        _, _, dones, _ = e.step(self.t_(applied))
        e.commands[:] = self.t_(cmd_b)
        self.fell |= dones.cpu().numpy().astype(bool)
        self.t += DT
        self.k += 1
        self.true_hist.append(self.true_pose())
        if len(self.true_hist) > 200:
            self.true_hist.pop(0)
        if self.on_frame is not None and self.k % 2 == 0:
            self.on_frame(self)

    def policy_step(self, cmd_b: np.ndarray, override: dict | None = None):
        """override: {体の番号: 目標角} — 終わった体は方策でなく初期姿勢への補間を当てる"""
        with self.torch.no_grad():
            from tensordict import TensorDict
            q, w, d = self._sensed()
            obs = self.bo.build(q, w, d, cmd_b)
            td = TensorDict({"policy": self.torch.as_tensor(obs, dtype=self.torch.float32)}, batch_size=[self.B])
            act = self.pol(td).numpy().astype(np.float64)
            self.bo.push_action(act)
            self.target = np.clip(self.ob.default + act * self.scale, self.lo, self.hi)
            for b, tgt in (override or {}).items():
                self.target[b] = tgt
            self._advance((self.target - self.ob.default) / self.scale, cmd_b)

    def go_start(self):
        """walk_session の go と同じく、観測の履歴を今の関節角でやり直す"""
        self.bo.reset(self._sensed()[0])

    def stance(self, sec: float = 1.0, hold: float = 0.0):
        """walk_session と同じく、1 秒かけて初期姿勢へ戻し（余弦の補間）、hold 秒保持する"""
        back_from = self.target.copy()
        n1, n2 = int(round(sec / DT)), int(round(hold / DT))
        for i in range(n1 + n2):
            frac = min(1.0, (i + 1) / n1)
            tgt = back_from + (self.ob.default - back_from) * (0.5 - 0.5 * math.cos(math.pi * frac))
            self.target = tgt
            self._advance((tgt - self.ob.default) / self.scale, np.zeros((self.B, 3)))

    def schedule(self, sched):
        self.go_start()
        for cmd, sec in sched:
            cb = np.repeat(np.asarray(cmd)[None], self.B, 0)
            for _ in range(int(round(sec / DT))):
                self.policy_step(cb)

    def go_to(self, goals: np.ndarray, cfg: ReturnCfg, active: np.ndarray | None = None) -> list[dict]:
        """全員それぞれの目標へ戻る（ReturnCtrl）。終わった体はすぐ 1 秒で初期姿勢へ戻して保持し、全員終わるのを待つ。
        active が False の体は動かさない（初期姿勢のまま）。"""
        self.go_start()
        if not self.true_hist:
            self.true_hist.append(self.true_pose())
        active = np.ones(self.B, bool) if active is None else active
        ctrls = [ReturnCtrl(tuple(g), cfg) for g in goals]
        t0 = self.t
        t_done = [None] * self.B
        path = np.zeros(self.B)
        prev = self.true_hist[-1][:, :2].copy()
        cmd_abs_max = np.zeros((self.B, 3))
        back_from = [None] * self.B
        for b in np.flatnonzero(~active):
            ctrls[b].status, t_done[b], back_from[b] = "skip", 0.0, self.ob.default.copy()
        self.cur_goals, self.cur_ctrls = goals, ctrls
        while True:
            obs = self.cam_pose()
            cmd_b = np.zeros((self.B, 3))
            for b, c in enumerate(ctrls):
                cmd_b[b] = c.update(self.t - t0, tuple(obs[b]))
                if c.status != "running" and t_done[b] is None:
                    t_done[b] = self.t - t0
            cmd_abs_max = np.maximum(cmd_abs_max, np.abs(cmd_b))
            if all(c.status != "running" for c in ctrls):
                break
            # 終わった体は、実機の serve と同じくすぐ 1 秒かけて初期姿勢へ戻して保持する（待つあいだに足踏みで動かないように）
            over = {}
            for b in range(self.B):
                if t_done[b] is not None:
                    if back_from[b] is None:
                        back_from[b] = self.target[b].copy()
                    frac = min(1.0, (self.t - t0 - t_done[b]) / 1.0)
                    over[b] = back_from[b] + (self.ob.default - back_from[b]) * (0.5 - 0.5 * math.cos(math.pi * frac))
            self.policy_step(cmd_b, over)
            cur = self.true_hist[-1][:, :2]
            path += np.linalg.norm(cur - prev, axis=1)
            prev = cur.copy()
        self.stance(1.0, 0.5)
        fin = self.true_hist[-1]
        out = []
        for b in range(self.B):
            ex, ey, ep = ctrls[b].error(tuple(fin[b]))
            out.append({"goal": [round(float(v), 3) for v in goals[b][:2]] + [round(math.degrees(goals[b][2]), 1)],
                        "status": ctrls[b].status, "t_s": None if t_done[b] is None else round(t_done[b], 2),
                        "err_after_stance_mm": round(1000 * math.hypot(ex, ey), 1),
                        "err_fwd_left_mm": [round(1000 * ex, 1), round(1000 * ey, 1)],
                        "err_yaw_deg": round(math.degrees(ep), 2), "path_m": round(float(path[b]), 2),
                        "cmd_abs_max": [round(float(v), 3) for v in cmd_abs_max[b]], "fell": bool(self.fell[b])})
        return out

    def go_to_iter(self, goals: np.ndarray, cfg: ReturnCfg, tol_m: float, tol_deg: float, rounds: int) -> list[dict]:
        """戻る → 初期姿勢で止まる → カメラで確かめ、外れていればもう一度（rounds 回まで）。実機の進行と同じ手順。"""
        active = np.ones(self.B, bool)
        hist: list[list[dict]] = [[] for _ in range(self.B)]
        for _ in range(rounds):
            res = self.go_to(goals, cfg, active)
            for b in np.flatnonzero(active):
                hist[b].append(res[b])
                r = res[b]
                active[b] = r["status"] == "done" and (r["err_after_stance_mm"] > tol_m * 1000 or abs(r["err_yaw_deg"]) > tol_deg)
            if not active.any():
                break
        out = []
        for b in range(self.B):
            h = hist[b]
            last = h[-1]
            ok = last["status"] == "done" and last["err_after_stance_mm"] <= tol_m * 1000 and abs(last["err_yaw_deg"]) <= tol_deg
            out.append({**last, "ok": ok, "rounds": len(h), "t_total_s": round(sum((r["t_s"] or 0) + 1.5 for r in h), 1),
                        "path_m": round(sum(r["path_m"] for r in h), 2),
                        "per_round": [[r["err_after_stance_mm"], r["err_yaw_deg"]] for r in h]})
        return out


def cfg_from(a) -> ReturnCfg:
    c = ReturnCfg()
    for k in ("k_lin", "k_yaw", "v_min", "w_min", "tol_pos"):
        v = getattr(a, k)
        if v is not None:
            setattr(c, k, v)
    return c


# 目標（始めの位置 = 原点・前 = +x から見た位置と向き）。実際の測定で起こる戻りの形
SWEEP_GOALS = [
    ("前進のあと全部戻る（1.3 m 後ろ・左 0.4 m）", (-1.30, 0.40, 0.0)),
    ("後退のあと全部戻る（1.3 m 前・左 0.4 m）", (1.30, 0.40, 0.0)),
    ("組の順の直し（0.4 m 後ろ・右 0.25 m）", (-0.40, -0.25, 0.0)),
    ("小さい直し（10 cm 前・5 cm 左・5°）", (0.10, 0.05, 5.0)),
    ("横だけの小さい直し（左 8 cm）", (0.0, 0.08, 0.0)),
    ("その場で 90°（横の測定の向き）", (0.0, 0.0, 90.0)),
    ("旋回のあとの巻き戻し（−172°）", (0.0, 0.0, -172.0)),
    ("斜めへ動きながら 90°", (0.60, -0.60, 90.0)),
]


def cmd_sweep(a) -> int:
    goals = np.array([[g[0], g[1], math.radians(g[2])] for _, g in SWEEP_GOALS])
    sim = Sim(len(goals), a.kp / KP_NOM, a)
    sim.schedule([(np.zeros(3), 1.0)])                   # 足踏みで落ち着かせる（go の最初の 0:1 と同じ）
    sim.stance(1.0, 0.5)
    p0 = sim.true_hist[-1].copy()                        # 始めの位置（体ごと）からの相対に目標を置く
    g_abs = np.zeros_like(goals)
    for b in range(len(goals)):
        c, s = math.cos(p0[b, 2]), math.sin(p0[b, 2])
        g_abs[b] = [p0[b, 0] + c * goals[b, 0] - s * goals[b, 1], p0[b, 1] + s * goals[b, 0] + c * goals[b, 1], p0[b, 2] + goals[b, 2]]
    cfg = cfg_from(a)
    res = sim.go_to_iter(g_abs, cfg, a.final_tol_mm / 1000, a.final_tol_deg, a.rounds)
    for (name, _), r in zip(SWEEP_GOALS, res):
        r["name"] = name
    out = {"exp": EXP, "ckpt": CKPT, "kp": a.kp, "camera": {"lat_s": a.lat_s, "hz": a.cam_hz, "noise_mm": a.noise_mm, "noise_deg": a.noise_deg},
           "ctrl": cfg.__dict__, "final_tol": [a.final_tol_mm, a.final_tol_deg], "rounds": a.rounds, "results": res}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    for r in res:
        print(f"{'OK' if r['ok'] else 'NG'} {r['status']:6s} {r['rounds']} 回 {r['t_total_s']:5.1f} s  誤差 {r['err_after_stance_mm']:5.1f} mm"
              f" {r['err_yaw_deg']:+6.2f}°  道 {r['path_m']:.2f} m{'  転倒' if r['fell'] else ''}  {r['name']}  {r['per_round']}")
    return 0


# ---- 動画: 小さな測定の一続き ------------------------------------------------------------------------------
def cmd_video(a) -> int:
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1280, 720
    CAM_H, FOV = 1.6, 43.0                      # 高さ 1.6 m・縦の画角 43°（よくある USB カメラ）
    cx, cy = 0.0, 0.0
    mark_h = 0.20                                # 背中の高さの目安（目標の矢印を描く平面）
    f_px = (H / 2) / math.tan(math.radians(FOV / 2))
    font = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 26)
    ff = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "25",
                           "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", a.out], stdin=subprocess.PIPE)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    sim = Sim(1, a.kp / KP_NOM, a, camera=True)
    sim.env.cam.set_pose(pos=(cx, cy, CAM_H), lookat=(cx, cy, 0.0), up=(0.0, 1.0, 0.0))
    label = {"text": ""}
    trail: list[tuple[float, float]] = []

    def to_px(x, y, z=mark_h):
        s = f_px / (CAM_H - z)
        return W / 2 + s * (x - cx), H / 2 - s * (y - cy)

    def on_frame(s: Sim):
        rgb = s.env.cam.render()[0]
        im = Image.fromarray(np.ascontiguousarray(rgb[..., :3]))
        dr = ImageDraw.Draw(im)
        p = s.true_hist[-1][0]
        trail.append((p[0], p[1]))
        if len(trail) > 1:
            dr.line([to_px(x, y) for x, y in trail[-600:]], fill=(40, 120, 255), width=3)
        g = getattr(s, "cur_goal_draw", None)
        if g is not None:
            u, v = to_px(g[0], g[1])
            du, dv = to_px(g[0] + 0.15 * math.cos(g[2]), g[1] + 0.15 * math.sin(g[2]))
            dr.ellipse([u - 12, v - 12, u + 12, v + 12], outline=(230, 40, 40), width=4)
            dr.line([(u, v), (du, dv)], fill=(230, 40, 40), width=4)
        dr.rectangle([0, 0, W, 44], fill=(255, 255, 255))
        dr.text((14, 6), f"{label['text']}   t = {s.t:5.1f} s   Kp {a.kp:g}（シミュ・上から 1.6 m）", font=font, fill=(0, 0, 0))
        ff.stdin.write(np.asarray(im).tobytes())

    sim.on_frame = on_frame
    cfg = cfg_from(a)
    log = []

    def goto(name, g):
        label["text"] = f"自動で戻る: {name}"
        gg = np.array([[g[0], g[1], math.radians(g[2])]])
        sim.cur_goal_draw = gg[0]
        r = sim.go_to_iter(gg, cfg, a.final_tol_mm / 1000, a.final_tol_deg, a.rounds)[0]
        r["name"] = name
        log.append(r)
        print(f"[戻る] {name}: {r['status']} {r['t_s']} s 誤差 {r['err_after_stance_mm']} mm {r['err_yaw_deg']}°", flush=True)

    def run(name, sched):
        label["text"] = f"測定の回: {name}（{sched}）"
        sim.cur_goal_draw = None
        p0 = sim.true_hist[-1][0].copy() if sim.true_hist else None
        sim.schedule(parse_schedule(sched))
        sim.stance(1.0, 0.5)
        p1 = sim.true_hist[-1][0]
        log.append({"name": name, "schedule": sched, "start": p0.round(3).tolist(), "end": p1.round(3).tolist()})
        print(f"[測定] {name}: {p0.round(3)} → {p1.round(3)}", flush=True)

    label["text"] = "始め"
    sim.schedule([(np.zeros(3), 0.5)])
    sim.stance(1.0, 0.5)
    S_FWD, S_LAT, S_TURN = (-0.60, 0.15, 0.0), (0.45, 0.0, 90.0), (0.0, 0.0, 0.0)
    goto("前進の始めの位置", S_FWD)
    run("前進", "0:1,0.3:7,0:1")
    goto("前進の始めの位置", S_FWD)
    goto("横の測定の始めの位置（左を向く）", S_LAT)
    run("左", "0:1,0/0.15:8,0:1")
    goto("横の測定の始めの位置", S_LAT)
    goto("旋回の始めの位置（前を向く）", S_TURN)
    run("左旋回", "0:1,0/0/0.5:6,0:1")
    goto("旋回の始めの位置（逆に回ってコードを戻す）", S_TURN)
    ff.stdin.close()
    ff.wait()
    # 記録の JSON は git に入れる側へ（media/videos は git に入れない）
    j = REPO_ROOT / "experiments" / "real" / "auto_measure" / (Path(a.out).stem.replace("return_sim_", "return_sim_video_") + ".json")
    j.parent.mkdir(parents=True, exist_ok=True)
    j.write_text(json.dumps({"kp": a.kp, "ctrl": cfg.__dict__, "log": log}, ensure_ascii=False, indent=1) + "\n")
    print(f"[ok  ] {a.out}（{sim.t:.1f} s 分）、{j}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    for name in ("sweep", "video"):
        s = sp.add_parser(name)
        s.add_argument("--kp", type=float, default=10.0, help="比例ゲイン（学習時 25、実機に近いのは 7〜10）")
        s.add_argument("--out", required=True)
        s.add_argument("--lat-s", type=float, default=0.10, help="カメラの遅れ [s]")
        s.add_argument("--cam-hz", type=float, default=15.0)
        s.add_argument("--noise-mm", type=float, default=2.0)
        s.add_argument("--noise-deg", type=float, default=0.3)
        for k in ("k_lin", "k_yaw", "v_min", "w_min", "tol_pos"):
            s.add_argument("--" + k.replace("_", "-"), dest=k, type=float, default=None)
        s.add_argument("--final-tol-mm", type=float, default=50.0, help="止まったあとの位置の許容（外れたらもう一度）")
        s.add_argument("--final-tol-deg", type=float, default=5.0)
        s.add_argument("--rounds", type=int, default=3)
    a = p.parse_args()
    return {"sweep": cmd_sweep, "video": cmd_video}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
