"""機体の状態の履歴（研究室版の 12）: 機体ごとに、セッションの要約を 1 行ずつ積み、表と図にする。

故障や不具合が増えてきたとき（2026-12）、同じ機体の前進の速さ・横へのずれ・旋回の速さ・転倒の回数が、日を追ってどう
変わったかを見るため。精度の確かめ（validate）をしたセッションなら、その繰り返し性も並べる。
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from labmeasure.io import read_csv, read_yaml, write_csv
from labmeasure.report import load_session, summary

COLS = ["date", "session", "profile", "n_runs", "n_valid", "n_fall", "forward_mps", "forward_sd", "lateral_per_m", "turn_left_dps",
        "turn_right_dps", "cam_rp_mm", "note"]
UNITS = ["-", "-", "-", "-", "-", "-", "m/s", "m/s", "m/m", "deg/s", "deg/s", "mm", "-"]


def row_of(session: Path) -> list:
    meta, runs, _ = load_session(session)
    sm = summary(runs)
    fw = sm.get("forward", {})
    v = fw.get("mid_forward_mps") or []
    lat = [l / a for l, a in zip(fw.get("lateral_m", []), fw.get("along_m", [])) if a and abs(a) > 0.1]
    tl, trr = sm.get("turn_left", {}).get("mid_yaw_dps") or [], sm.get("turn_right", {}).get("mid_yaw_dps") or []
    val = session / "validate.yaml"
    rp = read_yaml(val).get("rp_mm_max") if val.exists() else None
    m = lambda x: round(float(np.mean(x)), 4) if x else None
    return [str(meta.get("started", ""))[:10], session.name, meta.get("profile", {}).get("name"), len(runs), sum(bool(r["valid"]) for r in runs),
            len(meta.get("falls") or []), m(v), round(float(np.std(v, ddof=1)), 4) if len(v) > 1 else None, m(lat), m(tl), m(trr), rp,
            meta.get("note") or ""]


def add(history_dir: Path, robot: str, session: Path) -> Path:
    f = Path(history_dir) / f"{robot}.csv"
    rows = read_csv(f)[2] if f.exists() else []
    rows = [r for r in rows if r[1] != session.name] + [row_of(session)]          # 同じセッションは置き換える
    rows.sort(key=lambda r: (str(r[0]), str(r[1])))
    return write_csv(f, COLS, UNITS, rows)


def show(history_dir: Path, robot: str) -> tuple[str, Path | None]:
    f = Path(history_dir) / f"{robot}.csv"
    if not f.exists():
        return f"{f} が無い（python -m labmeasure history add で足す）", None
    cols, _, rows = read_csv(f)
    lines = ["| 日付 | セッション | 有効 / 回 | 転倒 | 前への速さ [m/s] | 横へのずれ [m/m] | 左旋回 [°/s] | 右旋回 [°/s] | カメラの RP [mm] | メモ |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    fmt = lambda v, nd: "―" if v is None else f"{v:.{nd}f}"
    for r in rows:
        d = dict(zip(cols, r))
        lines.append(f"| {d['date']} | {d['session']} | {d['n_valid']} / {d['n_runs']} | {d['n_fall']} | {fmt(d['forward_mps'], 3)}"
                     f"{'' if d['forward_sd'] is None else ' ± ' + fmt(d['forward_sd'], 3)} | {fmt(d['lateral_per_m'], 3)} | "
                     f"{fmt(d['turn_left_dps'], 1)} | {fmt(d['turn_right_dps'], 1)} | {fmt(d['cam_rp_mm'], 1)} | {d['note'] or ''} |")
    png = None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from labmeasure.report import INK, _font
        _font()
        k = [i for i, r in enumerate(rows) if dict(zip(cols, r))["forward_mps"] is not None]
        if k:
            fig, ax = plt.subplots(figsize=(7, 3.4))
            y = [dict(zip(cols, rows[i]))["forward_mps"] for i in k]
            e = [dict(zip(cols, rows[i]))["forward_sd"] or 0.0 for i in k]
            ax.errorbar(range(len(k)), y, yerr=e, color=INK, marker="o", ms=4, capsize=3, lw=1.2)
            ax.set_xticks(range(len(k)), [f"{dict(zip(cols, rows[i]))['date']}\n{dict(zip(cols, rows[i]))['session'][-12:]}" for i in k],
                          fontsize=7)
            ax.set(ylabel="前への速さ [m/s]", title=f"{robot} の前進の速さ（平均 ± 標準偏差）")
            ax.grid(True, color="#e4e3de")
            ax.spines[["top", "right"]].set_visible(False)
            fig.tight_layout()
            png = f.with_suffix(".png")
            fig.savefig(png, dpi=110)
            plt.close(fig)
    except ImportError:
        pass
    return "\n".join(lines), png


def nan_to_none(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else v
