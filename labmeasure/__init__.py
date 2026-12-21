"""labmeasure: 真上の Web カメラと ArUco のマーカーで、小型ロボットの歩行を測る研究室向けの道具（2026-12 から）。

四脚（KHR-3HV の四脚歩行の測定、2026-12）で作ったものを、機体・歩き方・動かし方を問わない形に分けた。OpenCV・numpy・
scipy・matplotlib・PyYAML だけで動く（Genesis・torch・Meridian に依存しない）。手順は README.md、全体の試験は
`python -m labmeasure selftest`。
"""
__version__ = "0.1.0"
