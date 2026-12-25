"""指摘 C15: 機体モデルの高さ（二足の全関節 0 と，四脚の公称姿勢 v31）と合計質量を，URDF から計算する（方策は使わない，CPU）。

実行: python experiments/thesis_review_v21/model_height_c15.py
入力: ../assets/khr3hv/urdf/khr3hv_symhip.urdf，logs/khr-quadruped31-s2/cfgs.pkl（base_init_quat・default_joint_angles）
高さ = 全リンクの衝突形状（Genesis では凸包）の AABB の z の最大 − 最小（床からの高さではなく機体の上下の幅）。
"""
import json
import pickle

import genesis as gs
import numpy as np

gs.init(backend=gs.cpu, logging_level="warning")
env = pickle.load(open("logs/khr-quadruped31-s2/cfgs.pkl", "rb"))[0]
scene = gs.Scene(show_viewer=False)
robot = scene.add_entity(gs.morphs.URDF(file="../assets/khr3hv/urdf/khr3hv_symhip.urdf", pos=(0, 0, 1.0)))
scene.build()
names = env["joint_names"]
idx = [robot.get_joint(n).dof_start for n in names]


def extent():
    scene.step() if False else None
    aabb = np.asarray(robot.get_AABB())   # [[xmin,ymin,zmin],[xmax,ymax,zmax]]
    return float(aabb[1, 2] - aabb[0, 2]), aabb.tolist()


out = {"mass_kg": float(robot.get_mass())}
robot.set_dofs_position(np.zeros(len(idx)), idx, zero_velocity=True)
robot.set_quat(np.array([1.0, 0, 0, 0]))
out["biped_zero_height_m"], out["biped_aabb"] = extent()
robot.set_dofs_position(np.array([env["default_joint_angles"][n] for n in names]), idx, zero_velocity=True)
robot.set_quat(np.array(env["base_init_quat"]))
out["quad_default_height_m"], out["quad_aabb"] = extent()
print(json.dumps({k: v for k, v in out.items() if "aabb" not in k}, indent=1))
json.dump(out, open("experiments/thesis_review_v21/model_height_c15.json", "w"), indent=1)
