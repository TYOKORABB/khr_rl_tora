"""合成画像で全部を通す（研究室版の 13）。カメラも機体も要らない。入れたその場で `python -m labmeasure selftest`。

  1. 設定: 四脚・二脚のプロファイルが読め、要る値が無ければ止まる
  2. 配置: 床のマーカーからカメラの高さ・傾きを当てはめる
  3. 追跡と区切り: 止まり → 前進 → 止まり → 左旋回 → 止まり → 右へ横 → 止まり、を 3 回に分け、移動量と速さを確かめる
  4. 印の区切り: 同じ記録を Enter の印の時刻で区切っても同じ量になる
  5. 転倒: マーカーが 70° 傾く・範囲の内側で見えなくなる、をカメラだけで見つける
  6. 貼り付けの角度: 2° ずらして貼ったマーカーでも、設定の yaw_offset_deg で横のずれが消える
  7. 形式とまとめ: 単位の行がある CSV・YAML・README・図、履歴の表と図
  8. 精度の確かめ: 既知の点へ置いた記録から、繰り返し性と距離・向きの誤差
  9. 二足の足跡（試作）: 色のシールから歩幅と歩隔
 10. その場で測る入口（live）: カメラの代わりに合成の映像を入れて、コマンドから結果のファイルまで
"""
from __future__ import annotations

import math
import tempfile
from pathlib import Path

import numpy as np

from labmeasure import config as cf
from labmeasure.core import estimate_layout, synthetic_camera
from labmeasure.sources import SyntheticScene

OK = True


def check(name: str, cond) -> None:
    global OK
    OK &= bool(cond)
    print(f"  {'OK' if cond else 'NG'} {name}", flush=True)


def piecewise(segs, x0=(-0.55, -0.05, 0.0)):
    """segs = [(秒, 前の速さ, 左の速さ, 左回りの速さ deg/s)] → f(t) = (x, y, 向き)（機体の向きの座標で積分、0.01 秒刻み）。"""
    dt = 0.01
    T = sum(s[0] for s in segs)
    ts = np.arange(0.0, T + dt, dt)
    P = np.zeros((len(ts), 3))
    P[0] = x0
    k, acc = 0, 0.0
    for i in range(1, len(ts)):
        while k < len(segs) - 1 and ts[i] > acc + segs[k][0]:
            acc += segs[k][0]
            k += 1
        _, vf, vl, wz = segs[k]
        h = P[i - 1, 2]
        P[i] = P[i - 1] + dt * np.array([math.cos(h) * vf - math.sin(h) * vl, math.sin(h) * vf + math.cos(h) * vl, math.radians(wz)])
    return lambda t: P[min(int(round(t / dt)), len(P) - 1)]


def main(keep: Path | None = None) -> int:
    from labmeasure.history import add as h_add, show as h_show
    from labmeasure.io import read_csv, read_yaml
    from labmeasure.segment import runs_from_marks
    from labmeasure.session import run_frames
    from labmeasure.track import Estimator, falls, track
    from labmeasure.validate import analyze, parse_points, placements
    print("[1] 設定", flush=True)
    q = cf.load_profile("khr3hv_quadruped")
    b = cf.load_profile("khr3hv_biped")
    check(f"プロファイル {cf.list_profiles()} が読める", q["kind"] == "quadruped" and b["kind"] == "biped" and b["footprint"])
    try:
        cf.load_profile("khr3hv_quadruped", {"robot_marker": {"height_m": None}})
        check("高さが無いと止まる", False)
    except ValueError:
        check("高さが無いと止まる", True)

    print("[2] 配置", flush=True)
    K, R, t, true_lay, size = synthetic_camera(floor_size=0.143)
    cfg = cf.load_profile("khr3hv_quadruped")
    ms, h = cfg["robot_marker"]["size_m"], cfg["robot_marker"]["height_m"]
    empty = SyntheticScene(K, R, t, true_lay, ms, lambda tt: None, size, noise=2.0)
    lay = estimate_layout([f[1][:, :, 0] for f in empty.frames(0.4)], K, np.zeros(5), 0.143, [10, 11, 12, 13, 14, 15])
    H_true = float((-R.T @ t)[2])
    check(f"カメラの高さ {lay['camera']['height_m']:.4f} m（真 {H_true:.4f}）", abs(lay["camera"]["height_m"] - H_true) < 0.01)
    calib = {"K": K.tolist(), "dist": [0.0] * 5, "size": list(size)}
    est = Estimator(calib, lay, cfg)

    tmp = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="labmeasure_selftest_"))
    print(f"[3] 追跡と区切り（{tmp}）", flush=True)
    segs = [(2.0, 0, 0, 0), (6.0, 0.15, 0, 0), (2.0, 0, 0, 0), (3.0, 0, 0, 30.0), (2.0, 0, 0, 0), (4.0, 0, -0.1, 0), (2.5, 0, 0, 0)]
    f = piecewise(segs)
    sc = SyntheticScene(K, R, t, true_lay, ms, lambda tt: (*f(tt), h, 0.0), size, fps=25.0)
    meta = {"robot": "selftest", "started": "selftest", "source": "合成"}
    res = run_frames(sc.frames(sum(s[0] for s in segs)), est, cfg, tmp / "s1", dict(meta))
    runs = res["runs"]
    kinds = [r["kind"] for r in runs]
    check(f"3 回に分かれる {kinds}", kinds == ["forward", "turn_left", "right"])
    if kinds == ["forward", "turn_left", "right"]:
        fw, tl, rt = runs
        check(f"前進 {fw['along_m']:.4f} m（真 0.900）・横 {fw['lateral_m']:+.4f} m", abs(fw["along_m"] - 0.9) < 0.006 and abs(fw["lateral_m"]) < 0.006)
        check(f"前進の速さ（真ん中 60 %）{fw['mid_forward_mps']:.4f} m/s（真 0.150）", abs(fw["mid_forward_mps"] - 0.15) < 0.003)
        check(f"左旋回 {tl['heading_change_deg']:.2f}°（真 90）・{tl['mid_yaw_dps']:.2f} °/s（真 30）",
              abs(tl["heading_change_deg"] - 90) < 1.0 and abs(tl["mid_yaw_dps"] - 30) < 1.0)
        check(f"右へ横 {rt['lateral_m']:+.4f} m（真 −0.400）", abs(rt["lateral_m"] + 0.4) < 0.006)
        print("[4] 印の区切り", flush=True)
        _, _, rows = read_csv(tmp / "s1" / "pose.csv")
        pose = np.array([[np.nan if v is None else v for v in r] for r in rows], float)
        mk = runs_from_marks(pose, [2.0, 8.6], cfg)
        check(f"印で区切った前進 {mk[0]['along_m']:.4f} m（止まりの区切り {fw['along_m']:.4f}）" if mk else "印で区切れる",
              bool(mk) and abs(mk[0]["along_m"] - fw["along_m"]) < 0.003)

    print("[5] 転倒（カメラだけ）", flush=True)
    f2 = piecewise([(1.5, 0, 0, 0), (3.0, 0.15, 0, 0), (3.0, 0, 0, 0)])
    def fall_pose(tt):
        x, y, yaw = f2(tt)
        tilt = 0.0 if tt < 4.5 else min(70.0, (tt - 4.5) * 140.0)     # 4.5 秒から 0.5 秒で 70° 倒れる
        return x, y, yaw, h - (0.0 if tt < 4.5 else 0.08 * min(1.0, (tt - 4.5) / 0.5)), tilt
    sc2 = SyntheticScene(K, R, t, true_lay, ms, fall_pose, size, fps=25.0)
    rows2 = track(sc2.frames(7.5), est)
    ev = falls(rows2, cfg, est.area())
    check(f"傾きで転倒を見つける: {[(round(e['t'], 2), e['what']) for e in ev]}", any(e["kind"] == "tilt" and 4.4 < e["t"] < 5.2 for e in ev))
    check(f"倒れる前の傾きの読み 最大 {np.nanmax(rows2[rows2[:, 0] < 4.4, 5]):.1f}°（15° 以内。しきい値 45°）", np.nanmax(rows2[rows2[:, 0] < 4.4, 5]) < 15)
    sc3 = SyntheticScene(K, R, t, true_lay, ms, lambda tt: None if 2.0 < tt < 4.5 else (-0.2, 0.0, 0.0, h, 0.0), size, fps=25.0)
    ev3 = falls(track(sc3.frames(5.0), est), cfg, est.area())
    check(f"範囲の内側で見えなくなったら知らせる: {[e['what'] for e in ev3]}", any(e["kind"] == "lost" for e in ev3))

    print("[6] 貼り付けの角度", flush=True)
    f4 = piecewise([(1.5, 0, 0, 0), (6.0, 0.15, 0, 0), (1.5, 0, 0, 0)])
    sc4 = SyntheticScene(K, R, t, true_lay, ms, lambda tt: (f4(tt)[0], f4(tt)[1], f4(tt)[2] + math.radians(2.0), h, 0.0), size, fps=25.0)
    fr4 = list(sc4.frames(9.0))
    lat = {}
    for off in (0.0, 2.0):
        c4 = cf.load_profile("khr3hv_quadruped", {"robot_marker": {"yaw_offset_deg": off}})
        from labmeasure.segment import runs_from_still
        r4 = runs_from_still(track(fr4, Estimator(calib, lay, c4)), c4)
        lat[off] = r4[0]["lateral_m"] if r4 else math.nan
    check(f"2° ずらして貼ると横 {lat[0.0] * 100:+.2f} cm（見込み −3.14）→ yaw_offset_deg 2 で {lat[2.0] * 100:+.2f} cm",
          abs(lat[0.0] * 100 + 3.14) < 0.4 and abs(lat[2.0]) < 0.004)

    print("[7] 形式とまとめ・履歴", flush=True)
    s1 = tmp / "s1"
    cols, units, _ = read_csv(s1 / "pose.csv")
    check(f"pose.csv に列の名前と単位の行 {units}", cols[0] == "time" and units[0] == "s" and units[1] == "m")
    y = read_yaml(s1 / "session.yaml")
    check("session.yaml に条件（プロファイル）と結果", y["profile"]["name"] == "khr3hv_quadruped" and y["n_runs"] == 3)
    check("README.md と図", (s1 / "README.md").exists() and (s1 / "trajectories.png").exists() and (s1 / "speed.png").exists())
    # 2 つめのセッション（前進だけ）を足して履歴に
    f5 = piecewise([(1.5, 0, 0, 0), (5.0, 0.12, 0, 0), (1.5, 0, 0, 0)])
    sc5 = SyntheticScene(K, R, t, true_lay, ms, lambda tt: (*f5(tt), h, 0.0), size, fps=25.0)
    run_frames(sc5.frames(8.0), est, cfg, tmp / "s2", {**meta, "started": "2027-01-05T10:00:00"})
    hd = tmp / "history"
    h_add(hd, "B", s1)
    h_add(hd, "B", tmp / "s2")
    h_add(hd, "B", tmp / "s2")                                        # 同じセッションは置き換え
    text, png = h_show(hd, "B")
    check("履歴の表（2 行）と図", text.count("\n") == 3 and png is not None and png.exists())

    print("[8] 精度の確かめ", flush=True)
    pts = parse_points("0,0,0;50,0,0;100,0,0;0,0,90")
    rng = np.random.default_rng(3)
    th = math.radians(5.0)
    Rj = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
    seq = []
    for _ in range(3):
        for x, y_, yaw in pts:
            p = Rj @ np.array([x / 100, y_ / 100]) + np.array([-0.5, -0.1]) + rng.normal(0, 0.001, 2)
            seq.append((float(p[0]), float(p[1]), th + math.radians(yaw) + rng.normal(0, math.radians(0.2))))
    def place(tt):
        k, r = divmod(tt, 2.6)
        k = int(k)
        return None if k >= len(seq) or r < 0.6 else (*seq[k], h, 0.0)
    sc6 = SyntheticScene(K, R, t, true_lay, ms, place, size, fps=20.0)
    pl = placements(track(sc6.frames(2.6 * len(seq)), est))
    an = analyze(pl, pts, 3)
    check(f"置いた回数 {len(pl)}（12）", len(pl) == 12)
    if an["pairs"]:
        check(f"繰り返し性 RP 最大 {an['rp_mm_max']:.1f} mm（置き方の散らばり 1 mm）", an["rp_mm_max"] < 6)
        check(f"距離の誤差 最大 {an['dist_err_pct_max']:.2f} %", an["dist_err_pct_max"] < 1.0)
        check(f"向きの差の誤差 最大 {an['yaw_err_deg_max']:.2f}°", an["yaw_err_deg_max"] < 1.0)

    print("[9] 二足の足跡（試作）", flush=True)
    from labmeasure.footprint import biped_feet_fn, draw_feet, steps, track_feet
    bcfg = cf.load_profile("khr3hv_biped")
    fc = bcfg["footprint"]
    pos = biped_feet_fn(step_len=0.04, width=0.07, t_step=0.6, n_steps=8)
    sc7 = SyntheticScene(K, R, t, true_lay, ms, lambda tt: None, size, fps=25.0,
                         extra_fn=draw_feet(K, R, t, pos, float(fc["sticker_height_m"])))
    feet = track_feet(sc7.frames(0.6 * 9 + 0.5), Estimator(calib, lay, bcfg), fc)
    st = steps(feet, fc)
    check(f"足跡 {len(st['contacts'])} か所・{len(st['steps'])} 歩、歩幅 {st.get('length_mean_m') or math.nan:.4f} m（真 0.040）・"
          f"歩隔 {st.get('width_mean_m') or math.nan:.4f} m（真 0.070）",
          len(st["steps"]) >= 6 and abs(st["length_mean_m"] - 0.04) < 0.004 and abs(st["width_mean_m"] - 0.07) < 0.004)
    print("[10] その場で測る入口（カメラの代わりに合成の映像）", flush=True)
    import json
    from labmeasure import __main__ as cli
    from labmeasure import sources

    class FakeCam:
        def __init__(self, dev, size, fps, record_dir=None, fix=None):
            self.applied = {"fake": 1}
        def start(self):
            return self
        def frames(self, seconds=None, stop_flag=None):
            return SyntheticScene(K, R, t, true_lay, ms, lambda tt: (*f5(tt), h, 0.0), size, fps=25.0).frames(seconds or 8.0)
        def stop(self):
            pass
    (tmp / "calib.json").write_text(json.dumps(calib))
    (tmp / "layout.json").write_text(json.dumps(lay))
    real_cam = sources.LiveCamera
    sources.LiveCamera = FakeCam
    try:
        rc = cli.main(["live", "--calib", str(tmp / "calib.json"), "--layout", str(tmp / "layout.json"), "--profile", "khr3hv_quadruped",
                       "--robot", "B", "--out", str(tmp / "s3"), "--seconds", "8"])
    finally:
        sources.LiveCamera = real_cam
    y3 = read_yaml(tmp / "s3" / "session.yaml")
    check(f"live で 1 回（前進）を測れる: {y3.get('n_runs')} 回、カメラの設定の記録 {y3.get('camera_settings')}",
          rc == 0 and y3.get("n_runs") == 1 and y3.get("camera_settings") == {"fake": 1})
    print("[11] 縮尺の確かめ（床に置いた校正の板）", flush=True)
    from labmeasure import scalecheck as scc
    from labmeasure.core import apply_tape_scale
    rng = np.random.default_rng(3)
    spots = [((0.0, 0.0), 10.0), ((-0.6, 0.35), -25.0), ((0.6, -0.35), 40.0)]
    bh, ps = 0.0335, 0.953   # 厚い台紙に貼り、印刷が 95.3 % に縮んだ板

    def board_frames(n_per=8):
        k = 0
        for (cxy, yaw) in spots:
            for _ in range(n_per):
                img = scc.render_board(K, R, t, size, cxy, yaw, bh, ps)
                img = np.clip(img.astype(float) + rng.normal(0, 2.0, img.shape), 0, 255).astype(np.uint8)
                yield k / 25.0, img
                k += 1
            for _ in range(2):   # 置き直しの間（板が写らない）
                yield k / 25.0, np.full(size[::-1], 170, np.uint8)
                k += 1
    e_lay = 100 * (lay["camera"]["height_m"] / H_true - 1)   # [2] で推定した配置そのものの縮尺のずれ（合成なので真の値が分かる）
    r0 = scc.analyze(board_frames(), calib, lay, bh, ps)
    check(f"推定した配置で縮尺の誤差 {r0.get('scale_err_pct_mean')} %（配置の実際のずれ {e_lay:+.3f} %、区間 {len(r0['places'])}、"
          f"残り {[p['res_mm'] for p in r0['places']]} mm）",
          len(r0["places"]) == 3 and abs(r0["scale_err_pct_mean"] - e_lay) < 0.1 and max(p["res_mm"] for p in r0["places"]) < 1.5)
    import copy
    lay2 = apply_tape_scale(copy.deepcopy(lay), [(10, 11, float(np.linalg.norm(np.array(lay["floor"]["10"][:2]) - np.array(lay["floor"]["11"][:2]))) * 1.02)])
    r2 = scc.analyze(board_frames(), calib, lay2, bh, ps)
    e2 = 100 * (1.02 * (1 + e_lay / 100) - 1)
    check(f"配置を 2 % 大きくすると縮尺の誤差 {r2.get('scale_err_pct_mean')} %（見込み {e2:+.2f}）、直す倍率 {r2.get('layout_factor')}",
          abs(r2["scale_err_pct_mean"] - e2) < 0.15)
    r3 = scc.analyze(board_frames(), calib, lay, 0.0, ps)
    e3 = 100 * ((1 + e_lay / 100) * H_true / (H_true - bh) - 1)
    check(f"板の厚み 33.5 mm を忘れると {r3.get('scale_err_pct_mean')} %（見込み {e3:+.2f}）", abs(r3["scale_err_pct_mean"] - e3) < 0.15)
    print(f"labmeasure selftest: {'OK' if OK else 'NG'}（合成のセッション {tmp}）")
    return 0 if OK else 1
