#!/bin/bash
# 12/4 のゼミのスライドに入れる動画の切り出し（2026-12-03、4 回目の版）。
# 出力は media/videos/seminar_20261204/clips/（git に入れない。どこにもアップロードしない）。
#
# V3b_seeds: v31 の 3 シードの比較の動画 media/videos/quad_progress/v31-seeds_compare.mp4（quad/jobs/v31_seeds_compare_video.sh、
#   2 分 37 秒・9 場面）から、シードの違いがはっきり出る 4 場面だけをつなぐ（区切りの画面は除く）。
#   場面の切れ目は ffmpeg の scene 検出で確かめた（10・16・21・27・32・38・47・53・63・…・137.5・142.5 秒）。
#     ① 学習 100 回目  16〜21 秒   左旋回の指令。回れるのはシード 2 だけ
#     ③ 学習 300 回目  38〜47 秒   左旋回 3 秒 → 前進 6 秒。前に歩き出したのはシード 1 だけ
#     ④ 学習 400 回目  53〜63 秒   30 体ずつに全強度の押し（3 シードで同じ乱数）。赤い輪が転んだ所
#     ⑨ 学習 3999 回目 137.5〜142.5 秒 完成した方策を後ろから。後脚の幅と胴体の傾きが違う
#   下の「学習の進み」の帯は文字が小さいので切り落とす（1920 × 880）。
#
#   bash docs/tools/make_seminar_20261204_clips.sh
set -euo pipefail
cd "$(dirname "$0")/../.."   # リポジトリのルート
SRC=media/videos/quad_progress/v31-seeds_compare.mp4
OUT=media/videos/seminar_20261204/clips
[ -f "$SRC" ] || { echo "元の動画が無い: $SRC（quad/jobs/v31_seeds_compare_video.sh で作る）"; exit 1; }

ffmpeg -loglevel error -y -i "$SRC" -filter_complex "\
[0:v]trim=16:21,setpts=PTS-STARTPTS,crop=1920:880:0:0[a];\
[0:v]trim=38:47,setpts=PTS-STARTPTS,crop=1920:880:0:0[b];\
[0:v]trim=53:63,setpts=PTS-STARTPTS,crop=1920:880:0:0[c];\
[0:v]trim=137.5:142.5,setpts=PTS-STARTPTS,crop=1920:880:0:0[d];\
[a][b][c][d]concat=n=4:v=1:a=0[v]" -map "[v]" -an -c:v libx264 -pix_fmt yuv420p -crf 23 -movflags +faststart "$OUT/V3b_seeds.mp4"
# 表紙の画像（スライドで再生する前に見える絵）: ④ の 7 秒目（シード 1 だけ赤い輪が多い）
ffmpeg -loglevel error -y -ss 21 -i "$OUT/V3b_seeds.mp4" -frames:v 1 "$OUT/V3b_seeds.png"
ffmpeg -i "$OUT/V3b_seeds.mp4" 2>&1 | grep -E "Duration|Video:" || true

# V5_weak_day: 比例ゲイン 7 と 5 の比較（getup/tools/weak_day_video.py の出力をそのまま写す。12/3 夜に見出しを「剛性が低い条件」に直して作り直した）
V5=media/videos/seminar_20261204/V5_weak_day.mp4
if [ -f "$V5" ]; then
  cp "$V5" "$OUT/V5_weak_day.mp4"
  ffmpeg -loglevel error -y -ss 4 -i "$OUT/V5_weak_day.mp4" -frames:v 1 "$OUT/V5_weak_day.png"
else
  echo "V5 の元が無い: $V5（python -m getup.tools.weak_day_video で作る）"
fi
