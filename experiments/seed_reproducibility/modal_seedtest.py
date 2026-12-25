"""同じシードの学習が同じ結果になるかを、Modal（クラウドの GPU）で確かめる（2026-12-25）。

    cd khr_rl_tora
    modal run experiments/seed_reproducibility/modal_seedtest.py              # 学習して比べる
    python experiments/seed_reproducibility/modal_seedtest.py --compare-only  # 取ってきた結果を比べ直すだけ

やること: v31 の学習（quad/khr_train_quad31.py、設定はそのまま、4096 体）を ITERS イテレーションずつ、2 つのコンテナで動かす。
  コンテナ A: シード 1 → シード 1 → シード 2 の順に 3 本（同じ GPU の上で、同じシードを 2 回）
  コンテナ B: シード 1 を 1 本（別の GPU の上で同じシード）
比べるもの: TensorBoard のすべての値（Perf/ の時間は除く）と、保存した重み（model_*.pt）。ビット単位で同じかと、差の大きさ。

送るもの（スケートボードの cloud/modal_app.py と同じ決まり）: コミットしてあるコード（quad/ と khr_common/ を git archive）、
Genesis のコミットの浅い複製（04cf3b44）、機体の URDF・メッシュ（../assets/khr3hv）。ログ・動画・.env は送らない。
イメージの作り方はスケートボードの方とそろえてある（torch と Genesis の層を使い回せる）。

お金: 既定は L4（$0.74/時）。L4 の空きがないときは KHR_GPU=L40S（$1.99/時）。1 コンテナの上限は TIMEOUT_MIN 分、自動のやり直しはしない。
  12/25 は L4 の空き待ちが 22 分続いたので、L40S・上限 30 分で動かした（上限いっぱいでも 2 コンテナで約 $2.3）。
結果: logs/modal-seedtest/<コンテナ>/<実験名>/（git の外）と、このフォルダの modal_seedtest.json・modal_seedtest.md。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import modal

LOCAL = modal.is_local()
GPU = os.environ.get("KHR_GPU", "L4")
ITERS = int(os.environ.get("SEEDTEST_ITERS", "10"))
TIMEOUT_MIN = int(os.environ.get("SEEDTEST_TIMEOUT_MIN", "40"))
USD_H = {"T4": 0.54, "L4": 0.74, "A10": 0.99, "L40S": 1.99}          # スケートボードの記録（2026-12-23 の料金）
CPU, MEM_GIB = 2.0, 8
REPO, GENESIS, ASSETS = "/work/khr_rl_tora", "/work/Genesis", "/work/assets"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                       # khr_rl_tora
OUT_LOGS = ROOT / "logs" / "modal-seedtest"
PLANS = {
    "A": [("seedtest-A1-s1", 1), ("seedtest-A2-s1", 1), ("seedtest-A3-s2", 2)],
    "B": [("seedtest-B1-s1", 1)],
}

image = modal.Image.debian_slim(python_version="3.12").apt_install(
    "git", "libgl1", "libglib2.0-0", "libegl1", "libgles2", "libxrender1", "libxext6", "libsm6", "libgomp1", "libosmesa6")
REV = None
if LOCAL and "--compare-only" not in sys.argv:
    gsw = ROOT.parent

    def git(*a, cwd=ROOT):
        return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, check=True).stdout.strip()

    dirty = [x for x in git("status", "--porcelain", "--", "quad", "khr_common").splitlines() if not x.startswith("??")]
    if dirty:
        sys.exit("[中止] quad/ か khr_common/ にコミットしていない変更があります（コミットしたものだけを送る）:\n" + "\n".join(dirty))
    REV = git("rev-parse", "HEAD")
    store = Path.home() / ".cache" / "khr-seedtest"
    code = store / f"khr_rl_tora-{REV[:12]}"
    if not code.exists():
        store.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(dir=store))
        subprocess.run(f"git -C {ROOT} archive HEAD quad khr_common | tar -x -C {tmp}", shell=True, check=True)
        tmp.rename(code)
    grev = git("rev-parse", "HEAD", cwd=gsw / "Genesis")
    # スケートボードの方が作った同じコミットの複製があれば、読むだけで使う（同じ中身ならイメージの層が使い回される）
    gsnap = Path.home() / ".cache" / "khr-modal" / f"Genesis-{grev[:12]}"
    if not gsnap.exists():
        gsnap = store / f"Genesis-{grev[:12]}"
        if not gsnap.exists():
            tmp = Path(tempfile.mkdtemp(dir=store)) / "Genesis"
            subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{gsw / 'Genesis'}", str(tmp)], check=True)
            subprocess.run(["git", "-C", str(tmp), "remote", "remove", "origin"], check=True)
            subprocess.run(["git", "-C", str(tmp), "checkout", "-q", "-B", "cloud"], check=True)
            tmp.rename(gsnap)
            tmp.parent.rmdir()
    if git("rev-parse", "HEAD", cwd=gsnap) != grev:
        sys.exit(f"[中止] Genesis の複製のコミットが手元と違う: {gsnap}")
    image = (image.pip_install("torch==2.12.0", "torchvision==0.27.0", index_url="https://download.pytorch.org/whl/cu130")
             .add_local_file(HERE / "constraints.txt", "/work/constraints.txt", copy=True)
             .add_local_dir(str(gsnap), GENESIS, copy=True)
             .run_commands(f"pip install -q -c /work/constraints.txt -e {GENESIS}",
                           "pip install -q -c /work/constraints.txt rsl-rl-lib==5.4.0 tensordict tensorboard imageio imageio-ffmpeg")
             # Genesis の床の URDF は先頭が <?xml version="0.0" ?> で、クラウドの Python の新しい expat は読めない（手元の expat 2.6.1 は読める）。
             # クラウドの複製の 2 ファイルだけ宣言を 1.0 にする（中身は同じ。手元の Genesis は変えない）。12/25 に 4 本ともここで止まった
             .run_commands("sed -i '1s/version=\"0.0\"/version=\"1.0\"/' "
                           f"{GENESIS}/genesis/assets/urdf/plane/plane.urdf {GENESIS}/genesis/assets/urdf/plane/plane_light.urdf",
                           f"head -1 {GENESIS}/genesis/assets/urdf/plane/plane_light.urdf")
             .add_local_dir(str(code), REPO, copy=True)           # 学習が logs/ を書くので、イメージに写す（写すものは読むだけのものより前に置く）
             .add_local_dir(gsw / "assets/khr3hv", f"{ASSETS}/khr3hv"))

app = modal.App("khr-rl-tora-seedtest", image=image)


@app.function(gpu=GPU, cpu=(CPU, CPU + 2), memory=(MEM_GIB * 1024, MEM_GIB * 2048), timeout=TIMEOUT_MIN * 60,
              max_containers=2, scaledown_window=2, single_use_containers=True)
def train_runs(container: str, plan: list, iters: int) -> dict:
    """plan の学習を順に動かし、出力のファイルをそのまま返す。"""
    import torch

    # 学習は ../assets/khr3hv を読むので、REPO の隣に assets を置く（/work/assets）
    smi = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout.strip()
    import pyexpat
    out = {"container": container, "gpu": torch.cuda.get_device_name(0), "nvidia_smi": smi, "torch": torch.__version__,
           "cuda": torch.version.cuda, "python": sys.version.split()[0], "expat": pyexpat.EXPAT_VERSION, "runs": {}}
    t_all = time.time()
    for name, seed in plan:
        t = time.time()
        p = subprocess.Popen([sys.executable, "quad/khr_train_quad31.py", "-e", name, "-B", "4096", "-I", str(iters), "--seed", str(seed)],
                             cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                             env={**os.environ, "PYTHONUNBUFFERED": "1", "OMP_NUM_THREADS": "2"})
        tail = []
        for line in p.stdout:                       # 途中の様子が手元のログに流れるように、そのまま出す
            print(f"[{container}] {line}", end="", flush=True)
            tail = [*tail, line.rstrip()][-25:]
        code = p.wait()
        d = Path(REPO) / "logs" / name
        files = {str(f.relative_to(d)): f.read_bytes() for f in d.rglob("*") if f.is_file()} if d.exists() else {}
        out["runs"][name] = {"seed": seed, "exit": code, "sec": round(time.time() - t, 1), "tail": tail, "files": files}
        print(f"[{container}] {name} seed={seed} exit={code} {time.time() - t:.0f}s", flush=True)
    sec = time.time() - t_all
    out["sec"] = round(sec, 1)
    out["usd_max"] = round(sec / 3600 * (USD_H.get(GPU, 2.0) + 2 * CPU * 0.0473 + 2 * MEM_GIB * 0.008), 3)
    return out


# ---- 手元で比べる ---------------------------------------------------------------------------------
def _scalars(run_dir: Path) -> dict:
    from tensorboard.backend.event_processing.event_accumulator import EventAccumulator
    ev = sorted(run_dir.glob("events.*"))
    ea = EventAccumulator(str(ev[0]), size_guidance={"scalars": 0})
    ea.Reload()
    return {tag: {e.step: e.value for e in ea.Scalars(tag)} for tag in ea.Tags()["scalars"] if not tag.startswith("Perf/")}


def _models(run_dir: Path) -> dict:
    import torch
    return {f.name: torch.load(f, map_location="cpu", weights_only=False) for f in sorted(run_dir.glob("model_*.pt"))}


def compare_pair(da: Path, db: Path) -> dict:
    import torch
    sa, sb = _scalars(da), _scalars(db)
    tags = sorted(set(sa) & set(sb))
    first_diff = {}
    for tag in tags:
        steps = sorted(set(sa[tag]) & set(sb[tag]))
        bad = [s for s in steps if sa[tag][s] != sb[tag][s]]
        first_diff[tag] = bad[0] if bad else None
    rew = "Train/mean_reward"
    ma, mb = _models(da), _models(db)
    models = {}
    for name in sorted(set(ma) & set(mb)):
        same, n = True, 0
        for part in ("actor_state_dict", "critic_state_dict"):
            for k, va in ma[name][part].items():
                vb = mb[name][part][k]
                n += 1
                if not torch.equal(va, vb):
                    same = False
        fa = torch.cat([v.flatten() for k, v in ma[name]["actor_state_dict"].items() if k.startswith("mlp")])
        fb = torch.cat([v.flatten() for k, v in mb[name]["actor_state_dict"].items() if k.startswith("mlp")])
        models[name] = {"bitwise_equal": same, "tensors": n, "actor_rel_diff": float((fa - fb).norm() / fa.norm())}
    return {
        "a": da.name, "b": db.name,
        "tags_compared": len(tags),
        "tags_all_equal": sum(1 for v in first_diff.values() if v is None),
        "first_diff_step": {k: v for k, v in first_diff.items() if v is not None},
        "mean_reward": {"a": sa.get(rew, {}), "b": sb.get(rew, {})},
        "models": models,
    }


def compare(meta: dict | None = None) -> dict:
    dirs = {name: OUT_LOGS / c / name for c, plan in PLANS.items() for name, _ in plan}
    pairs = [("seedtest-A1-s1", "seedtest-A2-s1", "同じコンテナ・同じシード"),
             ("seedtest-A1-s1", "seedtest-B1-s1", "別のコンテナ・同じシード"),
             ("seedtest-A1-s1", "seedtest-A3-s2", "同じコンテナ・違うシード（比較）")]
    res = {"meta": meta or json.loads((HERE / "modal_seedtest.json").read_text()).get("meta"), "pairs": {}}
    for a, b, label in pairs:
        if any(dirs[a].glob("events.*")) and any(dirs[b].glob("events.*")):      # 学習が途中で止まった回は比べない
            res["pairs"][label] = compare_pair(dirs[a], dirs[b])
    (HERE / "modal_seedtest.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))

    L = ["# 同じシードの学習の比べ（Modal、modal_seedtest.py の出力）", ""]
    m = res["meta"] or {}
    L += [f"- コード: khr_rl_tora {str(m.get('rev'))[:7]}、v31（quad/khr_train_quad31.py）、4096 体、{m.get('iters')} イテレーション",
          f"- GPU: " + "、".join(f"{c} {v.get('gpu')}（{v.get('nvidia_smi')}）" for c, v in (m.get("containers") or {}).items()),
          f"- かかった時間と額（多めの見積もり）: " + "、".join(f"{c} {v.get('sec')} 秒 ${v.get('usd_max')}" for c, v in (m.get("containers") or {}).items()),
          ""]
    L += ["| 比べた組 | TensorBoard の値がすべて同じ | 最初に違ったイテレーション（平均の報酬） | 重みがビット単位で同じ | 最後の重みの差（差 ÷ 大きさ） |",
          "|---|---|---|---|---|"]
    for label, r in res["pairs"].items():
        last = sorted(r["models"], key=lambda s: int(s.split("_")[1].split(".")[0]))[-1] if r["models"] else None
        eq = "、".join(f"{k.split('.')[0]} {'同じ' if v['bitwise_equal'] else '違う'}" for k, v in r["models"].items())
        fd = r["first_diff_step"].get("Train/mean_reward")
        L.append(f"| {label} | {r['tags_all_equal']} / {r['tags_compared']} 項目 | {'なし' if fd is None else fd} | {eq} | "
                 f"{r['models'][last]['actor_rel_diff']:.3g} |" if last else f"| {label} | — | — | — | — |")
    L += ["", "平均の報酬（Train/mean_reward）:", ""]
    names = [n for _, plan in PLANS.items() for n, _ in plan]
    rews = {}
    for n in names:
        d = dirs[n]
        if any(d.glob("events.*")):
            rews[n] = _scalars(d).get("Train/mean_reward", {})
    steps = sorted({s for v in rews.values() for s in v})
    L += ["| イテレーション | " + " | ".join(rews) + " |", "|---" * (1 + len(rews)) + "|"]
    for s in steps:
        L.append(f"| {s} | " + " | ".join(repr(v[s]) if s in v else "" for v in rews.values()) + " |")
    (HERE / "modal_seedtest.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return res


@app.local_entrypoint()
def main():
    calls = [(c, plan, ITERS) for c, plan in PLANS.items()]
    t = time.time()
    outs = list(train_runs.starmap(calls))
    meta = {"rev": REV, "iters": ITERS, "gpu_requested": GPU, "wall_sec": round(time.time() - t, 1), "containers": {}}
    for o in outs:
        meta["containers"][o["container"]] = {k: o[k] for k in ("gpu", "nvidia_smi", "torch", "cuda", "python", "expat", "sec", "usd_max")}
        for name, r in o["runs"].items():
            d = OUT_LOGS / o["container"] / name
            d.mkdir(parents=True, exist_ok=True)
            for rel, data in r["files"].items():
                (d / rel).parent.mkdir(parents=True, exist_ok=True)
                (d / rel).write_bytes(data)
            meta["containers"][o["container"]].setdefault("runs", {})[name] = {k: r[k] for k in ("seed", "exit", "sec", "tail")}
            if r["exit"]:
                print(f"[失敗] {name}:\n" + "\n".join(r["tail"]))
    (HERE / "modal_seedtest.json").write_text(json.dumps({"meta": meta}, ensure_ascii=False, indent=1))   # 比べで止まっても残す
    compare(meta)


if __name__ == "__main__" and "--compare-only" in sys.argv:
    compare()
