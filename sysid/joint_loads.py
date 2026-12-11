"""関節が伝えている力とモーメントを、学習環境（Genesis）の各ステップで求める（2026-12-11、本人の依頼）。

実機で「股関節の根本（股のヨー）や腰の関節（胸のヨー）が緩くなる」ことがよくあるので、どの動作でどの関節に
どんな向きの負荷がかかっているかをシミュで見るための部品。

やり方（部分木のニュートン・オイラー）:
  関節 j の子リンクから先の部分木 S について、親から関節を通して受ける力 F とモーメント M（関節の位置まわり）は
    F = Σ_{i∈S} m_i (a_i − g) − Σ_{c∈S} f_c
    M = Σ_{i∈S} [ (c_i − p) × m_i (a_i − g) + I_i α_i + ω_i × I_i ω_i ] − Σ_{c∈S} (x_c − p) × f_c
  （a_i・c_i は重心の加速度と位置、f_c・x_c は接触力と接触点、p は関節の位置）。
  M を関節の軸の成分（＝サーボが出すトルク。軸が回る向き）と、軸に垂直な成分（＝曲げ。サーボの軸受け・ホーン・
  取り付けのネジが受ける）に分け、F も軸の向き（押し・引き）と垂直（せん断）に分ける。
  軸の成分がサーボのトルク（get_dofs_control_force）と合うことで、計算が正しいことを確かめる（selftest）。

加速度は Genesis が各ステップの最後のサブステップで計算した値（リンクの加速度・角加速度）。方策の 1 ステップ（20 ms）に
1 回だけ読むので、衝撃の山は取り逃がしうる（ピークは下に出る）。統計（平均・分位）として比べる。
"""

from __future__ import annotations

import numpy as np


def _quat_to_mat(q: np.ndarray) -> np.ndarray:
    """(..., 4) wxyz → (..., 3, 3)"""
    w, x, y, z = (q[..., i] for i in range(4))
    R = np.empty(q.shape[:-1] + (3, 3))
    R[..., 0, 0] = 1 - 2 * (y * y + z * z)
    R[..., 0, 1] = 2 * (x * y - z * w)
    R[..., 0, 2] = 2 * (x * z + y * w)
    R[..., 1, 0] = 2 * (x * y + z * w)
    R[..., 1, 1] = 1 - 2 * (x * x + z * z)
    R[..., 1, 2] = 2 * (y * z - x * w)
    R[..., 2, 0] = 2 * (x * z - y * w)
    R[..., 2, 1] = 2 * (y * z + x * w)
    R[..., 2, 2] = 1 - 2 * (x * x + y * y)
    return R


class JointLoadProbe:
    """robot（Genesis の RigidEntity）の関節ごとの伝達力を求める。measure() を env.step() のあとに呼ぶ。"""

    def __init__(self, robot, joint_names: list[str], gravity=(0.0, 0.0, -9.81)):
        self.robot = robot
        self.names = list(joint_names)
        links = robot.links
        L = len(links)
        self.L = L
        start = robot.link_start
        parent = np.array([l.parent_idx - start if l.parent_idx >= 0 else -1 for l in links])
        self.m = np.array([l.inertial_mass for l in links], dtype=np.float64)
        Ri = _quat_to_mat(np.array([l.inertial_quat for l in links], dtype=np.float64))
        Ii = np.array([l.inertial_i for l in links], dtype=np.float64)
        self.I_link = Ri @ Ii @ np.transpose(Ri, (0, 2, 1))       # リンク座標での慣性（重心まわり）
        child = {}
        self.joints = []
        for li, l in enumerate(links):
            for j in l.joints:
                child[j.name] = li
        self.child = np.array([child[n] for n in self.names])
        self.joint_obj = [next(j for j in links[c].joints if j.name == n) for n, c in zip(self.names, self.child)]
        # 部分木: 子リンクとその子孫
        S = np.zeros((len(self.names), L), dtype=bool)
        for k, c in enumerate(self.child):
            for li in range(L):
                a = li
                while a >= 0:
                    if a == c:
                        S[k, li] = True
                        break
                    a = parent[a]
        self.S = S
        self.g = np.asarray(gravity, dtype=np.float64)
        self.geom_start, self.geom_end = robot.geom_start, robot.geom_end
        # 大域の geom 番号 → この entity のリンクの番号
        g2l = {}
        for li, l in enumerate(links):
            for gi in range(l.geom_start, l.geom_end):
                g2l[gi] = li
        self.g2l = g2l
        self.dof_glob = np.array([j.dof_start for j in self.joint_obj])
        # 回転子の慣性は環境が set_dofs_armature で入れた実行時の値を読む（joint.dofs_armature は URDF の値のまま）
        arm = robot.get_dofs_armature([int(d) - robot.dof_start for d in self.dof_glob])
        self.armature = arm.detach().cpu().numpy().astype(np.float64).reshape(-1, len(self.names))[0]

    def _np(self, x):
        return x.detach().cpu().numpy().astype(np.float64)

    def measure(self) -> dict:
        """戻り値（どれも (B, 関節) か (B, 関節, 3)）:
          tau     軸の成分のモーメント [Nm]（サーボのトルクに当たる）
          bend    軸に垂直なモーメントの大きさ [Nm]（曲げ）
          f_ax    軸の向きの力 [N]（親が子を軸の + の向きに押す力）
          f_sh    軸に垂直な力の大きさ [N]（せん断）
          qdd     関節の角加速度 [rad/s^2]
          servo   サーボが出しているトルク = tau + armature × qdd [Nm]（回転子の慣性の分を足したもの。selftest で
                  与えたトルクと 0.001 Nm で一致を確認。get_dofs_control_force はステップ後の状態で PD を計算し直した値なので使わない）
          M, F, axis  世界座標のベクトル
        """
        r = self.robot
        com = self._np(r.get_links_pos(ref="link_com"))
        org = self._np(r.get_links_pos())
        quat = self._np(r.get_links_quat())
        w = self._np(r.get_links_ang())
        a_o = self._np(r.get_links_acc())
        al = self._np(r.get_links_acc_ang())
        if com.ndim == 2:            # n_envs = 0
            com, org, quat, w, a_o, al = (x[None] for x in (com, org, quat, w, a_o, al))
        B = com.shape[0]
        rr = com - org
        a_c = a_o + np.cross(al, rr) + np.cross(w, np.cross(w, rr))
        R = _quat_to_mat(quat)                                         # (B, L, 3, 3)
        Iw = R @ self.I_link[None] @ np.transpose(R, (0, 1, 3, 2))      # 世界座標の慣性
        f_in = self.m[None, :, None] * (a_c - self.g)                  # (B, L, 3)
        n_in = np.einsum("blij,blj->bli", Iw, al) + np.cross(w, np.einsum("blij,blj->bli", Iw, w))
        # 接触（床・自己衝突とも）。この entity のリンクに働く力と点
        cd = r.get_contacts()
        ga, gb = self._np(cd["geom_a"]).astype(int), self._np(cd["geom_b"]).astype(int)
        pos_c = self._np(cd["position"])
        fa, fb = self._np(cd["force_a"]), self._np(cd["force_b"])
        valid = self._np(cd["valid_mask"]).astype(bool) if "valid_mask" in cd else np.ones(ga.shape, bool)
        if ga.ndim == 1:
            ga, gb, pos_c, fa, fb, valid = (x[None] for x in (ga, gb, pos_c, fa, fb, valid))
        anchor = np.stack([self._np(j.get_anchor_pos()).reshape(B, 3) for j in self.joint_obj], axis=1)   # (B, J, 3)
        axis = np.stack([self._np(j.get_anchor_axis()).reshape(B, 3) for j in self.joint_obj], axis=1)
        axis /= np.linalg.norm(axis, axis=-1, keepdims=True)
        J = len(self.names)
        F = np.zeros((B, J, 3))
        M = np.zeros((B, J, 3))
        for k in range(J):
            s = self.S[k]
            p = anchor[:, k, None, :]
            F[:, k] = f_in[:, s].sum(1)
            M[:, k] = (np.cross(com[:, s] - p, f_in[:, s]) + n_in[:, s]).sum(1)
        for b in range(B):
            for c in np.nonzero(valid[b])[0]:
                for gidx, f in ((ga[b, c], fa[b, c]), (gb[b, c], fb[b, c])):
                    li = self.g2l.get(int(gidx))
                    if li is None:
                        continue
                    ks = np.nonzero(self.S[:, li])[0]
                    F[b, ks] -= f
                    M[b, ks] -= np.cross(pos_c[b, c] - anchor[b, ks], f)
        tau = (M * axis).sum(-1)
        f_ax = (F * axis).sum(-1)
        bend = np.linalg.norm(M - tau[..., None] * axis, axis=-1)
        f_sh = np.linalg.norm(F - f_ax[..., None] * axis, axis=-1)
        from genesis.utils.misc import qd_to_torch
        acc = qd_to_torch(r.solver.dofs_state.acc, transpose=True, copy=True).cpu().numpy().astype(np.float64)
        acc = acc.reshape(B, -1)[:, self.dof_glob]
        servo = tau + self.armature[None] * acc
        return {"tau": tau, "bend": bend, "f_ax": f_ax, "f_sh": f_sh, "qdd": acc, "servo": servo, "M": M, "F": F, "axis": axis}
