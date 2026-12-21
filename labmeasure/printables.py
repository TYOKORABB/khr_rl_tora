"""印刷するもの: 床のマーカー・機体のマーカー・校正の板を、実寸の PDF（A4、1 ページに 1 枚）に。

「実際のサイズ」「100 %」で印刷する（「用紙に合わせる」にしない）。各ページの 10 cm の目盛りを定規で測って、印刷の倍率を確かめる。
マーカーの一辺は黒い四角の外側の辺（白いふちは含めない）。プロファイルの size_m には、印刷したものを定規で測った値を書く。
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from labmeasure.core import CH_MK, CH_SQ, CH_SQUARES, DICT, charuco_board

A4 = (0.210, 0.297)


def _page(pdf, img: np.ndarray, side_m: tuple[float, float], title: str, note: str):
    import matplotlib.pyplot as plt
    from labmeasure.report import _font
    _font()
    fig = plt.figure(figsize=(A4[0] / 0.0254, A4[1] / 0.0254))
    W, H = A4
    w, h = side_m
    x0, y0 = (W - w) / 2, max(0.024, H - 0.028 - h if h > 0.2 else (H - h) / 2)     # 見出しの下 28 mm から（大きな板）か、中央
    ax = fig.add_axes([x0 / W, y0 / H, w / W, h / H])
    ax.imshow(img, cmap="gray", vmin=0, vmax=255, interpolation="nearest")
    ax.axis("off")
    fig.text(0.5, 1 - 0.012 / H, title, ha="center", va="top", fontsize=13)
    fig.text(0.5, 1 - 0.022 / H, note, ha="center", va="top", fontsize=8)
    sb = fig.add_axes([0.02 / W, 0.012 / H, 0.10 / W, 0.004 / H])         # 10 cm の目盛り
    sb.add_patch(plt.Rectangle((0, 0), 1, 1, color="black"))
    sb.set_xlim(0, 1), sb.set_ylim(0, 1), sb.axis("off")
    fig.text(0.02 / W, 0.018 / H, "この黒い帯が 10.0 cm なら倍率は正しい", fontsize=8)
    pdf.savefig(fig)
    plt.close(fig)


def write_pdf(out: Path, cfg: dict) -> Path:
    from matplotlib.backends.backend_pdf import PdfPages
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fm, rm = cfg["floor_markers"], cfg["robot_marker"]
    with PdfPages(out) as pdf:
        for i in fm["ids"]:
            s = float(fm["size_m"])
            _page(pdf, ARUCO_IMG(int(i)), (s, s), f"床のマーカー ID {i}（一辺 {s * 1000:.0f} mm）",
                  "床に貼る。向きはそろえなくてよい。光が反射しない紙・つや消しのテープで")
        s = float(rm["size_m"])
        _page(pdf, ARUCO_IMG(int(rm["id"])), (s, s), f"機体のマーカー ID {rm['id']}（一辺 {s * 1000:.0f} mm）",
              "機体の背中に水平に、上の辺を機体の前へ向けて貼る（README の「機体のマーカー」）")
        b = charuco_board()
        nx, ny = CH_SQUARES
        img = b.generateImage((nx * 100, ny * 100), marginSize=0)
        _page(pdf, img, (nx * CH_SQ, ny * CH_SQ), f"校正の板（ChArUco {nx}×{ny}、1 マス {CH_SQ * 1000:.0f} mm・マーカー {CH_MK * 1000:.0f} mm）",
              "厚紙かアクリル板に平らに貼る（反りがあると校正が狂う）")
    return out


def ARUCO_IMG(i: int, px: int = 600) -> np.ndarray:
    return cv2.aruco.generateImageMarker(DICT, i, px)
