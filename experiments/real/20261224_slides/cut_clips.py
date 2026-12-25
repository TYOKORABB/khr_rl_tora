"""発表（2/12）用に、まとめの動画から方向ごとに 1 回ずつ切り出す（2026-12-24）。

選び方: 有効・普通の向き（逆向きでない）の回のうち、指令の区間の速さがその方向の中央値に最も近い回（代表の回）。
まとめの動画（make_review_video.py の出力）の章の始まりから、次の章の始まりまでを、再エンコードして切り出す。
重ねてある絵（黄の実機の軌跡、桃のシミュ（比例ゲイン 25）、水色のシミュ（比例ゲイン 10）、拡大、字幕）はそのまま。

    python experiments/real/20261224_slides/cut_clips.py
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "media/videos/auto_measure/20261223_night_review.mp4"
DST = ROOT / "media/videos/auto_measure/slides_20261224"
CH = ROOT / "experiments/real/20261224_video/CHAPTERS.md"
JP = {"forward": "前進", "backward": "後退", "left": "左", "right": "右", "turn_left": "左旋回", "turn_right": "右旋回"}
FF = str(Path.home() / ".local/bin/ffmpeg")


def secs(s: str) -> float:
    m, r = s.split(":")
    return int(m) * 60 + float(r)


def main() -> int:
    trend = json.load(open(ROOT / "experiments/real/20261224_backward/backward_trend.json"))
    chap = []
    for line in CH.read_text().splitlines():
        m = re.match(r"\| (\d+:\d+\.\d) \| (.+) \|$", line)
        if m:
            chap.append((secs(m.group(1)), m.group(2)))
    DST.mkdir(parents=True, exist_ok=True)
    out = ["# 発表用の切り出し（方向ごとの代表の回）", "", "| 方向 | 回 | 速さ | 方向の中央値 | ファイル |", "|---|---|---|---|---|"]
    for d, jp in JP.items():
        rr = [r for r in trend if r["dir"] == d and not r["flip"]]
        med = float(np.median([abs(r["rate"]) for r in trend if r["dir"] == d]))
        best = min(rr, key=lambda r: abs(abs(r["rate"]) - med))
        title = f"{best['sess']} の {best['k']} 回目 {jp}"
        i = next(n for n, (_, c) in enumerate(chap) if c.endswith(title) and re.match(r"\d+/53 ", c))
        t0, t1 = chap[i][0], chap[i + 1][0]
        name = f"{list(JP).index(d) + 1}_{d}.mp4"
        subprocess.run([FF, "-y", "-loglevel", "error", "-ss", f"{t0:.2f}", "-i", str(SRC), "-t", f"{t1 - t0:.2f}",
                        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-an", str(DST / name)], check=True)
        unit = "°/s" if "turn" in d else "m/s"
        out.append(f"| {jp} | {title} | {abs(best["rate"]):.{1 if "turn" in d else 3}f} {unit} | {med:.{1 if "turn" in d else 3}f} {unit} | `{name}` |")
        print(out[-1])
    (DST / "README.md").write_text("\n".join(out) + "\n\n作り方: `experiments/real/20261224_slides/cut_clips.py`。数値は今の配置（メジャーの補正あり）。\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
