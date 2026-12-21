"""追跡: フレーム → 機体のマーカーの位置・向き・傾き・高さ。カメラだけで転倒を判断する（機体の IMU や通信に頼らない）。"""
from __future__ import annotations

import math

import cv2
import numpy as np

from labmeasure.core import camera_pose_from_layout, detect_all, detector, floor_points, marker_pnp, marker_xy_yaw, ray_plane, tilt_deg

# pose.csv の列（time は time.monotonic か動画の秒）。見えないフレームは x 以降が空
COLUMNS = ["time", "x", "y", "yaw", "visible", "tilt", "height", "edge_px", "n_floor"]
UNITS = ["s", "m", "m", "deg", "-", "deg", "m", "px", "-"]


class Estimator:
    """1 枚の画像 → {pose: (x, y, 向き rad) か None, tilt, height, edge_px, n_floor, found}。向きは貼り付けの角度を引いたもの。"""

    def __init__(self, calib: dict, layout: dict, cfg: dict):
        self.K, self.dist = np.array(calib["K"]), np.array(calib["dist"])
        self.size = tuple(calib.get("size", (1920, 1080)))
        self.layout, self.cfg = layout, cfg
        rm = cfg["robot_marker"]
        self.rid, self.ms, self.h = int(rm["id"]), float(rm["size_m"]), float(rm["height_m"])
        self.yaw_off = math.radians(float(rm.get("yaw_offset_deg") or 0.0))
        self.R, self.t = camera_pose_from_layout(layout)
        self.cam_h = float((-self.R.T @ self.t)[2])
        self.fp = floor_points(layout)
        self.det = detector()
        self.normal = self.normal_prev = None    # 前と 2 つ前のフレームで選んだ面の法線（2 つの解のつながりに使う）

    def _tilt_height(self, rc) -> tuple[float, float]:
        """傾き（面の法線と鉛直の角度）と中心の高さを PnP の 2 つの解から。最初は傾きの小さい方（立って始まる前提）、
        あとは前のフレームの法線に近い方を取る（倒れるあいだも解が入れ替わらない）。"""
        sols = marker_pnp(rc, self.ms, self.K, self.dist, self.R, self.t)
        if not sols:
            return math.nan, math.nan
        if self.normal is None:
            n, c, _ = min(sols, key=lambda s: tilt_deg(s[0]))
        else:
            pred = self.normal
            if self.normal_prev is not None:                                # 角速度が一定として 1 フレーム先へ（視線を横切るときの入れ替わりを防ぐ）
                pred = self.normal + (self.normal - self.normal_prev)
            n, c, _ = max(sols, key=lambda s: float(s[0] @ pred) / float(np.linalg.norm(pred)))
        self.normal_prev, self.normal = self.normal, n
        return tilt_deg(n), float(c[2])

    def lost(self):
        """マーカーを見失ったとき（つながりを切る。次に見えたら傾きの小さい方から）。"""
        self.normal = self.normal_prev = None

    def __call__(self, img) -> dict:
        g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        found = detect_all(g, self.det)
        out = {"pose": None, "n_floor": sum(i in self.fp for i in found), "found": found}
        rc = found.get(self.rid)
        if rc is not None:
            P4 = ray_plane(rc, self.K, self.dist, self.R, self.t, self.h)[:, :2]
            c, yaw = marker_xy_yaw(P4)
            yaw = (yaw - self.yaw_off + math.pi) % (2 * math.pi) - math.pi
            out["pose"] = (float(c[0]), float(c[1]), yaw)
            out["tilt"], out["height"] = self._tilt_height(rc)
            W, H = self.size
            out["edge_px"] = float(min(rc[:, 0].min(), W - 1 - rc[:, 0].max(), rc[:, 1].min(), H - 1 - rc[:, 1].max()))
        return out

    def cam_shift_mm(self, found: dict) -> float | None:
        """床のマーカーで見たカメラの位置の、配置を求めたときからのずれ [mm]（台に触れて動いたら大きくなる）。"""
        obj = [self.fp[i] for i in found if i in self.fp]
        img = [found[i] for i in found if i in self.fp]
        if len(obj) < 2:
            return None
        ok, rv, tv = cv2.solvePnP(np.concatenate(obj), np.concatenate(img), self.K, self.dist, flags=cv2.SOLVEPNP_SQPNP)
        if not ok:
            return None
        R, _ = cv2.Rodrigues(rv)
        return float(np.linalg.norm((-R.T @ tv.ravel()) - (-self.R.T @ self.t)) * 1000)

    def area(self) -> tuple[float, float, float, float]:
        """歩く範囲（床のマーカーの中心の外接の長方形から margin 内側）: (x0, x1, y0, y1)。"""
        c = np.array([v[:2] for v in self.layout["floor"].values()], float)
        m = float(self.cfg["area"]["margin_m"])
        return float(c[:, 0].min() + m), float(c[:, 0].max() - m), float(c[:, 1].min() + m), float(c[:, 1].max() - m)


class Tracker:
    """フレームを順に入れると pose.csv の 1 行を返す。向きは巻き戻した連続の角度 [deg]。"""

    def __init__(self, est: Estimator):
        self.est = est
        self.yaw_prev = None
        self.rows: list[list] = []

    def push(self, t: float, img) -> list:
        r = self.est(img)
        if r["pose"] is None:
            self.miss = getattr(self, "miss", 0) + 1
            if self.miss * 0.04 > 0.5:                                      # 0.5 秒ほど見えなければ傾きのつながりを切る
                self.est.lost()
            row = [t, math.nan, math.nan, math.nan, 0, math.nan, math.nan, math.nan, r["n_floor"]]
        else:
            self.miss = 0
            x, y, yaw = r["pose"]
            yd = math.degrees(yaw)
            if self.yaw_prev is not None:
                yd = self.yaw_prev + ((yd - self.yaw_prev + 180.0) % 360.0 - 180.0)
            self.yaw_prev = yd
            row = [t, x, y, yd, 1, r["tilt"], r["height"], r["edge_px"], r["n_floor"]]
        self.rows.append(row)
        return row

    def array(self) -> np.ndarray:
        return np.array(self.rows, float).reshape(-1, len(COLUMNS))


def track(frames, est: Estimator) -> np.ndarray:
    tr = Tracker(est)
    for t, img in frames:
        tr.push(t, img)
    return tr.array()


class FallWatch:
    """カメラだけの転倒の判断（研究室版の 10）。行を順に入れ、転倒らしい出来事を返す。
    - 傾き: マーカーの面が鉛直から fall.tilt_deg より傾いた状態が hold_s 続く（横倒し・前のめり）
    - 高さ: マーカーの高さが設定の高さから height_drop_m より下がった状態が hold_s 続く（つぶれた・座り込んだ）
    - 見失い: 歩く範囲の内側で見えなくなり lost_s たつ（倒れてマーカーが下を向いたか、人が遮った。動画で確かめる）"""

    def __init__(self, cfg: dict, area: tuple[float, float, float, float]):
        self.f, self.h0, self.area = cfg["fall"], float(cfg["robot_marker"]["height_m"]), area
        self.since = {"tilt": None, "height": None}
        self.last_seen = None
        self.lost_reported = False
        self.events: list[dict] = []

    def push(self, row) -> dict | None:
        t, x, y, _, vis, tilt, h = row[:7]
        ev = None
        if vis:
            x0, x1, y0, y1 = self.area
            self.last_seen = (t, x0 <= x <= x1 and y0 <= y <= y1)
            self.lost_reported = False
            for k, bad in (("tilt", tilt > self.f["tilt_deg"]), ("height", h < self.h0 - self.f["height_drop_m"])):
                if bad:
                    self.since[k] = self.since[k] if self.since[k] is not None else t
                    if t - self.since[k] >= self.f["hold_s"] and not any(e["t_end"] is None and e["kind"] == k for e in self.events):
                        ev = {"kind": k, "t": float(self.since[k]), "t_end": None,
                              "what": f"転倒（マーカーの傾き {tilt:.0f}°）" if k == "tilt" else f"転倒（マーカーの高さ {h:.2f} m）"}
                        self.events.append(ev)
                else:
                    if self.since[k] is not None:
                        for e in self.events:
                            if e["kind"] == k and e["t_end"] is None:
                                e["t_end"] = t
                    self.since[k] = None
        elif self.last_seen is not None and self.last_seen[1] and not self.lost_reported and t - self.last_seen[0] >= self.f["lost_s"]:
            ev = {"kind": "lost", "t": float(self.last_seen[0]), "t_end": None, "what": f"範囲の内側で {self.f['lost_s']} 秒見えない（転倒か遮り）"}
            self.events.append(ev)
            self.lost_reported = True
        return ev


def falls(rows: np.ndarray, cfg: dict, area) -> list[dict]:
    fw = FallWatch(cfg, area)
    for r in rows:
        fw.push(r)
    return fw.events
