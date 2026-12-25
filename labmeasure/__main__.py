"""python -m labmeasure <コマンド>。手順は labmeasure/README.md。

  profiles [名前]                     プロファイル（設定）の一覧・中身
  print   --profile P --out markers.pdf   床・機体のマーカーと校正の板の実寸の PDF（A4）
  calib   (--video V | --live) --out calib.json                     カメラの校正（ChArUco の板）
  layout  --calib C --profile P --out layout.json (--video V | --live) [--tape 10,12,2.000 ...]   床のマーカーとカメラの高さ・傾き
  marker-yaw --front-left-mm A --front-right-mm B --width-mm W       背中のマーカーの貼り付けの角度
  live    --calib C --layout L --profile P --robot 名前 [--seconds S] [--marks] [--record]   その場で測る
  video   動画 --calib C --layout L --profile P --robot 名前 [--marks marks.csv]             録画から測る
  report  セッション                   表と図を作り直す
  validate セッション --points "0,0,0;50,0,0;100,0,0" --repeats 10   既知の点へ置いた記録から精度
  scalecheck 板の動画 --calib C --layout L [--board-h 0.0] [--print-scale 1.0]   床に置いた校正の板で縮尺を確かめる（メジャーなし）
  history add 機体 セッション / history show 機体                     機体の状態の履歴
  footprint 動画 --calib C --layout L --profile khr3hv_biped          二足の足跡（試作）
  selftest                            合成画像で全部を通す（カメラも機体も要らない）
共通: --set robot_marker.height_m=0.28 のように、プロファイルの値をその場で変えられる（何回でも）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import yaml

from labmeasure import config as cf


def _overrides(sets: list[str]) -> dict:
    out: dict = {}
    for s in sets or []:
        k, _, v = s.partition("=")
        d = out
        keys = k.strip().split(".")
        for kk in keys[:-1]:
            d = d.setdefault(kk, {})
        d[keys[-1]] = yaml.safe_load(v)
    return out


def _say(text: str, on: bool):
    print(f"[声] {text}", flush=True)
    if on and shutil.which("spd-say"):
        subprocess.run(["spd-say", "-l", "ja", text], check=False)


def _fix(a):
    """カメラの自動の露出・ピントを止める設定（--no-fix で止めない）。"""
    return None if a.no_fix else {"powerline_hz": a.powerline, "exposure_100us": a.exposure, "gain": a.gain}


def _gray_frames(frames):
    for t, img in frames:
        yield cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def cmd_profiles(a) -> int:
    if a.name:
        print(cf.dump(cf.load_profile(a.name)))
    else:
        print("\n".join(cf.list_profiles()))
    return 0


def cmd_print(a) -> int:
    from labmeasure.printables import write_pdf
    print(f"[ok  ] {write_pdf(Path(a.out), cf.load_profile(a.profile, _overrides(a.set)))}（「実際のサイズ」で印刷し、10 cm の帯を定規で確かめる）")
    return 0


def cmd_calib(a) -> int:
    from labmeasure.core import calibrate
    from labmeasure.sources import LiveCamera, video_frames
    if a.video:
        frames = list(_gray_frames(video_frames(a.video)))
    else:
        cam = LiveCamera(a.dev, (a.width, a.height), a.fps, fix=_fix(a)).start()
        print(f"[info] {a.seconds} 秒、校正の板を画面のいろいろな位置・傾きで動かす", flush=True)
        try:
            frames = list(_gray_frames(cam.frames(a.seconds)))
        finally:
            cam.stop()
    c = calibrate(frames)
    Path(a.out).write_text(json.dumps(c, indent=1))
    print(f"[ok  ] 再投影誤差 {c['rms_px']} px（{c['frames']} 枚）→ {a.out}（1 px 以下が目安）")
    return 0


def cmd_layout(a) -> int:
    import numpy as np
    from labmeasure.core import apply_tape_scale, estimate_layout
    from labmeasure.sources import LiveCamera, video_frames
    cfg = cf.load_profile(a.profile, _overrides(a.set))
    calib = json.loads(Path(a.calib).read_text())
    if a.video:
        frames = list(_gray_frames(video_frames(a.video)))[: int(a.seconds * 30)]
    else:
        cam = LiveCamera(a.dev, tuple(calib["size"]), a.fps, fix=_fix(a)).start()
        try:
            frames = list(_gray_frames(cam.frames(a.seconds)))
        finally:
            cam.stop()
    fm = cfg["floor_markers"]
    lay = estimate_layout(frames, np.array(calib["K"]), np.array(calib["dist"]), float(fm["size_m"]), [int(i) for i in fm["ids"]])
    if a.tape:
        checks = [(int(s.split(",")[0]), int(s.split(",")[1]), float(s.split(",")[2])) for s in a.tape]
        apply_tape_scale(lay, checks)
    lay["made"] = dt.datetime.now().isoformat(timespec="seconds")
    Path(a.out).write_text(json.dumps(lay, indent=1, ensure_ascii=False))
    print(f"[ok  ] カメラの高さ {lay['camera']['height_m']} m・傾き {lay['camera']['tilt_deg']}°、当てはめの残り {lay['fit_rms_px']} px、"
          f"床のマーカー {sorted(lay['floor'])} → {a.out}")
    if lay.get("dropped_corners"):
        print(f"[warn] 検出が揺れる隅を外した: {lay['dropped_corners']}（コードや物がマーカーに重なっていないか）")
    miss = sorted(set(int(i) for i in fm["ids"]) - set(int(i) for i in lay["floor"]))
    if miss:
        print(f"[warn] 床のマーカー {miss} が見つからない（画面の外・隅で小さい・光の反射・物が重なる）。残りで求めた")
    if "tape_scale" in lay:
        ts = lay["tape_scale"]
        spread = "" if ts.get("spread_pct") is None else f"（組どうしの幅 {ts['spread_pct']} %）"
        print(f"[info] メジャーで縮尺を {ts['factor']} 倍に直した{spread}")
        if abs(float(ts["factor"]) - 1) > 0.02:
            print("[warn] 直しが 2 % を超える。メジャーの値（中心どうし、m）と ID の組、プロファイルの floor_markers.size_m を確かめる")
    return 0


def cmd_marker_yaw(a) -> int:
    d = math.degrees(math.asin(max(-1.0, min(1.0, (a.front_left_mm - a.front_right_mm) / a.width_mm))))
    print(f"[info] 貼り付けの角度 {d:+.2f}°（左回りが正）。補正しないと、前進 1 m の横のずれ（左が正）が {-math.sin(math.radians(d)) * 100:+.1f} cm 余分に出る")
    print(f"       プロファイルの robot_marker.yaw_offset_deg に {d:.2f} を書くか、--set robot_marker.yaw_offset_deg={d:.2f} を付ける")
    return 0


def _session_common(a):
    from labmeasure.track import Estimator
    cfg = cf.load_profile(a.profile, _overrides(a.set))
    calib = json.loads(Path(a.calib).read_text())
    layout = json.loads(Path(a.layout).read_text())
    est = Estimator(calib, layout, cfg)
    from labmeasure.session import default_out
    out = Path(a.out) if a.out else default_out(a.robot)
    meta = {"robot": a.robot, "started": dt.datetime.now().isoformat(timespec="seconds"), "note": a.note, "calib": str(a.calib),
            "layout": str(a.layout), "layout_camera": layout.get("camera"), "tape_scale": layout.get("tape_scale")}
    return cfg, est, out, meta


def cmd_live(a) -> int:
    from labmeasure.session import EnterMarks, run_frames
    from labmeasure.sources import LiveCamera
    cfg, est, out, meta = _session_common(a)
    meta["source"] = f"その場のカメラ {a.dev}"
    marks = EnterMarks().start()
    cam = LiveCamera(a.dev, tuple(est.size), a.fps, record_dir=out if a.record else None, fix=_fix(a)).start()
    meta["camera_settings"] = cam.applied
    print(f"[info] 測っている（{'Enter で始めと終わりの印、' if a.marks else ''}q と Enter で終わる"
          f"{'、' + str(a.seconds) + ' 秒で終わる' if a.seconds else ''}）→ {out}", flush=True)
    try:
        res = run_frames(cam.frames(a.seconds, stop_flag=lambda: marks.quit), est, cfg, out, meta,
                         marks=marks.marks if a.marks else None, on_event=lambda s: _say(s, a.say))
    finally:
        cam.stop()
    print(f"[ok  ] {res['meta']['n_runs']} 回（有効 {res['meta']['n_valid']}）→ {out / 'README.md'}")
    return 0


def cmd_video(a) -> int:
    from labmeasure.io import read_csv
    from labmeasure.session import run_frames
    from labmeasure.sources import video_frames
    cfg, est, out, meta = _session_common(a)
    meta["source"] = f"録画 {Path(a.video).name}"
    marks = [r[0] for r in read_csv(Path(a.marks))[2]] if a.marks else None
    res = run_frames(video_frames(a.video, a.times, a.every), est, cfg, out, meta, marks=marks)
    print(f"[ok  ] {res['meta']['n_runs']} 回（有効 {res['meta']['n_valid']}）→ {out / 'README.md'}")
    return 0


def cmd_report(a) -> int:
    from labmeasure.report import write_report
    print(f"[ok  ] {write_report(Path(a.session))}")
    return 0


def cmd_validate(a) -> int:
    from labmeasure.validate import run
    _, text = run(Path(a.session), a.points, a.repeats)
    print(text)
    return 0


def cmd_scalecheck(a) -> int:
    from labmeasure.scalecheck import run
    res, text = run(Path(a.video), Path(a.calib), Path(a.layout), a.board_h, a.print_scale, a.every)
    print(text)
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1))
        print(f"[ok  ] {a.out}")
    return 0 if res["places"] else 1


def cmd_history(a) -> int:
    from labmeasure import history as hi
    from labmeasure.session import DATA_ROOT
    d = Path(a.dir) if a.dir else DATA_ROOT / "history"
    if a.action == "add":
        print(f"[ok  ] {hi.add(d, a.robot, Path(a.session))}")
    else:
        text, png = hi.show(d, a.robot)
        print(text)
        if png:
            print(f"[ok  ] {png}")
    return 0


def cmd_footprint(a) -> int:
    from labmeasure.footprint import steps, track_feet
    from labmeasure.io import write_yaml
    from labmeasure.sources import video_frames
    cfg, est, out, meta = _session_common(a)
    if not cfg.get("footprint"):
        sys.exit("[error] プロファイルに footprint が無い（khr3hv_biped を写して色を合わせる）")
    feet = track_feet(video_frames(a.video, a.times, a.every), est, cfg["footprint"])
    res = steps(feet, cfg["footprint"])
    out.mkdir(parents=True, exist_ok=True)
    write_yaml(out / "footprints.yaml", res)
    print(f"[ok  ] 接地 {len(res['contacts'])} 回・歩 {len(res['steps'])} 歩、歩幅 {res.get('length_mean_m')} m・歩隔 {res.get('width_mean_m')} m → {out}")
    return 0


def cmd_selftest(a) -> int:
    from labmeasure.selftest import main as st
    return st(keep=Path(a.keep) if a.keep else None)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m labmeasure", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("profiles")
    s.add_argument("name", nargs="?")
    s = sp.add_parser("print")
    s.add_argument("--profile", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--set", action="append", default=[])
    s = sp.add_parser("calib")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--video")
    g.add_argument("--live", action="store_true")
    s.add_argument("--out", required=True)
    s.add_argument("--seconds", type=float, default=40.0)
    for s in (s, sp.add_parser("layout"), sp.add_parser("live")):
        s.add_argument("--dev", default="/dev/video0")
        s.add_argument("--fps", type=int, default=30)
        s.add_argument("--width", type=int, default=1920)
        s.add_argument("--height", type=int, default=1080)
        s.add_argument("--powerline", type=int, default=60, choices=[50, 60], help="照明の電源の周波数（東日本 50、西日本 60）")
        s.add_argument("--exposure", type=int, default=None, help="露出 [100 µs]（既定はちらつきの半周期）")
        s.add_argument("--gain", type=int, default=None)
        s.add_argument("--no-fix", action="store_true", help="カメラの自動の設定を止めない")
    s = sp.choices["layout"]
    s.add_argument("--calib", required=True)
    s.add_argument("--profile", required=True)
    s.add_argument("--out", required=True)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--video")
    g.add_argument("--live", action="store_true")
    s.add_argument("--seconds", type=float, default=3.0)
    s.add_argument("--tape", action="append", default=[], help="メジャーで測った床のマーカーの中心どうしの距離 \"ID,ID,m\"（縮尺を直す）")
    s.add_argument("--set", action="append", default=[])
    s = sp.add_parser("marker-yaw")
    s.add_argument("--front-left-mm", type=float, required=True, help="マーカーの台紙の前の辺の左の端から、前にある機体の基準の線までのすき間")
    s.add_argument("--front-right-mm", type=float, required=True, help="同じく右の端")
    s.add_argument("--width-mm", type=float, required=True, help="2 点の間隔")
    for name in ("live", "video", "footprint"):
        s = sp.choices["live"] if name == "live" else sp.add_parser(name)
        if name != "live":
            s.add_argument("video")
            s.add_argument("--times", default=None, help="フレームの時刻の CSV（frame,t）。無ければ動画の横の frame_times.csv か、番号 ÷ fps")
            s.add_argument("--every", type=int, default=1, help="このフレームごとに 1 枚使う")
        s.add_argument("--calib", required=True)
        s.add_argument("--layout", required=True)
        s.add_argument("--profile", required=True)
        s.add_argument("--robot", default="robot", help="機体の名前（履歴の区別に使う）")
        s.add_argument("--out", default=None, help="既定 ~/labmeasure_data/<日時>_<機体>")
        s.add_argument("--note", default=None)
        s.add_argument("--set", action="append", default=[])
    s = sp.choices["live"]
    s.add_argument("--seconds", type=float, default=None)
    s.add_argument("--marks", action="store_true", help="区切りを Enter の印にする（既定は止まり）")
    s.add_argument("--record", action="store_true", help="動画も残す（video.mp4・frame_times.csv）")
    s.add_argument("--say", action="store_true", help="転倒らしい出来事を声で知らせる（spd-say があれば）")
    s = sp.choices["video"]
    s.add_argument("--marks", default=None, help="印の時刻の CSV（live --marks が残した marks.csv）")
    s = sp.add_parser("report")
    s.add_argument("session")
    s = sp.add_parser("validate")
    s.add_argument("session")
    s.add_argument("--points", required=True, help="印の座標 \"x cm,y cm,向き deg;...\"（置いた順）")
    s.add_argument("--repeats", type=int, required=True)
    s = sp.add_parser("scalecheck")
    s.add_argument("video")
    s.add_argument("--calib", required=True)
    s.add_argument("--layout", required=True)
    s.add_argument("--board-h", type=float, default=0.0, help="板の上の面の床からの高さ [m]（台紙の厚み）")
    s.add_argument("--print-scale", type=float, default=1.0, help="印刷の縮み（実物 ÷ PDF）。床のマーカーと同じ印刷機ならその縮み")
    s.add_argument("--every", type=int, default=2, help="このフレームごとに 1 枚使う")
    s.add_argument("--out", default=None, help="結果の JSON")
    s = sp.add_parser("history")
    s.add_argument("action", choices=["add", "show"])
    s.add_argument("robot")
    s.add_argument("session", nargs="?")
    s.add_argument("--dir", default=None, help="既定 ~/labmeasure_data/history")
    s = sp.add_parser("selftest")
    s.add_argument("--keep", default=None, help="合成のセッションを残すフォルダ")
    a = p.parse_args(argv)
    if a.cmd == "history" and a.action == "add" and not a.session:
        p.error("history add には セッション が要る")
    return {"profiles": cmd_profiles, "print": cmd_print, "calib": cmd_calib, "layout": cmd_layout, "marker-yaw": cmd_marker_yaw, "live": cmd_live,
            "video": cmd_video, "report": cmd_report, "validate": cmd_validate, "history": cmd_history, "footprint": cmd_footprint, "scalecheck": cmd_scalecheck,
            "selftest": cmd_selftest}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
