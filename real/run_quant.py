"""歩行 1 回の記録から、比べる量を出す部品（2026-12-17）。実機（auto_measure・track_video）とシミュに同じ計算を使う。

  - phase_table  : 指令の区間（足踏み → 指令 → 足踏み → 止まるとき）ごとの 前・左・向き の変化。止まるときに付く数度を歩行と分ける
  - command_rate : 指令の区間の速さ（機体の向きの座標の 前・左 [m/s] と旋回 [°/s]）と、指令に対する割合
  - base_to_marker: シミュの胴体の基準点の道を、背中のマーカーの位置の道に直す（旋回では基準点の違いだけで 15 cm ずれて見えるため）
  - flip_split   : 普通の向きと 180° 逆の向きの平均から、機体と一緒に回る成分と、部屋に固定された成分に分ける
  - robot_side   : walk_session の生の記録から、胴体の傾き・関節の追従誤差・歩容周波数・電流・温度・ジャイロの向き

道（traj）は (時刻 [s]、前 [m]、左 [m]、向き [deg]) の列で、時刻 0 が歩き始め、原点と向き 0 が始めの静止の姿勢。
歩くあいだの揺れ（歩容 1 周期 = 0.5 s）は、0.5 s の平均でならしてから区切りの値を読む。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

GAIT_S = 0.5                         # 歩容 1 周期。ならす幅
SETTLE_S = 0.5                       # 指令が変わってから速さを読み始めるまで（walk_analyze と同じ）
MARKER_OFFSET_M = (0.075, 0.0)       # 胴体の基準点から見た背中のマーカーの位置（前 = 頭の側、左）。12/9 のモデルの値


def cmd_name(c) -> str:
    vx, vy, wz = (float(v) for v in c)
    out = []
    if abs(vx) > 1e-6:
        out.append(f"{'前進' if vx > 0 else '後退'} {abs(vx):g} m/s")
    if abs(vy) > 1e-6:
        out.append(f"{'左' if vy > 0 else '右'} {abs(vy):g} m/s")
    if abs(wz) > 1e-6:
        out.append(f"{'左' if wz > 0 else '右'}旋回 {abs(wz):g} rad/s")
    return "・".join(out) or "足踏み"


def main_segment(sched) -> tuple[float, float, np.ndarray]:
    """いちばん長い、0 でない指令の区間 (始め, 終わり, 指令)"""
    t, best = 0.0, None
    for c, sec in sched:
        if np.abs(c).max() > 1e-6 and (best is None or sec > best[1] - best[0]):
            best = (t, t + sec, np.asarray(c, float))
        t += sec
    if best is None:
        raise ValueError("足踏みだけの指令")
    return best


def _clean(tj) -> np.ndarray:
    tj = np.asarray(tj, float)
    return tj[np.isfinite(tj).all(1)]


def _mean(tj: np.ndarray, a: float, b: float) -> np.ndarray:
    """a〜b 秒の平均（フレームの間隔のむらによらないよう、0.02 s のます目に直してから）"""
    g = np.clip(np.arange(a, b + 1e-9, 0.02), tj[0, 0], tj[-1, 0])
    return np.array([np.interp(g, tj[:, 0], tj[:, k]).mean() for k in (1, 2, 3)])


def phase_table(traj, sched, end=None) -> list[dict]:
    """区間ごとの変化。end = 止まったあとの静止の (前, 左, 向き)。シミュは止まる動作がないので None（最後の行を出さない）"""
    tj = _clean(traj)
    edges = np.r_[0.0, np.cumsum([s for _, s in sched])]
    pts = [np.zeros(3)]
    for k, e in enumerate(edges[1:], 1):
        pts.append(_mean(tj, e - GAIT_S, e) if k == len(edges) - 1 else _mean(tj, e - GAIT_S / 2, e + GAIT_S / 2))
    rows = [("" if c is None else cmd_name(c), float(s), pts[k + 1] - pts[k]) for k, (c, s) in enumerate(sched)]
    if end is not None:
        rows.append(("止まるとき", None, np.asarray(end, float) - pts[-1]))
    return [{"phase": n, "seconds": s, "along_m": round(float(d[0]), 4), "lateral_m": round(float(d[1]), 4), "heading_deg": round(float(d[2]), 2)}
            for n, s, d in rows]


def walk_total(phases: list[dict]) -> dict:
    """歩き始めから指令の列の終わりまで（止まるときを除く）。シミュと比べるのはこの量"""
    w = [p for p in phases if p["phase"] != "止まるとき"]
    return {k: round(sum(p[k] for p in w), 4) for k in ("along_m", "lateral_m", "heading_deg")}


def speed_series(traj, t0: float, t1: float) -> tuple[np.ndarray, np.ndarray]:
    """t0〜t1 の速さの時間変化（12/21、command_rate と同じ式）。0.1 秒の格子で GAIT_S の幅の平均の位置を取り、差分を
    その時の機体の向きから見た前・左の速さ [m/s] と向きの速さ [°/s] に直す。返すのは (時刻（隣り合う格子の中点）, [前, 左, 向き])。"""
    tj = _clean(traj)
    g = np.arange(t0, t1 + 1e-9, 0.1)
    if len(g) < 2:
        return np.zeros(0), np.zeros((0, 3))
    P = np.array([_mean(tj, t - GAIT_S / 2, t + GAIT_S / 2) for t in g])
    psi = np.radians((P[1:, 2] + P[:-1, 2]) / 2)
    d = np.diff(P, axis=0) / np.diff(g)[:, None]
    v = np.c_[np.cos(psi) * d[:, 0] + np.sin(psi) * d[:, 1], -np.sin(psi) * d[:, 0] + np.cos(psi) * d[:, 1], d[:, 2]]
    return (g[1:] + g[:-1]) / 2, v


def command_rate(traj, sched) -> dict:
    """指令の区間の速さ。前・左は、その時の機体の向きから見た速度（学習で指令と比べているのと同じ座標）の平均"""
    a, b, cmd = main_segment(sched)
    _, vs = speed_series(traj, a + SETTLE_S, b - GAIT_S / 2)
    v = vs.mean(0)
    k = int(np.argmax(np.abs(cmd) / np.array([0.3, 0.15, 0.5])))
    c = cmd * np.array([1, 1, 180 / math.pi])
    return {"forward_mps": round(float(v[0]), 4), "left_mps": round(float(v[1]), 4), "yaw_dps": round(float(v[2]), 2),
            "axis": ("forward_mps", "left_mps", "yaw_dps")[k], "command": round(float(c[k]), 3), "ratio": round(float(v[k] / c[k]), 3)}


def base_to_marker(traj, offset=MARKER_OFFSET_M) -> np.ndarray:
    tj = np.array(traj, float)
    c, s = np.cos(np.radians(tj[:, 3])), np.sin(np.radians(tj[:, 3]))
    tj[:, 1] += c * offset[0] - s * offset[1] - offset[0]
    tj[:, 2] += s * offset[0] + c * offset[1] - offset[1]
    return tj


def flip_split(normal, flipped) -> dict | None:
    """同じ指令を、普通の向きから始めた回と 180° 逆の向きから始めた回に分けた値（機体から見た量）。
    床の傾きやコードの引きのように部屋に固定された原因は、機体から見ると逆向きになる:
      普通 = 機体 + 部屋、逆 = 機体 − 部屋 → 機体 = (普通 + 逆)/2、部屋 = (普通 − 逆)/2"""
    a, b = np.asarray(normal, float), np.asarray(flipped, float)
    if len(a) == 0 or len(b) == 0:
        return None
    se = None
    if len(a) > 1 and len(b) > 1:
        se = 0.5 * math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return {"n": [len(a), len(b)], "normal": float(a.mean()), "flipped": float(b.mean()), "body": float((a.mean() + b.mean()) / 2),
            "room": float((a.mean() - b.mean()) / 2), "se": se}


# ---- walk_session の生の記録 -----------------------------------------------------------------------------
def find_raw(t_go: float, folder: Path, after: str | None = None) -> Path | None:
    """t_go_mono が入っている walk_*.npz。単調な時計は PC を再起動すると戻るので、記録の時刻が after（ISO）の前のファイルは見ない"""
    key = "" if not after else after.replace("-", "").replace(":", "").replace("T", "_")[:15]
    for p in sorted(folder.glob("walk_*.npz"), reverse=True):
        if key and p.stem[5:] < key:
            break
        z = np.load(p, allow_pickle=False)
        if "go_marks" in z.files and any(abs(g["t_go_mono"] - t_go) < 0.01 for g in json.loads(str(z["go_marks"]))):
            return p
    return None


def gyro_heading(z, t_a: float, t_b: float) -> tuple[np.ndarray, np.ndarray]:
    """ジャイロを重力の向きのまわりに積分した向き (単調な時計の時刻, deg、左回りが正)"""
    from khr_common.joint_map import JOINT2MERIDIM
    from khr_common.paths import REPO_ROOT
    from real.walk_session import read_meridim
    R = np.array(json.loads((REPO_ROOT / "real" / "calib" / "imu_mount.json").read_text())["r_mount"])
    slots = [JOINT2MERIDIM[str(k)] - 1 for k in z["joint_names"]]
    t = z["t_rx"] + float(z["t_start_mono"])
    k = (t > t_a) & (t < t_b)
    w = []
    for x in z["meridim"][k].astype(np.int64):
        _, om, dn = read_meridim(x, slots, R)
        w.append(-float(om @ dn) / float(np.linalg.norm(dn)))
    t = t[k]
    return t, np.degrees(np.cumsum(np.array(w) * np.diff(t, prepend=t[0])))


def robot_side(path: Path, t_go: float, t_end: float) -> dict:
    from real.servo_tel import TEL_NAMES, cur_amp, decode, tmp_deg
    from real.walk_analyze import seg_metrics, segments
    from real.walk_session import joint_limits
    z = np.load(path, allow_pickle=False)
    names = [str(n) for n in z["joint_names"]]
    tm = z["policy_t_mono"]
    run = z["policy_log"][(tm >= t_go) & (tm <= t_end)]
    out = {"raw": path.name}
    seg = max((s for s in segments(run) if np.abs(s[0]).max() > 1e-6), key=lambda s: len(s[1]), default=None)
    if seg is not None:
        m = seg_metrics(*seg, *joint_limits(names), names)
        out |= {k: m[k] for k in ("roll_mean_deg", "roll_sd_deg", "pitch_mean_deg", "pitch_sd_deg", "joint_err_mean_deg", "joint_err_p95_deg",
                                  "joint_err_max_deg", "joint_err_worst", "gait_freq_hz", "at_limit_pct") if k in m}
        out["gyro_yaw_dps"] = m.get("yaw_rate_mean_dps")
    t, h = gyro_heading(z, t_go - 0.4, t_end + 1.6)
    out["gyro_heading_deg"] = round(float(h[-1]), 2) if len(h) else None
    tr = z["t_rx"] + float(z["t_start_mono"])
    cur, tmp = [], {}
    for x in z["meridim"][(tr >= t_go) & (tr <= t_end)]:
        d = decode(x)
        if d is None:
            continue
        cur.append([np.nan if v is None else abs(cur_amp(v)) for v in d["cur_raw"]])
        if d["tmp"]:
            tmp.setdefault(TEL_NAMES[d["tmp"][0]], []).append(tmp_deg(d["tmp"][1]))
    if cur:
        c = np.array(cur, float)
        out["current_A"] = {n: {"mean": round(float(np.nanmean(c[:, j])), 2), "max": round(float(np.nanmax(c[:, j])), 2)}
                            for j, n in enumerate(TEL_NAMES) if np.isfinite(c[:, j]).any()}
        out["temp_C"] = {n: round(float(np.median(v)), 1) for n, v in tmp.items()}
    return out


def selftest() -> int:
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"  {'OK' if cond else 'NG'} {name}")
    sched = [(np.zeros(3), 2.0), (np.array([0.3, 0, 0]), 4.0), (np.zeros(3), 2.0)]
    t = np.arange(0, 9, 0.04)
    s = np.clip(t - 2, 0, 4)
    sway = np.where(t < 8, np.sin(2 * np.pi * 2 * t), 0)
    psi = 2.0 * s                                                           # 指令中に 2°/s で左へ曲がる
    x = 0.2 * np.sin(np.radians(psi)) / math.radians(2.0)
    y = 0.2 * (1 - np.cos(np.radians(psi))) / math.radians(2.0)
    tj = np.c_[t, x + 0.004 * sway, y + 0.006 * sway, psi + 2 * sway + 6 * np.clip(t - 8, 0, 1)]
    ph = phase_table(tj, sched, end=(x[-1], y[-1], 14.0))
    check(f"区間ごと: 指令で {ph[1]['heading_deg']}°（正しくは 8）、止まるときに {ph[3]['heading_deg']}°（正しくは 6）",
          abs(ph[1]["heading_deg"] - 8) < 0.4 and abs(ph[3]["heading_deg"] - 6) < 0.4)
    check("区間の合計が、始めと終わりの差になる", abs(sum(p["heading_deg"] for p in ph) - 14) < 0.05)
    r = command_rate(tj, sched)
    check(f"速さ {r['forward_mps']} m/s（正しくは 0.2）・横 {r['left_mps']}・{r['yaw_dps']}°/s（正しくは 2）・指令の {r['ratio']}",
          abs(r["forward_mps"] - 0.2) < 0.003 and abs(r["left_mps"]) < 0.003 and abs(r["yaw_dps"] - 2) < 0.1 and r["axis"] == "forward_mps")
    m = base_to_marker([[0, 0, 0, 0], [1, 0, 0, 180]])
    check(f"その場で 180° 回ると、マーカーは後ろへ 15 cm: {m[1, 1:3].round(3).tolist()}", np.allclose(m[1, 1:3], [-0.15, 0]) and np.allclose(m[0, 1:3], 0))
    f = flip_split([0.02, 0.03, 0.04], [-0.07, -0.09])
    check(f"逆向きとの比べ: 機体 {f['body']:+.3f}（正しくは −0.025）・部屋 {f['room']:+.3f}（正しくは +0.055）", np.allclose([f["body"], f["room"]], [-0.025, 0.055]))
    print(f"run_quant selftest: {'OK' if ok else 'NG'}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(selftest())
