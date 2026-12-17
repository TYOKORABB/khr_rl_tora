# 背中のマーカーの大きさと白い縁ごとに、検出の割合と誤差（合成画像）。カメラの値と配置は正しいとして、マーカーの影響だけを見る
# 実行: PYTHONPATH=. python experiments/real/auto_measure/marker_size_check.py（約 3 分）。結果は PLAN.md「背中のマーカーの貼り方」
import math
import numpy as np
import real.overhead_cam_sim as S
from real.marker_track import ARUCO, DICT, detector, ray_plane, marker_xy_yaw
det = detector(); N = 200
def items(x, y, yaw, h, tilt, size, marg):
    tex = S.paper(ARUCO.generateImageMarker(DICT, 0, 96), marg / size)
    s = size * tex.shape[0] / 96
    body = (np.full((8, 8), 30, np.uint8), S.quad((x, y), yaw + math.pi/2, 0.20, 0.32, h - 0.02, tilt))
    return [body, (tex, S.quad((x, y), yaw - math.pi/2, s, s, h, tilt))]
def pose(cam, g, h):
    c, ids, _ = det.detectMarkers(g)
    if ids is None or 0 not in ids.ravel(): return None
    P = ray_plane(c[list(ids.ravel()).index(0)].reshape(4, 2), cam.K, cam.dist, cam.R, cam.t, h)
    return marker_xy_yaw(P[:, :2])
for f, hc in ((824., 1.5), (824., 1.8)):
    cam = S.TrueCam(f=f, k=(-0.038, -0.002), h=hc)
    for size, marg in ((.076, .012), (.057, .010), (.057, .005), (.057, .003)):
        rng = np.random.default_rng(1); ok = 0; e = []; ey = []
        for k in range(N):
            x, y, yaw = rng.uniform(-1.3, 1.3), rng.uniform(-.55, .55), rng.uniform(-math.pi, math.pi)
            g = cam.render(items(x, y, yaw, .2 + rng.uniform(-.01, .01), tuple(rng.uniform(-.14, .14, 2)), size, marg), rng, motion_px=rng.uniform(0, 4), motion_dir=rng.uniform(0, math.pi))
            m = pose(cam, g, .2)
            if m is None: continue
            ok += 1; e.append(np.hypot(m[0][0]-x, m[0][1]-y)*1000); ey.append(abs((math.degrees(m[1]-yaw)+180) % 360-180))
        # 止まっているとき: 8 フレームの中央値（水平に貼った場合）
        se, sy = [], []
        for k in range(20):
            x, y, yaw = rng.uniform(-1.3, 1.3), rng.uniform(-.55, .55), rng.uniform(-math.pi, math.pi)
            M = [pose(cam, cam.render(items(x, y, yaw, .2, (0., 0.), size, marg), rng), .2) for _ in range(8)]
            M = [m for m in M if m is not None]
            if not M: se.append(np.nan); continue
            p = np.median([m[0] for m in M], 0); dy = np.median([(math.degrees(m[1]-yaw)+180) % 360-180 for m in M])
            se.append(np.hypot(*(p-[x, y]))*1000); sy.append(abs(dy))
        print(f"高さ {hc} 一辺 {size*1000:.0f} 縁 {marg*1000:.0f} mm 約 {f*size/(hc-.2):.0f} px | 歩行中 {ok}/{N} 位置 中央 {np.median(e):.1f} 95% {np.percentile(e,95):.1f} mm 向き 95% {np.percentile(ey,95):.1f} 度 | 静止 位置 最大 {np.nanmax(se):.1f} mm 向き 中央 {np.median(sy):.2f} 最大 {max(sy):.2f} 度 見えない {int(np.isnan(se).sum())}", flush=True)
