"""1 回の測定（セッション）を通す: フレーム → 追跡 → 転倒 → 区切り → pose.csv・runs.csv・session.yaml・README.md。

その場のカメラでも録画でも同じ流れ。その場のときは、Enter を押した時刻を印として残す（--marks で区切りに使える）。
"""
from __future__ import annotations

import datetime as dt
import math
import sys
import threading
import time
from pathlib import Path

import numpy as np

from labmeasure.config import dump
from labmeasure.io import write_csv, write_runs, write_yaml
from labmeasure.report import write_report
from labmeasure.segment import attach_falls, runs_from_marks, runs_from_still
from labmeasure.track import COLUMNS, UNITS, Estimator, FallWatch, Tracker

DATA_ROOT = Path.home() / "labmeasure_data"     # 既定の置き場（リポジトリの外。録画には部屋や人が写るので git に入れない）


def default_out(robot: str) -> Path:
    return DATA_ROOT / f"{dt.datetime.now():%Y%m%d_%H%M%S}_{robot}"


def finish(out: Path, rows: np.ndarray, est: Estimator, cfg: dict, meta: dict, marks: list[float] | None, falls: list[dict],
           cam_shift: list[float]) -> dict:
    """追跡の結果から 1 回ごとの量を出し、ファイルに書く。"""
    if marks:
        runs = runs_from_marks(rows, marks, cfg)
        meta["segmentation"] = f"印（Enter、{len(marks)} 回）"
    else:
        runs = runs_from_still(rows, cfg)
        s = cfg["segment"]
        meta["segmentation"] = f"止まり（{s['still_speed_mps']} m/s・{s['still_yaw_dps']} °/s より遅い状態が {s['still_s']} 秒）"
    attach_falls(runs, falls)
    write_csv(out / "pose.csv", COLUMNS, UNITS, rows.tolist())
    write_runs(out / "runs.csv", runs)
    if marks:
        write_csv(out / "marks.csv", ["time"], ["s"], [[m] for m in marks])
    meta.update(ended=dt.datetime.now().isoformat(timespec="seconds"), n_frames=int(len(rows)), n_runs=len(runs),
                n_valid=sum(r["valid"] for r in runs), falls=falls,
                cam_shift_mm_max=None if not cam_shift else round(float(max(cam_shift)), 1),
                area_m=[round(v, 3) for v in est.area()], profile=_cfg_plain(cfg))
    write_yaml(out / "session.yaml", meta)
    write_report(out)
    return {"runs": runs, "meta": meta}


def _cfg_plain(cfg: dict) -> dict:
    import yaml
    return yaml.safe_load(dump(cfg))


def run_frames(frames, est: Estimator, cfg: dict, out: Path, meta: dict, marks: list[float] | None = None, on_event=None,
               shift_every_s: float = 5.0) -> dict:
    """フレームの列（その場でも録画でも）を通す。on_event(文) は転倒らしい出来事のときに呼ぶ（声で知らせるなど）。"""
    out.mkdir(parents=True, exist_ok=True)
    tr = Tracker(est)
    fw = FallWatch(cfg, est.area())
    cam_shift, t_shift = [], -math.inf
    for t, img in frames:
        row = tr.push(t, img)
        ev = fw.push(row)
        if ev and on_event:
            on_event(ev["what"])
        if t - t_shift >= shift_every_s:                              # 床のマーカーで、カメラが動いていないか
            t_shift = t
            g = img if img.ndim == 2 else __import__("cv2").cvtColor(img, __import__("cv2").COLOR_BGR2GRAY)
            sh = est.cam_shift_mm(est(g)["found"])
            if sh is not None:
                cam_shift.append(sh)
    return finish(out, tr.array(), est, cfg, meta, marks, fw.events, cam_shift)


class EnterMarks:
    """端末で Enter を押した時刻（time.monotonic）を集める。q と Enter で終わる。"""

    def __init__(self):
        self.marks: list[float] = []
        self.quit = False

    def start(self):
        def loop():
            for line in sys.stdin:
                if line.strip().lower() == "q":
                    self.quit = True
                    return
                self.marks.append(time.monotonic())
                print(f"[印] {len(self.marks)} 回目（{'始め' if len(self.marks) % 2 else '終わり'}）", flush=True)
        threading.Thread(target=loop, daemon=True).start()
        return self
