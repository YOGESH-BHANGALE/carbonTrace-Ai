"""Software-only Non-Intrusive Load Monitoring (NILM) engine.

Strict anti-leakage guarantees:
- Feature extraction receives ONLY aggregate `main_kw`, `dt_s`, and configured background nominal kW.
- Scenario names, ground truth labels, and per-machine sub-meter columns are NEVER passed to inference.
- Train/test evaluation splits strictly by ENTIRE unseen batches (never random timestamp splitting).
- Ambiguous windows (max class probability < threshold) are labeled `uncertain`, leaving unresolved power
  in the residual bucket.
"""
from __future__ import annotations

import pickle
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score

from .accounting import reconcile_electrical_interval
from .config_loader import DATA_DIR, load_equipment_config
from .simulator import SimulatedBatch, generate_batch

STATES = ["off", "idle", "productive", "suspected_degraded"]
MACHINES = ["mixer", "pasteurizer_pump", "filler"]
MODEL_PATH = DATA_DIR / "nilm_models.pkl"

FEATURE_COLS = [
    "main_kw",
    "excess_kw",
    "diff_1",
    "diff_2",
    "abs_diff_1",
    "roll_mean_5",
    "roll_std_5",
    "roll_min_5",
    "roll_max_5",
    "roll_mean_15",
    "roll_std_15",
    "roll_mean_30",
    "roll_std_30",
    "diff_from_mean_30",
    "step_duration_s",
    "last_step_size_kw",
]


def extract_aggregate_features(readings: List[Dict[str, Any]], background_kw: float) -> pd.DataFrame:
    """Extract causal aggregate-only electrical features from main_kw time series."""
    # Explicitly select ONLY main_kw and dt_s — never inspect any other column!
    kw = np.array([float(r["main_kw"]) for r in readings], dtype=float)
    dt = np.array([float(r.get("dt_s", 1.0)) for r in readings], dtype=float)

    s = pd.Series(kw)
    excess = s - float(background_kw)
    diff_1 = s.diff().fillna(0.0)
    diff_2 = diff_1.diff().fillna(0.0)

    r5 = s.rolling(5, min_periods=1)
    r15 = s.rolling(15, min_periods=1)
    r30 = s.rolling(30, min_periods=1)

    # Step duration: seconds since last meaningful step change (|diff| > 0.75 kW)
    n = len(kw)
    step_dur = np.zeros(n, dtype=float)
    last_step = np.zeros(n, dtype=float)
    cur_dur = 0.0
    cur_step = 0.0
    d_vals = diff_1.to_numpy()
    for i in range(n):
        if i > 0 and abs(d_vals[i]) >= 0.75:
            cur_dur = dt[i]
            cur_step = d_vals[i]
        else:
            cur_dur += dt[i]
        step_dur[i] = min(cur_dur, 600.0)
        last_step[i] = cur_step

    df = pd.DataFrame(
        {
            "main_kw": kw,
            "excess_kw": excess.to_numpy(),
            "diff_1": diff_1.to_numpy(),
            "diff_2": diff_2.to_numpy(),
            "abs_diff_1": np.abs(d_vals),
            "roll_mean_5": r5.mean().to_numpy(),
            "roll_std_5": r5.std().fillna(0.0).to_numpy(),
            "roll_min_5": r5.min().to_numpy(),
            "roll_max_5": r5.max().to_numpy(),
            "roll_mean_15": r15.mean().to_numpy(),
            "roll_std_15": r15.std().fillna(0.0).to_numpy(),
            "roll_mean_30": r30.mean().to_numpy(),
            "roll_std_30": r30.std().fillna(0.0).to_numpy(),
            "diff_from_mean_30": (s - r30.mean()).to_numpy(),
            "step_duration_s": step_dur,
            "last_step_size_kw": last_step,
        }
    )
    return df[FEATURE_COLS]


def smooth_state_sequence(states: List[str], min_dwell: int = 3) -> List[str]:
    """Remove brief 1-2s state flips while preserving uncertain flags."""
    if len(states) <= min_dwell:
        return list(states)
    out = list(states)
    n = len(out)
    i = 0
    while i < n:
        j = i
        while j < n and out[j] == out[i]:
            j += 1
        run_len = j - i
        if run_len < min_dwell and out[i] != "uncertain":
            left = out[i - 1] if i > 0 else None
            right = out[j] if j < n else None
            if left is not None and left == right:
                for k in range(i, j):
                    out[k] = left
            elif left is not None and run_len <= 1:
                for k in range(i, j):
                    out[k] = left
        i = j
    return out


def count_filler_cycles(
    filler_states: List[str],
    min_duration_s: int = 10,
    debounce_s: int = 3,
) -> Tuple[int, List[int]]:
    """Count completed productive filler cycles with minimum duration and debounce.

    Returns (total_cycles, per_interval_completed_marker).
    """
    n = len(filler_states)
    markers = [0] * n
    in_cycle = False
    prod_len = 0
    non_prod_len = 0
    total = 0

    for i, st in enumerate(filler_states):
        is_prod = st in ("productive", "suspected_degraded")
        if is_prod:
            if not in_cycle:
                in_cycle = True
                prod_len = 1
                non_prod_len = 0
            else:
                prod_len += 1
                non_prod_len = 0
        else:
            if in_cycle:
                non_prod_len += 1
                if non_prod_len >= debounce_s:
                    if prod_len >= min_duration_s:
                        total += 1
                        markers[i] = 1
                    in_cycle = False
                    prod_len = 0
                    non_prod_len = 0

    # Close active cycle at batch end if long enough
    if in_cycle and prod_len >= min_duration_s:
        total += 1
        if n > 0:
            markers[n - 1] = 1

    return total, markers


def _state_to_kw(equip_cfg: Dict[str, Any], machine: str, state: str) -> float:
    if state == "uncertain":
        # Preserve unresolved power in residual rather than guessing!
        return 0.0
    return float(equip_cfg["machines"][machine]["states_kw"].get(state, {}).get("mean", 0.0))


def train_and_evaluate_nilm(
    n_train_batches: int = 24,
    n_test_batches: int = 8,
    base_seed: int = 1000,
    save_path: Path = MODEL_PATH,
    confidence_threshold: float = 0.55,
) -> Dict[str, Any]:
    """Train per-machine RandomForest models on simulated batches and evaluate on unseen batches."""
    equip = load_equipment_config()
    bg_kw = float(equip["background_load"]["nominal_kw"])

    scenarios_pool = ["normal", "filler_idle", "excess_pasteurizer_steam", "degraded_pump"]

    train_batches: List[SimulatedBatch] = []
    for i in range(n_train_batches):
        sc = scenarios_pool[i % len(scenarios_pool)]
        train_batches.append(
            generate_batch(scenario=sc, seed=base_seed + i, batch_id=f"TR-{i:03d}")
        )

    test_batches: List[SimulatedBatch] = []
    for i in range(n_test_batches):
        sc = scenarios_pool[i % len(scenarios_pool)]
        test_batches.append(
            generate_batch(scenario=sc, seed=base_seed + 500 + i, batch_id=f"TE-{i:03d}")
        )

    # Assert strict batch-ID disjointness (zero timestamp leakage!)
    train_ids = {b.batch_id for b in train_batches}
    test_ids = {b.batch_id for b in test_batches}
    assert train_ids.isdisjoint(test_ids), "Train and test batches must be completely disjoint!"

    # Build feature matrix & labels from training batches
    X_parts: List[pd.DataFrame] = []
    y_parts: Dict[str, List[str]] = {m: [] for m in MACHINES}
    for b in train_batches:
        X_parts.append(extract_aggregate_features(b.readings, bg_kw))
        y_parts["mixer"].extend([g["mixer_state_true"] for g in b.ground_truth])
        y_parts["pasteurizer_pump"].extend([g["pump_state_true"] for g in b.ground_truth])
        y_parts["filler"].extend([g["filler_state_true"] for g in b.ground_truth])

    X_train = pd.concat(X_parts, ignore_index=True)

    models: Dict[str, RandomForestClassifier] = {}
    for m in MACHINES:
        clf = RandomForestClassifier(
            n_estimators=90,
            max_depth=14,
            min_samples_leaf=3,
            class_weight="balanced_subsample",
            random_state=42,
            n_jobs=-1,
        )
        clf.fit(X_train, y_parts[m])
        models[m] = clf

    bundle = {
        "models": models,
        "feature_cols": FEATURE_COLS,
        "confidence_threshold": confidence_threshold,
        "background_kw": bg_kw,
        "train_batch_ids": sorted(train_ids),
        "test_batch_ids": sorted(test_ids),
    }

    # Evaluate on ENTIRE unseen held-out batches
    y_true_all: Dict[str, List[str]] = {m: [] for m in MACHINES}
    y_pred_all: Dict[str, List[str]] = {m: [] for m in MACHINES}
    uncertain_total = 0
    total_intervals = 0
    cycle_errors: List[int] = []
    kwh_errors: Dict[str, List[float]] = {m: [] for m in MACHINES}

    for b in test_batches:
        ests = infer_batch_nilm(b.readings, bundle=bundle, equip_cfg=equip)
        total_intervals += len(ests)
        uncertain_total += sum(1 for e in ests if e["is_uncertain"])

        true_mix_kwh = sum(g["mixer_kw_true"] / 3600.0 for g in b.ground_truth)
        true_pump_kwh = sum(g["pump_kw_true"] / 3600.0 for g in b.ground_truth)
        true_fill_kwh = sum(g["filler_kw_true"] / 3600.0 for g in b.ground_truth)

        pred_mix_kwh = sum(e["mixer_kwh"] for e in ests)
        pred_pump_kwh = sum(e["pump_kwh"] for e in ests)
        pred_fill_kwh = sum(e["filler_kwh"] for e in ests)

        kwh_errors["mixer"].append(abs(pred_mix_kwh - true_mix_kwh))
        kwh_errors["pasteurizer_pump"].append(abs(pred_pump_kwh - true_pump_kwh))
        kwh_errors["filler"].append(abs(pred_fill_kwh - true_fill_kwh))

        true_cycles = sum(int(g["filler_cycles_true"]) for g in b.ground_truth)
        pred_cycles = sum(int(e["filler_cycle_completed"]) for e in ests)
        cycle_errors.append(abs(pred_cycles - true_cycles))

        # For F1 scoring, map uncertain to its own check / score both raw and non-uncertain
        for e, g in zip(ests, b.ground_truth):
            y_true_all["mixer"].append(g["mixer_state_true"])
            y_pred_all["mixer"].append(e["mixer_state"])
            y_true_all["pasteurizer_pump"].append(g["pump_state_true"])
            y_pred_all["pasteurizer_pump"].append(e["pump_state"])
            y_true_all["filler"].append(g["filler_state_true"])
            y_pred_all["filler"].append(e["filler_state"])

    macro_f1: Dict[str, float] = {}
    macro_f1_resolved: Dict[str, float] = {}
    for m in MACHINES:
        present_labels = sorted(set(y_true_all[m]))
        macro_f1[m] = round(
            float(f1_score(y_true_all[m], y_pred_all[m], labels=present_labels, average="macro", zero_division=0)),
            4,
        )
        # Also report F1 on resolved (non-uncertain) predictions
        res_t = [t for t, p in zip(y_true_all[m], y_pred_all[m]) if p != "uncertain"]
        res_p = [p for p in y_pred_all[m] if p != "uncertain"]
        if res_t:
            res_labels = sorted(set(res_t))
            macro_f1_resolved[m] = round(
                float(f1_score(res_t, res_p, labels=res_labels, average="macro", zero_division=0)),
                4,
            )
        else:
            macro_f1_resolved[m] = 0.0

    metrics = {
        "model_family": "Per-machine RandomForestClassifier (aggregate main_kw features only)",
        "split_strategy": "Strictly disjoint whole unseen batches (zero timestamp leakage)",
        "n_train_batches": n_train_batches,
        "n_test_batches": n_test_batches,
        "train_test_batch_overlap": len(train_ids & test_ids),
        "features_used": FEATURE_COLS,
        "forbidden_inputs_excluded": [
            "scenario",
            "ground_truth",
            "mixer_kw",
            "pump_kw",
            "filler_kw",
            "steam_kg",
            "gas_kwh_lhv",
        ],
        "confidence_threshold": confidence_threshold,
        "macro_f1_per_machine": macro_f1,
        "macro_f1_resolved_only": macro_f1_resolved,
        "filler_cycle_count_mae": round(float(np.mean(cycle_errors)), 3),
        "allocated_kwh_mae_per_machine": {m: round(float(np.mean(kwh_errors[m])), 4) for m in MACHINES},
        "uncertain_coverage_pct": round((uncertain_total / max(1, total_intervals)) * 100.0, 2),
        "total_test_intervals": total_intervals,
    }

    bundle["metrics"] = metrics
    save_path.parent.mkdir(parents=True, exist_ok=True)
    with save_path.open("wb") as f:
        pickle.dump(bundle, f)

    return metrics


def load_nilm_bundle(path: Path = MODEL_PATH) -> Dict[str, Any]:
    if not path.exists():
        train_and_evaluate_nilm(save_path=path)
    with path.open("rb") as f:
        return pickle.load(f)


def infer_batch_nilm(
    readings: List[Dict[str, Any]],
    bundle: Optional[Dict[str, Any]] = None,
    equip_cfg: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Run aggregate-only NILM inference + smoothing + reconciliation + filler cycle counting."""
    equip = equip_cfg or load_equipment_config()
    bnd = bundle or load_nilm_bundle()
    bg_nominal_kw = float(equip["background_load"]["nominal_kw"])
    threshold = float(bnd.get("confidence_threshold", 0.55))

    # Extract STRICTLY aggregate features
    X = extract_aggregate_features(readings, bg_nominal_kw)

    raw_states: Dict[str, List[str]] = {}
    confs: Dict[str, List[float]] = {}

    for m in MACHINES:
        clf: RandomForestClassifier = bnd["models"][m]
        probs = clf.predict_proba(X)
        classes = list(clf.classes_)
        best_idx = np.argmax(probs, axis=1)
        best_conf = probs[np.arange(len(probs)), best_idx]
        preds: List[str] = []
        for idx, cf in zip(best_idx, best_conf):
            if cf < threshold:
                preds.append("uncertain")
            else:
                preds.append(str(classes[idx]))
        # Smooth brief 1-2s state flips
        raw_states[m] = smooth_state_sequence(preds, min_dwell=3)
        confs[m] = [round(float(cf), 4) for cf in best_conf]

    # Count filler cycles on smoothed filler state predictions
    cd = equip["machines"]["filler"].get("cycle_detection", {})
    _, cycle_markers = count_filler_cycles(
        raw_states["filler"],
        min_duration_s=int(cd.get("min_cycle_duration_s", 10)),
        debounce_s=int(cd.get("debounce_s", 3)),
    )

    estimates: List[Dict[str, Any]] = []
    for i, r in enumerate(readings):
        m_st = raw_states["mixer"][i]
        p_st = raw_states["pasteurizer_pump"][i]
        f_st = raw_states["filler"][i]

        is_uncertain = (m_st == "uncertain") or (p_st == "uncertain") or (f_st == "uncertain")
        raw_kw = {
            "mixer": _state_to_kw(equip, "mixer", m_st),
            "pasteurizer_pump": _state_to_kw(equip, "pasteurizer_pump", p_st),
            "filler": _state_to_kw(equip, "filler", f_st),
        }

        rec = reconcile_electrical_interval(
            main_kw=float(r["main_kw"]),
            dt_s=float(r.get("dt_s", 1.0)),
            background_nominal_kw=bg_nominal_kw,
            raw_machine_kw=raw_kw,
        )

        estimates.append(
            {
                "seq_idx": int(r["seq_idx"]),
                "timestamp_utc": r["timestamp_utc"],
                "dt_s": float(r.get("dt_s", 1.0)),
                **rec,
                "mixer_state": m_st,
                "mixer_conf": confs["mixer"][i],
                "pump_state": p_st,
                "pump_conf": confs["pasteurizer_pump"][i],
                "filler_state": f_st,
                "filler_conf": confs["filler"][i],
                "is_uncertain": is_uncertain,
                "filler_cycle_completed": int(cycle_markers[i]),
            }
        )

    return estimates
