#!/bin/bash
# 卒論の指摘 C7 の続き（2026-12-25）: 12/25 03:31 に本人の学習と重なってメモリ不足で失敗した abl31-drift の s1・s2 だけを測り直す。学習はしない。
# 本人の了承（2026-12-23）「GPUが空いていれば各種測定をしても構わない」と、12/25「Modal は頼んだときだけ」により、手元の GPU が空くまで待つ。
# 前回の教訓:
#  - Genesis はメモリ不足のエラーを捕まえて終了コード 0 で終わるので、成否は出力の JSON があるかで見る。
#  - 待ちの判定のあとで本人の学習が始まると重なるので、失敗したらもう一度待ってからやり直す（各 2 回まで）。
#  - nvidia-smi は 12/25 06:45 の自動更新でドライバーと版が合わず動かないので、空きは torch で見る。
cd /home/tora/gsw4/khr_rl_tora
source ../bin/activate
OUT=experiments/thesis_review_v21
free_gb() { python -c "import torch;f,t=torch.cuda.mem_get_info();print(int(f/1e9))" 2>/dev/null || echo 0; }
busy() { pgrep -f "skate.train|ollie_search|train_quad|train_getup|getup.train|khr_train" >/dev/null && return 0; [ "$(free_gb)" -lt 5 ] && return 0; return 1; }
wait_free() {
  echo "$(date '+%F %T') GPU の空きを待つ"
  local ok=0
  while [ $ok -lt 2 ]; do
    if busy; then ok=0; else ok=$((ok+1)); fi
    [ $ok -lt 2 ] && sleep 120
  done
  echo "$(date '+%F %T') 空いた"
}
for s in 1 2; do
  J=$OUT/drift_components_abl31-drift_s$s.json
  for try in 1 2; do
    [ -f $J ] && break
    wait_free
    python quad/khr_quad_drift_components.py -e abl31-drift-s$s -o $J > $OUT/log_drift_abl_s${s}_retry$try.txt 2>&1
    if [ -f $J ]; then echo "$(date '+%F %T') 成分 abl31-drift s$s 成功（$try 回目）"; else echo "$(date '+%F %T') 成分 abl31-drift s$s 失敗（$try 回目、log_drift_abl_s${s}_retry$try.txt）"; fi
  done
done
echo "$(date '+%F %T') すべて終了"
