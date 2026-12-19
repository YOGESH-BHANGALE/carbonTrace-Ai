"""Accounting conservation, over-allocation capping, partial coverage, zero output & no double counting."""
import pytest

from app.accounting import compute_thermal_interval, reconcile_electrical_interval, summarize_batch
from app.config_loader import flatten_factors, load_default_factors


def test_electrical_reconciliation_and_over_allocation_cap():
    # Normal case: residual absorbs unassigned power
    rec = reconcile_electrical_interval(
        main_kw=20.0,
        dt_s=1.0,
        background_nominal_kw=2.0,
        raw_machine_kw={"mixer": 8.0, "pasteurizer_pump": 4.0, "filler": 3.0},
    )
    assert not rec["over_allocated_conflict"]
    assert rec["residual_kw"] == pytest.approx(3.0)
    assert (
        rec["background_kwh"] + rec["mixer_kwh"] + rec["pump_kwh"] + rec["filler_kwh"] + rec["residual_kwh"]
    ) == pytest.approx(rec["main_kwh"], abs=1e-12)

    # Over-allocated case: estimates (25 kW) + bg (2 kW) > main (17 kW)
    over = reconcile_electrical_interval(
        main_kw=17.0,
        dt_s=3600.0,
        background_nominal_kw=2.0,
        raw_machine_kw={"mixer": 10.0, "pasteurizer_pump": 5.0, "filler": 10.0},
    )
    assert over["over_allocated_conflict"] is True
    assert over["allocation_correction_kwh"] == pytest.approx(10.0, abs=1e-9)
    assert over["residual_kw"] == pytest.approx(0.0, abs=1e-9)
    # Proportional scaling: 15 kW available -> 6, 3, 6
    assert over["mixer_kw"] == pytest.approx(6.0, abs=1e-9)
    assert over["pump_kw"] == pytest.approx(3.0, abs=1e-9)
    assert over["filler_kw"] == pytest.approx(6.0, abs=1e-9)
    assert (
        over["background_kwh"] + over["mixer_kwh"] + over["pump_kwh"] + over["filler_kwh"] + over["residual_kwh"]
    ) == pytest.approx(over["main_kwh"], abs=1e-12)


def test_partial_thermal_coverage_and_zero_heat():
    # Partial branch coverage: mixer steam missing -> put boiler fuel in unassigned_thermal!
    part = compute_thermal_interval(
        gas_kwh_lhv=2.0, mixer_steam_kg=None, pasteurizer_steam_kg=1.0, delta_h_kj_per_kg=2160.0
    )
    assert part["thermal_coverage"] == "partial_branch"
    assert part["gas_mixer_kwh"] is None
    assert part["gas_pasteurizer_kwh"] is None
    assert part["gas_unassigned_thermal_kwh"] == pytest.approx(2.0)

    # Zero total heat -> keep boiler fuel unallocated!
    zero_h = compute_thermal_interval(
        gas_kwh_lhv=1.5, mixer_steam_kg=0.0, pasteurizer_steam_kg=0.0, delta_h_kj_per_kg=2160.0
    )
    assert zero_h["thermal_coverage"] == "full_zero_heat"
    assert zero_h["gas_unallocated_kwh"] == pytest.approx(1.5)
    assert zero_h["gas_mixer_kwh"] == pytest.approx(0.0)
    assert zero_h["gas_pasteurizer_kwh"] == pytest.approx(0.0)


def test_zero_units_shows_no_intensity_and_absolute_waste():
    factors = flatten_factors(load_default_factors())
    readings = [
        {
            "seq_idx": 0,
            "timestamp_utc": "2026-12-19T06:00:00Z",
            "dt_s": 3600.0,
            "main_kw": 5.0,
            "gas_kwh_lhv": 10.0,
            "mixer_steam_kg": 0.0,
            "pasteurizer_steam_kg": 10.0,
            "good_units_delta": 0,
        }
    ]
    rec = reconcile_electrical_interval(5.0, 3600.0, 2.0, {"mixer": 0.0, "pasteurizer_pump": 0.0, "filler": 1.8})
    th = compute_thermal_interval(10.0, 0.0, 10.0, factors["steam_delta_h"])
    s = summarize_batch(readings, [{"seq_idx": 0, **rec, **th}], factors, batch_id="ZERO-01")

    assert s["zero_output_mode"] is True
    assert s["sec_kwh_per_pack"] is None
    assert s["co2e_g_per_pack"] is None
    assert s["cost_inr_per_pack"] is None
    # Absolute waste MUST still be reported!
    assert s["total_kg_co2e"] == pytest.approx(5.0 * 0.70 + 10.0 * 0.20, abs=1e-6)
    assert s["total_cost_inr"] == pytest.approx(5.0 * 8.0 + 10.0 * 4.0, abs=1e-4)


def test_no_double_counting_stage_sum_equals_plant_total():
    factors = flatten_factors(load_default_factors())
    readings = [
        {
            "seq_idx": 0,
            "timestamp_utc": "2026-12-19T06:00:00Z",
            "dt_s": 3600.0,
            "main_kw": 10.0,
            "gas_kwh_lhv": 20.0,
            "mixer_steam_kg": 5.0,
            "pasteurizer_steam_kg": 15.0,
            "good_units_delta": 50,
        }
    ]
    rec = reconcile_electrical_interval(10.0, 3600.0, 2.0, {"mixer": 3.0, "pasteurizer_pump": 2.0, "filler": 1.5})
    th = compute_thermal_interval(20.0, 5.0, 15.0, factors["steam_delta_h"])
    s = summarize_batch(readings, [{"seq_idx": 0, **rec, **th}], factors, batch_id="NDC-01")

    stage_co2e_sum = sum(st["total_kg_co2e"] for st in s["stages"])
    stage_grid_sum = sum(st["grid_kwh"] for st in s["stages"])
    stage_gas_sum = sum(st["gas_allocated_kwh"] for st in s["stages"])
    assert stage_co2e_sum == pytest.approx(s["total_kg_co2e"], abs=1e-6)
    assert stage_grid_sum == pytest.approx(s["grid_kwh"], abs=1e-6)
    assert stage_gas_sum == pytest.approx(s["gas_kwh_lhv"], abs=1e-6)
    # Scope 1 = 20 * 0.20 = 4.0 kg (steam adds 0 kg!)
    assert s["scope1_kg_co2e"] == pytest.approx(4.0, abs=1e-6)
    assert s["scope2_kg_co2e"] == pytest.approx(7.0, abs=1e-6)
    assert s["total_kg_co2e"] == pytest.approx(11.0, abs=1e-6)
