"""データの形式（研究室版の 11）: 時刻の列と単位の行がある CSV、条件と結果の YAML。

CSV は 1 行目が列の名前、2 行目が単位（"-" は単位なし）、3 行目から値。見えないフレームなどの欠けは空欄。
Eurobench（歩行ロボットの評価の共通の枠組み）の「時刻の列 + 単位の行の CSV、条件と結果は YAML」に合わせた。
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np
import yaml


def write_csv(path: Path, columns: list[str], units: list[str], rows, digits: int = 5) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        w.writerow(units)
        for r in rows:
            w.writerow(["" if v is None or (isinstance(v, float) and math.isnan(v)) else
                        (round(float(v), digits) if isinstance(v, (float, np.floating)) else v) for v in r])
    return path


def read_csv(path: Path) -> tuple[list[str], list[str], list[list]]:
    with open(path) as f:
        rd = csv.reader(f)
        cols, units = next(rd), next(rd)
        rows = [[_num(v) for v in r] for r in rd]
    return cols, units, rows


def read_csv_array(path: Path) -> tuple[list[str], np.ndarray]:
    cols, _, rows = read_csv(path)
    return cols, np.array([[math.nan if v is None or isinstance(v, str) else v for v in r] for r in rows], float).reshape(-1, len(cols))


def _num(v: str):
    if v == "":
        return None
    try:
        return int(v) if v.lstrip("-").isdigit() else float(v)
    except ValueError:
        return v


def write_yaml(path: Path, data: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(_plain(data), allow_unicode=True, sort_keys=False))
    return path


def read_yaml(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text()) or {}


def _plain(v):
    """numpy の値や tuple を YAML に書ける形に。"""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(float(v)) else float(v)
    if isinstance(v, np.integer):
        return int(v)
    return v


RUN_COLUMNS = ["k", "kind", "valid", "flags", "t_start", "t_end", "duration_s", "along_m", "lateral_m", "distance_m", "heading_change_deg",
               "steady_speed_mps", "mid_forward_mps", "mid_left_mps", "mid_yaw_dps", "max_gap_s"]
RUN_UNITS = ["-", "-", "-", "-", "s", "s", "s", "m", "m", "m", "deg", "m/s", "m/s", "m/s", "deg/s", "s"]


def write_runs(path: Path, runs: list[dict]) -> Path:
    return write_csv(path, RUN_COLUMNS, RUN_UNITS, [[k + 1, r["kind"], int(r["valid"]), "・".join(r["flags"]), *[r.get(c) for c in RUN_COLUMNS[4:]]]
                                                   for k, r in enumerate(runs)])
