# real/ — 実機側（Meridian 経由の Sim2Real）

`docs/GetUpSim2RealPlan.md` §4.1・§5.2 の実機側のコード。実行はリポジトリのルートから `python -m real.<名前>`。

| パス | 内容 |
|---|---|
| `firmware_patches/` | ESP32 ファーム（梶田研の Meridian_LITE）への改造パッチ。`khr-getup.4`: IMU の重力ベクトル送信（一括読み取り）・通信監視による脱力・受信の古いパケットの読み捨て。**`khr-getup.5`（11/7、11/9 から実機に入っている）**: .4 に、肩・肘のサーボの電流と温度、全サーボの設定の読み出しを足した（読むだけで書き換えない）。バックアップつき書き込み `flash_with_backup.py`、作り直し `build_fw.sh`。詳細は同フォルダの README |
| `fw_check.py` | 改造ファームの実機確認ツール（状態表示・IMU の 6 姿勢記録と取り付け回転の推定・通信監視の試験・IMU の読み取り方の比較 `imu-ab`・往復遅れ `latency`）。サーボに電源を入れる指令は送らない |
| `pose_session.py` | IMU の 6 姿勢試験を、全サーボに電源を入れて今の姿勢を保ったまま行う（`serve` を裏で動かし `record <姿勢>`）。指令とのずれが 5° を 0.3 s 超えたら全サーボ脱力 |
| `walk_session.py` | 四脚歩行の方策（既定 v31-s2）を画面なしで実機に動かす（コンソールの代わり）。観測は学習時と同じ作り方で、`replay-check` で学習環境と一致することを確かめられる。転倒（45°）・関節のずれ（30°）で全サーボ脱力。`serve` に `--wait-file`（方策を読み込んだまま合図のファイルを待つ、ポートは開かない）・`--limp-s`・`--auto-go`（初期姿勢に着いたらすぐ歩く）を 11/10 に追加。12/9: 外から渡す指令（`request.json` の live、`live_cmd.json` を毎周期読む、0.3 s 古ければ 0・1.0 s で終える）と `abort`（脱力せずに初期姿勢へ）、go ごとの時刻の記録、別のプロセスから使う部品、`selftest`（偽の ESP32）。12/21: 追従しない関節の見張り（`track_watch.py`）で脱力、go ごとの点検の要約（初期姿勢のずれ・追従・電流と温度）を done と状態に書く |
| `walk_analyze.py` | `walk_session` の記録を指令の区間ごとに分析し、同じ指令の列を学習環境でも動かして比べる（`--sim`）。結果は記録の日付の `experiments/real/<日付>_walk/` |
| `walk_joints.py` | 歩行の記録で 22 関節の動きを学習環境と比べ、関節を 1 つずつ反転したシミュとの比較で符号表（`khr_common/joint_map.py`）を確かめる |
| `obs_check.py` | P0-3 の単体テスト（実機なし）: 学習環境の状態を、実機から届く形（サーボと IMU の分解能・Meridim の int16・取り付け回転・0〜10 ms の古さ）にしてから `walk_session` の観測の作り方に通し、学習環境の観測と比べる |
| `imu_tests.py` | IMU の P0-1 の残りの確かめ（斜めの静止・360° 回し・落下からの戻り）。`--npz` で記録だけの分析もできる |
| `unified_session.py` | 四脚歩行と起き上がりを 1 つにした方策（unified、論文には入れない）を実機で動かす（11/25）。`run --label prone --schedule 0:5,0.3:6,0:3`（脱力 1 秒 → 通電 1.5 秒 → 指令の列のとおり方策 → 保持 2 秒 → 脱力。40 秒まで、`--long` で 120 秒まで）、`obs-check`（学習環境の観測と、実機から届く形から作った観測の一致）、`selftest`（偽の ESP32）、`analyze`。止める条件は `getup_session` と同じ。観測は起き上がりの 184 次元に指令・位相・累積ヨー角誤差の 6 次元。記録は `experiments/real/<日付>_unified/` |
| `getup_session.py` | 起き上がりの方策を実機で動かす。`getup`（通電した起き上がり。脱力 1 秒 → 通電で可動域の内側へ寄せる 1.5 秒 → 方策 8 秒 → 保持 3 秒 → 脱力。`--gap` でずれの上限、`--freeze N` で四脚の条件が N 周期続いたら目標角を固定、`--freeze-exit S --hold 0` で固定から S 秒で終えて保持なしで脱力（11/10））、`getup-loop`（機体が評価用バンクの関節角へ自分で動いてから起き上がる、を繰り返す。11/9）、`getup-selftest`・`getup-loop-selftest`（偽の ESP32）、`analyze-trial`、`sign-hand`（脱力のまま手で回した関節の読みの正負）。止める条件は、受信の 0.4 秒の途切れ（11/10 に 0.2 秒から変更）、stop ファイル、目標とのずれ。R0（全サーボ脱力のまま観測・方策の出力・目標角を記録）は `shadow`、`obs-check` は実機なしの P0-3 の起き上がり版。符号の表 `calib/joint_sign.json`（右の肘ヨーは −1、起き上がりの道具だけが使う） |
| `servo_tel.py` | khr-getup.5 のサーボの読み出しを受ける・読む: 肩・肘の電流と温度（`live`）、全サーボの設定（`dump`。プロテクション、電流制限、ストレッチなど）。電流の換算（1 = 0.1 A）は仮 |
| `summarize_r3.py` | 実機の起き上がり 2 回目（11/9）の全試行を同じ基準で集計する → `experiments/real/20261109_getup_r2/summary.md`（止まった肩の電流、受信の隙間も） |
| `protection_check.py` | プロテクション（ロックから設定の時間で出力 50 %）が働いたかを、押し続けた区間の電流で確かめる（11/9 は働いた跡なし） |
| `stand_cost.py` | 立ったあとに方策が目標角を動かし続けることの実害（崩れたか、外れる条件、腕の電流）を実機の記録で見る（11/10） |
| `video_analysis.py` | スマホの動画（`media/mp4/`）と実機の記録の時刻を合わせ、どの動画がどの試行か、手の写り込み、立っている間の揺れ、脱力のあとの様子を求める（11/9 の動画、11/10） |
| `video_analysis_1110.py` | 11/10 の動画 38 本の分析（11/11）: `align`（時刻合わせ、起き上がりと歩行）、`getup`（手・IMU の揺れ・脱力のあと）、`walk`・`walk-summary`（上から撮った動画で機体を追い、道の形・動き出し・一定の速さ）、`handoff`（起き上がって歩くのつなぎの時間、ファイルの時刻から） |
| `getup_then_walk.sh` | 起き上がって、そのまま歩く（11/10）。歩行の道具を先に起動して合図を待たせ、起き上がりが成功して 4 条件がそろったときだけ合図して前進する。固定から前への指令まで 5.8 秒 |
| `servo_failure_analysis.py` | 11/10 の左肘のサーボの故障の原因の分析（11/11）。全ログで腕の 6 関節の負荷・電流・温度、歩行の左右の肘の追従と保持のずれの時間の流れ |
| `servo_drive_check.py` | 起き上がりの 1 回ごとに、左右の肘ピッチが「3° 以上遅れているのに電流 0.1 A 以下」の時間・割合・最長の連続（2 秒以上なら 11/10 の故障の形）と、起き上がりの条件が初めてそろった時刻・方策の終わりの胸ヨーを出す（11/13）。回数の確認では各回のあとに使う |
| `servo_jog.py` | サーボ 1 個だけに電源を入れ、今の角度から小さく（既定 ±5°、上限 10°、機体を宙に浮かせたときだけ `--large` で 30° まで）1 往復させる動作確認。追従誤差と遅れを記録。ずれが `--abort-deg`（既定 2°）を 0.3 s 超えたら脱力 |
| `marker_track.py` | 歩行の測り直し（11/20、`experiments/real/session7_plan.md`）: 上から撮った動画のマーカー（機体の背中 ID 0、床 ID 10〜15、DICT_4X4_50）で機体の位置・向き・速度を床の座標で求める。`sheets`（印刷用 → `media/markers/`、git に入れない）、`calib`（ChArUco の板の動画からカメラの内部パラメータ）、`track`、`runs`（止まった区間で区切って 1 回ごとの進んだ距離・横のずれ・向きの変化・一定の速さ）、`selftest`（合成画像: 距離 0.3 mm・横 0.7 mm・向き 0.18° の誤差）。背中のマーカーの高さは定規で測って LAYOUT に書く（画像からの推定は 1〜2 cm 偏る） |
| `overhead_cam.py` | 測定の自動化（12/9、`experiments/real/auto_measure/PLAN.md`）: 真上の USB の Web カメラ。`check`（型・形式・fps・明るさ・ピント・写ったマーカー、`--fix` で露出・ピント・白のつり合いを固定）、`calib`（校正の板）、`layout`（床のマーカーの位置とカメラの高さ・傾きを動画から当てはめる、メジャーの代わり）、`marker-yaw`（背中のマーカーの貼り付けの角度を定規のすき間から求めて layout に書く、12/21）、`selftest`（合成画像）。部品: 録画しながら最新のフレームを時刻付きで持つ `Camera`、試験用の `FakeCamera`、位置と向きの `PoseEstimator` |
| `track_live.py` | 背中のマーカーをその場で追い、止まっている区間で区切って 1 回ごとの移動量・軌跡・録画を残す（12/17）。機体の動かし方は問わず、指令は送らない。`run --robot-height H --seconds S`、`selftest` |
| `run_quant.py` | 歩行 1 回の量の計算（区間ごとの変化、速さ、逆向きとの切り分け、機体側の量）。実機とシミュで同じ式を使う（12/17）。`python -m real.run_quant` で自己試験 |
| `demo_sequence.py` | 撮影用に、前進・後退・90° 旋回・左右移動・元の位置へ戻る、を 1 回の歩行で続けて行う（12/17）。旋回と戻りは真上のカメラで見ながら直す。`check` は機体を動かさずに置き場所を確かめる |
| `track_video.py` | `track_live` の録画に軌跡・向き・移動量のグラフを重ねた動画を作る（12/17）。`--walk <walk_session の npz>` で指令の区間とジャイロの向きも出し、区間ごとの移動量を表示する。色は `calib/overhead_cam_color.json` で自然な色に直す（測定には使わない） |
| `overhead_cam_sim.py` | 測定の自動化（12/9 夜）: 合成の画像で、手で持った板の校正 → 床のマーカーの配置の推定 → 機体の移動量を通して確かめる。真のカメラは 12/9 の写真から当てはめた TC-MC100 の値。結果は `experiments/real/auto_measure/overhead_sim_check.json` |
| `auto_return.py` | 測定の自動化（12/9）: カメラで見た位置と向きから、始めの位置へ歩いて戻る指令を作る制御（Genesis に依存しない。`sysid/return_sim.py` で確かめた） |
| `auto_measure.py` | 測定の自動化（12/9）: `run` で serve を子プロセスで動かし、6 方向 × 5 巡を通す（戻る → 止まって始めの位置 → 指令の列 → 止まって終わりの位置、自動の無効の判定、転倒のあとは本人の合図で続ける）。`report`（表・軌跡の図・速さの時間変化の図・1 回ごとの機体の点検の表・README の下書き）、`selftest`（偽の機体と偽のカメラで通す）。12/21: 機体の異常（go の前の初期姿勢のずれ 5° 超、追従しない関節、温度）で声で知らせて通しを止める。`--rest-limp`（休みのあいだ脱力、実機で試すまで使わない）、`--marker-yaw-deg` |
| `track_watch.py` | 歩行中の関節の追従の見張り（12/21、`walk_session` が go ごとに使う）。直近 2 秒で目標が 4° 以上動いたのに実測が 1.5° 未満（腰と首のヨーは 1.0° 未満）か、平均のずれが 10° を超えたら止める。肩と肘のピッチの電流・温度の go ごとの要約も作る。`python -m real.track_watch` で過去の記録に当てる（基準の決め方は `experiments/real/auto_measure/track_watch_thresholds.md`） |
| `validate_cam.py` | 真上のカメラの精度の確かめ（12/21）。床の印へマーカーを繰り返し置き、位置と向きの繰り返し性（ISO 9283 の RP）と、距離・向きの正確さを出す。`run --points ... --repeats 10`、`report`、`selftest` |
| `step_response.py` | E1-lite（計画書 §5.3）: 胴体を台に固定し、全関節 0° を保ったまま代表の関節を段差状に動かして、遅れ・立ち上がり・行き過ぎ・2 次の遅れの当てはめを記録。`selftest` は偽の ESP32 で動作確認。学習環境のモデルでの同じ計算は `sysid/step_sim.py` |
| `calib/` | 実機で測った IMU の取り付け回転など（`fw_check pose` / `solve` が書く） |

PC 側の共通コードは `khr_common/`（`gravity.py`: IMU 信号 → base 座標の重力ベクトル）。
実機の記録と学習環境の突き合わせ（ずれの原因探し・区間再生）は `sysid/`。機体の現状は `ROBOT_STATUS.md`。

## 出所とライセンス

- `firmware_patches/khr-getup.4.patch`・`khr-getup.5.patch` は `s-kajita/Meridian_LITE`（公開 fork）のコミット `85a62d1` に対する差分で、
  差分の文脈として元のコードを数行ずつ含む。上流は `Ninagawa123/Meridian_LITE`
  — MIT License, Copyright (c) 2021 Ninagawa123 (GitHub) and Project Meridian Team。
- 四脚デプロイヤ（`Meridian_consoleS_quad.py`・`khr_quad_env_no_gs.py`）は研究室の手元にだけある版なので、
  梶田先生の了承を得るまでこのリポジトリには入れない（計画書 §4.1）。
- Wi-Fi の設定（`keys.h`）・`board_ip.txt`・生ログ（`data/raw/`）・フラッシュのバックアップ（`firmware_patches/_work/`、Wi-Fi の設定を含む）はコミットしない（`.gitignore`）。

実機に載せた方策（チェックポイントと設定）は `policies/` に凍結してある（`policies/README.md`）。`walk_session.py` は `logs/` に無ければそこから読む。
