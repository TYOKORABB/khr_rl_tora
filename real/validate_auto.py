"""真上のカメラの精度の確かめ・半自動（2026-12-24）: 機体が線の上の点へ自分で歩いて止まり、本人がテープで印を付け、最後にメジャーで測る。

本人の依頼（12/24）「自動でその位置まで動かしてやってほしい」。real/validate_cam.py は人が印へ置く方法で、こちらはその代わり。
カメラで歩かせて止めるだけでは、カメラが自分を確かめることになるので、本当の位置はテープとメジャーで別に測る:

  1. 機体は auto_measure と同じやり方（real/auto_return.py の ReturnCtrl）で、範囲の真ん中を通る線の上の点へ歩いて止まる。
  2. 止まったら声で知らせる。本人が左手の先の床にテープを貼って番号を書き、resume ファイル（または Enter）で次へ。
     貼る前と後の 1 秒の位置（中央値）を残す。触れて動いたら（3 mm 超）知らせる。
  3. 全部止まったら機体は脱力。本人がテープどうしの距離をメジャーで測る。
  4. report で、テープの距離とカメラの距離を比べる。止まった向きが点ごとに違うと、マーカーの中心と左手の先のずれ o の分だけ
     距離が変わるので、o（機体の向きの座標で前・左、定規の値）とカメラの向きで直す。直さない値も並べる。

  python -m real.validate_auto run --calib real/calib/overhead_cam.json --layout L.json --esp-ip <IP> [--n 3 --spacing 0.5 --rounds 1]
  python -m real.validate_auto report experiments/real/<日付>_validate_auto --dist "1-2:50.1,2-3:49.9,1-3:100.0" --offset 12,8
      # --dist はテープの番号の組と距離 [cm]、--offset は o の前・左 [cm]
  python -m real.validate_auto selftest     # 偽の機体と偽のカメラで通す（テープの距離は偽の機体の本当の位置から作る）

auto_measure・overhead_cam の部品を読み込むだけで、本番のコード（real/ の既存のファイル）は変えない。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
import threading
import time
from pathlib import Path

import numpy as np

from khr_common.paths import REPO_ROOT
from real.auto_measure import Campaign, FakeRobot, PoseTracker, WalkSessionRobot, say, wait_user_factory
from real.overhead_cam import RAW, Camera, FakeCamera, PoseEstimator, apply_from_calib, estimate_layout, synthetic_setup

MOVED_WARN_MM = 3.0


def line_stops(rect, n: int, spacing: float, heading_deg: float, y_off: float) -> list[tuple[float, float, float]]:
    """範囲の真ん中を通り、heading_deg の向きの線の上に n 点（spacing おき）。機体もその向きにする。"""
    x0, x1, y0, y1 = rect
    c = np.array([(x0 + x1) / 2, (y0 + y1) / 2 + y_off])
    psi = math.radians(heading_deg)
    u = np.array([math.cos(psi), math.sin(psi)])
    return [(float(p[0]), float(p[1]), psi) for p in (c + s * u for s in (np.arange(n) - (n - 1) / 2) * spacing)]


def near_turn(psi: float, now: float | None) -> float:
    """目標の向きを、今の連続の角度に近い 360° 違いのものにする（余計に回らない）。"""
    if now is None:
        return psi
    return psi + 2 * math.pi * round((now - psi) / (2 * math.pi))


def still_stats(tr: PoseTracker, seconds: float):
    """今から seconds 秒の中央値と、その間の散らばり（標準偏差 mm・°）。"""
    t0 = time.monotonic()
    time.sleep(seconds)
    w = tr.window(t0, time.monotonic())
    ok = w[~np.isnan(w[:, 1])] if len(w) else w
    if len(ok) < 3:
        return None, None
    med = [float(v) for v in np.median(ok[:, 1:4], axis=0)]
    sd = {"x_mm": float(np.std(ok[:, 1]) * 1000), "y_mm": float(np.std(ok[:, 2]) * 1000), "yaw_deg": float(np.degrees(np.std(ok[:, 3]))), "n": int(len(ok))}
    return med, sd


def run_session(a, robot, cam, est, out_dir: Path, wait_user, say_fn, truth=None) -> list[dict]:
    """truth: 偽の機体のときだけ、テープを貼った瞬間の本当の姿勢を返す関数（selftest 用）。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    tr = PoseTracker(cam, est).start()
    ns = argparse.Namespace(return_timeout_s=a.return_timeout_s, area_margin_m=a.area_margin_m, edge_margin_m=0.10,
                            reposition_rounds=a.reposition_rounds, final_tol_mm=a.final_tol_mm, final_tol_deg=a.final_tol_deg,
                            quiet=a.quiet, schedules=None)
    camp = Campaign(robot, tr, est, ns, out_dir, out_dir, wait_user)
    stops = line_stops(camp.rect, a.n, a.spacing, a.heading_deg, a.y_off)
    meta = {"started": dt.datetime.now().isoformat(timespec="seconds"), "args": {k: v for k, v in vars(a).items() if k not in ("func", "esp_ip")},
            "rect_inner_m": [round(v, 3) for v in camp.rect], "stops_goal": [[round(v, 4) for v in s] for s in stops]}
    (out_dir / "session.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str) + "\n")
    path = out_dir / "stops.jsonl"
    recs: list[dict] = []
    try:
        t = time.monotonic()
        while tr.latest(0.5) is None:
            if time.monotonic() - t > 5.0:
                raise RuntimeError("機体のマーカーが見えません")
            time.sleep(0.05)
        order = [i for r in range(a.rounds) for i in (range(a.n) if r % 2 == 0 else reversed(range(a.n)))]
        for tape_no, i in enumerate(order, start=1):
            gx, gy, gpsi = stops[i]
            r = tr.latest(1.0)
            goal = (gx, gy, near_turn(gpsi, None if r is None else r[3]))
            print(f"[{tape_no}] 点 {i + 1}（{gx:+.3f}, {gy:+.3f} m）へ歩く", flush=True)
            rep = camp.reposition(goal)
            if not rep.get("ok"):
                say_fn(f"点 {i + 1} へ歩けません、{rep.get('reason')}。機体を線の近くに置いて、エンターを押してください")
                if not wait_user(f"点 {i + 1} へ歩けない（{rep.get('reason')}）") or not camp.recover("やり直します"):
                    break
                rep = camp.reposition(goal)
                if not rep.get("ok"):
                    print(f"[{tape_no}] また歩けない（{rep.get('reason')}）。止めます", flush=True)
                    break
            time.sleep(0.5)
            before, sd_b = still_stats(tr, 1.0)
            say_fn(f"テープ {tape_no}。左手の先の床にテープを貼って、{tape_no} と書いてください")
            if not wait_user(f"テープ {tape_no} を貼ったら"):
                break
            true_pose = truth() if truth else None
            after, sd_a = still_stats(tr, 1.0)
            moved = None if (before is None or after is None) else math.hypot(after[0] - before[0], after[1] - before[1]) * 1000
            rec = {"tape": tape_no, "point": i + 1, "goal": [round(v, 4) for v in goal], "time": dt.datetime.now().isoformat(timespec="seconds"),
                   "reposition": rep, "pose_before": before, "pose_after": after, "sd_before": sd_b, "sd_after": sd_a,
                   "moved_mm": None if moved is None else round(moved, 2)}
            if true_pose is not None:
                rec["true_pose"] = [float(v) for v in true_pose]
            recs.append(rec)
            with open(path, "a") as fp:
                fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
            mv = "" if moved is None else f"、貼る前と後の位置の差 {moved:.1f} mm"
            print(f"[{tape_no}] 点 {i + 1}: カメラ ({after[0]:+.4f}, {after[1]:+.4f}) m・{math.degrees(after[2]):+.2f}°{mv}" if after else
                  f"[{tape_no}] 点 {i + 1}: マーカーが見えない", flush=True)
            if moved is not None and moved > MOVED_WARN_MM:
                say_fn(f"テープ {tape_no} のあいだに機体が {moved:.0f} ミリ動きました。記録には残します")
        say_fn("終わりました。テープどうしの距離をメジャーで測ってください")
    finally:
        rows = tr.window(-math.inf, math.inf)
        np.savez_compressed(out_dir / "poses.npz", rows=rows)
        tr.stop()
        meta["ended"] = dt.datetime.now().isoformat(timespec="seconds")
        meta["n_stops"] = len(recs)
        (out_dir / "session.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str) + "\n")
    return recs


def taped_point(pose, off_m) -> np.ndarray:
    """カメラの姿勢（マーカーの中心、向き）から、テープの点（機体の向きの座標で前・左に off_m ずれた点）。"""
    x, y, psi = pose
    c, s = math.cos(psi), math.sin(psi)
    return np.array([x + c * off_m[0] - s * off_m[1], y + s * off_m[0] + c * off_m[1]])


def parse_dist(s: str) -> list[tuple[int, int, float]]:
    out = []
    for part in s.split(","):
        ab, v = part.split(":")
        a_, b_ = ab.split("-")
        out.append((int(a_), int(b_), float(v)))
    return out


def analyze(recs: list[dict], dists: list[tuple[int, int, float]], off_cm: tuple[float, float]) -> dict:
    by = {r["tape"]: r for r in recs if r.get("pose_after")}
    off = (off_cm[0] / 100, off_cm[1] / 100)
    rows = []
    for a_, b_, d_cm in dists:
        if a_ not in by or b_ not in by:
            rows.append({"a": a_, "b": b_, "tape_m": d_cm / 100, "missing": True})
            continue
        pa, pb = by[a_]["pose_after"], by[b_]["pose_after"]
        d0 = float(np.linalg.norm(np.array(pa[:2]) - np.array(pb[:2])))
        d1 = float(np.linalg.norm(taped_point(pa, off) - taped_point(pb, off)))
        dpsi = math.degrees((pb[2] - pa[2] + math.pi) % (2 * math.pi) - math.pi)
        t = d_cm / 100
        rows.append({"a": a_, "b": b_, "tape_m": t, "cam_m": d1, "err_mm": (d1 - t) * 1000, "err_pct": (d1 / t - 1) * 100,
                     "cam_nocorr_m": d0, "err_nocorr_mm": (d0 - t) * 1000, "dpsi_deg": dpsi})
    ok = [r for r in rows if not r.get("missing")]
    noise = [max(r["sd_after"]["x_mm"], r["sd_after"]["y_mm"]) for r in recs if r.get("sd_after")]
    return {"pairs": rows, "max_abs_err_mm": max((abs(r["err_mm"]) for r in ok), default=None),
            "mean_err_pct": float(np.mean([r["err_pct"] for r in ok])) if ok else None,
            "still_noise_max_mm": max(noise, default=None),
            "moved_max_mm": max((r["moved_mm"] for r in recs if r.get("moved_mm") is not None), default=None)}


def report_text(recs, an, meta, dists_s, off_cm) -> str:
    st = ["| テープ | 点 | カメラ x [m] | カメラ y [m] | 向き [°] | 止まっている 1 秒の散らばり x・y [mm] | 貼る前と後の差 [mm] |", "|---|---|---|---|---|---|---|"]
    for r in recs:
        p, sd = r.get("pose_after"), r.get("sd_after") or {}
        if p is None:
            st.append(f"| {r['tape']} | {r['point']} | ― | ― | ― | ― | ― |")
            continue
        st.append(f"| {r['tape']} | {r['point']} | {p[0]:+.4f} | {p[1]:+.4f} | {math.degrees(p[2]):+.2f} | "
                  f"{sd.get('x_mm', math.nan):.2f}・{sd.get('y_mm', math.nan):.2f} | {r.get('moved_mm')} |")
    pr = ["| テープ | テープ | メジャー [m] | カメラ [m] | 差 [mm] | 差 [%] | 直さないとき [mm] | 向きの差 [°] |", "|---|---|---|---|---|---|---|---|"]
    for q in an["pairs"]:
        if q.get("missing"):
            pr.append(f"| {q['a']} | {q['b']} | {q['tape_m']:.3f} | ― | ― | ― | ― | ― |")
            continue
        pr.append(f"| {q['a']} | {q['b']} | {q['tape_m']:.3f} | {q['cam_m']:.4f} | {q['err_mm']:+.1f} | {q['err_pct']:+.2f} | "
                  f"{q['err_nocorr_mm']:+.1f} | {q['dpsi_deg']:+.2f} |")
    return (f"# 真上のカメラの精度の確かめ・半自動（下書き）\n\n`python -m real.validate_auto report` が書いた。\n\n"
            f"- 日時: {meta.get('started', '―')}〜{meta.get('ended', '―')}\n- 点: {meta.get('args', {}).get('n')} 点、"
            f"{meta.get('args', {}).get('spacing')} m おき、{meta.get('args', {}).get('rounds')} 巡\n"
            f"- メジャー: {dists_s}\n- マーカーの中心から左手の先へのずれ o: 前 {off_cm[0]} cm・左 {off_cm[1]} cm（定規）\n\n"
            "## 止まった位置（カメラ）\n\n" + "\n".join(st) + "\n\n"
            "## 距離の正確さ（メジャーとの比べ）\n\nカメラの距離は、テープの点（マーカーの中心から o ずれた点）どうし。"
            "「直さないとき」はマーカーの中心どうし。向きの差が大きい組ほど o の影響が大きい。\n\n" + "\n".join(pr) + "\n\n"
            f"差の最大 {fnum(an['max_abs_err_mm'], 1)} mm、差の平均 {fnum(an['mean_err_pct'], 2)} %。止まっている 1 秒の散らばりの最大 "
            f"{fnum(an['still_noise_max_mm'], 2)} mm、貼る前と後の差の最大 {fnum(an['moved_max_mm'], 1)} mm。\n")


def fnum(v, nd: int) -> str:
    return "―" if v is None else f"{v:.{nd}f}"


def cmd_run(a) -> int:
    calib = json.loads(Path(a.calib).read_text())
    layout = json.loads(Path(a.layout).read_text())
    if a.marker_yaw_deg is not None:
        layout["robot_yaw_offset_deg"] = a.marker_yaw_deg
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(a.out) if a.out else REPO_ROOT / "experiments" / "real" / f"{dt.date.today():%Y%m%d}_validate_auto"
    raw_dir = RAW / f"validate_auto_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "layout.json").write_text(json.dumps(layout, ensure_ascii=False, indent=1) + "\n")
    est = PoseEstimator(calib, layout)
    apply_from_calib(a.dev, calib)
    cam = Camera(a.dev, tuple(calib["size"]), a.fps, record_dir=raw_dir).start()
    robot = WalkSessionRobot(raw_dir / "serve.log", a.exp, a.ckpt, a.max_minutes, a.esp_ip)
    try:
        say("初期姿勢へ動かします", a.quiet)
        if not robot.start():
            raise RuntimeError("serve が初期姿勢になりません（serve.log を見る）")
        run_session(a, robot, cam, est, out_dir, wait_user_factory(out_dir), lambda s: say(s, a.quiet))
    finally:
        robot.shutdown()
        cam.stop()
    print(f"[ok  ] {out_dir}（テープの距離を測って python -m real.validate_auto report {out_dir} --dist ... --offset 前,左）")
    return 0


def cmd_report(a) -> int:
    session = Path(a.session)
    recs = [json.loads(l) for l in (session / "stops.jsonl").read_text().splitlines() if l.strip()]
    meta = json.loads((session / "session.json").read_text())
    off = tuple(float(v) for v in a.offset.split(","))
    an = analyze(recs, parse_dist(a.dist), off)
    txt = report_text(recs, an, meta, a.dist, off)
    (session / "README_draft.md").write_text(txt)
    (session / "analysis.json").write_text(json.dumps({"dist": a.dist, "offset_cm": off, **an}, ensure_ascii=False, indent=1) + "\n")
    print(txt)
    print(f"[ok  ] {session / 'README_draft.md'}")
    return 0


def cmd_selftest(a) -> int:
    import tempfile
    K, R, t, layout, size = synthetic_setup(size=(1280, 720))
    robot = FakeRobot(pose=(-0.3, 0.1, math.radians(20)), seed=3)
    cam = FakeCamera(K, R, t, layout, robot.visible_pose, size=size, fps=15.0)
    lay = estimate_layout([cam.frame(None) for _ in range(8)], K, np.zeros(5), 0.15)
    lay.update(robot_size_m=0.08, robot_height_m=layout["robot_height_m"])
    est = PoseEstimator({"K": K.tolist(), "dist": [0] * 5, "size": list(size)}, lay)
    ns = argparse.Namespace(n=3, spacing=0.4, rounds=2, heading_deg=0.0, y_off=0.0, return_timeout_s=40.0, area_margin_m=0.12,
                            reposition_rounds=3, final_tol_mm=50.0, final_tol_deg=5.0, quiet=True)
    off_true = (0.11, 0.07)                                      # 偽の機体のマーカーの中心から左手の先（前・左 m）
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"  {'OK' if cond else 'NG'} {name}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "session"
        cam.start()
        try:
            recs = run_session(ns, robot, cam, est, out, wait_user=lambda why: (time.sleep(0.2), True)[1], say_fn=lambda s: None,
                               truth=lambda: tuple(robot.p))
        finally:
            cam.stop()
            robot.shutdown()
        check(f"止まった回数 {len(recs)} / {ns.n * ns.rounds}", len(recs) == ns.n * ns.rounds)
        # メジャーの代わり: 偽の機体の本当の姿勢からテープの点を作り、距離を 0.1 cm に丸める（本人の読みの細かさ）
        T = {r["tape"]: taped_point(r["true_pose"], off_true) for r in recs}
        pairs = [(i, i + 1) for i in range(1, len(recs))] + [(1, ns.n)]
        dist = ",".join(f"{i}-{j}:{round(float(np.linalg.norm(T[i] - T[j])) * 100, 1)}" for i, j in pairs)
        an = analyze(recs, parse_dist(dist), (off_true[0] * 100, off_true[1] * 100))
        meta = json.loads((out / "session.json").read_text())
        print(report_text(recs, an, meta, dist, (off_true[0] * 100, off_true[1] * 100)))
        e = [abs(q["err_mm"]) for q in an["pairs"]]
        e0 = [abs(q["err_nocorr_mm"]) for q in an["pairs"]]
        dpsi = [abs(q["dpsi_deg"]) for q in an["pairs"]]
        check(f"o で直した距離の差は最大 {max(e):.1f} mm（5 mm 以内）", max(e) < 5.0)
        check(f"直さない差は最大 {max(e0):.1f} mm（向きの差 最大 {max(dpsi):.1f}°のぶん大きいか同じ）", max(e0) >= max(e) - 0.5)
        an_bad = analyze(recs, parse_dist(dist), (0.0, 0.0))
        check("o を 0 にすると report の差は「直さないとき」と同じ", all(abs(q["err_mm"] - q["err_nocorr_mm"]) < 1e-6 for q in an_bad["pairs"]))
        check("目標の点は 0.4 m おき", abs(np.linalg.norm(np.subtract(meta["stops_goal"][1][:2], meta["stops_goal"][0][:2])) - 0.4) < 1e-6)
    print(f"[selftest] {'OK' if ok else 'NG'}")
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("run")
    s.add_argument("--calib", required=True)
    s.add_argument("--layout", required=True)
    s.add_argument("--marker-yaw-deg", type=float, default=None)
    s.add_argument("--esp-ip", default=None)
    s.add_argument("--dev", default="/dev/video0")
    s.add_argument("--fps", type=int, default=30)
    s.add_argument("--out", default=None, help="既定 experiments/real/<日付>_validate_auto")
    s.add_argument("--exp", default="khr-quadruped31-s2")
    s.add_argument("--ckpt", type=int, default=3999)
    s.add_argument("--n", type=int, default=3, help="線の上の点の数")
    s.add_argument("--spacing", type=float, default=0.5, help="点の間隔 [m]")
    s.add_argument("--rounds", type=int, default=1, help="線を往復する回数（2 巡目は逆の順）")
    s.add_argument("--heading-deg", type=float, default=0.0, help="線と機体の向き（床の x 軸から左回り）")
    s.add_argument("--y-off", type=float, default=0.0, help="線を範囲の真ん中から左へずらす [m]")
    s.add_argument("--return-timeout-s", type=float, default=40.0)
    s.add_argument("--area-margin-m", type=float, default=0.15)
    s.add_argument("--reposition-rounds", type=int, default=3)
    s.add_argument("--final-tol-mm", type=float, default=30.0)
    s.add_argument("--final-tol-deg", type=float, default=3.0)
    s.add_argument("--max-minutes", type=float, default=15.0)
    s.add_argument("--quiet", action="store_true")
    s.set_defaults(func=cmd_run)
    s = sub.add_parser("report")
    s.add_argument("session")
    s.add_argument("--dist", required=True, help='テープの番号の組と距離 [cm]、例 "1-2:50.1,2-3:49.9,1-3:100.0"')
    s.add_argument("--offset", required=True, help="マーカーの中心から左手の先へのずれ（機体の向きで前,左）[cm]、例 12,8")
    s.set_defaults(func=cmd_report)
    s = sub.add_parser("selftest")
    s.set_defaults(func=cmd_selftest)
    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
