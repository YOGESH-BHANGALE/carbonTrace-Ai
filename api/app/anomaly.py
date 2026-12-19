"""Golden Batch baseline, Isolation Forest batch anomaly detection, and deterministic timed idle RULE."""
from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from sklearn.ensemble import IsolationForest

from .accounting import compute_thermal_interval, summarize_batch
from .config_loader import DATA_DIR, flatten_factors, load_default_factors, load_equipment_config
from .nilm import infer_batch_nilm, load_nilm_bundle
from .simulator import generate_batch

ISO_MODEL_PATH = DATA_DIR / "isolation_forest.pkl"

ANOMALY_FEATURES = [
    "grid_kwh_per_pack",
    "mixer_kwh_per_pack",
    "pump_kwh_per_pack",
    "filler_kwh_per_pack",
    "mixer_heat_per_pack",
    "pasteurizer_heat_per_pack",
    "gas_kwh_per_pack",
    "sec_kwh_per_pack",
    "co2e_g_per_pack",
]


def extract_batch_intensity_vector(summary: Dict[str, Any]) -> Optional[List[float]]:
    packs = int(summary.get("accepted_packs") or 0)
    if packs <= 0 or summary.get("coverage_status") != "full":
        return None
    if summary.get("mixer_heat_kwh") is None or summary.get("pasteurizer_heat_kwh") is None or summary.get("gas_kwh_lhv") is None:
        return None
    return [
        float(summary["grid_kwh"]) / packs,
        float(summary["mixer_kwh"]) / packs,
        float(summary["pump_kwh"]) / packs,
        float(summary["filler_kwh"]) / packs,
        float(summary["mixer_heat_kwh"]) / packs,
        float(summary["pasteurizer_heat_kwh"]) / packs,
        float(summary["gas_kwh_lhv"]) / packs,
        float(summary["sec_kwh_per_pack"]),
        float(summary["co2e_g_per_pack"]),
    ]


def build_golden_pool_and_train_iforest(
    n_train_healthy: int = 48,
    n_calib_healthy: int = 16,
    base_seed: int = 2000,
    save_path: Path = ISO_MODEL_PATH,
) -> Dict[str, Any]:
    """Generate healthy completed batches, compute summaries, and train Isolation Forest."""
    equip = load_equipment_config()
    factors = flatten_factors(load_default_factors())
    nilm_bundle = load_nilm_bundle()
    delta_h = factors["steam_delta_h"]

    healthy_records: List[Dict[str, Any]] = []
    vectors_train: List[List[float]] = []
    vectors_calib: List[List[float]] = []

    total = n_train_healthy + n_calib_healthy
    for i in range(total):
        b = generate_batch(
            scenario="normal",
            seed=base_seed + i,
            batch_id=f"GB-{i + 1:03d}",
            include_ambiguous=False,
            target_packs=100,
        )
        ests = infer_batch_nilm(b.readings, bundle=nilm_bundle, equip_cfg=equip)
        # Attach thermal interval values
        for e, r in zip(ests, b.readings):
            th = compute_thermal_interval(
                r["gas_kwh_lhv"], r["mixer_steam_kg"], r["pasteurizer_steam_kg"], delta_h
            )
            e.update(th)
        summ = summarize_batch(b.readings, ests, factors, batch_id=b.batch_id)
        vec = extract_batch_intensity_vector(summ)
        if vec is None:
            continue

        if i < n_train_healthy:
            vectors_train.append(vec)
        else:
            vectors_calib.append(vec)

        healthy_records.append(
            {
                "batch_id": b.batch_id,
                "line_id": b.line_id,
                "recipe": b.recipe,
                "is_healthy": 1,
                "accepted_packs": summ["accepted_packs"],
                "grid_kwh": summ["grid_kwh"],
                "mixer_kwh": summ["mixer_kwh"],
                "pump_kwh": summ["pump_kwh"],
                "filler_kwh": summ["filler_kwh"],
                "background_kwh": summ["background_kwh"],
                "residual_kwh": summ["residual_kwh"],
                "mixer_heat_kwh": summ["mixer_heat_kwh"],
                "pasteurizer_heat_kwh": summ["pasteurizer_heat_kwh"],
                "gas_kwh_lhv": summ["gas_kwh_lhv"],
                "gas_mixer_kwh": summ["gas_mixer_kwh"],
                "gas_pasteurizer_kwh": summ["gas_pasteurizer_kwh"],
                "sec_kwh_per_pack": summ["sec_kwh_per_pack"],
                "co2e_kg": summ["total_kg_co2e"],
                "co2e_g_per_pack": summ["co2e_g_per_pack"],
                "cost_inr": summ["total_cost_inr"],
                "source": "SIMULATED_HEALTHY_POOL",
            }
        )

    X_train = np.array(vectors_train, dtype=float)
    X_calib = np.array(vectors_calib, dtype=float)

    clf = IsolationForest(
        n_estimators=150,
        contamination=0.05,
        random_state=42,
    )
    clf.fit(X_train)

    # Calibrate threshold on held-out healthy batches (5th percentile minus small margin)
    calib_scores = clf.decision_function(X_calib)
    threshold = float(np.percentile(calib_scores, 5) - 0.01)

    metrics = {
        "model_family": "IsolationForest on batch-level intensity features",
        "features_used": ANOMALY_FEATURES,
        "n_train_healthy_batches": len(vectors_train),
        "n_calib_healthy_batches": len(vectors_calib),
        "calibrated_threshold": round(threshold, 5),
        "calib_score_min": round(float(np.min(calib_scores)), 5),
        "calib_score_median": round(float(np.median(calib_scores)), 5),
        "calib_score_max": round(float(np.max(calib_scores)), 5),
        "false_positive_rate_on_held_out": round(float(np.mean(calib_scores < threshold)), 4),
    }

    bundle = {
        "model": clf,
        "feature_names": ANOMALY_FEATURES,
        "threshold": threshold,
        "metrics": metrics,
    }
    save_path.parent.mkdir(parents=True, exist_ok=True)
    with save_path.open("wb") as f:
        pickle.dump(bundle, f)

    return {"bundle": bundle, "metrics": metrics, "healthy_records": healthy_records}


def load_iforest_bundle(path: Path = ISO_MODEL_PATH) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    with path.open("rb") as f:
        return pickle.load(f)


def compute_golden_baseline(
    history_rows: List[Dict[str, Any]],
    line_id: str,
    recipe: str,
    target_packs: int,
    min_batches: int = 10,
    pack_tolerance: float = 0.15,
) -> Dict[str, Any]:
    """Compute Golden Batch median baseline from >= 10 healthy matched batches."""
    if target_packs <= 0:
        return {
            "status": "baseline_unavailable",
            "reason": "Zero accepted packs — cannot match comparable batch output.",
            "matched_count": 0,
            "required_min": min_batches,
        }

    lo = target_packs * (1.0 - pack_tolerance)
    hi = target_packs * (1.0 + pack_tolerance)
    matched = [
        h
        for h in history_rows
        if h["is_healthy"]
        and h["line_id"] == line_id
        and h["recipe"] == recipe
        and lo <= h["accepted_packs"] <= hi
    ]

    if len(matched) < min_batches:
        return {
            "status": "baseline_unavailable",
            "reason": f"Need at least {min_batches} matched healthy completed batches (found {len(matched)}).",
            "matched_count": len(matched),
            "required_min": min_batches,
        }

    def med(key: str) -> float:
        return float(np.median([float(m[key]) for m in matched]))

    def med_per_pack(key: str) -> float:
        return float(np.median([float(m[key]) / float(m["accepted_packs"]) for m in matched]))

    # Also compute median per-stage CO2e & steam for fair loss ranking
    med_packs = med("accepted_packs")
    med_mix_kwh = med("mixer_kwh")
    med_pump_kwh = med("pump_kwh")
    med_fill_kwh = med("filler_kwh")
    med_mix_heat = med("mixer_heat_kwh")
    med_past_heat = med("pasteurizer_heat_kwh")
    med_gas_mix = med("gas_mixer_kwh")
    med_gas_past = med("gas_pasteurizer_kwh")
    med_gas = med("gas_kwh_lhv")
    med_grid = med("grid_kwh")

    # Reference pasteurizer steam kg (using 2160 kJ/kg illustrative -> 0.6 kWh_th/kg)
    ref_past_steam_kg = med_past_heat / (2160.0 / 3600.0)
    ref_mix_steam_kg = med_mix_heat / (2160.0 / 3600.0)

    return {
        "status": "available",
        "matched_count": len(matched),
        "required_min": min_batches,
        "line_id": line_id,
        "recipe": recipe,
        "accepted_packs": round(med_packs, 1),
        "grid_kwh": round(med_grid, 4),
        "mixer_kwh": round(med_mix_kwh, 4),
        "pump_kwh": round(med_pump_kwh, 4),
        "filler_kwh": round(med_fill_kwh, 4),
        "background_kwh": round(med("background_kwh"), 4),
        "residual_kwh": round(med("residual_kwh"), 4),
        "mixer_heat_kwh": round(med_mix_heat, 4),
        "pasteurizer_heat_kwh": round(med_past_heat, 4),
        "total_heat_kwh": round(med_mix_heat + med_past_heat, 4),
        "mixer_steam_kg": round(ref_mix_steam_kg, 4),
        "pasteurizer_steam_kg": round(ref_past_steam_kg, 4),
        "gas_kwh_lhv": round(med_gas, 4),
        "gas_mixer_kwh": round(med_gas_mix, 4),
        "gas_pasteurizer_kwh": round(med_gas_past, 4),
        "sec_kwh_per_pack": round(med("sec_kwh_per_pack"), 4),
        "co2e_kg": round(med("co2e_kg"), 4),
        "co2e_g_per_pack": round(med("co2e_g_per_pack"), 2),
        "cost_inr": round(med("cost_inr"), 2),
        "grid_kwh_per_pack": round(med_per_pack("grid_kwh"), 5),
        "mixer_heat_per_pack": round(med_per_pack("mixer_heat_kwh"), 5),
        "pasteurizer_heat_per_pack": round(med_per_pack("pasteurizer_heat_kwh"), 5),
    }


def score_batch_anomaly(
    summary: Dict[str, Any],
    baseline: Dict[str, Any],
    iforest_bundle: Optional[Dict[str, Any]],
    factors: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Score a completed comparable batch with Isolation Forest and return largest measured deltas."""
    if baseline.get("status") != "available" or iforest_bundle is None:
        return None
    vec = extract_batch_intensity_vector(summary)
    if vec is None:
        return None

    clf: IsolationForest = iforest_bundle["model"]
    threshold = float(iforest_bundle["threshold"])
    score = float(clf.decision_function([vec])[0])
    is_anomaly = score < threshold

    grid_ef = factors["grid_ef"]
    gas_ef = factors["gas_ef"]

    # Compute largest measured stage deltas vs golden median
    mix_delta_co2e = (
        (summary["mixer_kwh"] - baseline["mixer_kwh"]) * grid_ef
        + (summary["gas_mixer_kwh"] - baseline["gas_mixer_kwh"]) * gas_ef
    )
    past_delta_co2e = (
        (summary["pump_kwh"] - baseline["pump_kwh"]) * grid_ef
        + (summary["gas_pasteurizer_kwh"] - baseline["gas_pasteurizer_kwh"]) * gas_ef
    )
    fill_delta_co2e = (summary["filler_kwh"] - baseline["filler_kwh"]) * grid_ef

    deltas = [
        {
            "stage": "pasteurization",
            "label": "Pasteurization",
            "delta_co2e_kg": round(past_delta_co2e, 4),
            "delta_heat_kwh": round((summary.get("pasteurizer_heat_kwh") or 0.0) - baseline["pasteurizer_heat_kwh"], 4),
            "delta_grid_kwh": round(summary["pump_kwh"] - baseline["pump_kwh"], 4),
        },
        {
            "stage": "mixing",
            "label": "Mixing",
            "delta_co2e_kg": round(mix_delta_co2e, 4),
            "delta_heat_kwh": round((summary.get("mixer_heat_kwh") or 0.0) - baseline["mixer_heat_kwh"], 4),
            "delta_grid_kwh": round(summary["mixer_kwh"] - baseline["mixer_kwh"], 4),
        },
        {
            "stage": "packaging",
            "label": "Packaging (Filler)",
            "delta_co2e_kg": round(fill_delta_co2e, 4),
            "delta_heat_kwh": 0.0,
            "delta_grid_kwh": round(summary["filler_kwh"] - baseline["filler_kwh"], 4),
        },
    ]
    deltas.sort(key=lambda d: d["delta_co2e_kg"], reverse=True)

    return {
        "alert_type": "ML",
        "is_anomaly": is_anomaly,
        "anomaly_score": round(score, 5),
        "threshold": round(threshold, 5),
        "largest_deltas": deltas,
    }


def detect_idle_rule_alerts(
    estimates: List[Dict[str, Any]],
    factors: Dict[str, Any],
    equip_cfg: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], float]:
    """Deterministic timed rule alerts (explicitly NOT ML!).

    Triggers when a machine stays `idle` >= threshold seconds after having been `productive`.
    Also computes total excess filler idle kWh for optional sandbox reduction.
    """
    equip = equip_cfg or load_equipment_config()
    grid_tariff = factors["grid_tariff"]
    alerts: List[Dict[str, Any]] = []
    excess_filler_idle_kwh = 0.0

    machine_specs = [
        ("filler", "filler_state", "filler_kw", "packaging", "Rotary Carton Filler", 30, "Review staging/waiting time between filler cycles and carton feed readiness."),
        ("mixer", "mixer_state", "mixer_kw", "mixing", "High-Shear Mixer", 45, "Check operator handover timing after blending cycle completion."),
        ("pasteurizer_pump", "pump_state", "pump_kw", "pasteurization", "Pasteurizer Feed Pump", 45, "Review line hold timing before/after pasteurization (do not modify food-safety temperatures)."),
    ]

    for m_key, st_col, kw_col, stage, label, default_thr, rec in machine_specs:
        thr = int(equip["machines"][m_key].get("idle_alert_threshold_s", default_thr))
        seen_prod = False
        idle_s = 0.0
        idle_kw_samples: List[float] = []
        active_alert_emitted = False
        start_seq = 0
        start_ts = ""

        for e in estimates:
            st = e[st_col]
            dt = float(e.get("dt_s", 1.0))
            if st in ("productive", "suspected_degraded"):
                if active_alert_emitted and m_key == "filler":
                    excess_filler_idle_kwh += sum(idle_kw_samples) * (1.0 / 3600.0)
                seen_prod = True
                idle_s = 0.0
                idle_kw_samples = []
                active_alert_emitted = False
            elif st == "idle" and seen_prod:
                if idle_s == 0.0:
                    start_seq = int(e["seq_idx"])
                    start_ts = e["timestamp_utc"]
                idle_s += dt
                idle_kw_samples.append(float(e[kw_col]))
                if idle_s >= thr and not active_alert_emitted:
                    avg_idle_kw = float(np.mean(idle_kw_samples)) if idle_kw_samples else float(
                        equip["machines"][m_key]["states_kw"]["idle"]["mean"]
                    )
                    avoidable_inr_per_hr = avg_idle_kw * grid_tariff
                    alerts.append(
                        {
                            "alert_type": "RULE",
                            "code": f"RULE_IDLE_{m_key.upper()}",
                            "severity": "warning",
                            "stage": stage,
                            "title": f"{label} idle >= {thr}s after production",
                            "message": (
                                f"Deterministic timed rule (NOT ML): {label} remained in estimated IDLE state "
                                f"for >= {thr}s after a productive run ({avg_idle_kw:.2f} kW avg idle draw)."
                            ),
                            "recommendation": rec,
                            "triggered_at_seq": int(e["seq_idx"]),
                            "triggered_at_ts": e["timestamp_utc"],
                            "metrics": {
                                "rule_threshold_s": thr,
                                "idle_started_seq": start_seq,
                                "idle_started_ts": start_ts,
                                "avg_idle_kw": round(avg_idle_kw, 3),
                                "avoidable_inr_per_hr": round(avoidable_inr_per_hr, 2),
                                "grid_tariff_inr_per_kwh": grid_tariff,
                            },
                        }
                    )
                    active_alert_emitted = True
            else:
                if active_alert_emitted and m_key == "filler":
                    excess_filler_idle_kwh += sum(idle_kw_samples) * (1.0 / 3600.0)
                idle_s = 0.0
                idle_kw_samples = []
                active_alert_emitted = False

        if active_alert_emitted and m_key == "filler":
            excess_filler_idle_kwh += sum(idle_kw_samples) * (1.0 / 3600.0)

    return alerts, round(excess_filler_idle_kwh, 6)
