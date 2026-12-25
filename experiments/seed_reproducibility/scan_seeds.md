# シードの集計（scan_seeds.py の出力）

## gs.init の seed の渡し方（フォルダ別の呼び出しの数）

| フォルダ | 引数で渡す | 0 に固定 | 渡していない |
|---|---|---|---|
| biped | 5 | 0 | 2 |
| docs | 0 | 2 | 0 |
| experiments | 0 | 2 | 1 |
| getup | 17 | 17 | 1 |
| go2_reference | 1 | 0 | 1 |
| quad | 35 | 10 | 11 |
| real | 2 | 2 | 0 |
| sysid | 0 | 4 | 0 |
| unified | 2 | 13 | 0 |

渡していないもの:

- `biped/khr_eval.py:26`
- `biped/pd_test.py:47`
- `experiments/thesis_review_v21/model_height_c15.py:13`
- `getup/precheck/_scene.py:44`
- `go2_reference/go2_eval.py:26`
- `quad/khr_quad_eval.py:61`
- `quad/khr_quad_plot_torque.py:51`
- `quad/khr_quad_record13.py:55`
- `quad/khr_quad_record14.py:55`
- `quad/khr_quad_record15.py:55`
- `quad/khr_quad_record16.py:55`
- `quad/khr_quad_record17.py:55`
- `quad/khr_quad_record18.py:55`
- `quad/khr_quad_record19.py:55`
- `quad/khr_quad_record21.py:56`
- `quad/quad_pose_test.py:50`

引数で渡すもの（--seed の既定値）:

- 既定 0: 12 本
- 既定 1: 49 本
- 既定 20261109: 1 本

## 学習の記録

- 重みのある学習: 498 本、run_info.json なし: 6 本（eureka-s2r-final, eureka-walk-long, eureka-walk2-fast, eureka-walk2-final, khr-baseline, khr-quadruped）
- シードの値ごとの本数: {1: 176, 2: 142, 3: 127, 4: 15, 5: 13, 6: 13, 42: 2, 43: 2, 44: 2}
- 名前に -sN がない: 30 本、-sN とシードの食い違い: 0 本 []
- 設定・シード・並列数・イテレーション数が同じ組: 47 組（URDF のファイルと環境のコードは cfgs.pkl に入らないので、組の中で同じとは限らない）

## 同じシードの組の重みの差（差のノルム ÷ 重みのノルム、方策の MLP）

| イテレーション | 同じシード 1 | 同じシード 2 | シード 1 と 2（比較） |
|---|---|---|---|
| 0 | 0.010 | 0.010 | 1.414 |
| 100 | 0.948 | 0.964 | 1.408 |
| 500 | 0.977 | 0.992 | 1.408 |
| 1000 | 0.984 | 1.003 | 1.406 |
| 3999 | 1.008 | 1.028 | 1.400 |

## Train/mean_reward

| イテレーション | fixurdf-v28-s1 | fixurdf-v28-s2 | khr-quadruped30-s1 | khr-quadruped30-s2 |
|---|---|---|---|---|
| 0 | -5.344 | -4.784 | -5.354 | -4.784 |
| 1 | -13.811 | -14.556 | -13.873 | -14.585 |
| 2 | -25.127 | -25.469 | -25.023 | -25.538 |
| 3 | -35.657 | -38.179 | -35.414 | -38.051 |
| 5 | -59.163 | -60.284 | -59.538 | -61.114 |
| 10 | -128.746 | -126.301 | -129.342 | -126.330 |
| 50 | -621.027 | -640.981 | -633.558 | -622.603 |
| 100 | -375.834 | -357.611 | -407.576 | -412.020 |
| 1000 | 139.757 | 143.011 | 138.136 | 142.484 |
| 3999 | 123.948 | 130.072 | 127.856 | 127.925 |
