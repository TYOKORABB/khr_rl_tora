"""12/23〜24 の機体 B の本番は 5 つの通し（本体・part2・part3・part4_fwdflip・part5）に分かれた。runs.jsonl を合わせて方向ごとにまとめる（2026-12-24）。

量は auto_measure が 1 回ごとに書いた値（along_m・lateral_m・heading_change_deg・rate）をそのまま使い、計算し直さない。
  python experiments/real/20261223_auto/combine_sessions.py [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SESSIONS = [("本体", HERE), ("part2", HERE / "part2"), ("part3", HERE / "part3"), ("part4", HERE / "part4_fwdflip"), ("part5", HERE / "part5")]
ORDER = ["forward", "backward", "left", "right", "turn_left", "turn_right"]


def ms(v, nd=3):
    v = [x for x in v if x is not None]
    if not v:
        return "―"
    return f"{np.mean(v):+.{nd}f} ± {np.std(v, ddof=1):.{nd}f}" if len(v) > 1 else f"{v[0]:+.{nd}f}"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--json", default=None)
    a = p.parse_args()
    runs = []
    for name, d in SESSIONS:
        for line in (d / "runs.jsonl").read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                r["session"] = name
                runs.append(r)
    out = {"n_runs": len(runs), "by_dir": {}}
    print(f"全 {len(runs)} 回: " + "、".join(f"{k} {sum(r['result'] == k for r in runs)}" for k in sorted({r['result'] for r in runs})))
    print("| 方向 | 有効（うち逆向き） | 前 [m] | 左 [m] | 向きの変化 [°] | 指令の区間の速さ | 指令に対する割合 |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for d in ORDER:
        v = [r for r in runs if r["dir"] == d and r["result"] == "有効"]
        if not v:
            continue
        rate = [r["rate"] for r in v if r.get("rate")]
        ax = rate[0]["axis"] if rate else None
        spd = [x[ax] for x in rate]
        ratio = [x["ratio"] for x in rate]
        unit = "°/s" if ax == "yaw_dps" else "m/s"
        nd = 1 if ax == "yaw_dps" else 3
        print(f"| {v[0]['name']} | {len(v)}（{sum(r['flip'] for r in v)}） | {ms([r['along_m'] for r in v])} | {ms([r['lateral_m'] for r in v])} | "
              f"{ms([r['heading_change_deg'] for r in v], 1)} | {ms(spd, nd)} {unit} | {np.mean(ratio):.0%} |")
        out["by_dir"][d] = {"n_valid": len(v), "n_flip": sum(r["flip"] for r in v),
                            "along_m": [r["along_m"] for r in v], "lateral_m": [r["lateral_m"] for r in v],
                            "heading_change_deg": [r["heading_change_deg"] for r in v], "rate_axis": ax, "rate": spd, "ratio": ratio,
                            "sessions": [f"{r['session']}#{r['k']}" for r in v]}
    if a.json:
        Path(a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
