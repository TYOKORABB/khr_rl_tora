"""12/4 のゼミの V3b（シードの比較の動画）の文字を、卒論の用語で描き直す（2026-12-04、6 回目の版）。

本人「文章が全体的にAIっぽい」を受けて、スライドと同じ書き方にそろえる。元の動画（quad/jobs/v31_seeds_compare_video.sh）は
シミュレーションを回し直すと時間がかかるので、絵はそのままにして、文字の部分だけを塗り直す:
  - 上の見出しの帯（高さ 124 px）: 「① 学習 100 回目　その場旋回を最初に覚えるのは？」→「① 100イテレーション目　旋回できたのはシード2のみ」など。
    2 行目の指令と経過時間も「指令：左旋回0.50 rad/s　経過時間 2.0秒」の形で描き直す（経過時間は場面の始まりからの時刻。元の表示と切り替わりの前後 13 フレームで一致を確認）。
  - 場面の番号は元の 9 場面の番号（①③④⑨）ではなく、切り出した 4 場面の順に ①〜④ と振り直す。
  - 各画面の左上の札「seed 1」→「シード1」（色の印はそのまま）。
  - 外乱の場面の下の「押した回数 30」→「外乱の回数 30」（同じ 5 文字なので数字の位置は変わらない）。
位置と文字の大きさは quad/khr_quad_progress.py の ComparePainter（1920 × 1080、s = 1.5、画面 624 px、間 12 px、上端 126 px）と同じ。

  python docs/tools/make_seminar_20261204_relabel_seeds.py media/videos/seminar_20261204/clips/V3b_seeds.mp4
  （make_seminar_20261204_clips.sh が切り出しのあとに呼ぶ。入力を上書きする）
"""

from __future__ import annotations

import sys
from pathlib import Path

import imageio.v2 as iio
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc"
S = 1.5
P, GAP, TOP = 624, 12, 126
BG = (20, 22, 28)
SEED_RGB = [(57, 135, 229), (217, 89, 38), (25, 158, 112)]
FPS = 25
# 場面: (始まりのフレーム, 番号, イテレーション, 見出し, 指令の文字を返す関数, 外乱の場面か)
# 始まりのフレームは見出しの番号の画素が変わる所（126・351・601、全 726 フレーム）。元の「経過」は (k − 始まり) × 0.04 秒と一致する。
SCENES = [
    (0, "①", 100, "左旋回ができたのはシード2のみ", lambda t: "指令：左旋回0.50 rad/s", False),
    (126, "②", 300, "シード3も旋回できる。前進できたのはシード1のみ",
     lambda t: "指令：左旋回0.50 rad/s" if t < 2.99 else "指令：前進0.30 m/s", False),
    (351, "③", 400, "外乱への強さ：前進を覚えた直後",
     lambda t: "指令：5種類（各6体）　最大強度の外乱（3秒ごと、乱数は3シードで共通）", True),
    (601, "④", 3999, "学習完了：後脚の幅と胴体の傾きが異なる（後方から撮影）", lambda t: "指令：前進0.30 m/s", False),
]


def main(path: str) -> None:
    src = Path(path)
    tmp = src.with_name(src.stem + "_relabel.mp4")
    f_mid = ImageFont.truetype(FONT, int(30 * S), index=0)
    f_small = ImageFont.truetype(FONT, int(22 * S), index=0)
    reader = iio.get_reader(str(src))
    writer = iio.get_writer(str(tmp), fps=FPS, codec="libx264", quality=8, macro_block_size=8)
    n = 0
    for k, fr in enumerate(reader):
        k0, idx, it, title, cmd, crowd = [sc for sc in SCENES if sc[0] <= k][-1]
        t = (k - k0) / FPS
        img = Image.fromarray(fr).convert("RGB")
        d = ImageDraw.Draw(img)
        # 見出しの帯
        d.rectangle([0, 0, img.width, 124], fill=BG)
        head = f"{idx}  {it}イテレーション目"
        d.text((GAP, 10 * S), head, font=f_mid, fill=(255, 255, 255))
        d.text((GAP + d.textlength(head, font=f_mid) + 24 * S, 17 * S), title, font=f_small, fill=(255, 210, 90))
        d.text((GAP, 50 * S), f"{cmd(t)}　経過時間 {t:3.1f}秒", font=f_small, fill=(230, 230, 230))
        for i in range(3):
            x = GAP + i * (P + GAP)
            # 札（元の半透明の札より大きく、不透明で塗る）
            lab = f"シード{i + 1}"
            tw = d.textlength(lab, font=f_small)
            d.rounded_rectangle([x + 10 * S, TOP + 10 * S, x + max(46 * S + tw, 125 * S), TOP + 46 * S], 8 * S, fill=(32, 34, 40))
            d.rounded_rectangle([x + 18 * S, TOP + 20 * S, x + 32 * S, TOP + 34 * S], 3 * S, fill=SEED_RGB[i])
            d.text((x + 38 * S, TOP + 13 * S), lab, font=f_small, fill=(255, 255, 255))
            if crowd:   # 2 行目の「押した回数」だけを塗り直す（数字はそのまま）
                y = TOP + P + (10 + 32) * S
                old_w = d.textlength("押した回数", font=f_small)
                d.rectangle([x + 6 * S - 2, y + 2, x + 6 * S + old_w + 2, y + 32 * S - 2], fill=BG)
                d.text((x + 6 * S, y), "外乱の回数", font=f_small, fill=(235, 235, 235))
        writer.append_data(np.asarray(img))
        n += 1
    writer.close()
    reader.close()
    tmp.replace(src)
    print(f"→ {src}（{n} フレームの文字を描き直した）")


if __name__ == "__main__":
    main(sys.argv[1])
