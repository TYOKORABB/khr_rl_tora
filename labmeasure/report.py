"""まとめ: 1 回ごとの表、種類ごとの平均と標準偏差、軌跡と速さの時間変化の図、README.md。"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from labmeasure.io import read_csv, read_csv_array, read_yaml
from labmeasure.segment import speed_series

KIND_JA = {"forward": "前進", "backward": "後退", "left": "左", "right": "右", "turn_left": "左旋回", "turn_right": "右旋回"}
INK, GRAY, ORANGE = "#0b0b0b", "#b8b7b0", "#eb6834"


def ms(v, nd=3) -> str:
    v = [x for x in v if x is not None and not (isinstance(x, float) and math.isnan(x))]
    if not v:
        return "―"
    return f"{np.mean(v):+.{nd}f}" + (f" ± {np.std(v, ddof=1):.{nd}f}" if len(v) > 1 else "")


def load_session(session: Path) -> tuple[dict, list[dict], np.ndarray]:
    meta = read_yaml(session / "session.yaml")
    cols, _, rows = read_csv(session / "runs.csv")
    runs = [dict(zip(cols, r)) for r in rows]
    _, pose = read_csv_array(session / "pose.csv")
    return meta, runs, pose


def summary(runs: list[dict]) -> dict:
    out = {}
    for k in KIND_JA:
        v = [r for r in runs if r["kind"] == k and r["valid"]]
        if not v:
            continue
        g = lambda c: [r[c] for r in v if r.get(c) is not None]
        out[k] = {"n": len(v), "along_m": g("along_m"), "lateral_m": g("lateral_m"), "heading_change_deg": g("heading_change_deg"),
                  "mid_forward_mps": g("mid_forward_mps"), "mid_left_mps": g("mid_left_mps"), "mid_yaw_dps": g("mid_yaw_dps")}
    return out


def _font():
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf"):
        if Path(f).exists():
            font_manager.fontManager.addfont(f)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
            return


def figures(session: Path, runs: list[dict], pose: np.ndarray, gait_s: float) -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _font()
    kinds = [k for k in KIND_JA if any(r["kind"] == k for r in runs)]
    if not kinds:
        return []
    t, x, y, yaw = pose[:, 0], pose[:, 1], pose[:, 2], pose[:, 3]
    out = []
    for name, title in (("trajectories.png", "機体から見たマーカーの軌跡（始めの位置と向きが原点。旋回は向きの変化）"),
                        ("speed.png", f"速さの時間変化（{gait_s} 秒の幅でならした位置の差分、その時の向きから見た速さ）")):
        n = len(kinds)
        fig, axes = plt.subplots(1, n, figsize=(4.3 * n, 3.8), squeeze=False)
        for ax, k in zip(axes[0], kinds):
            for r in [r for r in runs if r["kind"] == k]:
                m = (t >= r["t_start"] - 0.5) & (t <= r["t_end"] + 0.5) & np.isfinite(x)
                h0 = math.radians(np.interp(r["t_start"], t[np.isfinite(yaw)], yaw[np.isfinite(yaw)]))
                f = np.array([math.cos(h0), math.sin(h0)])
                l_ = np.array([-f[1], f[0]])
                i0 = int(np.argmin(np.abs(t - r["t_start"])))
                p0 = np.array([np.nanmedian(x[max(0, i0 - 10):i0 + 1]), np.nanmedian(y[max(0, i0 - 10):i0 + 1])])
                d = np.c_[x[m], y[m]] - p0
                rel = np.c_[t[m] - r["t_start"], d @ f, d @ l_, yaw[m] - math.degrees(h0)]
                c, ls = (INK, "-") if r["valid"] else (GRAY, "--")
                if name == "trajectories.png" and k.startswith("turn"):           # 旋回は位置がほぼ動かないので、向きの変化を時間で
                    ax.plot(rel[:, 0], rel[:, 3], color=c, ls=ls, lw=1.2)
                elif name == "trajectories.png":
                    ax.plot(rel[:, 1], rel[:, 2], color=c, ls=ls, lw=1.2)
                else:
                    col = 2 if k.startswith("turn") else 0 if k in ("forward", "backward") else 1
                    ts, vs = speed_series(rel, rel[0, 0] + gait_s / 2, rel[-1, 0] - gait_s / 2, gait_s)
                    if len(ts):
                        ax.plot(ts, vs[:, col], color=c, ls=ls, lw=1.2)
            if name == "trajectories.png" and k.startswith("turn"):
                ax.set(xlabel="動き始めからの時間 [s]", ylabel="向きの変化（左回りが正）[°]")
            elif name == "trajectories.png":
                ax.plot(0, 0, "o", color=INK, ms=4)
                ax.set(xlabel="前 [m]", ylabel="左 [m]")
                ax.set_aspect("equal", adjustable="datalim")
            else:
                ax.set(xlabel="動き始めからの時間 [s]",
                       ylabel="左回りの速さ [°/s]" if k.startswith("turn") else "前への速さ [m/s]" if k in ("forward", "backward") else "左への速さ [m/s]")
            ax.set_title(f"{KIND_JA[k]}（有効 {sum(r['kind'] == k and r['valid'] for r in runs)} 回）")
            ax.grid(True, color="#e4e3de")
            ax.spines[["top", "right"]].set_visible(False)
        fig.suptitle(title + "。破線は無効")
        fig.tight_layout()
        out.append(session / name)
        fig.savefig(out[-1], dpi=110)
        plt.close(fig)
    return out


def write_report(session: Path) -> Path:
    meta, runs, pose = load_session(session)
    cfg = meta.get("profile", {})
    gait_s = float(cfg.get("segment", {}).get("gait_period_s", 0.5))
    figs = figures(session, runs, pose, gait_s)
    rows = []
    for r in runs:
        rows.append(f"| {r['k']} | {KIND_JA.get(r['kind'], r['kind'])} | {'有効' if r['valid'] else '無効'} | {r['flags'] or ''} | "
                    f"{r['duration_s']:.1f} | {r['along_m']:+.3f} | {r['lateral_m']:+.3f} | {r['heading_change_deg']:+.1f} | "
                    f"{'―' if r['mid_forward_mps'] is None else format(r['mid_forward_mps'], '+.3f')} | "
                    f"{'―' if r['mid_left_mps'] is None else format(r['mid_left_mps'], '+.3f')} | "
                    f"{'―' if r['mid_yaw_dps'] is None else format(r['mid_yaw_dps'], '+.1f')} |")
    sm = summary(runs)
    srows = [f"| {KIND_JA[k]} | {v['n']} | {ms(v['along_m'])} | {ms(v['lateral_m'])} | {ms(v['heading_change_deg'], 1)} | "
             f"{ms(v['mid_forward_mps'])} | {ms(v['mid_left_mps'])} | {ms(v['mid_yaw_dps'], 1)} |" for k, v in sm.items()]
    ev = meta.get("falls") or []
    vis = float(np.mean(pose[:, 4])) if len(pose) else math.nan
    text = f"""# 歩行の測定（labmeasure）

- 機体: {meta.get('robot', '―')}（プロファイル {cfg.get('name', '―')}、{cfg.get('kind', '―')}）
- 日時: {meta.get('started', '―')}、入力: {meta.get('source', '―')}
- 区切り: {meta.get('segmentation', '―')}
- マーカーが見えたフレーム: {100 * vis:.1f} %、カメラの動き（床のマーカーから、最大）: {meta.get('cam_shift_mm_max', '―')} mm
- 転倒らしい出来事: {len(ev)} 回{'（' + '、'.join(f"{e['t']:.1f} s {e['what']}" for e in ev) + '）' if ev else ''}
- メモ: {meta.get('note') or '―'}

## 種類ごと（有効な回）

平均 ± 標準偏差。前・左は始めの向きの座標（m）、向きは左回りが正（°）。速さは動いた時間の真ん中 60 % の平均。

| 種類 | 回数 | 前 [m] | 左 [m] | 向きの変化 [°] | 前への速さ [m/s] | 左への速さ [m/s] | 左回りの速さ [°/s] |
|---|---|---|---|---|---|---|---|
{chr(10).join(srows) if srows else '| ― | 0 | | | | | | |'}

## 1 回ごと

| 回 | 種類 | 判定 | 理由 | 時間 [s] | 前 [m] | 左 [m] | 向きの変化 [°] | 前への速さ [m/s] | 左への速さ [m/s] | 左回りの速さ [°/s] |
|---|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## 図

{chr(10).join(f'- `{f.name}`' for f in figs)}

## ファイル

- `pose.csv`: フレームごとの位置・向き・傾き・高さ（1 行目が列の名前、2 行目が単位）
- `runs.csv`: 1 回ごとの量（同じ形）
- `session.yaml`: 条件（プロファイル・校正・配置・メモ）と結果の要約
"""
    (session / "README.md").write_text(text)
    return session / "README.md"
