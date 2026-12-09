"""測定の自動化（2026-12-09）: 上のカメラで見た機体の位置と向きから、始めの位置へ歩いて戻るための歩行の指令を作る。

本人の依頼（12/9）「測定の進行は完全自動化したい。自分が手動で初期位置に置くと、若干のずれが発生する可能性があるので、
マーカーの位置等に合わせて自分で初期位置に移動する感じにしたい」。

Genesis にも実機にも依存しない部品。学習環境での確かめ（sysid/return_sim.py）と実機の進行（測定の進行のスクリプト）が同じものを使う。

座標: 床の座標（m）。向き ψ は床の x 軸から左回り（rad）で、**巻き戻した連続の角度**（±180° で折り返さない）を渡す。
  目標の向きも連続の角度で決めるので、旋回の測定（約 170°）のあとに 0° へ戻すと、逆向きに回って電源のコードのねじれが戻る。
指令: (vx, vy, wz) = (前, 左, 左回り)。学習時の範囲 vx ±0.3 m/s、vy ±0.15 m/s、wz ±0.5 rad/s に収める。

制御（12/9 の初版、学習環境で決める値は ReturnCfg）:
  - 位置の誤差を機体の向きの座標（前・左）に直し、比例で速度にする。前と左の上限が違う（0.3 と 0.15）ので、向きを保ったまま
    どちらかが上限に当たるまで一緒に縮める。
  - 向きの誤差が大きいあいだ（turn_first_deg 以上）は、移動を弱めて先に向きを合わせる（大きく回りながら横へ歩くと曲がるため）。
  - 方策は小さすぎる指令では動かない（不感帯）ことがあるので、誤差が許容の外なら下限（v_min・w_min）まで上げる。
  - 許容の内（tol）に入ったら指令を 0 にし、外へ 1.5 倍出るまで 0 のまま（行ったり来たりを防ぐ）。位置と向きがそろって
    hold_s 続いたら終わり。
  - カメラから見えなくなって lost_s たったら止める（失敗）。timeout_s で止める（失敗）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

CMD_LIMITS = (0.3, 0.15, 0.5)


@dataclass
class ReturnCfg:
    k_lin: float = 1.0            # 位置の比例 [1/s]
    k_yaw: float = 1.5            # 向きの比例 [1/s]
    v_min: float = 0.06           # 許容の外のときの移動の下限 [m/s]（前の上限 0.3 に対する割合で横にも当てる）
    w_min: float = 0.15           # 許容の外のときの旋回の下限 [rad/s]
    tol_pos: float = 0.03         # 位置の許容 [m]
    tol_yaw_deg: float = 3.0      # 向きの許容 [deg]
    hyst: float = 1.5             # 許容の内に入ったあと、この倍だけ外れるまで動かさない
    hold_s: float = 0.5           # 許容の内にこれだけ続いたら終わり
    turn_first_deg: float = 30.0  # 向きの誤差がこれより大きいあいだは移動を弱める
    turn_first_scale: float = 0.3
    filt_s: float = 0.3           # 位置と向きの移動平均（歩くときの胴体の揺れをならす）
    lost_s: float = 0.5           # 見えない時間がこれを超えたら失敗
    timeout_s: float = 40.0


def wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


@dataclass
class ReturnCtrl:
    goal: tuple                   # (x, y, ψ_連続) [m, m, rad]
    cfg: ReturnCfg = field(default_factory=ReturnCfg)

    def __post_init__(self):
        self.t0 = None
        self.t_seen = None
        self.hist: list[tuple[float, np.ndarray]] = []
        self.in_pos = False
        self.in_yaw = False
        self.t_inside = None
        self.status = "running"   # running / done / lost / timeout
        self.last_err = (math.nan, math.nan)

    def error(self, pose) -> tuple[float, float, float]:
        """(前の誤差, 左の誤差, 向きの誤差) = 目標 − 今（機体の座標）"""
        x, y, psi = pose
        dx, dy = self.goal[0] - x, self.goal[1] - y
        c, s = math.cos(psi), math.sin(psi)
        return c * dx + s * dy, -s * dx + c * dy, self.goal[2] - psi

    def update(self, t: float, pose) -> np.ndarray:
        """t: 時刻 [s]、pose: (x, y, ψ_連続) か None（見えない）。戻り値は指令 (vx, vy, wz)。終わったら self.status が変わる。"""
        c = self.cfg
        zero = np.zeros(3)
        if self.t0 is None:
            self.t0 = self.t_seen = t
        if self.status != "running":
            return zero
        if t - self.t0 > c.timeout_s:
            self.status = "timeout"
            return zero
        if pose is None:
            if t - self.t_seen > c.lost_s:
                self.status = "lost"
            return zero
        self.t_seen = t
        self.hist.append((t, np.asarray(pose, dtype=float)))
        while self.hist and t - self.hist[0][0] > c.filt_s:
            self.hist.pop(0)
        p = np.mean([h for _, h in self.hist], axis=0)
        ex, ey, epsi = self.error(p)
        dist = math.hypot(ex, ey)
        tol_y = math.radians(c.tol_yaw_deg)
        self.last_err = (dist, epsi)
        # 許容の内か（入るときは tol、出るときは tol × hyst）
        self.in_pos = dist < c.tol_pos * (c.hyst if self.in_pos else 1.0)
        self.in_yaw = abs(epsi) < tol_y * (c.hyst if self.in_yaw else 1.0)
        if self.in_pos and self.in_yaw:
            self.t_inside = self.t_inside if self.t_inside is not None else t
            if t - self.t_inside >= c.hold_s:
                self.status = "done"
            return zero
        self.t_inside = None
        vx = vy = wz = 0.0
        if not self.in_pos:
            vx, vy = c.k_lin * ex, c.k_lin * ey
            # 上限に対する割合で向きを保って縮める・下限まで上げる
            r = max(abs(vx) / CMD_LIMITS[0], abs(vy) / CMD_LIMITS[1])
            r_min = c.v_min / CMD_LIMITS[0]
            if r > 1.0:
                vx, vy = vx / r, vy / r
            elif 0 < r < r_min:
                vx, vy = vx * r_min / r, vy * r_min / r
            if abs(epsi) > math.radians(c.turn_first_deg):
                vx, vy = vx * c.turn_first_scale, vy * c.turn_first_scale
        if not self.in_yaw:
            wz = c.k_yaw * epsi
            wz = math.copysign(min(max(abs(wz), c.w_min), CMD_LIMITS[2]), wz)
        return np.array([vx, vy, wz])


def unwrap_step(prev_unwrapped: float | None, psi_wrapped: float) -> float:
    """折り返しのある向き（±π）を、1 つ前の連続の角度に一番近い連続の角度に直す。"""
    if prev_unwrapped is None:
        return psi_wrapped
    return prev_unwrapped + wrap(psi_wrapped - prev_unwrapped)
