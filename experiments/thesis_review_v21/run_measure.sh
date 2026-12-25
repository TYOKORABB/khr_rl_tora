#!/bin/bash
# 卒論 v20 の指摘 B13（右への横移動）と C7（速度追従誤差の成分）の測定。既存の方策 v31 の 3 シード、学習はしない。
# 本人の了承（2026-12-23）「GPUが空いていれば各種測定をしても構わない」により、GPU が空くまで待ってから動かす。
# 空いている = skate.train などの学習のプロセスが無く、GPU の空きメモリが 5 GB 以上。2 分おいて 2 回続けて空いていたら始める。
cd /home/tora/gsw4/khr_rl_tora
source ../bin/activate
OUT=experiments/thesis_review_v21
free_gb() { python -c "import torch;f,t=torch.cuda.mem_get_info();print(int(f/1e9))" 2>/dev/null || echo 0; }
busy() { pgrep -f "skate.train|train_quad|train_getup|getup.train|khr_train" >/dev/null && return 0; [ "$(free_gb)" -lt 5 ] && return 0; return 1; }
echo "$(date '+%F %T') GPU の空きを待つ"
ok=0
while [ $ok -lt 2 ]; do
  if busy; then ok=0; else ok=$((ok+1)); fi
  [ $ok -lt 2 ] && sleep 120
done
echo "$(date '+%F %T') 開始"
for s in 1 2 3; do
  [ -f experiments/results_json/v31_s${s}_strafeR.json ] || \
    python quad/khr_quad_eval_metrics.py -e khr-quadruped31-s$s --env khr_quad_env21 --ckpt 3999 -n 128 \
      --cmd 0 -0.15 0 -o experiments/results_json/v31_s${s}_strafeR.json > $OUT/log_strafeR_s$s.txt 2>&1
  echo "$(date '+%F %T') 右への横移動 s$s 終了 ($?)"
done
for s in 1 2 3; do
  [ -f $OUT/drift_components_v31_s$s.json ] || \
    python quad/khr_quad_drift_components.py -e khr-quadruped31-s$s -o $OUT/drift_components_v31_s$s.json > $OUT/log_drift_s$s.txt 2>&1
  echo "$(date '+%F %T') 成分 s$s 終了 ($?)"
done
# 検証のたびに動画（本人の決まり）: 右への横移動の 10 s を 3 シードとも
mkdir -p media/videos/thesis_review_v21
for s in 1 2 3; do
  DISPLAY=:1 python quad/khr_quad_record21.py -e khr-quadruped31-s$s --ckpt 3999 --vx 0 --vy -0.15 --wz 0 \
    -o media/videos/thesis_review_v21/v31-s${s}_strafeR.mp4 > $OUT/log_video_s$s.txt 2>&1
  echo "$(date '+%F %T') 動画 s$s 終了 ($?)"
done
echo "$(date '+%F %T') すべて終了"
