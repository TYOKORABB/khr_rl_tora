"""シードについての事実を、コードと学習の記録から集める（2026-12-25）。

資料 docs/SeedReference.md の数値の出典。GPU は使わない（CPU で数十秒）。

    python experiments/seed_reproducibility/scan_seeds.py

出力（このファイルと同じフォルダ）:
  scan_seeds.json  すべての数値
  scan_seeds.md    表（資料に写したもの）

集めるもの:
  1. gs.init の呼び出しごとの seed の渡し方（ast で読むので、複数行の呼び出しや docstring に惑わされない）
  2. logs/*/run_info.json のシードと、実験名の末尾 -sN との一致
  3. 設定（cfgs.pkl、run_name を除く）・シード・並列数・イテレーション数が同じ学習の組
  4. 同じシードの組（是正後の v28 と v30、シード 1・2）の重みの差と、最初のイテレーションの報酬
"""
import ast
import collections
import glob
import hashlib
import json
import os
import pickle
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SKIP_DIRS = ("quad/archive_v1_v15", ".agents", "skills", "logs", "media", "third_party_private")  # 最後は git の外（非公開）


# ---- 1. gs.init の呼び出し ------------------------------------------------------------------
def scan_gs_init():
    rows = []
    for path in sorted(glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True)):
        rel = os.path.relpath(path, ROOT)
        if rel.startswith(SKIP_DIRS):
            continue
        try:
            tree = ast.parse(open(path, encoding="utf-8").read())
        except (SyntaxError, UnicodeDecodeError):
            continue
        src = open(path, encoding="utf-8").read()
        default = None
        for node in ast.walk(tree):
            # argparse の --seed の既定値
            if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "add_argument":
                if node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == "--seed":
                    for kw in node.keywords:
                        if kw.arg == "default":
                            default = ast.unparse(kw.value)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if not (isinstance(f, ast.Attribute) and f.attr == "init" and isinstance(f.value, ast.Name) and f.value.id == "gs"):
                continue
            seed = None
            for kw in node.keywords:
                if kw.arg == "seed":
                    seed = ast.unparse(kw.value)
            rows.append({
                "file": rel,
                "line": node.lineno,
                "seed_expr": seed,              # None = 渡していない
                "argparse_seed_default": default,
                "manual_seed_calls": len(re.findall(r"torch\.manual_seed\(", src)),
            })
    return rows


# ---- 2・3. 学習の記録 -----------------------------------------------------------------------
def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in sorted(o.items()) if k != "run_name"}
    if isinstance(o, (list, tuple)):
        return [_strip(v) for v in o]
    return o


def scan_logs():
    runs = []
    for d in sorted(glob.glob(os.path.join(ROOT, "logs", "*", ""))):
        name = os.path.basename(d.rstrip("/"))
        if not glob.glob(os.path.join(d, "model_*.pt")):
            continue
        info_p = os.path.join(d, "run_info.json")
        info = json.load(open(info_p)) if os.path.exists(info_p) else None
        h = None
        try:
            h = hashlib.md5(repr(_strip(list(pickle.load(open(os.path.join(d, "cfgs.pkl"), "rb"))))).encode()).hexdigest()[:10]
        except Exception:
            pass
        m = re.search(r"-s(\d+)(?:[-_].*)?$", name)
        runs.append({
            "name": name,
            "has_run_info": info is not None,
            "seed": None if info is None else info.get("seed"),
            "name_suffix_seed": int(m.group(1)) if m else None,
            "num_envs": None if info is None else info.get("num_envs"),
            "max_iterations": None if info is None else info.get("max_iterations"),
            "cfg_hash": h,
        })
    with_info = [r for r in runs if r["has_run_info"]]
    mismatch = [r["name"] for r in with_info if r["name_suffix_seed"] is not None and r["name_suffix_seed"] != r["seed"]]
    groups = collections.defaultdict(list)
    for r in with_info:
        groups[(r["cfg_hash"], r["seed"], r["num_envs"], r["max_iterations"])].append(r["name"])
    same = [{"cfg_hash": k[0], "seed": k[1], "runs": v} for k, v in groups.items() if len(v) > 1 and k[1] is not None]
    return {
        "n_runs_with_models": len(runs),
        "n_without_run_info": len(runs) - len(with_info),
        "without_run_info": [r["name"] for r in runs if not r["has_run_info"]],
        "seed_counts": dict(sorted(collections.Counter(r["seed"] for r in with_info).items())),
        "n_without_suffix": sum(1 for r in with_info if r["name_suffix_seed"] is None),
        "suffix_mismatch": mismatch,
        "same_cfg_seed_groups": same,
    }


# ---- 4. 同じシードの組 ----------------------------------------------------------------------
PAIRS = [
    ("fixurdf-v28-s1", "khr-quadruped30-s1", "同じシード 1"),
    ("fixurdf-v28-s2", "khr-quadruped30-s2", "同じシード 2"),
    ("fixurdf-v28-s1", "fixurdf-v28-s2", "シード 1 と 2（比較）"),
]
ITERS = [0, 100, 500, 1000, 3999]
REW_ITERS = [0, 1, 2, 3, 5, 10, 50, 100, 1000, 3999]


def same_seed_pairs():
    import torch
    from tensorboard.backend.event_processing.event_accumulator import EventAccumulator

    def flat(d, it):
        sd = torch.load(os.path.join(ROOT, "logs", d, f"model_{it}.pt"), map_location="cpu", weights_only=False)["actor_state_dict"]
        return torch.cat([v.flatten() for k, v in sd.items() if k.startswith("mlp")])

    def rewards(d):
        ea = EventAccumulator(glob.glob(os.path.join(ROOT, "logs", d, "events.*"))[0], size_guidance={"scalars": 0})
        ea.Reload()
        return {e.step: e.value for e in ea.Scalars("Train/mean_reward")}

    out = {"weight_rel_diff": {}, "mean_reward": {}}
    for a, b, label in PAIRS:
        out["weight_rel_diff"][label] = {
            it: float((flat(a, it) - flat(b, it)).norm() / flat(a, it).norm()) for it in ITERS
        }
    for d in sorted({p for a, b, _ in PAIRS for p in (a, b)}):
        r = rewards(d)
        out["mean_reward"][d] = {it: r[it] for it in REW_ITERS if it in r}
    return out


def main():
    os.chdir(ROOT)
    res = {"gs_init": scan_gs_init(), "logs": scan_logs(), "same_seed_pairs": same_seed_pairs()}
    json.dump(res, open(os.path.join(HERE, "scan_seeds.json"), "w"), ensure_ascii=False, indent=1)

    L = ["# シードの集計（scan_seeds.py の出力）", ""]
    # 1
    cnt = collections.Counter()
    for r in res["gs_init"]:
        top = r["file"].split("/")[0]
        kind = "渡していない" if r["seed_expr"] is None else ("0 に固定" if r["seed_expr"] == "0" else "引数で渡す")
        cnt[(top, kind)] += 1
    L += ["## gs.init の seed の渡し方（フォルダ別の呼び出しの数）", "", "| フォルダ | 引数で渡す | 0 に固定 | 渡していない |", "|---|---|---|---|"]
    for top in sorted({k[0] for k in cnt}):
        L.append(f"| {top} | {cnt[(top, '引数で渡す')]} | {cnt[(top, '0 に固定')]} | {cnt[(top, '渡していない')]} |")
    L += ["", "渡していないもの:", ""]
    L += [f"- `{r['file']}:{r['line']}`" for r in res["gs_init"] if r["seed_expr"] is None]
    L += ["", "引数で渡すもの（--seed の既定値）:", ""]
    dflt = collections.defaultdict(list)
    for r in res["gs_init"]:
        if r["seed_expr"] not in (None, "0"):
            dflt[r["argparse_seed_default"]].append(r["file"])
    for k, v in sorted(dflt.items(), key=lambda kv: str(kv[0])):
        L.append(f"- 既定 {k}: {len(v)} 本")
    # 2・3
    lg = res["logs"]
    L += ["", "## 学習の記録", "",
          f"- 重みのある学習: {lg['n_runs_with_models']} 本、run_info.json なし: {lg['n_without_run_info']} 本（{', '.join(lg['without_run_info'])}）",
          f"- シードの値ごとの本数: {lg['seed_counts']}",
          f"- 名前に -sN がない: {lg['n_without_suffix']} 本、-sN とシードの食い違い: {len(lg['suffix_mismatch'])} 本 {lg['suffix_mismatch']}",
          f"- 設定・シード・並列数・イテレーション数が同じ組: {len(lg['same_cfg_seed_groups'])} 組（URDF のファイルと環境のコードは cfgs.pkl に入らないので、組の中で同じとは限らない）",
          ""]
    # 4
    sp = res["same_seed_pairs"]
    L += ["## 同じシードの組の重みの差（差のノルム ÷ 重みのノルム、方策の MLP）", "", "| イテレーション | " + " | ".join(sp["weight_rel_diff"]) + " |", "|---" * (1 + len(sp["weight_rel_diff"])) + "|"]
    for it in ITERS:
        L.append(f"| {it} | " + " | ".join(f"{v[it]:.3f}" for v in sp["weight_rel_diff"].values()) + " |")
    L += ["", "## Train/mean_reward", "", "| イテレーション | " + " | ".join(sp["mean_reward"]) + " |", "|---" * (1 + len(sp["mean_reward"])) + "|"]
    for it in REW_ITERS:
        L.append(f"| {it} | " + " | ".join(f"{v[it]:.3f}" if it in v else "" for v in sp["mean_reward"].values()) + " |")
    open(os.path.join(HERE, "scan_seeds.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    sys.exit(main())
