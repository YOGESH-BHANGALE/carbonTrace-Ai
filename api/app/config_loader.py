"""Configuration loader for equipment signatures and versioned illustrative factors."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

API_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = API_ROOT / "config"
DATA_DIR = API_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def load_equipment_config() -> Dict[str, Any]:
    path = CONFIG_DIR / "equipment.json"
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_default_factors() -> Dict[str, Any]:
    path = CONFIG_DIR / "factors.json"
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def flatten_factors(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Return numeric accounting parameters alongside provenance metadata."""
    return {
        "version_id": cfg["version_id"],
        "status": cfg.get("status", "ILLUSTRATIVE_TEST_ASSUMPTION"),
        "applicable_date": cfg.get("applicable_date", "2026-12-19"),
        "source": cfg.get("source", "CarbonTrace AI Prototype Config"),
        "grid_ef": float(cfg["grid_emission_factor"]["value"]),
        "grid_ef_id": cfg["grid_emission_factor"]["factor_id"],
        "grid_ef_source": cfg["grid_emission_factor"]["source"],
        "gas_ef": float(cfg["gas_emission_factor"]["value"]),
        "gas_ef_id": cfg["gas_emission_factor"]["factor_id"],
        "gas_ef_source": cfg["gas_emission_factor"]["source"],
        "grid_tariff": float(cfg["grid_tariff"]["value"]),
        "grid_tariff_id": cfg["grid_tariff"]["factor_id"],
        "grid_tariff_source": cfg["grid_tariff"]["source"],
        "gas_tariff": float(cfg["gas_tariff"]["value"]),
        "gas_tariff_id": cfg["gas_tariff"]["factor_id"],
        "gas_tariff_source": cfg["gas_tariff"]["source"],
        "steam_delta_h": float(cfg["steam_delta_h_kj_per_kg"]["value"]),
        "steam_delta_h_id": cfg["steam_delta_h_kj_per_kg"]["factor_id"],
        "steam_delta_h_source": cfg["steam_delta_h_kj_per_kg"]["source"],
        "boiler_efficiency": float(cfg["boiler_efficiency"]["value"]),
        "boiler_efficiency_id": cfg["boiler_efficiency"]["factor_id"],
        "boiler_efficiency_source": cfg["boiler_efficiency"]["source"],
    }
