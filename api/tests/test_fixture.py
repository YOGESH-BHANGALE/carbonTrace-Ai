"""Exact fixed regression fixture tests (independent of noisy replay)."""
import pytest

from app.accounting import compute_thermal_interval, compute_what_if, summarize_batch
from app.config_loader import flatten_factors, load_default_factors
from app.simulator import generate_fixed_fixture


def _run_fixture(is_steam_loss: bool):
    factors = flatten_factors(load_default_factors())
    delta_h = factors["steam_delta_h"]
    b = generate_fixed_fixture(is_steam_loss=is_steam_loss)
    ests = []
    for r in b.readings:
        th = compute_thermal_interval(
            r["gas_kwh_lhv"], r["mixer_steam_kg"], r["pasteurizer_steam_kg"], delta_h
        )
        ests.append(
            {
                "seq_idx": r["seq_idx"],
                "main_kwh": r["main_kw"] * r["dt_s"] / 3600.0,
                "background_kwh": 2.0 * r["dt_s"] / 3600.0,
                "mixer_kwh": 18.0 * r["dt_s"] / 3600.0,
                "pump_kwh": 12.0 * r["dt_s"] / 3600.0,
                "filler_kwh": 28.0 * r["dt_s"] / 3600.0,
                "residual_kwh": 0.0,
                "over_allocated_conflict": False,
                "allocation_correction_kwh": 0.0,
                **th,
            }
        )
    return summarize_batch(b.readings, ests, factors, batch_id=b.batch_id), factors


def test_fixed_fixture_reference_exact_numbers():
    s, _ = _run_fixture(is_steam_loss=False)
    assert s["accepted_packs"] == 100
    assert s["grid_kwh"] == pytest.approx(10.0, abs=1e-6)
    assert s["mixer_steam_kg"] == pytest.approx(10.0, abs=1e-6)
    assert s["pasteurizer_steam_kg"] == pytest.approx(30.0, abs=1e-6)
    assert s["gas_kwh_lhv"] == pytest.approx(30.0, abs=1e-6)
    assert s["total_heat_kwh"] == pytest.approx(24.0, abs=1e-6)
    assert s["sec_kwh_per_pack"] == pytest.approx(0.34, abs=1e-6)
    assert s["total_kg_co2e"] == pytest.approx(13.0, abs=1e-6)
    assert s["co2e_g_per_pack"] == pytest.approx(130.0, abs=1e-4)
    assert s["total_cost_inr"] == pytest.approx(200.0, abs=1e-4)
    assert s["gas_mixer_kwh"] == pytest.approx(7.5, abs=1e-6)
    assert s["gas_pasteurizer_kwh"] == pytest.approx(22.5, abs=1e-6)
    # Scope 1 counted once (30 * 0.2 = 6), Scope 2 (10 * 0.7 = 7)
    assert s["scope1_kg_co2e"] == pytest.approx(6.0, abs=1e-6)
    assert s["scope2_kg_co2e"] == pytest.approx(7.0, abs=1e-6)


def test_fixed_fixture_steam_loss_and_recovery():
    ref, factors = _run_fixture(is_steam_loss=False)
    loss, _ = _run_fixture(is_steam_loss=True)

    assert loss["accepted_packs"] == 100
    assert loss["grid_kwh"] == pytest.approx(10.0, abs=1e-6)
    assert loss["mixer_steam_kg"] == pytest.approx(10.0, abs=1e-6)
    assert loss["pasteurizer_steam_kg"] == pytest.approx(40.0, abs=1e-6)
    assert loss["gas_kwh_lhv"] == pytest.approx(37.5, abs=1e-6)
    assert loss["total_heat_kwh"] == pytest.approx(30.0, abs=1e-6)
    assert loss["sec_kwh_per_pack"] == pytest.approx(0.40, abs=1e-6)
    assert loss["total_kg_co2e"] == pytest.approx(14.5, abs=1e-6)
    assert loss["co2e_g_per_pack"] == pytest.approx(145.0, abs=1e-4)
    assert loss["total_cost_inr"] == pytest.approx(230.0, abs=1e-4)
    assert loss["gas_mixer_kwh"] == pytest.approx(7.5, abs=1e-6)
    assert loss["gas_pasteurizer_kwh"] == pytest.approx(30.0, abs=1e-6)

    # 100% recovery returns to reference: saves INR 30 and 1.5 kg CO2e
    rec100 = compute_what_if(loss, reference_pasteurizer_steam_kg=30.0, recovery_pct=100.0, factors=factors)
    assert rec100["record_status"] == "HYPOTHETICAL"
    assert rec100["results"]["cost_saved_inr"] == pytest.approx(30.0, abs=1e-4)
    assert rec100["results"]["co2e_saved_kg"] == pytest.approx(1.5, abs=1e-6)
    assert rec100["results"]["projected_total_kg_co2e"] == pytest.approx(ref["total_kg_co2e"], abs=1e-6)
    assert rec100["results"]["projected_cost_inr"] == pytest.approx(ref["total_cost_inr"], abs=1e-4)
    assert rec100["results"]["projected_sec_kwh_per_pack"] == pytest.approx(0.34, abs=1e-4)

    # 50% recovery: saves INR 15 and 0.75 kg CO2e
    rec50 = compute_what_if(loss, reference_pasteurizer_steam_kg=30.0, recovery_pct=50.0, factors=factors)
    assert rec50["results"]["cost_saved_inr"] == pytest.approx(15.0, abs=1e-4)
    assert rec50["results"]["co2e_saved_kg"] == pytest.approx(0.75, abs=1e-6)
    assert rec50["results"]["projected_total_kg_co2e"] == pytest.approx(13.75, abs=1e-6)
    assert rec50["results"]["projected_cost_inr"] == pytest.approx(215.0, abs=1e-4)

    # Observed loss dict must NEVER be mutated
    assert loss["total_kg_co2e"] == pytest.approx(14.5, abs=1e-6)
    assert loss["total_cost_inr"] == pytest.approx(230.0, abs=1e-4)
