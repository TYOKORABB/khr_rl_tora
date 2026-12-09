#!/usr/bin/env bash
# 測定の自動化（12/9）: session7 と同じ指令の列を学習環境で 1 体ずつ動かし、軌跡（xy_t）付きで残す（sysid/sim_disp.py、CPU）。
# 実機の軌跡の図に重ねる。移動量は experiments/real/session7_sim/ と同じ計算（乱数化なし、比例ゲイン 25・15・10・7）。
cd "$(dirname "$0")/../../../.." || exit 1
PY=/home/tora/gsw4/bin/python
declare -A SEQ=([forward]="0:2,0.3:7,0:2" [backward]="0:2,-0.3:7,0:2" [left]="0:2,0/0.15:8,0:2" [right]="0:2,0/-0.15:8,0:2" \
                [turn_left]="0:2,0/0/0.5:6,0:2" [turn_right]="0:2,0/0/-0.5:6,0:2")
for kp in 1.0 0.6 0.4 0.28; do
  for k in forward backward left right turn_left turn_right; do
    out=experiments/real/auto_measure/sim_traj/${k}_kp$(printf '%.0f' "$(echo "$kp*25" | bc -l)").json
    [ -f "$out" ] && continue
    echo "PYTHONPATH=. CUDA_VISIBLE_DEVICES= nice -n 10 $PY sysid/sim_disp.py $kp '${SEQ[$k]}' $out > /dev/null 2>&1 || echo '[warn] $out'"
  done
done | xargs -P 6 -I{} bash -c "{}"
echo done
