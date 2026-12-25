"""本番の各回の歩行ログ（walk_*.npz の policy_log）から、指令の区間の歩き方の量を出す（2026-12-24）。

後退の速さが通しを追うごとに上がった件で、歩き方そのものが変わったか（関節の振れ幅・目標との差・行動の大きさ・胴体の傾き）を見る。
読むだけで、記録は書き換えない。

policy_log の 1 行（real/walk_session.py 441 行）: [go からの秒, q(22), 目標(22), 角速度(3), 重力の向き(3), 指令(3), 行動(22), heading, tilt]

    python experiments/real/20261224_backward/walklog_features.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
RAW = ROOT / "real/data/raw"
LOGS = ["walk_20261223_235725", "walk_20261224_000125", "walk_20261224_001358", "walk_20261224_002419", "walk_20261224_004226"]
N = 22


def spearman(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    rx, ry = np.argsort(np.argsort(x)), np.argsort(np.argsort(y))
    return float(np.corrcoef(rx, ry)[0, 1])


def main() -> int:
    trend = json.load(open(OUT / "backward_trend.json"))
    runs = {}
    auto = ROOT / "experiments/real/20261223_auto"
    for sess, d in [("本体", auto), ("part2", auto / "part2"), ("part3", auto / "part3"), ("part4", auto / "part4_fwdflip"), ("part5", auto / "part5")]:
        for line in (d / "runs.jsonl").read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if "t_go_mono" in r:
                    runs[(sess, r["k"])] = r
    segs = []
    names = None
    for f in LOGS:
        z = np.load(RAW / f"{f}.npz", allow_pickle=True)
        names = [str(n) for n in z["joint_names"]]
        segs.append((z["policy_log"], z["policy_t_mono"]))
    idx = {n: i for i, n in enumerate(names)}
    rows = []
    for t in trend:
        r = runs.get((t["sess"], t["k"]))
        if r is None:
            continue
        hit = None
        for L, tm in segs:
            s = (tm >= r["t_go_mono"] + 2.5) & (tm <= r["t_go_mono"] + 8.5)   # 指令の区間（go の 2 s 後から）の端を 0.5 s ずつ除く
            if s.sum() > 100:
                hit = L[s]
                break
        if hit is None:
            continue
        q, tgt = hit[:, 1:1 + N], hit[:, 1 + N:1 + 2 * N]
        w, down = hit[:, 1 + 2 * N:4 + 2 * N], hit[:, 4 + 2 * N:7 + 2 * N]
        act = hit[:, 10 + 2 * N:10 + 3 * N]
        tilt = hit[:, -1]

        def amp(j):  # 振れ幅（5〜95 % 点の幅）[°]
            v = np.degrees(q[:, idx[j]])
            return float(np.percentile(v, 95) - np.percentile(v, 5))

        def tamp(j):  # 目標関節角の振れ幅 [°]
            v = np.degrees(tgt[:, idx[j]])
            return float(np.percentile(v, 95) - np.percentile(v, 5))

        legs = ["l_hip_pitch", "r_hip_pitch", "l_knee_pitch", "r_knee_pitch"]
        arms = ["l_shoulder_pitch", "r_shoulder_pitch", "l_elbow_pitch", "r_elbow_pitch"]
        err = np.degrees(tgt - q)
        rows.append({**{k: t[k] for k in ("sess", "k", "dir", "flip", "rate", "min")},
                     "n": int(len(hit)),
                     "leg_amp_deg": float(np.mean([amp(j) for j in legs])),
                     "leg_tgt_amp_deg": float(np.mean([tamp(j) for j in legs])),
                     "arm_amp_deg": float(np.mean([amp(j) for j in arms])),
                     "leg_err_rms_deg": float(np.sqrt(np.mean(err[:, [idx[j] for j in legs]] ** 2))),
                     "arm_err_rms_deg": float(np.sqrt(np.mean(err[:, [idx[j] for j in arms]] ** 2))),
                     "act_rms": float(np.sqrt(np.mean(act ** 2))),
                     "yaw_rate_sd_dps": float(np.degrees(np.std(w[:, 2]))),
                     "tilt_mean_deg": float(np.degrees(np.mean(tilt))) if np.nanmax(np.abs(tilt)) < 3.2 else float(np.mean(tilt)),
                     "down_x_mean": float(np.mean(down[:, 0]))})
    keys = ["leg_amp_deg", "leg_tgt_amp_deg", "arm_amp_deg", "leg_err_rms_deg", "arm_err_rms_deg", "act_rms", "yaw_rate_sd_dps", "tilt_mean_deg"]
    lines = ["# 歩行ログから見た歩き方の量（指令の区間 2.5〜8.5 s、有効な回）", ""]
    lines.append("各方向で、速さの大きさと各量の Spearman の順位相関（上）と、時刻との順位相関（下）。")
    lines.append("")
    lines.append("| 方向 | n | " + " | ".join(keys) + " |")
    lines.append("|---|---|" + "---|" * len(keys))
    for d in ["forward", "backward", "left", "right", "turn_left", "turn_right"]:
        rr = [r for r in rows if r["dir"] == d]
        if len(rr) < 4:
            continue
        sp = np.abs([r["rate"] for r in rr])
        tm = [r["min"] for r in rr]
        lines.append(f"| {d} 速さと | {len(rr)} | " + " | ".join(f"{spearman([r[k] for r in rr], sp):+.2f}" for k in keys) + " |")
        lines.append(f"| {d} 時刻と | {len(rr)} | " + " | ".join(f"{spearman([r[k] for r in rr], tm):+.2f}" for k in keys) + " |")
    lines.append("")
    lines.append("## 後退の回ごと")
    lines.append("")
    lines.append("| 通し | 回 | 逆向き | 速さ [m/s] | " + " | ".join(keys) + " |")
    lines.append("|---|---|---|---|" + "---|" * len(keys))
    for r in sorted([r for r in rows if r["dir"] == "backward"], key=lambda r: r["min"]):
        lines.append(f"| {r['sess']} | {r['k']} | {'逆' if r['flip'] else ''} | {abs(r['rate']):.3f} | " + " | ".join(f"{r[k]:.2f}" for k in keys) + " |")
    txt = "\n".join(lines) + "\n"
    (OUT / "walklog_features.md").write_text(txt)
    json.dump(rows, open(OUT / "walklog_features.json", "w"), ensure_ascii=False, indent=1)
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
