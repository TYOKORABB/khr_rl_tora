"""真上のカメラの精度の確かめ（12/21）: 床に印を付けた既知の位置へ背中のマーカーを繰り返し置き、正確さと繰り返し性を出す。

計画は experiments/real/auto_measure/PLAN.md（手元で直せること 5）、測り方の考え方は docs/MeasurementSystem_Survey.md の 5 章。
ISO 9283（ロボットの位置の正確さと繰り返し性）の考え方を借りる: 同じ点へ何度も置いたときの散らばりが繰り返し性、
置いた点の平均と本当の位置の差が正確さ。

  python -m real.validate_cam run --calib real/calib/overhead_cam.json --layout L.json \
      --points "0,0,0;50,0,0;100,0,0;0,0,90;0,0,180" --repeats 10 [--marker-height 0.2775]
      # 点を順に声で知らせる。マーカーを動かして（一度見えなくなるか 3 cm・10° 以上動いて）置き、1 秒止まったら記録する
  python -m real.validate_cam report experiments/real/<日付>_validate     # 表（README_draft.md）
  python -m real.validate_cam selftest                                  # 合成画像で、置く人の代わりに偽のマーカーを動かして通す

点は「印の座標」で書く: x [cm]、y [cm]（左が正）、向き [deg]（左回りが正）。印の座標と床の座標のずれ（回転と平行移動）は
当てはめて消す（縮尺は当てはめない。縮尺の誤差は距離の誤差としてそのまま出る）。
背中のマーカーの高さ: 位置の推定はマーカーが歩くときと同じ高さにあるとして計算する。力を抜いた機体はつぶれて低くなるので、
同じ大きさの ID 0 のマーカーを、箱などで歩くときと同じ高さ（layout の robot_height_m）に置くのがよい。違う高さなら
--marker-height に定規の値を書く。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from khr_common.paths import REPO_ROOT
from real.overhead_cam import Camera, FakeCamera, PoseEstimator, apply_from_calib, estimate_layout, say_ja, synthetic_setup

MOVE_M, MOVE_DEG = 0.03, 10.0        # 前の記録からこれだけ動くか、一度見えなくなったら「置き直した」とみなす
STILL_S = 1.0                        # この秒数止まっていたら記録する
STILL_MM, STILL_DEG = 1.0, 0.3       # 止まっているとみなす揺れ（標準偏差）
MIN_SEEN = 0.8                       # 止まっている窓の中で見えているフレームの割合


def parse_points(text: str) -> list[tuple[float, float, float]]:
    pts = []
    for p in text.split(";"):
        v = [float(x) for x in p.split(",")]
        pts.append((v[0], v[1], v[2] if len(v) > 2 else 0.0))
    return pts


class Recorder:
    """カメラのフレームごとにマーカーの位置と向きを出し、置き直し → 1 秒止まる、で 1 つ記録する。"""

    def __init__(self, cam, est: PoseEstimator):
        self.cam, self.est = cam, est
        self.buf: deque = deque()            # (t, x, y, ψ) / 見えないときは nan
        self._lock = threading.Lock()
        self._stop = False

    def start(self):
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()
        return self

    def stop(self):
        self._stop = True
        self.th.join(2.0)

    def _loop(self):
        last = -1
        while not self._stop:
            lt = self.cam.latest()
            if lt is None or lt[2] == last:
                time.sleep(0.003)
                continue
            last = lt[2]
            r = self.est(lt[1])
            row = (lt[0], *(r["pose"] if r["pose"] is not None else (math.nan,) * 3))
            with self._lock:
                self.buf.append(row)
                while self.buf and self.buf[0][0] < lt[0] - 5.0:
                    self.buf.popleft()

    def rows(self, seconds: float) -> np.ndarray:
        with self._lock:
            if not self.buf:
                return np.zeros((0, 4))
            t_end = self.buf[-1][0]
            return np.array([r for r in self.buf if r[0] >= t_end - seconds]).reshape(-1, 4)

    def wait_placement(self, prev, timeout: float) -> dict | None:
        """prev（前の記録）から置き直されて、STILL_S 止まった姿勢。timeout で None。"""
        t_moved = -math.inf if prev is None else None                 # 置き直したと分かった時刻。止まっているかはそれより後の行だけで見る
        t_end = time.monotonic() + timeout
        while time.monotonic() < t_end:
            time.sleep(0.05)
            w = self.rows(STILL_S)
            if len(w) < 5:
                continue
            last = w[-1]
            if t_moved is None:
                if np.isnan(last[1]):
                    t_moved = last[0]
                else:
                    dyaw = abs((math.degrees(last[3] - prev["yaw"]) + 180) % 360 - 180)
                    if math.hypot(last[1] - prev["x"], last[2] - prev["y"]) > MOVE_M or dyaw > MOVE_DEG:
                        t_moved = last[0]
                continue
            if last[0] - max(t_moved, w[0, 0]) < 0.9 * STILL_S:
                continue
            w = w[w[:, 0] > t_moved]
            ok = w[~np.isnan(w[:, 1])]
            if len(ok) < 5 or len(ok) < MIN_SEEN * len(w):
                continue
            yaw = np.unwrap(ok[:, 3])
            if ok[:, 1].std() * 1000 > STILL_MM or ok[:, 2].std() * 1000 > STILL_MM or math.degrees(yaw.std()) > STILL_DEG:
                continue
            return {"x": float(np.median(ok[:, 1])), "y": float(np.median(ok[:, 2])), "yaw": float(math.atan2(np.sin(yaw).mean(), np.cos(yaw).mean())),
                    "n": int(len(ok)), "sd_mm": round(float(max(ok[:, 1].std(), ok[:, 2].std()) * 1000), 3),
                    "sd_deg": round(float(math.degrees(yaw.std())), 3)}
        return None


def run_session(cam, est, points, repeats: int, out: Path, say=say_ja, timeout_s: float = 120.0) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    f = out / "placements.jsonl"
    rec = Recorder(cam, est).start()
    recs, prev = [], None
    try:
        for r in range(1, repeats + 1):
            for i, (x, y, yaw) in enumerate(points):
                say(f"{r} 回目、点 {i + 1}、{x:g} センチ、{y:g} センチ、向き {yaw:g} 度")
                print(f"[{r}/{repeats}] 点 {i + 1}: ({x:g} cm, {y:g} cm, {yaw:g}°) に置く", flush=True)
                p = rec.wait_placement(prev, timeout_s)
                if p is None:
                    say("時間内に置かれませんでした。止めます")
                    return recs
                row = {"repeat": r, "point": i, "nominal": [x, y, yaw], **p, "time": dt.datetime.now().isoformat(timespec="seconds")}
                recs.append(row)
                with open(f, "a") as fp:
                    fp.write(json.dumps(row, ensure_ascii=False) + "\n")
                print(f"    記録: x {p['x']:.4f} m・y {p['y']:.4f} m・向き {math.degrees(p['yaw']):.2f}°（揺れ {p['sd_mm']} mm・{p['sd_deg']}°）", flush=True)
                say("記録しました")
                prev = p
    finally:
        rec.stop()
    return recs


# ---- まとめ ---------------------------------------------------------------------------------------------
def rigid_fit(A: np.ndarray, B: np.ndarray):
    """B ≈ R A + t（2 次元、縮尺なし）。返すのは (R, t, 回転の角度 [rad])。"""
    ca, cb = A.mean(0), B.mean(0)
    U, _, Vt = np.linalg.svd((A - ca).T @ (B - cb))
    D = np.diag([1.0, np.sign(np.linalg.det(Vt.T @ U.T))])
    R = Vt.T @ D @ U.T
    return R, cb - R @ ca, math.atan2(R[1, 0], R[0, 0])


def analyze(recs: list[dict]) -> dict:
    pts = sorted({r["point"] for r in recs})
    nom = {r["point"]: r["nominal"] for r in recs}
    per = {}
    for i in pts:
        rr = [r for r in recs if r["point"] == i]
        P = np.array([[r["x"], r["y"]] for r in rr])
        yaw = np.array([r["yaw"] for r in rr])
        my = math.atan2(np.sin(yaw).mean(), np.cos(yaw).mean())
        dy = np.degrees((yaw - my + math.pi) % (2 * math.pi) - math.pi)
        mu = P.mean(0)
        l = np.linalg.norm(P - mu, axis=1) * 1000
        per[i] = {"n": len(rr), "mean": mu, "yaw": my, "sd_x_mm": float(P[:, 0].std(ddof=1) * 1000) if len(rr) > 1 else None,
                  "sd_y_mm": float(P[:, 1].std(ddof=1) * 1000) if len(rr) > 1 else None,
                  "rp_mm": float(l.mean() + 3 * l.std(ddof=1)) if len(rr) > 1 else None,      # ISO 9283 の位置の繰り返し性 RP = l̄ + 3 S_l
                  "rp_deg": float(3 * dy.std(ddof=1)) if len(rr) > 1 else None}               # 向きの繰り返し性 ±3 S
    out = {"per_point": per, "fit": None, "pairs": [], "yaw_pairs": []}
    pos = {}                                                          # 同じ位置の点（向きだけ違う）はまとめる
    for i in pts:
        key = tuple(nom[i][:2])
        pos.setdefault(key, []).append(i)
    if len(pos) >= 2:
        keys = list(pos)
        A = np.array([[k[0] / 100, k[1] / 100] for k in keys])
        B = np.array([np.mean([per[i]["mean"] for i in pos[k]], axis=0) for k in keys])
        R, t, th = rigid_fit(A, B)
        res = np.linalg.norm(B - (A @ R.T + t), axis=1) * 1000
        out["fit"] = {"rot_deg": math.degrees(th), "res_mm": dict(zip([f"{k[0]:g},{k[1]:g}" for k in keys], res.round(2).tolist())),
                      "res_max_mm": float(res.max())}
        for a in range(len(keys)):
            for b in range(a + 1, len(keys)):
                dn = float(np.linalg.norm(A[b] - A[a]))
                dm = float(np.linalg.norm(B[b] - B[a]))
                out["pairs"].append({"a": keys[a], "b": keys[b], "nominal_m": dn, "measured_m": dm, "err_mm": (dm - dn) * 1000,
                                     "err_pct": 100 * (dm - dn) / dn if dn > 0 else None})
    # 向き: 同じ位置で向きだけ違う点どうしの差を、印の向きの差と比べる
    for k, ii in pos.items():
        for a in range(len(ii)):
            for b in range(a + 1, len(ii)):
                i, j = ii[a], ii[b]
                dn = nom[j][2] - nom[i][2]
                dm = math.degrees((per[j]["yaw"] - per[i]["yaw"] + math.pi) % (2 * math.pi) - math.pi)
                err = (dm - dn + 180) % 360 - 180
                out["yaw_pairs"].append({"pos": k, "a": nom[i][2], "b": nom[j][2], "nominal_deg": dn, "err_deg": err})
    # 前進の向き（印の x 軸）と、そこに 0° で置いたマーカーの向きの差 = 印に対する置き方と貼り付けの角度の和（参考）
    if out["fit"] is not None:
        z = [i for i in pts if abs(nom[i][2]) < 1e-9]
        if z:
            out["yaw0_vs_line_deg"] = float(np.mean([(math.degrees(per[i]["yaw"]) - out["fit"]["rot_deg"] + 180) % 360 - 180 for i in z]))
    return out


def report_text(recs: list[dict], meta: dict) -> str:
    an = analyze(recs)
    nom = {r["point"]: r["nominal"] for r in recs}
    rows = ["| 点 | 印の位置と向き | 置いた回数 | 標準偏差 x・y [mm] | 位置の繰り返し性 RP [mm] | 向きの繰り返し性 ±3σ [°] |", "|---|---|---|---|---|---|"]
    for i, p in an["per_point"].items():
        n = nom[i]
        sd = "―" if p["sd_x_mm"] is None else f"{p['sd_x_mm']:.2f}・{p['sd_y_mm']:.2f}"
        rows.append(f"| {i + 1} | {n[0]:g} cm・{n[1]:g} cm・{n[2]:g}° | {p['n']} | {sd} | {'―' if p['rp_mm'] is None else format(p['rp_mm'], '.2f')} | "
                    f"{'―' if p['rp_deg'] is None else format(p['rp_deg'], '.2f')} |")
    parts = ["## 繰り返し性（同じ点へ置き直したときの散らばり）\n\n置き方の散らばりも入る（置く人の手の精度より小さくは出ない）。RP は ISO 9283 の"
             "「平均からの距離の平均 + 3 × 標準偏差」。\n\n" + "\n".join(rows)]
    if an["fit"] is not None:
        f = an["fit"]
        pr = ["| 印 | 印 | 印の距離 [m] | 測った距離 [m] | 差 [mm] | 差 [%] |", "|---|---|---|---|---|---|"]
        for q in an["pairs"]:
            pr.append(f"| {q['a'][0]:g},{q['a'][1]:g} cm | {q['b'][0]:g},{q['b'][1]:g} cm | {q['nominal_m']:.3f} | {q['measured_m']:.4f} | "
                      f"{q['err_mm']:+.1f} | {q['err_pct']:+.2f} |")
        parts.append("## 正確さ（距離）\n\n点ごとの平均どうしの距離を、印の距離と比べる。縮尺の誤差はここに出る（メジャーで縮尺を直した layout なら 0.2 % 程度のはず）。\n\n"
                     + "\n".join(pr) + f"\n\n印の座標を回転と平行移動だけで重ねたときの残り: 最大 {f['res_max_mm']:.1f} mm（{f['res_mm']}）。")
    if an["yaw_pairs"]:
        yr = ["| 位置 | 向き | 向き | 印の差 [°] | 測った差 − 印の差 [°] |", "|---|---|---|---|---|"]
        for q in an["yaw_pairs"]:
            yr.append(f"| {q['pos'][0]:g},{q['pos'][1]:g} cm | {q['a']:g}° | {q['b']:g}° | {q['nominal_deg']:g} | {q['err_deg']:+.2f} |")
        parts.append("## 正確さ（向き）\n\n同じ位置で向きだけ変えた点どうし。向きの印（直角定規など）の精度も入る。\n\n" + "\n".join(yr))
    if "yaw0_vs_line_deg" in an:
        parts.append(f"## 参考: 印の線と、0° で置いたマーカーの向きの差\n\n{an['yaw0_vs_line_deg']:+.2f}°。置くときに台や機体を印の線にそろえた"
                     "なら、背中のマーカーの貼り付けの角度（`overhead_cam marker-yaw`）に近い値になる。")
    head = (f"# 真上のカメラの精度の確かめ（下書き）\n\n`python -m real.validate_cam report` が書いた。\n\n- 日時: {meta.get('started', '―')}\n"
            f"- 点: {meta.get('points', '―')}、{meta.get('repeats', '―')} 巡\n- マーカーの高さ: {meta.get('marker_height_m', '―')} m\n"
            f"- 記録: {len(recs)} 回\n")
    return head + "\n" + "\n\n".join(parts) + "\n"


def cmd_run(a) -> int:
    calib = json.loads(Path(a.calib).read_text())
    layout = json.loads(Path(a.layout).read_text())
    if a.marker_height is not None:
        layout["robot_height_m"] = a.marker_height
    out = Path(a.out) if a.out else REPO_ROOT / "experiments" / "real" / f"{dt.date.today():%Y%m%d}_validate"
    out.mkdir(parents=True, exist_ok=True)
    meta = {"started": dt.datetime.now().isoformat(timespec="seconds"), "points": a.points, "repeats": a.repeats,
            "marker_height_m": layout["robot_height_m"], "layout": str(a.layout), "calib": str(a.calib)}
    (out / "validate.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    est = PoseEstimator(calib, layout)
    apply_from_calib(a.dev, calib)
    cam = Camera(a.dev, tuple(calib["size"]), a.fps).start()
    try:
        recs = run_session(cam, est, parse_points(a.points), a.repeats, out, say=lambda s: say_ja(s, a.quiet), timeout_s=a.timeout_s)
    finally:
        cam.stop()
    (out / "README_draft.md").write_text(report_text(recs, meta))
    print(f"[ok  ] {out}（{len(recs)} 回）")
    return 0


def load(session: Path) -> tuple[list[dict], dict]:
    recs = [json.loads(l) for l in (session / "placements.jsonl").read_text().splitlines() if l.strip()]
    meta = json.loads((session / "validate.json").read_text()) if (session / "validate.json").exists() else {}
    return recs, meta


def cmd_report(a) -> int:
    recs, meta = load(Path(a.session))
    text = report_text(recs, meta)
    (Path(a.session) / "README_draft.md").write_text(text)
    print(text)
    return 0


# ---- 実機なしの確かめ ---------------------------------------------------------------------------------------
class FakePlacer:
    """置く人の代わり: 印の座標の点を、床の座標へ (回転 rot, 平行移動 t0) で移し、置き方の散らばり（sd_m, sd_deg）を付けて置く。
    1 回 = 見えない 0.6 秒（手で持って動かす）+ 置いて hold_s 秒。印の座標の縮尺は scale 倍（縮尺の誤差の真似）。"""

    def __init__(self, points, repeats, rot_deg=7.0, t0=(-0.4, -0.1), sd_m=0.001, sd_deg=0.3, hold_s=2.2, scale=1.0, mount_deg=0.0, seed=0):
        rng = np.random.default_rng(seed)
        th = math.radians(rot_deg)
        R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
        self.seq = []
        for _ in range(repeats):
            for x, y, yaw in points:
                p = R @ (np.array([x, y]) / 100 * scale) + np.array(t0) + rng.normal(0, sd_m, 2)
                self.seq.append((float(p[0]), float(p[1]), th + math.radians(yaw + mount_deg) + rng.normal(0, math.radians(sd_deg))))
        self.hold_s, self.t_start = hold_s, None

    def visible_pose(self):
        if self.t_start is None:
            self.t_start = time.monotonic()
        el = time.monotonic() - self.t_start
        k, r = divmod(el, 0.6 + self.hold_s)
        k = int(k)
        if k >= len(self.seq) or r < 0.6:
            return None
        return self.seq[k]


def cmd_selftest(a) -> int:
    import tempfile
    K, R, t, layout, size = synthetic_setup(size=(1280, 720))
    points = parse_points("0,0,0;50,0,0;100,0,0;0,0,90;0,0,180")
    repeats = 3
    placer = FakePlacer(points, repeats, scale=1.0, mount_deg=1.0)
    cam = FakeCamera(K, R, t, layout, placer.visible_pose, size=size, fps=15.0)
    lay = estimate_layout([cam.frame(None) for _ in range(8)], K, np.zeros(5), 0.15)
    lay.update(robot_size_m=0.08, robot_height_m=layout["robot_height_m"])
    est = PoseEstimator({"K": K.tolist(), "dist": [0] * 5, "size": list(size)}, lay)
    ok = True

    def check(name, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f"  {'OK' if cond else 'NG'} {name}", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        cam.start()
        try:
            recs = run_session(cam, est, points, repeats, Path(tmp), say=lambda s: None, timeout_s=10.0)
        finally:
            cam.stop()
        meta = {"points": "selftest", "repeats": repeats, "marker_height_m": lay["robot_height_m"]}
        an = analyze(recs)
        print(report_text(recs, meta))
    check(f"全部の点を記録した（{len(recs)} / {len(points) * repeats}）", len(recs) == len(points) * repeats)
    if len(recs) == len(points) * repeats:
        rp = [p["rp_mm"] for p in an["per_point"].values()]
        check(f"位置の繰り返し性は置き方の散らばり（1 mm）相当: RP {min(rp):.1f}〜{max(rp):.1f} mm", max(rp) < 6.0)
        e = [abs(q["err_mm"]) for q in an["pairs"]]
        check(f"距離の誤差は数 mm 以内: 最大 {max(e):.1f} mm", max(e) < 5.0)
        ye = [abs(q["err_deg"]) for q in an["yaw_pairs"]]
        check(f"向きの差の誤差は 1° 以内: 最大 {max(ye):.2f}°", max(ye) < 1.0)
        check(f"印の線と 0° のマーカーの向きの差に、貼り付けの 1° が出る: {an.get('yaw0_vs_line_deg', math.nan):+.2f}°",
              abs(an.get("yaw0_vs_line_deg", math.nan) - 1.0) < 0.5)
    # 縮尺が 1 % 違う配置（印刷の大きさの誤差の真似）では、距離の誤差が 1 % 出る（当てはめで消さない）
    pts2 = parse_points("0,0,0;100,0,0")
    placer2 = FakePlacer(pts2, 2, scale=1.01, sd_m=0.0005, sd_deg=0.1, hold_s=1.8, seed=1)
    cam2 = FakeCamera(K, R, t, layout, placer2.visible_pose, size=size, fps=15.0)
    with tempfile.TemporaryDirectory() as tmp:
        cam2.start()
        try:
            recs2 = run_session(cam2, est, pts2, 2, Path(tmp), say=lambda s: None, timeout_s=10.0)
        finally:
            cam2.stop()
    an2 = analyze(recs2) if len(recs2) == 4 else {"pairs": [{"err_pct": math.nan}]}
    # 合成の配置そのものの縮尺の誤差（上の 0〜100 cm の組）を引いて比べる
    base = next((q["err_pct"] for q in an["pairs"] if q["nominal_m"] > 0.99), math.nan) if len(recs) == len(points) * repeats else math.nan
    d2 = an2["pairs"][0]["err_pct"] - base
    check(f"縮尺の誤差 1 % がそのまま出る: {an2['pairs'][0]['err_pct']:+.2f} % − 配置そのもの {base:+.2f} % = {d2:+.2f} %", abs(d2 - 1.0) < 0.3)
    print(f"validate_cam selftest: {'OK' if ok else 'NG'}")
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("run")
    s.add_argument("--calib", required=True)
    s.add_argument("--layout", required=True)
    s.add_argument("--points", default="0,0,0;50,0,0;100,0,0;0,0,90;0,0,180", help="印の座標 \"x cm,y cm,向き deg;...\"")
    s.add_argument("--repeats", type=int, default=10)
    s.add_argument("--marker-height", type=float, default=None, help="マーカーの高さ [m]（既定は layout の robot_height_m）")
    s.add_argument("--timeout-s", type=float, default=120.0, help="1 回置くのを待つ秒数")
    s.add_argument("--out", default=None, help="既定 experiments/real/<日付>_validate")
    s.add_argument("--dev", default="/dev/video0")
    s.add_argument("--fps", type=int, default=30)
    s.add_argument("--quiet", action="store_true")
    s = sp.add_parser("report")
    s.add_argument("session")
    sp.add_parser("selftest")
    a = p.parse_args(argv)
    return {"run": cmd_run, "report": cmd_report, "selftest": cmd_selftest}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
