"""歩行中の関節の追従の見張り（12/21、Genesis・torch なし。walk_session と auto_measure が使う）。

12/17 の機体 B は左肘のピッチが途中から動かなくなり、11/10 の機体 A も左肘のピッチが動かないまま歩いていた。今までの安全
（指令と実測の差 30° が 0.5 秒、初期姿勢で 15° が 0.5 秒、go の前に 5°）では、ずれが 3〜9° にとどまるので止まらなかった。
そこで、直近 2 秒（WINDOW_S）で目標がはっきり動いた（MIN_TARGET_DEG 以上）のに実測がほとんど動かない（STUCK_DEG 未満）関節が
あれば、または直近 2 秒の平均のずれが ERR_DEG を超えたら、その場で止める（walk_session は全サーボ脱力して終える）。

基準は過去の歩行の記録 16 本（go に分けて 28 区間）で決めた（experiments/real/auto_measure/track_watch_thresholds.md）:
  - 正常な区間で、目標が 4° 以上動いた 2 秒の実測の動いた幅は、腰のヨー 1.25°（機体 B）、それ以外の関節 1.96° 以上
  - 動かなかった左肘のピッチ（11/10 の 6 区間、12/17 の 17:08 と 18:31）は 0.0〜1.3°。どの区間も 2.0〜2.8 秒で止まる
  - 2 秒の平均のずれは、正常な区間で最大 5.8°（膝）
check_every_s ごとに直近 window_s の窓で調べる（窓の始まりは go から）。
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

from real.servo_tel import TEL_NAMES, cur_amp, decode, tmp_deg

WINDOW_S = 2.0
CHECK_EVERY_S = 0.25
MIN_TARGET_DEG = 5.0   # 12/23 23:57 に左股のヨーが目標 4.0°・実測 1.3° の境目で止まったので本人の決定で 4.0 → 5.0
STUCK_DEG = 1.5
STUCK_DEG_BY_JOINT = {"c_chest_yaw": 0.0, "c_head_yaw": 1.0}   # 腰のヨーは機体 B で正常でも 1.25° まで小さくなる。12/23 23:43 に 1.0° で止まったので本人の決定で 0.5° に。12/24 00:01 に実測 0.0° で止まったので本人の決定で 0.0（腰のヨーは「動かない」の判定から外す。平均のずれの見張りは残す）
ERR_DEG = 10.0
MIN_FILL = 0.6          # 窓の中に方策の周期（50 Hz）の 6 割以上の行があるときだけ調べる

JA = {"c_head_yaw": "首のヨー", "c_chest_yaw": "腰のヨー", "shoulder_pitch": "肩のピッチ", "shoulder_roll": "肩のロール",
      "elbow_yaw": "肘のヨー", "elbow_pitch": "肘のピッチ", "hip_yaw": "股のヨー", "hip_roll": "股のロール", "hip_pitch": "股のピッチ",
      "knee_pitch": "膝のピッチ", "ankle_pitch": "足首のピッチ", "ankle_roll": "足首のロール"}


def ja_name(n: str) -> str:
    """関節名の読み上げ用（l_elbow_pitch → 左肘のピッチ）。"""
    if n in JA:
        return JA[n]
    side, _, rest = n.partition("_")
    return {"l": "左", "r": "右"}.get(side, side) + JA.get(rest, rest)


class TrackWatch:
    """go ごとに reset し、方策の周期ごとに push(t, q, target)（rad）。止めるべきなら理由の文を返す。"""

    def __init__(self, names, window_s=WINDOW_S, every_s=CHECK_EVERY_S, min_target_deg=MIN_TARGET_DEG, stuck_deg=STUCK_DEG,
                 stuck_by_joint=None, err_deg=ERR_DEG, rate_hz=50.0, min_fill=MIN_FILL):
        self.names = list(names)
        self.W, self.every, self.min_tg, self.err_deg = window_s, every_s, min_target_deg, err_deg
        sb = STUCK_DEG_BY_JOINT if stuck_by_joint is None else stuck_by_joint
        self.stuck = np.array([sb.get(n, stuck_deg) for n in self.names])
        self.min_rows = int(min_fill * window_s * rate_hz)
        self.reset(0.0)

    def reset(self, t0: float) -> None:
        self.t0 = t0
        self.buf = deque()                            # 直近 window_s ぶんの (go からの秒, 実測, 目標)（度）
        self.err_sum = np.zeros(len(self.names))
        self.n_rows = 0
        self.next_check = self.W
        self.ratios = [[] for _ in self.names]      # 目標が動いた窓の「実測の幅 ÷ 目標の幅」
        self.win_err = np.zeros(len(self.names))      # 窓の平均のずれの最大
        self.n_checks = 0
        self.fired = None

    def _window(self, t_end: float):
        rows = [(q, g) for t, q, g in self.buf if t_end - self.W <= t < t_end]
        if not rows:
            return np.zeros((0, len(self.names))), np.zeros((0, len(self.names)))
        return np.array([r[0] for r in rows]), np.array([r[1] for r in rows])

    def push(self, t: float, q_rad, target_rad) -> str | None:
        el = t - self.t0
        q = np.degrees(np.asarray(q_rad, dtype=float))
        g = np.degrees(np.asarray(target_rad, dtype=float))
        why = None
        while el >= self.next_check and why is None:   # 窓は「この行の前まで」（記録での確かめと同じ区切り）
            why = self.check(self.next_check)
            self.next_check += self.every
        self.buf.append((el, q, g))
        while self.buf and self.buf[0][0] < el - self.W - self.every:
            self.buf.popleft()
        self.err_sum += np.abs(q - g)
        self.n_rows += 1
        if why and self.fired is None:
            self.fired = why
        return why

    def check(self, t_end: float) -> str | None:
        q, tg = self._window(t_end)
        if len(q) < self.min_rows:
            return None
        self.n_checks += 1
        pt, pm = np.ptp(tg, 0), np.ptp(q, 0)
        err = np.abs(q - tg).mean(0)
        self.win_err = np.maximum(self.win_err, err)
        moved = pt >= self.min_tg
        for j in np.where(moved)[0]:
            self.ratios[j].append(pm[j] / pt[j])
        stuck = moved & (pm < self.stuck)
        if stuck.any():
            j = int(np.argmax(np.where(stuck, pt - pm, -np.inf)))
            return (f"{self.names[j]} が目標に追従しない（直近 {self.W:.0f} 秒で目標は {pt[j]:.1f}° 動いたが実測は {pm[j]:.1f}°、"
                    f"go から {t_end:.2f} 秒）")
        if err.max() > self.err_deg:
            j = int(err.argmax())
            return f"{self.names[j]} が目標から平均 {err[j]:.1f}° ずれている（直近 {self.W:.0f} 秒、go から {t_end:.2f} 秒）"
        return None

    def summary(self) -> dict:
        """go 全体の要約（runs に残す）: 関節ごとの追従の比（中央値・最小）、平均のずれ、2 秒の平均のずれの最大。"""
        out = {"n_checks": self.n_checks, "fired": self.fired}
        if not self.n_rows:
            return out
        e = self.err_sum / self.n_rows
        rmed = {n: round(float(np.median(r)), 2) for n, r in zip(self.names, self.ratios) if r}
        rmin = {n: round(float(np.min(r)), 2) for n, r in zip(self.names, self.ratios) if r}
        out.update(ratio_med=rmed, ratio_min=rmin, err_mean_deg={n: round(float(v), 2) for n, v in zip(self.names, e)},
                   err_win_max_deg={n: round(float(v), 2) for n, v in zip(self.names, self.win_err)})
        if rmin:
            j = min(rmin, key=rmin.get)
            out["worst"] = {"joint": j, "ratio_min": rmin[j], "ratio_med": rmed[j]}
        return out


# ---- サーボの読み出し（4 関節の電流と温度）の go ごとの要約 ------------------------------------------------
TMP_WARN_C, TMP_STOP_C = 60.0, 70.0     # 温度（目安の換算）の go 中の中央値。読み出しには 1 周期ぶんの外れ値が混じるので中央値で見る


class TelWatch:
    """khr-getup.5 の Meridim から肩と肘のピッチ（左右）の電流・温度を集める。古いファームなら何も残らない。"""

    def __init__(self):
        self.names = TEL_NAMES
        self.reset()

    def reset(self):
        self.cur = [[] for _ in self.names]
        self.tmp = [[] for _ in self.names]
        self.last_frame = None

    def push(self, m) -> None:
        d = decode(m)
        if d is None or d["frame"] == self.last_frame:
            return
        self.last_frame = d["frame"]
        for k, v in enumerate(d["cur_raw"]):
            if v is not None:
                self.cur[k].append(abs(cur_amp(v)))
        if d["tmp"] is not None:
            k, v = d["tmp"]
            if 0 <= k < len(self.names):
                self.tmp[k].append(tmp_deg(v))

    def summary(self) -> dict | None:
        if not any(self.cur) and not any(self.tmp):
            return None

        def r(v, f):
            return None if not v else round(float(f(v)), 2)
        return {"cur_max_A": {n: r(c, np.max) for n, c in zip(self.names, self.cur)},
                "cur_p99_A": {n: r(c, lambda x: np.percentile(x, 99)) for n, c in zip(self.names, self.cur)},
                "tmp_med_C": {n: r(t, np.median) for n, t in zip(self.names, self.tmp)},
                "tmp_max_C": {n: r(t, np.max) for n, t in zip(self.names, self.tmp)}}


def tel_alarm(tel: dict | None) -> tuple[str | None, str | None]:
    """(止める理由, 知らせるだけの文)。温度の中央値で見る。"""
    if not tel:
        return None, None
    med = {n: v for n, v in tel.get("tmp_med_C", {}).items() if v is not None}
    if not med:
        return None, None
    n = max(med, key=med.get)
    if med[n] >= TMP_STOP_C:
        return f"{ja_name(n)}の温度が {med[n]:.0f} 度（目安）", None
    if med[n] >= TMP_WARN_C:
        return None, f"{ja_name(n)}の温度が {med[n]:.0f} 度（目安）"
    return None, None


# ---- 記録での確かめ（replay） -----------------------------------------------------------------------------
def segments(policy_log: np.ndarray):
    """walk_*.npz の policy_log を go ごとに分ける（列 0 = go からの秒が小さくなるところで切る。古い記録には go_marks が無い）。"""
    t = policy_log[:, 0]
    cut = np.r_[0, np.where(np.diff(t) < 0)[0] + 1, len(t)]
    return [policy_log[cut[i]:cut[i + 1]] for i in range(len(cut) - 1) if cut[i + 1] - cut[i] >= 60]


def replay(policy_log: np.ndarray, names, **kw) -> list[dict]:
    """記録を方策の周期ごとに流し、go ごとに {"t_fire", "why", "summary"} を返す（止まらなければ t_fire = None）。"""
    n = len(names)
    out = []
    for seg in segments(policy_log):
        w = TrackWatch(names, **kw)
        w.reset(0.0)
        t_fire = why = None
        for row in seg:
            why = w.push(float(row[0]), row[1:1 + n], row[1 + n:1 + 2 * n])
            if why:
                t_fire = float(row[0])
                break
        out.append({"t_fire": t_fire, "why": why, "summary": w.summary(), "walk_s": round(float(seg[-1, 0]), 2)})
    return out


def main(argv=None) -> int:
    import argparse
    import glob
    from khr_common.paths import REPO_ROOT
    p = argparse.ArgumentParser(description="記録の歩行に見張りを当てて、どこで止まるかを表示する")
    p.add_argument("files", nargs="*", help="walk_*.npz（省略で real/data/raw/walk_2026*.npz）")
    a = p.parse_args(argv)
    files = a.files or sorted(glob.glob(str(REPO_ROOT / "real" / "data" / "raw" / "walk_2026*.npz")))
    n_fire = 0
    for f in files:
        z = np.load(f, allow_pickle=True)
        L = z["policy_log"]
        if L.ndim != 2 or len(L) < 60:
            continue
        names = [str(x) for x in z["joint_names"]]
        for i, r in enumerate(replay(L, names)):
            s = r["summary"].get("worst") or {}
            tag = f"止める {r['t_fire']:.2f} s: {r['why']}" if r["t_fire"] is not None else "止めない"
            n_fire += r["t_fire"] is not None
            print(f"{Path_name(f)}#{i}  {r['walk_s']:5.1f} s  比の最小 {s.get('joint', '-')} {s.get('ratio_min', math.nan):.2f}  {tag}")
    print(f"止めた go: {n_fire}")
    return 0


def Path_name(f: str) -> str:
    return f.rsplit("/", 1)[-1].removesuffix(".npz")


if __name__ == "__main__":
    raise SystemExit(main())
