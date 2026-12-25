"""後退の速さが通しを追うごとに上がった件（12/23〜24 の本番）を、記録にある量と並べて調べる（2026-12-24）。

読むだけで、記録は書き換えない。どの方向でも同じ表を出し、後退だけに起きたことかを見る。

    python experiments/real/20261224_backward/backward_trend.py

並べる量（どれも runs.jsonl・cable_motion.json・accel_by_run.json にあるもの）:
  時刻、逆向きか、始めの位置（床の座標、カメラの真下が原点）と向き、指令の区間の速さ（rate）、
  向きの変化、関節の追従（go ごとの点検の ratio_med: 目標の動きに対する実際の動きの比）、
  ケーブルの動き（遠く・近く）、方策に入れた重力の向き（頭の上がり）
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
AUTO = ROOT / "experiments/real/20261223_auto"
SESSIONS = [("本体", AUTO), ("part2", AUTO / "part2"), ("part3", AUTO / "part3"), ("part4", AUTO / "part4_fwdflip"), ("part5", AUTO / "part5")]
LEG_PITCH = ["l_hip_pitch", "r_hip_pitch", "l_knee_pitch", "r_knee_pitch", "l_ankle_pitch", "r_ankle_pitch"]
ARM_PITCH = ["l_shoulder_pitch", "r_shoulder_pitch", "l_elbow_pitch", "r_elbow_pitch"]
OUT = Path(__file__).resolve().parent


def spearman(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 4:
        return None, len(x)
    rx, ry = np.argsort(np.argsort(x)), np.argsort(np.argsort(y))
    return float(np.corrcoef(rx, ry)[0, 1]), len(x)


def perm_p(x, y, n=20000, seed=0):
    """Spearman の両側の並べ替えの p 値（小さい n 向け）。"""
    r0, m = spearman(x, y)
    if r0 is None:
        return None
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    rng = np.random.default_rng(seed)
    rx = np.argsort(np.argsort(x))
    cnt = 0
    for _ in range(n):
        ry = np.argsort(np.argsort(rng.permutation(y)))
        if abs(np.corrcoef(rx, ry)[0, 1]) >= abs(r0) - 1e-12:
            cnt += 1
    return cnt / n


def main() -> int:
    cable = {(c["sess"], c["k"]): c for c in json.load(open(ROOT / "experiments/real/20261224_cable/cable_motion.json"))}
    accel = {}
    for a in json.load(open(AUTO / "accel_by_run.json")):
        s = {"20261223_auto": "本体"}.get(a["session"], a["session"])
        accel[(s, a["k"])] = a
    rows = []
    t_first = None
    for sess, d in SESSIONS:
        for line in (d / "runs.jsonl").read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("result") != "有効" or not r.get("rate"):
                continue
            t = datetime.fromisoformat(r["time"])
            t_first = t if t_first is None or t < t_first else t_first
            tr = (r.get("go_check") or {}).get("track") or {}
            med = tr.get("ratio_med") or {}
            c = cable.get((sess, r["k"]), {})
            a = accel.get((sess, r["k"]), {})
            rate = r["rate"]
            rows.append({
                "sess": sess, "k": r["k"], "dir": r["dir"], "time": t, "flip": bool(r.get("flip")),
                "x0": r["p0"][0], "y0": r["p0"][1], "psi0_deg": float(np.degrees(r["p0"][2])),
                "rate": rate[rate["axis"]], "axis": rate["axis"], "ratio": rate["ratio"],
                "heading": r.get("heading_change_deg"),
                "leg_follow": float(np.mean([med[j] for j in LEG_PITCH if j in med])) if med else np.nan,
                "arm_follow": float(np.mean([med[j] for j in ARM_PITCH if j in med])) if med else np.nan,
                "stance_err": r.get("stance_err_deg"),
                "cam_shift": r.get("cam_shift_mm"),
                "far_cm": c.get("far_max_cm", np.nan), "near_cm": c.get("near_max_cm", np.nan),
                "head_up": a.get("grav_head_up_deg", np.nan),
            })
    for r in rows:
        r["min"] = (r["time"] - t_first).total_seconds() / 60.0

    lines = ["# 後退の速さの上がり方と、記録にある量（12/23〜24 の本番、有効な回）", ""]
    lines.append("各方向で、時刻（最初の有効な回からの分）と各量の Spearman の順位相関（並べ替えの両側 p）。")
    lines.append("速さは指令の軸の向きの値（後退と右と右旋回は負）なので、相関は大きさ（絶対値）で取る。")
    lines.append("")
    keys = [("min", "時刻"), ("leg_follow", "脚のピッチの追従"), ("arm_follow", "腕のピッチの追従"), ("x0", "始めの x"), ("y0", "始めの y"),
            ("far_cm", "ケーブル 遠く"), ("near_cm", "ケーブル 近く"), ("head_up", "頭の上がり"), ("stance_err", "姿勢の差")]
    lines.append("| 方向 | n | " + " | ".join(n for _, n in keys) + " |")
    lines.append("|---|---|" + "---|" * len(keys))
    for d in ["forward", "backward", "left", "right", "turn_left", "turn_right"]:
        rr = [r for r in rows if r["dir"] == d]
        sp = np.abs([r["rate"] for r in rr])
        cells = []
        for k, _ in keys:
            v = [r[k] if r[k] is not None else np.nan for r in rr]
            rho, m = spearman(v, sp)
            if rho is None:
                cells.append("―")
            else:
                cells.append(f"{rho:+.2f}（p {perm_p(v, sp):.2f}，n {m}）")
        lines.append(f"| {d} | {len(rr)} | " + " | ".join(cells) + " |")
    lines.append("")
    for d in ["backward", "forward"]:
        lines.append(f"## {d} の回ごと")
        lines.append("")
        lines.append("| 通し | 回 | 時刻 | 逆向き | 速さ [m/s] | 向きの変化 [°] | 始めの x, y [m] | 脚の追従 | 腕の追従 | ケーブル 遠く・近く [cm] | 頭の上がり [°] |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
        for r in sorted([r for r in rows if r["dir"] == d], key=lambda r: r["time"]):
            lines.append(f"| {r['sess']} | {r['k']} | {r['time']:%H:%M} | {'逆' if r['flip'] else ''} | {abs(r['rate']):.3f} | {r['heading']:+.1f} | "
                         f"{r['x0']:+.2f}, {r['y0']:+.2f} | {r['leg_follow']:.2f} | {r['arm_follow']:.2f} | "
                         f"{r['far_cm']:.0f}・{r['near_cm']:.0f} | {r['head_up']:.1f} |")
        lines.append("")
    txt = "\n".join(lines) + "\n"
    (OUT / "backward_trend.md").write_text(txt)
    json.dump([{**r, "time": r["time"].isoformat()} for r in rows], open(OUT / "backward_trend.json", "w"), ensure_ascii=False, indent=1)
    print(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
