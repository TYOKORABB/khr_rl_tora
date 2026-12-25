#!/bin/bash
# 卒論の指摘 C7 の続き: 速度追従誤差の項を外した構成（abl31-drift、既存の方策）の項の成分を、v31 と同じ測り方で測る。学習はしない。
# 本人の了承（2026-12-23）「GPUが空いていれば各種測定をしても構わない」により、run_measure.sh と同じく GPU が空くまで待つ。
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
  [ -f $OUT/drift_components_abl31-drift_s$s.json ] || \
    python quad/khr_quad_drift_components.py -e abl31-drift-s$s -o $OUT/drift_components_abl31-drift_s$s.json > $OUT/log_drift_abl_s$s.txt 2>&1
  echo "$(date '+%F %T') 成分 abl31-drift s$s 終了 ($?)"
done
# 検証のたびに動画（本人の決まり）: 横移動の改善が主な差なので、左への横移動の 10 s を 3 シードとも
mkdir -p media/videos/thesis_review_v21
for s in 1 2 3; do
  DISPLAY=:1 python quad/khr_quad_record21.py -e abl31-drift-s$s --ckpt 3999 --vx 0 --vy 0.15 --wz 0 \
    -o media/videos/thesis_review_v21/abl31-drift-s${s}_strafeL.mp4 > $OUT/log_video_abl_s$s.txt 2>&1
  echo "$(date '+%F %T') 動画 abl31-drift s$s 終了 ($?)"
done
echo "$(date '+%F %T') すべて終了"
