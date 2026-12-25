"""12/23〜24 夜の録画を 1 本にまとめ、解説を入れる（2026-12-24、本人「録画の確認をしたいから、主要な動画ファイルを一つにし、解説を入れた動画を作成して」）。

中身（章ごと、VLC などで章を飛べる）:
  1. はじめの説明（タイトル・見方・章の一覧）
  2. 始めの位置へ戻る例（4 倍速）
  3. 本番の全回（本体・part2・part3・part4・part5、時刻の順、1 倍速）。実機の軌跡（黄）と、同じ始めの位置・向きから動かした
     シミュの軌跡（比例ゲイン 25 = 学習の設定は桃、比例ゲイン 10 は水色）を重ね、右上に機体のまわりの拡大
  4. 機体の異常で止めた 2 回（23:36・23:43、本番の前）
  5. 半自動のテープの確かめ（4 倍速）、床に置いた板（4 倍速）
  6. まとめ（方向ごとの結果とシミュ、精度）

距離と速さは本番の配置（メジャーの補正あり）の値。縮尺の見直し（../20261224_board_floor/）で 1.05 % 小さくなる見込み。
生の録画は real/data/raw/auto_measure/ に残る（git に入れない）。出力も git に入れない（*.mp4）。

  python experiments/real/20261224_video/make_review_video.py [--out media/videos/auto_measure/20261223_night_review.mp4] [--limit N] [--snap DIR]
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from real.overhead_cam import PoseEstimator  # noqa: E402

AUTO = ROOT / "experiments/real/20261223_auto"
RAW = ROOT / "real/data/raw/auto_measure"
FFMPEG = str(Path.home() / ".local/bin/ffmpeg")
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc"
FONT_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
W, H, FPS = 1920, 1080, 30

SESSIONS = [("本体", AUTO), ("part2", AUTO / "part2"), ("part3", AUTO / "part3"), ("part4", AUTO / "part4_fwdflip"), ("part5", AUTO / "part5")]
STOPPED = [("23:36 ファーム .5", AUTO / "stopped_robotB_g5_2336"), ("23:43 ファーム .4", AUTO / "stopped_robotB_g4_2343")]
DIRS = {"forward": "前進", "backward": "後退", "left": "左", "right": "右", "turn_left": "左旋回", "turn_right": "右旋回"}
# シミュの指令の区間の速さ（../20261223_auto/*/README_draft.md の表、比例ゲイン 25・10）
SIM_RATE = {"forward": (0.227, 0.156), "backward": (-0.265, -0.180), "left": (0.112, 0.080), "right": (-0.099, -0.072),
            "turn_left": (28.8, 25.5), "turn_right": (-29.2, -26.0)}
CABLE = {(c["sess"], c["k"]): c for c in json.loads((ROOT / "experiments/real/20261224_cable/cable_motion.json").read_text())} \
    if (ROOT / "experiments/real/20261224_cable/cable_motion.json").exists() else {}
YELLOW, PINK, CYAN, RED, ORANGE, WHITE, GRAY = (0, 230, 255), (200, 80, 255), (255, 220, 0), (60, 60, 255), (0, 160, 255), (255, 255, 255), (180, 180, 180)

_fonts: dict = {}


def font(size: int, bold: bool = False):
    k = (size, bold)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(FONT_B if bold else FONT, size)
    return _fonts[k]


def rgb(bgr):
    return (bgr[2], bgr[1], bgr[0])


# ---- 文字の板 ----------------------------------------------------------------------------------------------
_panels: dict = {}


def panel(lines: list, pad: int = 14, alpha: int = 170, width: int | None = None) -> np.ndarray:
    """lines: [(文字, 大きさ, 色 BGR, 太字)] → BGRA の板（半透明の黒の上に文字）。"""
    key = (tuple(lines), pad, alpha, width)
    if key in _panels:
        return _panels[key]
    tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    sizes = [tmp.textbbox((0, 0), t or " ", font=font(s, b)) for t, s, _, b in lines]
    w = width or max(bb[2] for bb in sizes) + 2 * pad
    hs = [int(s * 1.45) for _, s, _, _ in lines]
    h = sum(hs) + 2 * pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, alpha))
    d = ImageDraw.Draw(im)
    y = pad
    for (t, s, c, b), hh in zip(lines, hs):
        d.text((pad, y), t, font=font(s, b), fill=rgb(c) + (255,))
        y += hh
    arr = cv2.cvtColor(np.array(im), cv2.COLOR_RGBA2BGRA)
    _panels[key] = arr
    return arr


def blend(img: np.ndarray, p: np.ndarray, x: int, y: int):
    h, w = p.shape[:2]
    x, y = max(0, min(x, img.shape[1] - w)), max(0, min(y, img.shape[0] - h))
    a = p[:, :, 3:4].astype(np.float32) / 255.0
    roi = img[y:y + h, x:x + w].astype(np.float32)
    img[y:y + h, x:x + w] = (roi * (1 - a) + p[:, :, :3].astype(np.float32) * a).astype(np.uint8)


def card(lines: list, title: str | None = None) -> np.ndarray:
    """黒い画面に文字（はじめの説明・まとめ）。lines: [(文字, 大きさ, 色, 太字)] または表の行 ("TABLE", [列...], [x...], 大きさ, 色)。"""
    im = Image.new("RGB", (W, H), (12, 12, 12))
    d = ImageDraw.Draw(im)
    y = 90
    if title:
        d.text((110, y), title, font=font(54, True), fill=(255, 255, 255))
        y += 110
    for ln in lines:
        if ln[0] == "TABLE":
            _, cols, xs, s, c = ln
            for t, x in zip(cols, xs):
                d.text((x, y), t, font=font(s), fill=rgb(c))
            y += int(s * 1.55)
        else:
            t, s, c, b = ln
            d.text((110, y), t, font=font(s, b), fill=rgb(c))
            y += int(s * 1.6)
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)


# ---- 録画 --------------------------------------------------------------------------------------------------
class Rec:
    def __init__(self, d: Path):
        self.dir = d
        self.T = np.loadtxt(d / "cam_t.csv", delimiter=",", skiprows=1)
        self.cap = cv2.VideoCapture(str(d / "cam.mp4"))
        self.n = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        p = d / "poses.npz"
        self.P = np.load(p)["rows"] if p.exists() else None
        self.pos = -1

    def frame_at(self, t: float) -> int:
        return int(min(max(np.searchsorted(self.T[:, 1], t), 0), min(len(self.T), self.n) - 1))

    def read(self, fi: int):
        if fi != self.pos + 1:
            if 0 < fi - self.pos <= 12:                  # 少し先なら読み飛ばす（seek より速い）
                while self.pos + 1 < fi:
                    self.cap.grab()
                    self.pos += 1
            else:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
        ok, img = self.cap.read()
        self.pos = fi
        return img if ok else None


class Out:
    def __init__(self, path: Path, dry: bool = False):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.dry, self.n = path, dry, 0
        if dry:
            return
        self.p = subprocess.Popen([FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
                                   "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", str(path)],
                                  stdin=subprocess.PIPE)

    def put(self, img: np.ndarray):
        if not self.dry:
            self.p.stdin.write(np.ascontiguousarray(img).tobytes())
        self.n += 1

    def close(self):
        if not self.dry:
            self.p.stdin.close()
            self.p.wait()


# ---- 図形 --------------------------------------------------------------------------------------------------
class Proj:
    def __init__(self, est: PoseEstimator):
        self.est = est
        self.rv = cv2.Rodrigues(est.R)[0]

    def px(self, xy: np.ndarray) -> np.ndarray:
        if len(xy) == 0:
            return np.zeros((0, 2), np.int32)
        P = np.c_[xy, np.full(len(xy), self.est.h)].astype(np.float64)
        q, _ = cv2.projectPoints(P, self.rv, self.est.t.astype(np.float64), self.est.K, self.est.dist)
        return q.reshape(-1, 2)


def sim_path(dir_key: str, kp: int, p0) -> tuple[np.ndarray, np.ndarray]:
    d = json.loads((ROOT / f"experiments/real/auto_measure/sim_traj/{dir_key}_kp{kp}.json").read_text())
    a = np.array(d["xy_t"])                     # 時刻・前・左・向き（始めの向きから）
    x0, y0, psi = p0
    c, s = math.cos(psi), math.sin(psi)
    xy = np.c_[x0 + c * a[:, 1] - s * a[:, 2], y0 + s * a[:, 1] + c * a[:, 2]]
    return a[:, 0], xy


def phase_names(schedule: str, dir_key: str):
    out, t = [], 0.0
    for seg in schedule.split(","):
        cmd, dur = seg.split(":")
        v = [float(x) for x in cmd.split("/")]
        if all(abs(x) < 1e-9 for x in v):
            n = "足踏み（指令 0）"
        elif len(v) == 1:
            n = f"{'前' if v[0] > 0 else '後ろ'}へ {abs(v[0])} m/s"
        elif len(v) == 2:
            n = f"{'左' if v[1] > 0 else '右'}へ {abs(v[1])} m/s"
        else:
            n = f"{'左' if v[2] > 0 else '右'}旋回 {abs(v[2])} rad/s（{math.degrees(abs(v[2])):.1f}°/s）"
        out.append((t, t + float(dur), n))
        t += float(dur)
    return out, t


def sched_text(schedule: str, dir_key: str) -> str:
    ph, _ = phase_names(schedule, dir_key)
    return " → ".join(f"{n.split('（')[0] if n.startswith('足踏み') else n} {b - a:.0f} 秒" for a, b, n in ph)


# ---- 章 ----------------------------------------------------------------------------------------------------
class Video:
    def __init__(self, out: Out, est: PoseEstimator, snap: Path | None):
        self.out, self.proj, self.snap = out, Proj(est), snap
        self.chapters: list[tuple[float, str]] = []
        self.recs: dict[Path, Rec] = {}

    def rec(self, d: Path) -> Rec:
        if d not in self.recs:
            self.recs[d] = Rec(d)
        return self.recs[d]

    def chapter(self, title: str):
        self.chapters.append((self.out.n / FPS, title))
        print(f"[章] {self.out.n / FPS:7.1f} s  {title}", flush=True)

    def still(self, img: np.ndarray, seconds: float):
        if self.out.dry:
            self.out.n += int(seconds * FPS)
            return
        for _ in range(int(seconds * FPS)):
            self.out.put(img)

    def snapshot(self, img, name):
        if self.snap:
            self.snap.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(self.snap / f"{name}.jpg"), cv2.resize(img, None, fx=0.5, fy=0.5))

    def clip(self, rec: Rec, t0: float, t1: float, speed: float, draw, snap_name: str | None = None):
        """t0〜t1（単調時計）を speed 倍で。draw(img, t) が重ね書きする。"""
        f0, f1 = rec.frame_at(t0), rec.frame_at(t1)
        n_out = max(1, int((f1 - f0) / speed))
        if self.out.dry:
            self.out.n += n_out
            return
        for i in range(n_out):
            fi = f0 + int(round(i * speed))
            img = rec.read(fi)
            if img is None:
                break
            t = rec.T[min(fi, len(rec.T) - 1), 1]
            draw(img, t)
            self.out.put(img)
            if snap_name and i == int(n_out * 0.6):
                self.snapshot(img, snap_name)

    # 実機の軌跡・シミュ・拡大
    def run_overlay(self, rec: Rec, r: dict, caption: list, t_go: float, schedule: str, dir_key: str, sims: bool = True):
        ph, t_sched = phase_names(schedule, dir_key)
        p0 = r.get("p0")
        sp = {kp: sim_path(dir_key, kp, p0) for kp in (25, 10)} if (sims and p0) else {}
        P = rec.P
        legend = panel([("黄: 実機（背中のマーカー）", 24, YELLOW, False), ("桃: シミュ 比例ゲイン 25（学習の設定）", 24, PINK, False),
                        ("水色: シミュ 比例ゲイン 10", 24, CYAN, False)] if sp else [("黄: 実機（背中のマーカー）", 24, YELLOW, False)])
        if P is not None:
            P = P[np.isfinite(P[:, 1:4]).all(1)]
        cap = panel(caption)

        def draw(img, t):
            dt = t - t_go
            # シミュ（同じ始めの位置・向きから）
            for kp, col in ((10, CYAN), (25, PINK)):
                if kp in sp:
                    ts, xy = sp[kp]
                    k = int(np.searchsorted(ts, max(dt, 0.0), side="right"))
                    q = self.proj.px(xy[:max(k, 1)]).astype(np.int32)
                    if len(q) > 1:
                        cv2.polylines(img, [q], False, col, 2, cv2.LINE_AA)
                    if dt >= 0:
                        cv2.circle(img, tuple(q[-1]), 7, col, 2, cv2.LINE_AA)
            # 実機
            cur = None
            if P is not None:
                m = (P[:, 0] >= t_go - 0.5) & (P[:, 0] <= t)
                if m.any():
                    q = self.proj.px(P[m, 1:3]).astype(np.int32)
                    if len(q) > 1:
                        cv2.polylines(img, [q], False, YELLOW, 3, cv2.LINE_AA)
                    cur = q[-1]
            # 拡大（機体のまわり）
            if cur is not None:
                cs = 160
                x0, y0 = int(np.clip(cur[0] - cs, 0, W - 2 * cs)), int(np.clip(cur[1] - cs, 0, H - 2 * cs))
                crop = cv2.resize(img[y0:y0 + 2 * cs, x0:x0 + 2 * cs], (480, 480), interpolation=cv2.INTER_LINEAR)
                cv2.rectangle(crop, (0, 0), (479, 479), WHITE, 2)
                img[20:500, W - 500:W - 20] = crop
            # いまの区間
            if dt < 0:
                now = "go の前（四脚の姿勢）"
            elif dt < t_sched:
                now = next(n for a, b, n in ph if a <= dt < b)
            else:
                now = "指令の列が終わった → 止まる（四脚の姿勢へ）"
            blend(img, cap, 20, 20)
            blend(img, panel([(f"go から {dt:+5.1f} 秒　いま: {now}", 30, WHITE, True)]), 20, H - 80)
            blend(img, legend, W - legend.shape[1] - 20, H - legend.shape[0] - 20)
        return draw


def runs_of(sdir: Path):
    return [json.loads(l) for l in open(sdir / "runs.jsonl")]


def run_caption(idx: int, total: int, sess: str, r: dict, note: list) -> list:
    dk = r["dir"]
    head = f"{idx} / {total}　{sess} の {r['k']} 回目　{DIRS[dk]}{'（逆向き）' if r.get('flip') else ''}　{r['time'][11:19]}"
    lines = [(head, 34, WHITE, True), ("指令: " + sched_text(r["schedule"], dk), 24, GRAY, False)]
    if r["result"] == "有効":
        lines.append((f"有効　前 {r['along_m']:+.3f} m　左 {r['lateral_m']:+.3f} m　向きの変化 {r['heading_change_deg']:+.1f}°", 26, WHITE, False))
        rt = r.get("rate") or {}
        ax = rt.get("axis")
        if ax:
            turn = ax == "yaw_dps"
            u, f = ("°/s", ".1f") if turn else ("m/s", ".3f")
            s25, s10 = SIM_RATE[dk]
            lines.append((f"指令の区間の速さ {rt[ax]:+{f}} {u}（指令の {rt['ratio'] * 100:.0f} %）　シミュ 比例ゲイン 25: {s25:+{f}}・10: {s10:+{f}}", 26, WHITE, False))
    else:
        lines.append((f"{r['result']}: {r.get('reason')}", 26, RED, True))
    c = CABLE.get((sess, r["k"]))
    if c:
        lines.append((f"電源ケーブルが go の前から動いた量（目安）: 機体から 0.4 m より遠く {c['far_end_cm']:.0f} cm、機体の近く 最大 {c['near_max_cm']:.0f} cm", 22, GRAY, False))
    lines += note
    return lines


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "media/videos/auto_measure/20261223_night_review.mp4"))
    ap.add_argument("--limit", type=int, default=None, help="本番の回をこの数だけ（試し）")
    ap.add_argument("--snap", default=None, help="各章の静止画を書くフォルダ（確かめ用）")
    ap.add_argument("--skip-runs", action="store_true", help="本番の全回の章を飛ばす（ほかの章の試し）")
    ap.add_argument("--chapters-only", action="store_true", help="書き出さずに長さだけ数え、できている --out の動画の章を入れ直す")
    a = ap.parse_args()
    calib = json.loads((ROOT / "real/calib/overhead_cam.json").read_text())
    lay = json.loads((AUTO / "layout.json").read_text())
    est = PoseEstimator(calib, lay)
    out = Out(Path(a.out).with_suffix(".nochap.mp4"), dry=a.chapters_only)
    v = Video(out, est, Path(a.snap) if a.snap else None)

    allruns = [(name, sdir, r) for name, sdir in SESSIONS for r in runs_of(sdir)]
    total = len(allruns)
    outlier = {("part2", "left")}                       # 向きの変化 +35.9°、本人に確認をお願いしている回

    # 章の一覧（長さを先に見積もる）
    plan = [("はじめに", 21.0), ("始めの位置へ戻る例（4 倍速）", None), ("本番の全 53 回（1 倍速）", None), ("機体の異常で止めた 2 回（本番の前）", None),
            ("半自動のテープの確かめ（4 倍速）", None), ("床に置いた板（4 倍速）", None), ("まとめ", 24.0)]

    # 1. はじめに
    v.chapter("はじめに")
    v.still(card([("方策 khr-quadruped31-s2 model_3999、ファーム khr-getup.4、機体 B", 34, WHITE, False),
                  ("2026-12-23 23:36 〜 12-24 01:03（研究室の床）", 34, WHITE, False),
                  ("", 20, WHITE, False),
                  ("真上のカメラ（TC-MC100、床から約 1.78 m）で、背中のマーカーを追う", 34, WHITE, False),
                  ("1 回ごとに、機体が自分で始めの位置へ戻ってから歩く（本番では戻る所を省く）", 34, WHITE, False),
                  ("6 方向（前進・後退・左・右・左旋回・右旋回）× 2 周＋逆向き、全 53 回（有効 50）", 34, WHITE, False),
                  ("", 20, WHITE, False),
                  ("このあと: 戻る例 → 本番の全回 → 止まった 2 回 → テープの確かめ → 板 → まとめ", 30, GRAY, False),
                  ("VLC などの章（チャプター）で飛べる", 30, GRAY, False)], "四脚歩行の自動測定（12/23〜24 夜）"), 9.0)
    v.still(card([("黄の線: 実機の背中のマーカーの軌跡（go の 0.5 秒前から）", 34, YELLOW, False),
                  ("桃の線と丸: シミュ（比例ゲイン 25 = 学習の設定）。同じ指令を、実機と同じ始めの位置・向きから", 34, PINK, False),
                  ("水色の線と丸: シミュ（比例ゲイン 10）。実機の前進・右・右旋回の速さに近い", 34, CYAN, False),
                  ("右上: 機体のまわりの拡大（2 倍弱）", 34, WHITE, False),
                  ("左上: 回の番号・指令・結果、左下: go からの時間といまの区間", 34, WHITE, False),
                  ("", 20, WHITE, False),
                  ("距離と速さは本番の配置の値。縮尺の見直し（板と背中のマーカーの印刷の大きさ）で 1.05 % 小さくなる見込み", 30, GRAY, False),
                  ("シミュには止まる動作がない（指令の列の終わりで止まったまま）", 30, GRAY, False)], "見方"), 12.0)

    # 2. 戻る例: 本体の 1 回目の終わり → 2 回目の go
    v.chapter("始めの位置へ戻る例（4 倍速）")
    rs0 = runs_of(AUTO)
    s0 = json.loads((AUTO / "session.json").read_text())
    rec0 = v.rec(Path(s0["raw_dir"]))
    pairs = [(a_, b_) for a_, b_ in zip(rs0, rs0[1:]) if a_.get("t_end_mono") and b_.get("t_go_mono")]
    r1, r2 = max(pairs[:6], key=lambda p: p[1]["t_go_mono"] - p[0]["t_end_mono"])     # 戻る歩きがいちばん長い組（本体の 2 → 3 回目）
    cap = panel([("始めの位置へ戻る（4 倍速）", 34, WHITE, True),
                 (f"本体の {r1['k']} 回目（{DIRS[r1['dir']]}）が終わったあと、{r2['k']} 回目（{DIRS[r2['dir']]}）の始めの位置・向きへ自分で歩いて戻る", 26, WHITE, False),
                 ("戻る歩き方も同じ方策（指令は位置と向きのずれから作る）。本番はずれ 50 mm・5° 以内で次へ", 26, GRAY, False)])

    def d_ret(img, t):
        blend(img, cap, 20, 20)
        blend(img, panel([(f"本体の {r1['k']} 回目の終わりから {t - r1['t_end_mono']:5.1f} 秒", 30, WHITE, True)]), 20, H - 80)
    v.clip(rec0, r1["t_end_mono"] + 3.0, r2["t_go_mono"] - 0.5, 4.0, d_ret, "02_return")

    # 3. 本番
    v.chapter("本番の全 53 回（1 倍速）")
    idx = 0
    prev_end = {}
    for name, sdir, r in allruns:
        idx += 1
        if (a.limit and idx > a.limit) or a.skip_runs:
            break
        s = json.loads((sdir / "session.json").read_text())
        rec = v.rec(Path(s["raw_dir"]))
        note = []
        if (name, r["dir"]) in outlier and r["result"] == "有効":
            note.append(("確かめてほしい回: 向きの変化 +35.9°（ほかの左は +18° 前後）。手や物が触れていないか", 26, ORANGE, True))
        if r.get("flip"):
            note.append(("逆向き: いつもと反対の向きで始める（床や部屋の側の影響を分けるため）", 22, GRAY, False))
        if r["result"] == "機体の異常":
            note.append(("このあと本人の決定で見張りの判定を変えた（NOTES_20261223.md）", 22, GRAY, False))
        if r.get("t_go_mono") is None:                       # 時刻の記録がない回（戻れない・part2 の 4 回目の止まり）: 前の回の終わり → 次の回の go
            v.chapter(f"{idx}/{total} {name} の {r['k']} 回目 {DIRS[r['dir']]}{'（逆）' if r.get('flip') else ''}: {r['result']}")
            rr = runs_of(sdir)
            j = [x["k"] for x in rr].index(r["k"])
            ta = rr[j - 1]["t_end_mono"] + 3.0 if j > 0 and rr[j - 1].get("t_end_mono") else float(rec.T[0, 1])
            tb = rr[j + 1]["t_go_mono"] - 0.5 if j + 1 < len(rr) and rr[j + 1].get("t_go_mono") else float(rec.T[-1, 1])
            if r["result"] == "戻れない":
                sp, extra = 8.0, "始めの位置へ 42 秒で戻れず（ずれ 38 mm・−8.6°）→ 測らずに次の回へ（8 倍速）"
            else:
                sp, extra = 2.0, "この回は時刻が記録に残っていないので、前の回の終わりから録画の終わりまで（2 倍速）。始めの位置へ戻ったあと歩き、止まる"
            cap = panel(run_caption(idx, total, name, r, [(extra, 26, ORANGE, True)] + note))

            def d_fail(img, t, cap=cap, ta=ta):
                blend(img, cap, 20, 20)
                blend(img, panel([(f"前の回の終わりから {t - ta + 3.0:5.1f} 秒", 30, WHITE, True)]), 20, H - 80)
            v.clip(rec, ta, tb, sp, d_fail, f"03_{idx:02d}_notime")
            continue
        draw = v.run_overlay(rec, r, run_caption(idx, total, name, r, note), r["t_go_mono"], r["schedule"], r["dir"]) if not out.dry else None
        tag = "" if r["result"] == "有効" else f": {r['result']}"
        if r["result"] == "有効" and (name, r["dir"]) in outlier:
            tag = ": 確かめてほしい回"
        v.chapter(f"{idx}/{total} {name} の {r['k']} 回目 {DIRS[r['dir']]}{'（逆）' if r.get('flip') else ''}{tag}")
        v.clip(rec, r["t_go_mono"] - 1.0, r["t_end_mono"] + 4.0, 1.0, draw, f"03_{idx:02d}_{name}_{r['k']}")

    if not a.limit:
        # 4. 止まった 2 回（本番の前）
        v.chapter("機体の異常で止めた 2 回（本番の前）")
        notes = {0: [("ファーム khr-getup.5（肩と肘の電流を毎回読む）。左肘のピッチが 11° から 29° へ動いて止まった", 24, ORANGE, False),
                     ("→ ファームを .4（電流を読まない）へ書き直した（23:41）", 24, GRAY, False)],
                 1: [("ファーム .4。腰のヨーが目標 7.7° に対して 1.0° しか動かない（機体 B の腰は 12/17 から追従が 0.15〜0.35）", 24, ORANGE, False),
                     ("→ 本人の決定で判定の下限を 0.5° に（のちに腰のヨーは判定から外した）", 24, GRAY, False)]}
        for i, (lab, sdir) in enumerate(STOPPED):
            s = json.loads((sdir / "session.json").read_text())
            rec = v.rec(Path(s["raw_dir"]))
            r = runs_of(sdir)[0]
            t_go = r.get("t_go_mono")
            if t_go is None:
                m = rec.P[:, 0] if rec.P is not None else rec.T[:, 1]
                t_go = float(m[0]) + 3.0
            t_end = r.get("t_end_mono") or (t_go + 6.0)
            cap_lines = [(f"本番の前 {lab}　前進", 34, WHITE, True), ("指令: " + sched_text(r["schedule"], r["dir"]), 24, GRAY, False),
                         (f"機体の異常: {r.get('reason')}", 26, RED, True)] + notes[i]
            draw = v.run_overlay(rec, r, cap_lines, t_go, r["schedule"], r["dir"], sims=False)
            v.clip(rec, t_go - 1.0, t_end + 4.0, 1.0, draw, f"04_stop_{i}")

        # 4b. ケーブルの確かめ（拡大、go の前のケーブルを青、いまのケーブルを赤で重ねる）
        v.chapter("電源ケーブルの確かめ（拡大）")
        v.still(card([("本人の指摘: 一部の動作で電源ケーブルを若干踏んだり押したりしていた", 34, WHITE, False),
                      ("映像から: 平行移動のほぼ毎回、機体から 0.4 m より遠いケーブルが引きずられていた（前進は 10 回とも 27〜91 cm）", 30, WHITE, False),
                      ("ただし同じ回の中で引きずりの前と後を比べると、回る速さは変わらず（−0.10 ± 1.93 °/s、16 回）、", 30, WHITE, False),
                      ("進む速さは 16 回中 11 回で遅くなったが平均 −0.004 m/s（約 3 %）で、ばらつきの範囲", 30, WHITE, False),
                      ("", 20, WHITE, False),
                      ("このあと: 機体の近くでケーブルがよく動いた回と、外れていた part2 の左を拡大で", 30, WHITE, False),
                      ("青: go の 0.5 秒前のケーブル、赤: いまのケーブル（暗い細い線を画像から切り出したもの。脚の黒も赤になる）", 28, GRAY, False),
                      ("足がケーブルに乗ったかは、脚もケーブルも黒く 1 画素が約 2 mm なので自動では決められない。目で確かめる", 28, ORANGE, False)],
                     "電源ケーブルの確かめ"), 12.0)
        import importlib.util                            # cable_motion.py と同じ切り出しを使う
        spec = importlib.util.spec_from_file_location("cable_motion", ROOT / "experiments/real/20261224_cable/cable_motion.py")
        cmm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cmm)
        cands = sorted([c for c in CABLE.values() if c["result"] == "有効"], key=lambda c: -c["near_max_cm"])[:6]
        keys = [(c["sess"], c["k"]) for c in cands]
        for extra in (("part2", 3), ("本体", 1)):
            if extra not in keys:
                keys.append(extra)
        for sess, k in keys:
            sdir = dict(SESSIONS)[sess]
            r = next(x for x in runs_of(sdir) if x["k"] == k)
            s_ = json.loads((sdir / "session.json").read_text())
            rec = v.rec(Path(s_["raw_dir"]))
            c = CABLE[(sess, k)]
            fi = rec.frame_at(r["t_go_mono"] - 0.5)
            ref = cmm.cable_mask(rec.read(fi))
            why = "外れていた回（向きの変化 +35.9°）" if (sess, k) == ("part2", 3) else ("ケーブルが張った例" if (sess, k) == ("本体", 1) else "機体の近くでケーブルがよく動いた回")
            cap = panel([(f"{sess} の {k} 回目　{DIRS[r['dir']]}{'（逆向き）' if r['flip'] else ''}　{why}", 32, WHITE, True),
                         (f"向きの変化 {r['heading_change_deg']:+.1f}°　ケーブル: 遠く {c['far_end_cm']:.0f} cm・近く 最大 {c['near_max_cm']:.0f} cm", 26, WHITE, False),
                         ("青: go の前のケーブル　赤: いまのケーブル（脚の黒も赤）", 24, GRAY, False)])
            P = rec.P

            def d_cab(img, t, ref=ref, cap=cap, r=r, P=P):
                m = cmm.cable_mask(img)
                pp = P[int(np.clip(np.searchsorted(P[:, 0], t), 0, len(P) - 1)), 1:3]
                cpx = v.proj.px(pp[None])[0]
                cs = 230
                x0, y0 = int(np.clip(cpx[0] - cs, 0, W - 2 * cs)), int(np.clip(cpx[1] - cs, 0, H - 2 * cs))
                crop = img[y0:y0 + 2 * cs, x0:x0 + 2 * cs].copy()
                crop[ref[y0:y0 + 2 * cs, x0:x0 + 2 * cs] > 0] = (255, 120, 0)
                crop[m[y0:y0 + 2 * cs, x0:x0 + 2 * cs] > 0] = (0, 0, 255)
                big = cv2.resize(crop, (900, 900), interpolation=cv2.INTER_LINEAR)
                img[:] = (img * 0.6).astype(np.uint8)
                img[150:1050, 980:1880] = big
                cv2.rectangle(img, (980, 150), (1879, 1049), WHITE, 2)
                blend(img, cap, 20, 20)
                blend(img, panel([(f"go から {t - r['t_go_mono']:+5.1f} 秒（1 倍速）", 30, WHITE, True)]), 20, H - 80)
            v.clip(rec, r["t_go_mono"] - 1.0, r["t_end_mono"] + 3.0, 1.0, d_cab, f"04b_cable_{sess}_{k}")

        # 5. テープの確かめ・板
        v.chapter("半自動のテープの確かめ（4 倍速）")
        vd = sorted(RAW.glob("validate_auto_*"))[-1]
        rec = v.rec(vd)
        cap = panel([("半自動の確かめ（4 倍速）", 34, WHITE, True),
                     ("機体が線の上の 3 点へ自分で歩いて止まり、本人が左手の先の床にテープを貼る", 26, WHITE, False),
                     ("カメラとメジャーの差: 1-2 +17.2 mm、2-3 +6.3 mm、1-3 +24.5 mm（+1.3〜+3.9 %）", 26, WHITE, False),
                     ("テープの読みの誤差（1 本 ±5〜8 mm）が大きく、縮尺の決め手にならなかった", 26, ORANGE, False)])

        def d_val(img, t, t0=rec.T[0, 1]):
            blend(img, cap, 20, 20)
            blend(img, panel([(f"録画の始めから {t - t0:5.1f} 秒", 30, WHITE, True)]), 20, H - 80)
        v.clip(rec, rec.T[0, 1], rec.T[-1, 1], 4.0, d_val, "05_validate")

        v.chapter("床に置いた板（4 倍速）")
        rec = v.rec(RAW / "board_floor_20261224")
        cap = panel([("床に置いた校正の板（4 倍速）", 34, WHITE, True),
                     ("ます目 35 mm で作った板（木の板 33.5 mm の上）を、本人が範囲のあちこちに置く", 26, WHITE, False),
                     ("床のマーカー（150 mm で作り 143 mm に印刷）と同じ縮みなら、板と床のマーカーは 0.12 % で合う", 26, WHITE, False),
                     ("→ 21:49 のメジャーの補正（+1.07 %）を外すのが良さそう（本人と決める）", 26, ORANGE, False)])

        def d_board(img, t, t0=rec.T[0, 1]):
            blend(img, cap, 20, 20)
            blend(img, panel([(f"録画の始めから {t - t0:5.1f} 秒", 30, WHITE, True)]), 20, H - 80)
        v.clip(rec, rec.T[0, 1], rec.T[-1, 1], 4.0, d_board, "06_board")

        # 6. まとめ
        v.chapter("まとめ")
        xs = [110, 330, 520, 820, 1110, 1380, 1620]
        tbl = [("TABLE", ["方向", "有効", "実機の速さ", "シミュ（学習の設定）", "実機 / シミュ", "合う比例ゲイン", "向きの変化"], xs, 30, GRAY)]
        rows = [("前進", "10", "0.153 m/s", "0.227 m/s", "67 %", "約 10", "+12.3°"), ("後退", "9", "0.135 m/s", "0.265 m/s", "51 %", "約 8", "+2.1°"),
                ("左", "9", "0.097 m/s", "0.112 m/s", "86 %", "約 14", "+18.4°"), ("右", "8", "0.076 m/s", "0.099 m/s", "77 %", "約 11", "+5.1°"),
                ("左旋回", "7", "27.8 °/s", "28.8 °/s", "96 %", "約 14", "+173.9°"), ("右旋回", "7", "25.7 °/s", "29.2 °/s", "88 %", "約 10", "−149.2°")]
        tbl += [("TABLE", list(rw), xs, 30, WHITE) for rw in rows]
        v.still(card(tbl + [("", 20, WHITE, False),
                            ("平行移動はシミュより 15〜49 % 遅く、旋回は 4〜12 % 遅い。実機はシミュの比例ゲイン 8〜14 にあたる", 30, WHITE, False),
                            ("実機は左（反時計回り）へ曲がる。シミュは 2° 前後", 30, WHITE, False),
                            ("速さは本番の配置の値（縮尺の見直しで 1.05 % 小さくなる見込み）。向きの変化は止まるときの分も入る", 26, GRAY, False)],
                     "まとめ: 方向ごとの結果（全 53 回、有効 50）"), 14.0)
        v.still(card([("止まっているときのカメラの揺れ: 位置 0.1〜0.24 mm、向き 0.1〜0.2°", 32, WHITE, False),
                      ("測っている間のカメラの台の動き: 中央値 2.0 mm、最大 3.2 mm（56 回）", 32, WHITE, False),
                      ("縮尺: ±0.5 % 程度（前進 1.07 m で ±5 mm）。場所による差は真ん中と端で最大 0.8 %", 32, WHITE, False),
                      ("背中のマーカーの高さ 27.5 cm: 体の傾きが 1° 変わるとマーカーが足元に対して約 5 mm 動く", 32, WHITE, False),
                      ("", 20, WHITE, False),
                      ("機体の回ごとのばらつき: 速さで 2〜15 %（後退がいちばん大きい）", 32, WHITE, False),
                      ("→ シミュとの差（15〜49 %）は、測る側の誤差（約 0.5 %）よりずっと大きい", 32, ORANGE, True)], "まとめ: 精度"), 10.0)

    out.close()
    # 章を入れる
    meta = Path(a.out).with_suffix(".chapters.txt")
    total_s = out.n / FPS
    lines = [";FFMETADATA1", "title=四脚歩行の自動測定（12/23〜24 夜）"]
    ch = v.chapters + [(total_s, "")]
    for (t0, name), (t1, _) in zip(ch[:-1], ch[1:]):
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(t0 * 1000)}", f"END={int(t1 * 1000)}", f"title={name}"]
    meta.write_text("\n".join(lines) + "\n")
    if a.chapters_only:                                  # できている動画に章だけ入れ直す
        tmp = Path(a.out).with_suffix(".rechap.mp4")
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(a.out), "-i", str(meta), "-map", "0", "-map_metadata", "1", "-map_chapters", "1",
                        "-codec", "copy", str(tmp)], check=True)
        tmp.replace(a.out)
    else:
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(out.path), "-i", str(meta), "-map_metadata", "1", "-map_chapters", "1",
                        "-codec", "copy", str(a.out)], check=True)
        out.path.unlink()
    md = ROOT / "experiments/real/20261224_video/CHAPTERS.md"
    if not a.limit:
        md.write_text("# 録画のまとめの章（`media/videos/auto_measure/20261223_night_review.mp4`、git に入れない）\n\n"
                      f"全体 {int(total_s // 60)} 分 {total_s % 60:.0f} 秒。作り方は `make_review_video.py`。\n\n| 始まり | 章 |\n|---|---|\n" +
                      "\n".join(f"| {int(t // 60)}:{t % 60:04.1f} | {n} |" for t, n in v.chapters) + "\n")
    print(f"[ok  ] {a.out}（{total_s:.0f} 秒、章 {len(v.chapters)}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
