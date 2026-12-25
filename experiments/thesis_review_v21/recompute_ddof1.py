"""σv23（ノイズ床、v23 × 4 シード）を標本標準偏差（n−1）で計算し直し、それを使う集計をやり直す（2026-12-23、卒論 v20 の指摘 A1）。

原因: quad/build_noise_floor.py 91 行が statistics.pstdev（母標準偏差、n で割る）を使っていた。
卒論 6.3 節の定義は標本標準偏差なので、4 シードでは σ が sqrt(4/3) ≈ 1.155 倍になる。
元の記録（experiments/noise_floor_fixurdf.json と各集計の results.*）は書き換えない。
元の集計スクリプトのソースを読み、ノイズ床のパスと出力先だけを置き換えて実行する（計算の中身は同じ）。

出力（すべて experiments/thesis_review_v21/ の下）:
  noise_floor_fixurdf_ddof1.json   ノイズ床（sd・two_sigma を n−1 で。mean と values は元と同じ）
  ablation_v31/results.{json,md}   quad/summarize_abl31.py
  ablation_v31_ext/results.{json,md} quad/summarize_abl31_ext.py
  tqsens_v31/results.{json,md}     quad/summarize_tqsens.py
  v28v30_seeds/results.{json,md}   quad/summarize_v28v30.py
  v31_kp_robustness/results.{json,md} experiments/v31_kp_robustness/analyze.py
  retrain_fixurdf/tier_d_summary.{json,md} experiments/retrain_fixurdf/summarize.py
  pooled_sigma.json                experiments/thesis_figs/record_pooled_sigma.py

使い方（リポジトリの直下から）: python experiments/thesis_review_v21/recompute_ddof1.py
"""

import json
import os
import runpy
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "quad"))  # summarize_tqsens.py などが summarize_abl31 を名前だけで読む
HERE = Path(__file__).resolve().parent
NF_SRC = ROOT / "experiments" / "noise_floor_fixurdf.json"
NF_NEW = HERE / "noise_floor_fixurdf_ddof1.json"


def build_floor():
    src = json.loads(NF_SRC.read_text())
    out = dict(src)
    out["_about_ddof1"] = ("2026-12-23 に recompute_ddof1.py で sd と two_sigma を標本標準偏差（n−1）で計算し直した。"
                           "元は statistics.pstdev（n で割る）。values・mean は元と同じ")
    for cond in ("no_offset", "with_offset"):
        block = {}
        for k, v in src[cond].items():
            vals = v["values"]
            sd = st.stdev(vals) if len(vals) > 1 else 0.0
            block[k] = {"mean": v["mean"], "sd": sd, "two_sigma": 2 * sd, "values": vals, "sd_pstdev": v["sd"]}
        out[cond] = block
    NF_NEW.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("->", NF_NEW.relative_to(ROOT))


def run_patched(script: Path, outdir: Path, repl):
    """script のソースに repl（(元, 置き換え) の列）を当てて実行する。置き換えが当たらなければ止める。"""
    outdir.mkdir(parents=True, exist_ok=True)
    code = script.read_text(encoding="utf-8")
    for a, b in repl:
        if a not in code:
            raise SystemExit(f"{script}: 置き換え元が見つからない: {a}")
        code = code.replace(a, b)
    g = {"__name__": "__main__", "__file__": str(script)}
    old_argv = sys.argv
    sys.argv = [str(script)]
    try:
        exec(compile(code, str(script), "exec"), g)
    except SystemExit as ex:              # retrain_fixurdf/summarize.py は raise SystemExit(main()) で終わる
        if ex.code not in (0, None):
            raise
    finally:
        sys.argv = old_argv
    print("->", outdir.relative_to(ROOT))


def main():
    os.chdir(ROOT)
    build_floor()
    nf_q = f'Path(r"{NF_NEW}")'
    nf_s = f'r"{NF_NEW}"'

    def outp(sub):
        return f'Path(r"{HERE / sub}")'

    q = ROOT / "quad"
    run_patched(q / "summarize_abl31.py", HERE / "ablation_v31", [
        ('NOISE = ROOT / "experiments" / "noise_floor_fixurdf.json"', f"NOISE = {nf_q}"),
        ('(D / "results.json").write_text', f'({outp("ablation_v31")} / "results.json").write_text'),
        ('(D / "results.md").write_text', f'({outp("ablation_v31")} / "results.md").write_text'),
    ])
    run_patched(q / "summarize_abl31_ext.py", HERE / "ablation_v31_ext", [
        ('(ROOT / "experiments" / "noise_floor_fixurdf.json")', f"{nf_q}"),
        ('(D / "results.json").write_text', f'({outp("ablation_v31_ext")} / "results.json").write_text'),
        ('(D / "results.md").write_text', f'({outp("ablation_v31_ext")} / "results.md").write_text'),
    ])
    run_patched(q / "summarize_tqsens.py", HERE / "tqsens_v31", [
        ('NOISE = ROOT / "experiments" / "noise_floor_fixurdf.json"', f"NOISE = {nf_q}"),
        ('(D / "results.json").write_text', f'({outp("tqsens_v31")} / "results.json").write_text'),
        ('(D / "results.md").write_text', f'({outp("tqsens_v31")} / "results.md").write_text'),
    ])
    run_patched(q / "summarize_v28v30.py", HERE / "v28v30_seeds", [
        ('NOISE = ROOT / "experiments" / "noise_floor_fixurdf.json"', f"NOISE = {nf_q}"),
        ('(D / "results.json").write_text', f'({outp("v28v30_seeds")} / "results.json").write_text'),
        ('(D / "results.md").write_text', f'({outp("v28v30_seeds")} / "results.md").write_text'),
    ])
    e = ROOT / "experiments"
    run_patched(e / "v31_kp_robustness" / "analyze.py", HERE / "v31_kp_robustness", [
        ('json.load(open("experiments/noise_floor_fixurdf.json"))', f"json.load(open({nf_s}))"),
        ('open(HERE / "results.json", "w")', f'open({outp("v31_kp_robustness")} / "results.json", "w")'),
        ('(HERE / "results.md").write_text', f'({outp("v31_kp_robustness")} / "results.md").write_text'),
    ])
    run_patched(e / "retrain_fixurdf" / "summarize.py", HERE / "retrain_fixurdf", [
        ('(EXP / "noise_floor_fixurdf.json")', f"{nf_q}"),
        ('(HERE / "tier_d_summary.md").write_text', f'({outp("retrain_fixurdf")} / "tier_d_summary.md").write_text'),
        ('(HERE / "tier_d_summary.json").write_text', f'({outp("retrain_fixurdf")} / "tier_d_summary.json").write_text'),
    ])
    run_patched(e / "thesis_figs" / "record_pooled_sigma.py", HERE, [
        ('open(EXP / "noise_floor_fixurdf.json")', f"open({nf_s})"),
        ('OUT = Path(__file__).resolve().parent / "data" / "pooled_sigma.json"', f'OUT = {outp("pooled_sigma.json")}'),
    ])


if __name__ == "__main__":
    main()
