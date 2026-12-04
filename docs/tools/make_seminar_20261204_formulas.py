"""12/4 のゼミの付録（数式）の式の画像を作る（2026-12-04）。スライドは make_seminar_20261204_formulas.js が組む。

本人「付録に、各種数式を追加したい。独立させて、付録だけのスライドを作成して。後からこっちで合成するわ。」
式は matplotlib の mathtext（Computer Modern、卒論の pLaTeX と同じ見た目）で PNG にし、日本語の説明はスライドの文字（編集できる）にする。
画像は 300 dpi で書き、manifest.json に「その文字の大きさ（pt）で置いたときの幅と高さ（インチ）」を残す。JS はその大きさで置くので、
式の文字の大きさは FS（既定 18 pt）のとおりになる。

式の中身はすべてプログラムと学習の設定（logs/<exp>/cfgs.pkl）で確かめた。出典は各キーの横のコメント:
  四脚歩行 = quad/khr_quad_env21.py と logs/khr-quadruped31-s2/cfgs.pkl
  評価 = quad/khr_quad_eval_metrics.py と experiments/noise_floor_fixurdf.json
  起き上がり = khr_common/action_post.py・getup/envs/getup_env3.py と logs/getup13-kpjk-long-s6/cfgs.pkl
  一つの方策 = unified/envs/unified_env1.py・unified_env2.py と logs/unified1b-head-s2/cfgs.pkl（改善案 C）
  PPO = rsl-rl-lib 5.4.0 の algorithms/ppo.py と getup/ppo_bound.py

  python docs/tools/make_seminar_20261204_formulas.py   （出力: media/videos/seminar_20261204/formulas/）
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "media/videos/seminar_20261204/formulas"
DPI = 300
FS = 18
plt.rcParams["mathtext.fontset"] = "cm"

TGT = r"q^{\mathrm{tgt}}"
F: dict[str, tuple[str, float]] = {}


def f(key: str, tex: str, size: float = FS) -> None:
    F[key] = (tex, size)


# ---- A9 記号と制御（四脚歩行）: khr_quad_env21.py step()・_update_state、cfgs の env・command ----
f("w_tgt", rf"${TGT}_t = q^{{*}} + 0.15\,a_{{t-1}} + \delta$")                                     # action_scale 0.15、simulate_action_latency
f("w_pd", r"$\tau = K_p\,(q^{\mathrm{tgt}} - q) - K_d\,\dot{q},\quad K_p = 25,\ \ K_d = 0.5$")       # kp 25, kd 0.5
f("w_loco", r"$v = R_0\,v^{\mathrm{b}},\quad \omega = R_0\,\omega^{\mathrm{b}},\quad g = R_0\,g^{\mathrm{b}}$")   # loco = R(init_base_quat)·base
f("w_head", r"$e_t = (1 - 0.002)\,e_{t-1} + (\omega_z - c_\omega)\,\Delta t$")                     # heading_err_decay 0.002
f("w_phase", r"$\varphi = \dfrac{t\ \mathrm{mod}\ T}{T},\qquad \varphi_i = (\varphi + o_i)\ \mathrm{mod}\ 1$")   # gait_period 0.5
f("w_phase2", r"$T = 0.5\,\mathrm{s},\qquad o = (0,\ 0.5,\ 0.5,\ 0)$", 16)                          # gait_offsets FL,FR,RL,RR
f("w_cmd", r"$c_x \sim \mathcal{U}(-0.3,\ 0.3),\quad c_y \sim \mathcal{U}(-0.15,\ 0.15),\quad c_\omega \sim \mathcal{U}(-0.5,\ 0.5)$", 16)

# ---- A10・A11 四脚歩行の報酬（18 項目）: _reward_* ----
f("r_total", r"$r_t = \Delta t \sum_{k} w_k\, r_k,\qquad \Delta t = 0.02\,\mathrm{s}$")
f("r_lin", r"$\exp\left(-\|c_{xy} - v_{xy}\|^2 / 0.08\right)$")                                    # tracking_sigma 0.08
f("r_ang", r"$\exp\left(-(c_\omega - \omega_z)^2 / 0.08\right)$")
f("r_drift", r"$(v_x - c_x)^2 + (v_y - c_y)^2 + (\omega_z - c_\omega)^2$")                        # yaw_drift_weight 1.0
f("r_head", r"$e_t^{\,2}$")
f("r_alive", r"$1$")
f("r_clear", r"$\sum_{i=1}^{4} s_i\, \exp\left(-50\,\left|h_i^{\mathrm{tgt}} - (z_i - z_i^{0})\right|\right)$")   # feet_height_sharpness 50
f("r_knee", r"$\sum_{k=1}^{2} s_k\, \dfrac{\mathrm{clip}(q_k - \bar{q}_k,\ 0,\ 0.25)}{0.25}$")       # knee_swing_flexion_target 0.25
f("r_knee_ema", r"$\bar{q}_k \leftarrow 0.95\,\bar{q}_k + 0.05\,q_k$", 16)                          # knee_stance_ema_alpha 0.05（立脚中のみ）
f("r_gait", r"$\sum_{i=1}^{4} \mathbb{1}\left[\,c_i = 1 - s_i\,\right]$")                           # ~(contact ^ is_stance)
f("r_ori", r"$g_x^{\,2} + g_y^{\,2}$")
f("r_feet", r"$\sum_{k=1}^{2} m_k\,\left(n_{k,x}^{\,2} + n_{k,y}^{\,2}\right)$")                   # prelanding_phase 0.8
f("r_h", r"$(z - z^{\mathrm{tgt}})^2$")                                                            # base_height_target 0.1946
f("r_wxy", r"$\omega_x^{\,2} + \omega_y^{\,2}$")
f("r_vz", r"$v_z^{\,2}$")
f("r_tlim", r"$\sum_{j=1}^{22} \max\left(|\tau_j| - 0.6\,\tau_j^{\max},\ 0\right)^2$")             # torque_soft_ratio 0.6
f("r_rate", r"$\|a_t - a_{t-1}\|^2$")
f("r_jerk", r"$\|a_t - 2a_{t-1} + a_{t-2}\|^2$")
f("r_dq", r"$\|\dot{q}\|^2$")
f("r_tau", r"$\|\tau\|^2$")

# ---- A12 評価指標と 2σ: khr_quad_eval_metrics.py evaluate()、noise_floor_fixurdf.json（sd は母標準偏差、4 シード） ----
f("e_head", r"$h = \dfrac{p_{50} - p_0}{\|p_{50} - p_0\|},\qquad h_\perp \perp h$")
f("e_speed", r"$\bar{v} = \dfrac{|(p_N - p_0) \cdot h|}{T}$")
f("e_drift", r"$D = \dfrac{|(p_N - p_0) \cdot h_\perp|}{|(p_N - p_0) \cdot h|} \times 100$")
f("e_p99", r"$P_{99}\left(\,|\tau_{j,t,n}| \,/\, \tau_j^{\max}\,\right) \times 100$")
f("e_sigma", r"$\sigma = \sqrt{\dfrac{1}{4}\sum_{s=1}^{4}(x_s - \bar{x})^2}$")
f("e_judge", r"$|\bar{x}_A - \bar{x}_B| > 2\sigma$")

# ---- A13 起き上がりの目標関節角とトルク: action_post.py、getup_env3.py step()（action: margin 0.03, s_max 1.2, delta 0.03, gap 0.08） ----
f("g_clip", r"$a = \mathrm{clip}(a^{\mathrm{raw}},\ {-1},\ 1)$")
f("g_map", r"$q^{\mathrm{raw}} = q^{*} + s^{+}\max(a,\ 0) + s^{-}\min(a,\ 0)$")
f("g_s", r"$s^{+} = \min(q^{\mathrm{hi}} - m - q^{*},\ 1.2),\qquad s^{-} = \min(q^{*} - q^{\mathrm{lo}} - m,\ 1.2)$", 16)
f("g_rate", rf"${TGT}_t = {TGT}_{{t-1}} + \mathrm{{clip}}(q^{{\mathrm{{raw}}}} - {TGT}_{{t-1}},\ {{-\Delta}},\ \Delta)$")
f("g_lim", rf"${TGT}_t \leftarrow \mathrm{{clip}}({TGT}_t,\ q^{{\mathrm{{lo}}}} + m,\ q^{{\mathrm{{hi}}}} - m)$")
f("g_gap", rf"${TGT}_t \leftarrow \mathrm{{clip}}({TGT}_t,\ q^{{\mathrm{{obs}}}} - d,\ q^{{\mathrm{{obs}}}} + d)$")
f("g_pd", rf"$\tau_j = \mathrm{{clip}}\left(K_{{p,j}}\,({TGT}_{{j,t-1}} + \delta_j - q_j) - K_d\,\dot{{q}}_j,\ \ \pm 0.9\,\tau_j^{{\max}}\right)$")
f("g_max", r"$|\tau_j| \approx K_{p,j}\, d$")

# ---- A14 起き上がりの報酬（10 項目）: getup_env3.py _reward_*（reward_cfg: pose_sigma 0.25, torque_thr 0.6/0.85, dof_vel_thr 6, limit_margin 0.03） ----
f("u_def", r"$u = g^{\mathrm{b}}_x$")
f("h_hat", r"$\hat{h} = \mathrm{clip}\left(\dfrac{h - h^{\mathrm{prone}}}{h^{\star} - h^{\mathrm{prone}}},\ 0,\ 1\right)$", 16)
f("sig", r"$\mathrm{sig}(x) = \dfrac{1}{1 + e^{-x}}$", 16)
f("gr_up", r"$\left(\dfrac{u + 1}{2}\right)^2$")
f("gr_h", r"$\mathrm{sig}\left(\dfrac{u - 0.7}{0.05}\right) \cdot \dfrac{\hat{h}_{\mathrm{b}} + \hat{h}_{\mathrm{c}}}{2}$")
f("gr_pose", r"$\exp\left(-\bar{e} / 0.25^2\right) \cdot \mathrm{sig}\left(\dfrac{u - 0.9}{0.03}\right) \cdot \mathrm{clip}\left(\dfrac{h_{\mathrm{b}} - 0.15}{0.03},\ 0,\ 1\right)$")
f("e_bar", r"$\bar{e} = \dfrac{1}{22}\sum_{j=1}^{22} (q_j - q_j^{*})^2$", 16)
f("gr_succ", r"$S_t \cdot \exp\left(-\left(\|v\|^2 + 0.1\,\|\omega\|^2\right) / 0.05\right)$")
f("gr_contact", r"$N_c \cdot \mathbb{1}\left[h_{\mathrm{b}} > 0.12\right]$")
f("gr_tlim", r"$\sum_j \max\left(|\tau_j| / \tau_j^{\max} - \theta,\ 0\right)^2$")
f("gr_lim", r"$\sum_j \mathbb{1}\left[q_j < q_j^{\mathrm{lo}} + 0.03\ \vee\ q_j > q_j^{\mathrm{hi}} - 0.03\right]$")
f("gr_dq", r"$\sum_j \max\left(|\dot{q}_j| - 6,\ 0\right)$")
f("gr_smooth", rf"$S^{{0}}_t \cdot \dfrac{{1}}{{22}}\sum_j \left(\dfrac{{{TGT}_{{j,t}} - {TGT}_{{j,t-1}}}}{{\Delta}}\right)^2$")

# ---- A15 成功判定・左右反転: getup_env3.py _success_instant（success: u_min 0.966, delta_rad 0.3, h_thr 0.175, omega_max 0.5, hold_s 1.0）、khr_common/mirror.py ----
f("s_stand", r"$S^{0}_t = [u > 0.966] \wedge [\max_j |q_j - q_j^{*}| < 0.3] \wedge [h_{\mathrm{b}} \geq 0.175] \wedge [N_c = 0]$", 16)
f("s_succ", r"$S_t = S^{0}_t \wedge [\|\omega\| < 0.5]$", 16)
f("s_angle", r"$u > 0.966\ \ \Leftrightarrow\ \ \theta < 15^{\circ}$", 16)
f("m_vec", r"$(x,\ y,\ z) \mapsto (x,\ {-y},\ z)$", 16)
f("m_ang", r"$(\omega_x,\ \omega_y,\ \omega_z) \mapsto (-\omega_x,\ \omega_y,\ {-\omega_z})$", 16)
f("m_aug", r"$\mathcal{B} \leftarrow \mathcal{B} \cup \{\,(M_o\,o,\ M_a\,a,\ \hat{A},\ R)\,\}$", 16)

# ---- A17 一つの方策: unified_env1.py _alpha・_reward_w_*、unified_env2.py（heading = alpha_err）、alpha u (0.9, 0.966)・h (0.12, 0.175) ----
f("a_u", r"$a_u = \mathrm{clip}\left(\dfrac{u - 0.90}{0.966 - 0.90},\ 0,\ 1\right)$")
f("a_h", r"$a_h = \mathrm{clip}\left(\dfrac{h_{\mathrm{b}} - 0.12}{0.175 - 0.12},\ 0,\ 1\right)$")
f("alpha", r"$\alpha = a_u\, a_h$")
f("mix", r"$r_t = \Delta t \left[\,\sum_{k \in \mathcal{C}} w_k r_k + (1 - \alpha)\sum_{k \in \mathcal{G}} w_k r_k + \alpha \sum_{k \in \mathcal{W}} w_k r_k\,\right]$")
f("u_lin", r"$\exp\left(-\|c_{xy} - \alpha\,v_{xy}\|^2 / 0.08\right)$", 16)
f("u_ang", r"$\exp\left(-(c_\omega - \alpha\,\omega_z)^2 / 0.08\right)$", 16)
f("u_drift", r"$(\alpha v_x - c_x)^2 + (\alpha v_y - c_y)^2 + (\alpha\,\omega_z - c_\omega)^2$", 16)
f("u_head", r"$e_t = (1 - 0.002)\,e_{t-1} + \alpha\,(\omega_z - c_\omega)\,\Delta t$", 16)

# ---- A18 PPO: rsl-rl 5.4.0 PPO.update（clip_param 0.2, gamma 0.99, lam 0.95, desired_kl 0.01, adaptive）、ppo_bound.py ----
f("p_ratio", r"$\rho_t(\theta) = \dfrac{\pi_\theta(a_t \mid o_t)}{\pi_{\theta_{\mathrm{old}}}(a_t \mid o_t)}$", 16)
f("p_clip", r"$L^{\mathrm{clip}}(\theta) = \mathbb{E}_t\left[\min\left(\rho_t \hat{A}_t,\ \mathrm{clip}(\rho_t,\ 1 - \epsilon,\ 1 + \epsilon)\,\hat{A}_t\right)\right],\quad \epsilon = 0.2$", 16)
f("p_gae", r"$\delta_t = r_t + \gamma V(s_{t+1}) - V(s_t),\qquad \hat{A}_t = \sum_{l \geq 0} (\gamma\lambda)^l\, \delta_{t+l},\qquad \gamma = 0.99,\ \ \lambda = 0.95$", 16)
f("p_loss", r"$L = -L^{\mathrm{clip}} + c_v L^{V} - c_e H[\pi_\theta] + c_b L^{\mathrm{bound}}$", 16)
f("p_bound", r"$L^{\mathrm{bound}} = \sum_j \left(\max(\mu_j - 1,\ 0)^2 + \min(\mu_j + 1,\ 0)^2\right)$", 16)
f("p_lr", r"$\eta \leftarrow \eta / 1.5\ \ (D_{\mathrm{KL}} > 0.02),\qquad \eta \leftarrow 1.5\,\eta\ \ (D_{\mathrm{KL}} < 0.005)$", 16)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for key, (tex, size) in F.items():
        fig = plt.figure(figsize=(14, 2))
        fig.text(0, 0.5, tex, fontsize=size, color="black", va="center")
        path = OUT / f"{key}.png"
        fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.02, transparent=True)
        plt.close(fig)
        from PIL import Image
        w, h = Image.open(path).size
        manifest[key] = {"file": path.name, "w": round(w / DPI, 4), "h": round(h / DPI, 4), "pt": size}
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {OUT}（{len(manifest)} 個の式）")


if __name__ == "__main__":
    main()
