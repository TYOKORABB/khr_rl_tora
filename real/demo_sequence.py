"""撮影用: 1 回の歩行の中で、いくつかの動作を続けて行う（2026-12-17、本人の依頼「前進、後退、左に90度回転、右移動、左移動、
右に90度回転、元の位置」）。

  python -m real.demo_sequence run --robot-height 0.2775 [--steps "forward:3 backward:3 turn:90 right:4 left:4 turn:-90 home"] [--esp-ip ...]
  python -m real.demo_sequence check --robot-height 0.2775     # 機体を動かさず、カメラ・配置・余裕だけ見る
  python -m real.demo_sequence selftest                        # 実機なし（偽の機体と偽のカメラ）

  forward / backward / left / right : 秒。学習時の範囲の最大の指令を出すだけで、カメラでは直さない
  turn : 度（左が正）。始めの向きからの合計の角度を目標に、カメラで向きを見ながら回る
  home : 始めの位置と向きへ、カメラで見ながら歩いて戻る（real/auto_return.py）
動作と動作の間は、その場の足踏みを --pause-s 秒はさむ。床のマーカーで囲んだ範囲の端（--margin-m）に近づいたら、その動作を早めに切り上げて
次へ進む。マーカーを 1 秒見失う・範囲の外へ出る・転倒・通信の途絶では終える。
出力（real/data/raw/auto_measure/demo_<時刻>/、git に入れない）: cam.mp4・cam_t.csv・layout.json・pose.csv・steps.json（動作の時刻と量）
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from real import walk_session as ws
from real.auto_measure import FakeRobot, PoseTracker, WalkSessionRobot, say
from real.auto_return import ReturnCfg, ReturnCtrl
from real.overhead_cam import RAW, Camera, FakeCamera, PoseEstimator, apply_from_calib, estimate_layout, grab, synthetic_setup
from real.track_live import CALIB

MOVE = {"forward": ((0.3, 0, 0), "前進", 0.0), "backward": ((-0.3, 0, 0), "後退", 180.0),
        "left": ((0, 0.15, 0), "左移動", 90.0), "right": ((0, -0.15, 0), "右移動", -90.0)}
DEFAULT = "forward:3 backward:3 turn:90 right:4 left:4 turn:-90 home"
MAX_S = 90.0


def parse(text: str) -> list[tuple[str, float]]:
    out = []
    for w in text.split():
        k, _, v = w.partition(":")
        if k not in (*MOVE, "turn", "home"):
            raise SystemExit(f"[error] 動作 {k} はありません")
        v = float(v or 0)
        if k in MOVE and not 0 < v <= 6:
            raise SystemExit(f"[error] {w}: 秒は 0〜6")
        if k == "turn" and not 0 < abs(v) <= 180:
            raise SystemExit(f"[error] {w}: 角度は ±180 まで")
        out.append((k, v))
    return out


def fence_of(est: PoseEstimator):
    f = np.array([v[:2] for v in est.layout["floor"].values()])
    return f[:, 0].min(), f[:, 0].max(), f[:, 1].min(), f[:, 1].max()


def room(fence, x, y, psi) -> float:
    """(x, y) から向き psi へまっすぐ進んで、範囲の端に当たるまでの距離 [m]"""
    dx, dy, r = math.cos(psi), math.sin(psi), []
    if abs(dx) > 1e-6:
        r.append(((fence[1] if dx > 0 else fence[0]) - x) / dx)
    if abs(dy) > 1e-6:
        r.append(((fence[3] if dy > 0 else fence[2]) - y) / dy)
    return min(r)


def check_room(fence, p, need_front: float = 0.7, need_side: float = 0.35) -> list[str]:
    r = {n: room(fence, p[0], p[1], p[2] + math.radians(a)) for n, a in (("前", 0), ("後ろ", 180), ("左", 90), ("右", -90))}
    print("[確認] 範囲の端まで " + "、".join(f"{n} {v:.2f} m" for n, v in r.items()), flush=True)
    return [f"{n}の余裕が足りない（{r[n]:.2f} m、{q:.2f} m 要る）" for n, q in (("前", need_front), ("左", need_side), ("右", need_side), ("後ろ", 0.25)) if r[n] < q]


def play(robot, tr: PoseTracker, fence, steps, pause_s: float = 1.0, margin: float = 0.10, quiet: bool = False) -> dict:
    """1 回の go の中で動作を続ける。戻り値に、動作ごとの時刻（time.monotonic）と始め・終わりの位置"""
    p0 = tr.still_pose(0.5)
    if p0 is None:
        return {"ok": False, "reason": "背中のマーカーが見えない", "steps": []}
    rid = robot.go(live=True, max_s=MAX_S)
    log, seen, stop = [], [time.monotonic()], [None]

    def tick(cmd):
        """指令を 1 回送る。位置を返す（見えなければ None）。続けられないときは stop に理由"""
        robot.send_live(rid, cmd)
        time.sleep(1 / 15)
        now, r = time.monotonic(), tr.latest(0.3)
        d = robot.poll_done(rid)
        if d is not None:
            stop[0] = d.get("reason") or "歩行が終わった"
        elif r is None:
            if now - seen[0] > 1.0:
                stop[0] = "マーカーを見失った"
            return None
        else:
            seen[0] = now
            if not (fence[0] <= r[1] <= fence[1] and fence[2] <= r[2] <= fence[3]):
                stop[0] = "範囲の外へ出た"
            return r[1:4]
        return None

    def rest(name, sec):
        t = time.monotonic()
        while time.monotonic() - t < sec and stop[0] is None:
            tick((0, 0, 0))
        log.append({"name": name, "t0": t, "t1": time.monotonic()})

    rest("足踏み", 2.0)
    target = p0[2]
    for k, v in steps:
        if stop[0]:
            break
        t, note = time.monotonic(), None
        if k in MOVE:
            cmd, name, ang = MOVE[k]
            while time.monotonic() - t < v and stop[0] is None:
                p = tick(cmd)
                if p is not None and room(fence, p[0], p[1], p[2] + math.radians(ang)) < margin:
                    note = "範囲の端に近いので切り上げ"
                    break
        elif k == "turn":
            name = f"{'左' if v > 0 else '右'}へ {abs(v):.0f}° 旋回"
            target += math.radians(v)
            h, inside = [], None
            while stop[0] is None:
                if time.monotonic() - t > 5.0 + abs(v) / 10.0:
                    note = "時間切れ"
                    break
                e = target - np.mean(h[-5:]) if h else math.copysign(1.0, v)
                if abs(e) < math.radians(3.0):
                    inside = inside or time.monotonic()
                    if time.monotonic() - inside > 0.4:
                        break
                    cmd = (0, 0, 0)
                else:
                    inside = None
                    cmd = (0, 0, math.copysign(min(max(1.5 * abs(e), 0.15), 0.5), e))
                p = tick(cmd)
                if p is not None:
                    h.append(p[2])
        else:
            name = "元の位置へ戻る"
            ctrl = ReturnCtrl(tuple(p0), ReturnCfg(timeout_s=25.0))
            p = p0 if tr.latest(0.3) is None else tr.latest(0.3)[1:4]
            while stop[0] is None:
                cmd = ctrl.update(time.monotonic() - t, p)
                if ctrl.status != "running":
                    note = None if ctrl.status == "done" else {"timeout": "時間切れ", "lost": "見失った"}[ctrl.status]
                    break
                p = tick(cmd)
        log.append({"name": name, "t0": t, "t1": time.monotonic(), **({"note": note} if note else {})})
        print(f"[{len(log)}] {name}{'（' + note + '）' if note else ''}", flush=True)
        if stop[0] is None and k != "home":
            rest("足踏み", pause_s)
    robot.send_live(rid, (0, 0, 0), end=True)
    t = time.monotonic()
    d = None
    while d is None and time.monotonic() - t < 5.0:
        d = robot.poll_done(rid)
        time.sleep(0.02)
    robot.wait_stance(5.0)
    time.sleep(0.3)
    p1 = tr.still_pose(0.5) if robot.alive() else None
    return {"ok": stop[0] is None and bool(d and d.get("ok")), "reason": stop[0] or (d or {}).get("reason"), "t_go": (d or {}).get("t_go_mono"),
            "t_end": (d or {}).get("t_end_mono"), "p0": p0, "p1": p1, "steps": log}


def finish(res: dict, tr: PoseTracker, out: Path | None) -> dict:
    """動作ごとの量（始めの向きから見た 前・左 [cm] と向き [°]）を足して書く"""
    W = tr.window(-math.inf, math.inf)
    W = W[~np.isnan(W[:, 1])]
    if res.get("p0"):
        c, s = math.cos(res["p0"][2]), math.sin(res["p0"][2])

        def at(t):
            q = W[np.abs(W[:, 0] - t) < 0.25]
            return np.median(q[:, 1:4], 0) if len(q) else np.full(3, math.nan)

        def rel(d):
            return {"前 cm": round(float(100 * (c * d[0] + s * d[1])), 1), "左 cm": round(float(100 * (-s * d[0] + c * d[1])), 1), "向き deg": round(math.degrees(d[2]), 1)}
        for st in res["steps"]:
            a, b = at(st["t0"]), at(st["t1"])
            st["change"] = rel(b - a) if np.isfinite(b - a).all() else None
        if res.get("p1"):
            res["back_error"] = rel(np.array(res["p1"]) - np.array(res["p0"]))
    if out is not None:
        (out / "steps.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
        with open(out / "pose.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t_mono", "x_m", "y_m", "yaw_deg"])
            w.writerows([round(r[0], 4), round(r[1], 5), round(r[2], 5), round(math.degrees(r[3]), 3)] for r in W)
    for st in res["steps"]:
        if st["name"] != "足踏み":
            print(f"  {st['name']}: {st['t1'] - st['t0']:.1f} 秒、{st.get('change')}{' ' + st['note'] if st.get('note') else ''}")
    print(f"  始めの位置とのずれ: {res.get('back_error')}、{'OK' if res['ok'] else '途中で終わった: ' + str(res['reason'])}")
    return res


def cmd_run(a) -> int:
    steps = parse(a.steps)
    calib = json.loads(CALIB.read_text())
    out = RAW / f"demo_{dt.datetime.now():%Y%m%d_%H%M%S}"
    apply_from_calib(a.dev, calib)
    cam = Camera(a.dev, tuple(calib["size"]), a.fps, record_dir=None if a.cmd == "check" else out).start()
    robot = tr = None
    try:
        time.sleep(1.0)
        lay = estimate_layout(grab(cam, 2.0), np.array(calib["K"]), np.array(calib["dist"]), a.floor_size)
        lay.update(robot_height_m=a.robot_height, robot_size_m=0.057)
        est = PoseEstimator(calib, lay)
        fence = fence_of(est)
        tr = PoseTracker(cam, est).start()
        time.sleep(1.0)
        p = tr.still_pose(0.5)
        bad = [] if len(lay["floor"]) >= 5 else [f"床のマーカーが {sorted(lay['floor'])} しか見えない"]
        if p is None:
            bad.append("背中のマーカーが見えない")
        else:
            print(f"[確認] 床のマーカー {sorted(lay['floor'])}、機体 x {p[0]:+.2f} y {p[1]:+.2f} m、向き {math.degrees(p[2]):+.0f}°", flush=True)
            bad += check_room(fence, p)
        if lay["dropped_corners"]:
            print(f"[注意] コードか何かが重なっているマーカー: {sorted(lay['dropped_corners'])}")
        print("[確認] " + ("よし" if not bad else "直すこと: " + "、".join(bad)), flush=True)
        if a.cmd == "check":
            return 1 if bad else 0
        (out / "layout.json").write_text(json.dumps(lay, ensure_ascii=False, indent=1))
        if bad:
            return 1
        robot = WalkSessionRobot(out / "serve.log", a.exp, a.ckpt, 5.0, a.esp_ip)
        say("初期姿勢にします", a.quiet)
        if not robot.start():
            raise RuntimeError("初期姿勢にならない（serve.log を見る）")
        time.sleep(0.5)
        for n in range(a.countdown, 0, -1):
            if n in (10, 5, 3, 2, 1):
                say(str(n), a.quiet)
            time.sleep(1.0)
            if not robot.alive():
                raise RuntimeError("待っているあいだに止まった（serve.log を見る）")
        # 初期姿勢になったあとの位置で、もう一度余裕を見る
        bad = check_room(fence, tr.still_pose(0.5) or (9, 9, 0))
        if bad:
            raise RuntimeError("、".join(bad))
        res = play(robot, tr, fence, steps, a.pause_s, a.margin_m, a.quiet)
        time.sleep(1.5)
        finish(res, tr, out)
        say("終わりました", a.quiet)
        time.sleep(a.hold_s)                                            # 撮影の終わりに、初期姿勢のまま少し止まる
        return 0 if res["ok"] else 1
    finally:
        if robot is not None:
            robot.shutdown()                                            # 脱力
        if tr is not None:
            tr.stop()
        cam.stop()
        print(f"[ok  ] {out}" if a.cmd == "run" else "[ok  ] 確認だけ（機体には何も送っていない）")


def cmd_selftest(a) -> int:
    K, R, t, layout, size = synthetic_setup(size=(1280, 720))
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"  {'OK' if cond else 'NG'} {name}")

    def once(pose, steps, faults=None, hide_at=None):
        robot = FakeRobot(pose=pose, faults=faults)
        cam = FakeCamera(K, R, t, layout, robot.visible_pose, size=size, fps=15.0)
        lay = estimate_layout([cam.frame(None) for _ in range(8)], K, np.zeros(5), 0.15)
        lay.update(robot_size_m=0.08, robot_height_m=layout["robot_height_m"])
        est = PoseEstimator({"K": K.tolist(), "dist": [0] * 5, "size": list(size)}, lay)
        cam.start()
        tr = PoseTracker(cam, est).start()
        time.sleep(0.8)
        if hide_at is not None:
            robot.hidden_until = 0
            import threading
            threading.Timer(hide_at, lambda: setattr(robot, "hidden_until", time.monotonic() + 3.0)).start()
        try:
            return finish(play(robot, tr, fence_of(est), steps, quiet=True), tr, None)
        finally:
            tr.stop()
            cam.stop()
            robot.shutdown()
    r = once((-0.25, 0.0, 0.0), parse(DEFAULT))
    s = [x for x in r["steps"] if x["name"] != "足踏み"]
    check("7 つの動作を順に終えた", r["ok"] and [x["name"] for x in s] == ["前進", "後退", "左へ 90° 旋回", "右移動", "左移動", "右へ 90° 旋回", "元の位置へ戻る"])
    check("旋回のあとの向きが 90° と 0°（±6°）", abs(s[0]["change"]["向き deg"] + s[1]["change"]["向き deg"] + s[2]["change"]["向き deg"] - 90) < 12)
    e = r["back_error"]
    check(f"始めの位置へ戻った {e}", math.hypot(e["前 cm"], e["左 cm"]) < 7 and abs(e["向き deg"]) < 8)
    r = once((0.35, 0.0, 0.0), parse("forward:5 backward:2"))
    check("範囲の端の手前で前進を切り上げ、次の動作へ進んだ", r["ok"] and r["steps"][1].get("note") and r["steps"][3]["name"] == "後退")
    r = once((-0.2, 0.0, 0.0), parse("forward:3 backward:3"), hide_at=4.0)
    check(f"見失ったら終える（{r['reason']}）", not r["ok"] and r["reason"] == "マーカーを見失った" and r["steps"][-1]["name"] != "後退")
    print(f"demo_sequence selftest: {'OK' if ok else 'NG'}")
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    for c in ("run", "check"):
        s = sp.add_parser(c)
        s.add_argument("--robot-height", type=float, required=True, help="背中のマーカーの高さ [m]（四脚の初期姿勢で定規で測る）")
        s.add_argument("--steps", default=DEFAULT)
        s.add_argument("--floor-size", type=float, default=0.143)
        s.add_argument("--dev", default="/dev/video0")
        s.add_argument("--fps", type=int, default=30)
        s.add_argument("--exp", default="khr-quadruped31-s2")
        s.add_argument("--ckpt", type=int, default=3999)
        s.add_argument("--esp-ip", default=None)
        s.add_argument("--pause-s", type=float, default=1.0)
        s.add_argument("--margin-m", type=float, default=0.10)
        s.add_argument("--countdown", type=int, default=10, help="初期姿勢になってから歩き始めるまでの秒読み")
        s.add_argument("--hold-s", type=float, default=3.0)
        s.add_argument("--quiet", action="store_true")
    sp.add_parser("selftest")
    a = p.parse_args(argv)
    return cmd_selftest(a) if a.cmd == "selftest" else cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
