"""ML tests: anti-leakage batch split, NILM metrics, Golden Batch guard, Isolation Forest, idle RULE."""
import pytest

from app.accounting import compute_thermal_interval, summarize_batch
from app.anomaly import (
    build_golden_pool_and_train_iforest,
    compute_golden_baseline,
    detect_idle_rule_alerts,
    score_batch_anomaly,
)
from app.config_loader import flatten_factors, load_default_factors, load_equipment_config
from app.nilm import FEATURE_COLS, extract_aggregate_features, infer_batch_nilm, load_nilm_bundle, train_and_evaluate_nilm
from app.simulator import generate_batch


def test_nilm_aggregate_only_features_and_no_leakage(tmp_path):
    # Ensure feature extractor works even when ALL non-electrical columns are removed!
    b = generate_batch(scenario="normal", seed=123, batch_id="CLEAN-01")
    stripped_readings = [
        {"seq_idx": r["seq_idx"], "timestamp_utc": r["timestamp_utc"], "dt_s": r["dt_s"], "main_kw": r["main_kw"]}
        for r in b.readings
    ]
    X = extract_aggregate_features(stripped_readings, background_kw=2.0)
    assert list(X.columns) == FEATURE_COLS
    assert len(X) == 600

    # Train/eval on disjoint unseen batches
    metrics = train_and_evaluate_nilm(
        n_train_batches=12, n_test_batches=4, base_seed=5000, save_path=tmp_path / "nilm.pkl"
    )
    assert metrics["train_test_batch_overlap"] == 0
    for m in ("mixer", "pasteurizer_pump", "filler"):
        assert 0.0 <= metrics["macro_f1_per_machine"][m] <= 1.0
        assert metrics["macro_f1_per_machine"][m] >= 0.50
    assert 0.0 <= metrics["uncertain_coverage_pct"] <= 100.0


def test_golden_batch_requires_ten_healthy_batches():
    res = compute_golden_baseline(history_rows=[], line_id="L1", recipe="milk_A", target_packs=100, min_batches=10)
    assert res["status"] == "baseline_unavailable"
    assert res["matched_count"] == 0


def test_isolation_forest_flags_excess_steam_and_idle_rule_triggers(tmp_path):
    factors = flatten_factors(load_default_factors())
    equip = load_equipment_config()
    nilm_bundle = load_nilm_bundle()

    pool = build_golden_pool_and_train_iforest(
        n_train_healthy=24, n_calib_healthy=12, base_seed=7000, save_path=tmp_path / "iso.pkl"
    )
    baseline = compute_golden_baseline(pool["healthy_records"], "L1", "milk_A", target_packs=100)
    assert baseline["status"] == "available"

    # Evaluate excess pasteurizer steam batch
    b_loss = generate_batch(scenario="excess_pasteurizer_steam", seed=99, batch_id="LOSS-99")
    ests_loss = infer_batch_nilm(b_loss.readings, bundle=nilm_bundle, equip_cfg=equip)
    for e, r in zip(ests_loss, b_loss.readings):
        e.update(compute_thermal_interval(r["gas_kwh_lhv"], r["mixer_steam_kg"], r["pasteurizer_steam_kg"], factors["steam_delta_h"]))
    summ_loss = summarize_batch(b_loss.readings, ests_loss, factors, batch_id="LOSS-99")
    anom = score_batch_anomaly(summ_loss, baseline, pool["bundle"], factors)
    assert anom is not None
    assert anom["is_anomaly"] is True
    assert anom["largest_deltas"][0]["stage"] == "pasteurization"

    # Evaluate filler idle timed RULE alert (must be labeled RULE, never ML!)
    b_idle = generate_batch(scenario="filler_idle", seed=42, batch_id="IDLE-42")
    ests_idle = infer_batch_nilm(b_idle.readings, bundle=nilm_bundle, equip_cfg=equip)
    rule_alerts, excess_kwh = detect_idle_rule_alerts(ests_idle, factors, equip_cfg=equip)
    filler_rules = [a for a in rule_alerts if a["code"] == "RULE_IDLE_FILLER"]
    assert len(filler_rules) >= 1
    assert filler_rules[0]["alert_type"] == "RULE"
    assert filler_rules[0]["metrics"]["avoidable_inr_per_hr"] > 0
    assert excess_kwh > 0
