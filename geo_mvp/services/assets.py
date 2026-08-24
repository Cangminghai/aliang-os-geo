from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
OPS_DIR = WORKSPACE_ROOT / "ops"


def _read_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_editorial_rules() -> Dict[str, Any]:
    return _read_json(OPS_DIR / "editorial_rules.json")


def load_channel_catalog() -> Dict[str, Any]:
    return _read_json(OPS_DIR / "channel_catalog.json")


def load_template_catalog() -> Dict[str, Any]:
    return _read_json(OPS_DIR / "template_catalog.json")


def load_action_shapes() -> Dict[str, Any]:
    return _read_json(OPS_DIR / "action_shapes.json")


def load_aigeo_reference_assets() -> Dict[str, Any]:
    return _read_json(OPS_DIR / "aigeo_reference_assets.json")


def load_runtime_assets() -> Dict[str, Any]:
    editorial_rules = load_editorial_rules()
    channel_catalog = load_channel_catalog()
    template_catalog = load_template_catalog()
    action_shapes = load_action_shapes()
    aigeo_reference_assets = load_aigeo_reference_assets()
    return {
        "editorial_rules": editorial_rules,
        "channel_catalog": channel_catalog,
        "template_catalog": template_catalog,
        "action_shapes": action_shapes,
        "aigeo_reference_assets": aigeo_reference_assets,
        "workspace_root": str(WORKSPACE_ROOT),
        "ops_dir": str(OPS_DIR),
    }
