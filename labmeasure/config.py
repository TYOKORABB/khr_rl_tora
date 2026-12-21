"""設定（プロファイル）: マーカーの ID・大きさ・高さ、歩く範囲、止まりの区切り、転倒、足跡。機体と歩き方ごとに 1 つの YAML。"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

PROFILE_DIR = Path(__file__).resolve().parent / "profiles"

DEFAULTS = {
    "name": "default",
    "kind": "quadruped",
    "robot_marker": {"id": 0, "size_m": 0.057, "height_m": None, "yaw_offset_deg": 0.0},
    "floor_markers": {"ids": [10, 11, 12, 13, 14, 15], "size_m": 0.143},
    "area": {"margin_m": 0.15},
    "segment": {"still_speed_mps": 0.01, "still_yaw_dps": 2.0, "still_s": 0.8, "max_gap_s": 0.5, "jump_m": 0.05, "gait_period_s": 0.5},
    "fall": {"tilt_deg": 45.0, "height_drop_m": 0.10, "hold_s": 0.3, "lost_s": 1.5},
    "footprint": None,
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def list_profiles() -> list[str]:
    return sorted(p.stem for p in PROFILE_DIR.glob("*.yaml"))


def load_profile(name_or_path: str, overrides: dict | None = None) -> dict:
    """名前（profiles/<名前>.yaml）かファイルの道。足りない項目は既定値で埋め、要る値が無ければ止める。"""
    p = Path(name_or_path)
    if not p.exists():
        p = PROFILE_DIR / f"{name_or_path}.yaml"
    if not p.exists():
        raise FileNotFoundError(f"プロファイル {name_or_path} が無い（{', '.join(list_profiles())}、またはファイルの道）")
    cfg = _merge(DEFAULTS, yaml.safe_load(p.read_text()) or {})
    cfg = _merge(cfg, overrides or {})
    cfg["_path"] = str(p)
    check(cfg)
    return cfg


def check(cfg: dict) -> None:
    rm = cfg["robot_marker"]
    if rm["height_m"] is None or not 0.0 <= float(rm["height_m"]) < 2.0:
        raise ValueError("robot_marker.height_m（床からマーカーの面までの高さ、定規の値）を書く")
    if not 0.01 < float(rm["size_m"]) < 0.5:
        raise ValueError(f"robot_marker.size_m がおかしい: {rm['size_m']}")
    if rm["id"] in cfg["floor_markers"]["ids"]:
        raise ValueError("機体のマーカーと床のマーカーの ID が重なっている")
    if cfg["kind"] not in ("quadruped", "biped", "other"):
        raise ValueError(f"kind は quadruped / biped / other: {cfg['kind']}")


def dump(cfg: dict) -> str:
    return yaml.safe_dump({k: v for k, v in cfg.items() if not k.startswith("_")}, allow_unicode=True, sort_keys=False)
