"""Multi-vector energy, thermal, Scope 1/2 carbon, cost, and reconciliation accounting engine.

Guarantees:
1. Electricity reconciliation: background + mixer + pump + filler + residual == main_meter.
2. Over-allocation cap: if machine estimates + background > main_meter, flag conflict,
   scale machine estimates proportionally to max(0, main_meter - background), track correction.
3. Thermal heat: kWh_th = steam_kg * delta_h_kj_per_kg / 3600 (never inferred from electrical meter).
4. Boiler gas split: proportional by useful heat share when both branches have coverage.
   Partial coverage uses an explicit unassigned_thermal bucket. Zero total heat keeps gas unallocated.
5. Zero double counting: Scope 1 counts on-site gas LHV ONCE; steam never adds Scope 1 again.
6. Shared denominator: all stage intensities divide by accepted finished packs (or None if 0).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


def integrate_kwh(kw: float, dt_s: float) -> float:
    return (kw * dt_s) / 3600.0


def reconcile_electrical_interval(
    main_kw: float,
    dt_s: float,
    background_nominal_kw: float,
    raw_machine_kw: Dict[str, float],
) -> Dict[str, Any]:
    """Reconcile aggregate meter power with background and estimated machine loads."""
    bg_kw = min(max(0.0, background_nominal_kw), max(0.0, main_kw))
    available_for_machines = max(0.0, main_kw - bg_kw)

    m_kw = max(0.0, float(raw_machine_kw.get("mixer", 0.0)))
    p_kw = max(0.0, float(raw_machine_kw.get("pasteurizer_pump", 0.0)))
    f_kw = max(0.0, float(raw_machine_kw.get("filler", 0.0)))
    est_sum = m_kw + p_kw + f_kw

    conflict = False
    correction_kw = 0.0
    if est_sum > available_for_machines + 1e-9:
        conflict = True
        correction_kw = est_sum - available_for_machines
        if est_sum > 0:
            scale = available_for_machines / est_sum
            m_kw *= scale
            p_kw *= scale
            f_kw *= scale
        else:
            m_kw = p_kw = f_kw = 0.0
        residual_kw = 0.0
    else:
        residual_kw = max(0.0, available_for_machines - est_sum)

    # Exact floating-point closure check
    total_check = bg_kw + m_kw + p_kw + f_kw + residual_kw
    if abs(total_check - main_kw) > 1e-9:
        residual_kw += main_kw - total_check

    return {
        "main_kw": main_kw,
        "main_kwh": integrate_kwh(main_kw, dt_s),
        "background_kw": bg_kw,
        "background_kwh": integrate_kwh(bg_kw, dt_s),
        "mixer_kw": m_kw,
        "mixer_kwh": integrate_kwh(m_kw, dt_s),
        "pump_kw": p_kw,
        "pump_kwh": integrate_kwh(p_kw, dt_s),
        "filler_kw": f_kw,
        "filler_kwh": integrate_kwh(f_kw, dt_s),
        "residual_kw": residual_kw,
        "residual_kwh": integrate_kwh(residual_kw, dt_s),
        "over_allocated_conflict": conflict,
        "allocation_correction_kwh": integrate_kwh(correction_kw, dt_s),
    }


def compute_thermal_interval(
    gas_kwh_lhv: Optional[float],
    mixer_steam_kg: Optional[float],
    pasteurizer_steam_kg: Optional[float],
    delta_h_kj_per_kg: float,
) -> Dict[str, Any]:
    """Compute useful branch heat and split boiler gas LHV without inventing missing streams."""
    kwh_per_kg = delta_h_kj_per_kg / 3600.0

    mix_heat = None if mixer_steam_kg is None else mixer_steam_kg * kwh_per_kg
    past_heat = None if pasteurizer_steam_kg is None else pasteurizer_steam_kg * kwh_per_kg

    has_gas = gas_kwh_lhv is not None
    has_mix = mix_heat is not None
    has_past = past_heat is not None

    if has_gas and has_mix and has_past:
        total_heat = mix_heat + past_heat
        if total_heat > 1e-12:
            gas_mix = gas_kwh_lhv * (mix_heat / total_heat)
            gas_past = gas_kwh_lhv * (past_heat / total_heat)
            gas_unalloc = 0.0
            gas_unassigned_thermal = 0.0
            cov = "full"
        else:
            gas_mix = 0.0
            gas_past = 0.0
            gas_unalloc = gas_kwh_lhv
            gas_unassigned_thermal = 0.0
            cov = "full_zero_heat"
    elif has_gas and (has_mix != has_past):
        # Partial branch coverage: do NOT assign 100% of boiler fuel to the single visible branch!
        total_heat = mix_heat if has_mix else past_heat
        gas_mix = None
        gas_past = None
        gas_unalloc = 0.0
        gas_unassigned_thermal = gas_kwh_lhv
        cov = "partial_branch"
    elif has_gas and not has_mix and not has_past:
        total_heat = None
        gas_mix = None
        gas_past = None
        gas_unalloc = gas_kwh_lhv
        gas_unassigned_thermal = 0.0
        cov = "gas_only"
    else:
        total_heat = (mix_heat or 0.0) + (past_heat or 0.0) if (has_mix or has_past) else None
        gas_mix = None
        gas_past = None
        gas_unalloc = None
        gas_unassigned_thermal = None
        cov = "missing_gas"

    return {
        "mixer_heat_kwh": mix_heat,
        "pasteurizer_heat_kwh": past_heat,
        "total_heat_kwh": total_heat,
        "gas_mixer_kwh": gas_mix,
        "gas_pasteurizer_kwh": gas_past,
        "gas_unallocated_kwh": gas_unalloc,
        "gas_unassigned_thermal_kwh": gas_unassigned_thermal,
        "thermal_coverage": cov,
    }


def _safe_div(num: Optional[float], den: int) -> Optional[float]:
    if num is None or den <= 0:
        return None
    return num / float(den)


def summarize_batch(
    readings: List[Dict[str, Any]],
    estimates: List[Dict[str, Any]],
    factors: Dict[str, Any],
    batch_id: str,
    input_ids: Optional[List[int]] = None,
    coverage_status_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute batch-level multi-vector totals, stage breakdowns, Scope 1/2, SEC, cost, and provenance."""
    delta_h = factors["steam_delta_h"]
    kwh_per_kg = delta_h / 3600.0
    grid_ef = factors["grid_ef"]
    gas_ef = factors["gas_ef"]
    grid_tariff = factors["grid_tariff"]
    gas_tariff = factors["gas_tariff"]

    accepted_packs = int(sum(int(r["good_units_delta"]) for r in readings))
    total_grid_kwh = float(sum(e["main_kwh"] for e in estimates))
    bg_kwh = float(sum(e["background_kwh"] for e in estimates))
    mixer_kwh = float(sum(e["mixer_kwh"] for e in estimates))
    pump_kwh = float(sum(e["pump_kwh"] for e in estimates))
    filler_kwh = float(sum(e["filler_kwh"] for e in estimates))
    residual_kwh = float(sum(e["residual_kwh"] for e in estimates))
    correction_kwh = float(sum(e.get("allocation_correction_kwh", 0.0) for e in estimates))
    conflict_count = int(sum(1 for e in estimates if e.get("over_allocated_conflict")))

    # Thermal totals using raw measured sums (preserving missing coverage honestly!)
    any_missing_gas = any(r["gas_kwh_lhv"] is None for r in readings)
    any_missing_mix = any(r["mixer_steam_kg"] is None for r in readings)
    any_missing_past = any(r["pasteurizer_steam_kg"] is None for r in readings)

    raw_gas_vals = [float(r["gas_kwh_lhv"]) for r in readings if r["gas_kwh_lhv"] is not None]
    raw_mix_vals = [float(r["mixer_steam_kg"]) for r in readings if r["mixer_steam_kg"] is not None]
    raw_past_vals = [float(r["pasteurizer_steam_kg"]) for r in readings if r["pasteurizer_steam_kg"] is not None]

    total_gas_kwh: Optional[float] = sum(raw_gas_vals) if raw_gas_vals else (None if any_missing_gas else 0.0)
    mixer_steam_kg: Optional[float] = sum(raw_mix_vals) if raw_mix_vals else (None if any_missing_mix else 0.0)
    past_steam_kg: Optional[float] = sum(raw_past_vals) if raw_past_vals else (None if any_missing_past else 0.0)

    mixer_heat_kwh = None if mixer_steam_kg is None else mixer_steam_kg * kwh_per_kg
    past_heat_kwh = None if past_steam_kg is None else past_steam_kg * kwh_per_kg

    # Batch-level boiler fuel allocation (matches exact fixture math!)
    if not any_missing_gas and not any_missing_mix and not any_missing_past:
        total_heat_kwh = (mixer_heat_kwh or 0.0) + (past_heat_kwh or 0.0)
        if total_gas_kwh is not None and total_heat_kwh > 1e-12:
            gas_mixer_kwh = total_gas_kwh * ((mixer_heat_kwh or 0.0) / total_heat_kwh)
            gas_past_kwh = total_gas_kwh * ((past_heat_kwh or 0.0) / total_heat_kwh)
            gas_unallocated_kwh = 0.0
            gas_unassigned_thermal_kwh = 0.0
            thermal_coverage = "full"
        else:
            gas_mixer_kwh = 0.0
            gas_past_kwh = 0.0
            gas_unallocated_kwh = total_gas_kwh or 0.0
            gas_unassigned_thermal_kwh = 0.0
            thermal_coverage = "full_zero_heat" if total_gas_kwh else "full"
    elif total_gas_kwh is not None and (any_missing_mix != any_missing_past):
        total_heat_kwh = (mixer_heat_kwh or 0.0) + (past_heat_kwh or 0.0)
        gas_mixer_kwh = 0.0
        gas_past_kwh = 0.0
        gas_unallocated_kwh = 0.0
        gas_unassigned_thermal_kwh = total_gas_kwh
        thermal_coverage = "partial_branch"
    else:
        total_heat_kwh = (
            ((mixer_heat_kwh or 0.0) + (past_heat_kwh or 0.0))
            if (mixer_heat_kwh is not None or past_heat_kwh is not None)
            else None
        )
        gas_mixer_kwh = 0.0
        gas_past_kwh = 0.0
        gas_unallocated_kwh = total_gas_kwh or 0.0
        gas_unassigned_thermal_kwh = 0.0
        thermal_coverage = "incomplete"

    cov_status = coverage_status_override or ("full" if thermal_coverage in ("full", "full_zero_heat") else "incomplete")

    # Scope 1 (fuel ONCE) and Scope 2 (grid electricity)
    scope2_kg = total_grid_kwh * grid_ef
    scope1_kg = (total_gas_kwh or 0.0) * gas_ef
    total_co2e_kg = scope1_kg + scope2_kg

    grid_cost_inr = total_grid_kwh * grid_tariff
    gas_cost_inr = (total_gas_kwh or 0.0) * gas_tariff
    total_cost_inr = grid_cost_inr + gas_cost_inr

    # Delivered SEC = (grid kWh + useful thermal kWh) / accepted packs
    delivered_energy_kwh = total_grid_kwh + (total_heat_kwh or 0.0)
    sec_total = _safe_div(delivered_energy_kwh, accepted_packs)
    sec_elec = _safe_div(total_grid_kwh, accepted_packs)
    sec_therm = _safe_div(total_heat_kwh, accepted_packs)
    co2e_g_per_pack = _safe_div(total_co2e_kg * 1000.0, accepted_packs)
    cost_per_pack = _safe_div(total_cost_inr, accepted_packs)

    # Check conservation error
    recon_sum = bg_kwh + mixer_kwh + pump_kwh + filler_kwh + residual_kwh
    recon_error_kwh = recon_sum - total_grid_kwh

    # Per-stage breakdown (same finished-pack denominator for all stages!)
    def _stage_obj(
        stage: str,
        display_name: str,
        elec_kwh: float,
        steam_kg: Optional[float],
        heat_kwh: Optional[float],
        gas_kwh: float,
        measurement_status: str,
        elec_rule: str,
        therm_rule: Optional[str],
    ) -> Dict[str, Any]:
        s2 = elec_kwh * grid_ef
        s1 = gas_kwh * gas_ef
        co2 = s1 + s2
        cost = elec_kwh * grid_tariff + gas_kwh * gas_tariff
        return {
            "stage": stage,
            "display_name": display_name,
            "grid_kwh": round(elec_kwh, 6),
            "steam_kg": None if steam_kg is None else round(steam_kg, 6),
            "useful_heat_kwh": None if heat_kwh is None else round(heat_kwh, 6),
            "gas_allocated_kwh": round(gas_kwh, 6),
            "scope1_kg_co2e": round(s1, 6),
            "scope2_kg_co2e": round(s2, 6),
            "total_kg_co2e": round(co2, 6),
            "cost_inr": round(cost, 4),
            "grid_kwh_per_pack": None if accepted_packs <= 0 else round(elec_kwh / accepted_packs, 6),
            "heat_kwh_per_pack": None if (accepted_packs <= 0 or heat_kwh is None) else round(heat_kwh / accepted_packs, 6),
            "co2e_g_per_pack": None if accepted_packs <= 0 else round((co2 * 1000.0) / accepted_packs, 4),
            "cost_inr_per_pack": None if accepted_packs <= 0 else round(cost / accepted_packs, 4),
            "measurement_status": measurement_status,
            "elec_rule": elec_rule,
            "therm_rule": therm_rule,
            "coverage_status": cov_status,
        }

    stages: List[Dict[str, Any]] = [
        _stage_obj(
            "mixing",
            "Mixing (High-Shear Mixer)",
            mixer_kwh,
            mixer_steam_kg,
            mixer_heat_kwh,
            gas_mixer_kwh,
            "estimated_nilm+measured_steam",
            "RULE-NILM-ELEC-INT",
            "RULE-THERM-ENTHALPY-SHARE" if thermal_coverage == "full" else f"RULE-THERM-{thermal_coverage.upper()}",
        ),
        _stage_obj(
            "pasteurization",
            "Pasteurization (Feed Pump & HX)",
            pump_kwh,
            past_steam_kg,
            past_heat_kwh,
            gas_past_kwh,
            "estimated_nilm+measured_steam",
            "RULE-NILM-ELEC-INT",
            "RULE-THERM-ENTHALPY-SHARE" if thermal_coverage == "full" else f"RULE-THERM-{thermal_coverage.upper()}",
        ),
        _stage_obj(
            "packaging",
            "Packaging (Rotary Carton Filler)",
            filler_kwh,
            0.0,
            0.0,
            0.0,
            "estimated_nilm",
            "RULE-NILM-ELEC-INT",
            "RULE-NO-STEAM-BRANCH",
        ),
        _stage_obj(
            "facility_background",
            "Facility Background Load (2 kW nominal)",
            bg_kwh,
            0.0,
            0.0,
            0.0,
            "modeled_constant",
            "RULE-BG-CONST",
            None,
        ),
        _stage_obj(
            "residual_unassigned",
            "Unassigned Electricity Residual",
            residual_kwh,
            0.0,
            0.0,
            0.0,
            "derived_residual",
            "RULE-RECON-RESIDUAL",
            None,
        ),
    ]

    if gas_unassigned_thermal_kwh > 1e-9:
        stages.append(
            _stage_obj(
                "unassigned_thermal",
                "Unassigned Thermal Fuel (Partial Coverage)",
                0.0,
                None,
                None,
                gas_unassigned_thermal_kwh,
                "unassigned_partial_coverage",
                "RULE-NONE",
                "RULE-THERM-PARTIAL-BUCKET",
            )
        )
    if gas_unallocated_kwh > 1e-9:
        stages.append(
            _stage_obj(
                "unallocated_boiler_gas",
                "Unallocated Boiler Gas (Zero/Unknown Heat)",
                0.0,
                0.0,
                0.0,
                gas_unallocated_kwh,
                "unallocated_fuel",
                "RULE-NONE",
                "RULE-THERM-ZERO-HEAT",
            )
        )

    # Provenance-rich ledger entries
    in_ids = input_ids or [int(r.get("seq_idx", 0)) for r in readings]
    sample_ids = in_ids if len(in_ids) <= 20 else [in_ids[0], in_ids[-1]]
    ledger_rows: List[Dict[str, Any]] = []
    for st in stages:
        ledger_rows.append(
            {
                "batch_id": batch_id,
                "stage": st["stage"],
                "scope_type": "Scope 2",
                "metric_name": "grid_kwh",
                "value": st["grid_kwh"],
                "unit": "kWh",
                "input_ids": sample_ids,
                "rule_id": st["elec_rule"],
                "factor_id": factors["grid_ef_id"],
                "source": factors["grid_ef_source"],
                "applicable_date": factors["applicable_date"],
                "coverage_status": st["coverage_status"],
                "measurement_status": st["measurement_status"],
                "notes": f"Integrated kW*s/3600 across {len(readings)} intervals; residual preserved in plant total.",
            }
        )
        if st["useful_heat_kwh"] is not None and (st["useful_heat_kwh"] > 0 or st["stage"] in ("mixing", "pasteurization")):
            ledger_rows.append(
                {
                    "batch_id": batch_id,
                    "stage": st["stage"],
                    "scope_type": "Thermal (Useful)",
                    "metric_name": "useful_heat_kwh",
                    "value": st["useful_heat_kwh"],
                    "unit": "kWh_th",
                    "input_ids": sample_ids,
                    "rule_id": "RULE-THERM-ENTHALPY",
                    "factor_id": factors["steam_delta_h_id"],
                    "source": factors["steam_delta_h_source"],
                    "applicable_date": factors["applicable_date"],
                    "coverage_status": st["coverage_status"],
                    "measurement_status": "derived_from_measured_steam",
                    "notes": f"steam_kg * {delta_h:.1f} kJ/kg / 3600 (distribution losses included in proportional boiler fuel split).",
                }
            )
        if st["gas_allocated_kwh"] > 0 or st["stage"] in ("mixing", "pasteurization"):
            ledger_rows.append(
                {
                    "batch_id": batch_id,
                    "stage": st["stage"],
                    "scope_type": "Scope 1",
                    "metric_name": "gas_allocated_kwh_lhv",
                    "value": st["gas_allocated_kwh"],
                    "unit": "kWh_LHV",
                    "input_ids": sample_ids,
                    "rule_id": st["therm_rule"] or "RULE-THERM-SPLIT",
                    "factor_id": factors["gas_ef_id"],
                    "source": factors["gas_ef_source"],
                    "applicable_date": factors["applicable_date"],
                    "coverage_status": st["coverage_status"],
                    "measurement_status": "allocated_by_heat_share",
                    "notes": "On-site fuel counted ONCE in Scope 1; steam never adds Scope 1 emissions again.",
                }
            )
        ledger_rows.append(
            {
                "batch_id": batch_id,
                "stage": st["stage"],
                "scope_type": "Scope 1+2",
                "metric_name": "total_kg_co2e",
                "value": st["total_kg_co2e"],
                "unit": "kg_CO2e",
                "input_ids": sample_ids,
                "rule_id": "RULE-GHG-NO-DOUBLE-COUNT",
                "factor_id": f"{factors['gas_ef_id']}+{factors['grid_ef_id']}",
                "source": factors["source"],
                "applicable_date": factors["applicable_date"],
                "coverage_status": st["coverage_status"],
                "measurement_status": st["measurement_status"],
                "notes": f"Scope 1 ({st['scope1_kg_co2e']:.4f}) + Scope 2 ({st['scope2_kg_co2e']:.4f}).",
            }
        )

    return {
        "batch_id": batch_id,
        "interval_count": len(readings),
        "accepted_packs": accepted_packs,
        "output_source": "reported_good_units",
        "zero_output_mode": accepted_packs <= 0,
        "grid_kwh": round(total_grid_kwh, 6),
        "background_kwh": round(bg_kwh, 6),
        "mixer_kwh": round(mixer_kwh, 6),
        "pump_kwh": round(pump_kwh, 6),
        "filler_kwh": round(filler_kwh, 6),
        "residual_kwh": round(residual_kwh, 6),
        "reconciliation_sum_kwh": round(recon_sum, 6),
        "reconciliation_error_kwh": round(recon_error_kwh, 9),
        "over_allocated_conflict_count": conflict_count,
        "allocation_correction_kwh": round(correction_kwh, 6),
        "mixer_steam_kg": None if mixer_steam_kg is None else round(mixer_steam_kg, 6),
        "pasteurizer_steam_kg": None if past_steam_kg is None else round(past_steam_kg, 6),
        "mixer_heat_kwh": None if mixer_heat_kwh is None else round(mixer_heat_kwh, 6),
        "pasteurizer_heat_kwh": None if past_heat_kwh is None else round(past_heat_kwh, 6),
        "total_heat_kwh": None if total_heat_kwh is None else round(total_heat_kwh, 6),
        "gas_kwh_lhv": None if total_gas_kwh is None else round(total_gas_kwh, 6),
        "gas_mixer_kwh": round(gas_mixer_kwh, 6),
        "gas_pasteurizer_kwh": round(gas_past_kwh, 6),
        "gas_unallocated_kwh": round(gas_unallocated_kwh, 6),
        "gas_unassigned_thermal_kwh": round(gas_unassigned_thermal_kwh, 6),
        "thermal_coverage": thermal_coverage,
        "coverage_status": cov_status,
        "delivered_energy_kwh": round(delivered_energy_kwh, 6),
        "sec_kwh_per_pack": None if sec_total is None else round(sec_total, 6),
        "sec_elec_kwh_per_pack": None if sec_elec is None else round(sec_elec, 6),
        "sec_therm_kwh_per_pack": None if sec_therm is None else round(sec_therm, 6),
        "scope1_kg_co2e": round(scope1_kg, 6),
        "scope2_kg_co2e": round(scope2_kg, 6),
        "total_kg_co2e": round(total_co2e_kg, 6),
        "co2e_g_per_pack": None if co2e_g_per_pack is None else round(co2e_g_per_pack, 4),
        "grid_cost_inr": round(grid_cost_inr, 4),
        "gas_cost_inr": round(gas_cost_inr, 4),
        "total_cost_inr": round(total_cost_inr, 4),
        "cost_inr_per_pack": None if cost_per_pack is None else round(cost_per_pack, 4),
        "stages": stages,
        "ledger_rows": ledger_rows,
        "factors_snapshot": {
            "version_id": factors["version_id"],
            "status": factors["status"],
            "applicable_date": factors["applicable_date"],
            "grid_ef": grid_ef,
            "gas_ef": gas_ef,
            "grid_tariff": grid_tariff,
            "gas_tariff": gas_tariff,
            "steam_delta_h_kj_per_kg": delta_h,
            "boiler_efficiency": factors["boiler_efficiency"],
        },
    }


def compute_what_if(
    observed_summary: Dict[str, Any],
    reference_pasteurizer_steam_kg: float,
    recovery_pct: float,
    factors: Dict[str, Any],
    idle_reduction_pct: float = 0.0,
    excess_filler_idle_kwh: float = 0.0,
) -> Dict[str, Any]:
    """Hypothetical sandbox calculation holding output and modeled boiler efficiency fixed.

    Example (exact fixture):
      Observed pasteurizer steam = 40 kg, reference = 30 kg -> excess = 10 kg (6 kWh_th).
      At 50% recovery: recover 5 kg (3 kWh_th) -> gas saved = 3 / 0.80 = 3.75 kWh LHV.
      CO2e saved = 3.75 * 0.20 = 0.75 kg CO2e.
      Cost saved = 3.75 * 4.0 = INR 15.00.
    """
    rec_frac = max(0.0, min(1.0, recovery_pct / 100.0))
    idle_frac = max(0.0, min(1.0, idle_reduction_pct / 100.0))

    delta_h = factors["steam_delta_h"]
    kwh_per_kg = delta_h / 3600.0
    boiler_eff = factors["boiler_efficiency"]
    gas_ef = factors["gas_ef"]
    gas_tariff = factors["gas_tariff"]
    grid_ef = factors["grid_ef"]
    grid_tariff = factors["grid_tariff"]

    obs_past_steam = float(observed_summary.get("pasteurizer_steam_kg") or 0.0)
    obs_mix_steam = float(observed_summary.get("mixer_steam_kg") or 0.0)
    obs_gas = float(observed_summary.get("gas_kwh_lhv") or 0.0)
    obs_grid = float(observed_summary.get("grid_kwh") or 0.0)
    obs_heat = float(observed_summary.get("total_heat_kwh") or 0.0)
    obs_co2e = float(observed_summary.get("total_kg_co2e") or 0.0)
    obs_cost = float(observed_summary.get("total_cost_inr") or 0.0)
    packs = int(observed_summary.get("accepted_packs") or 0)

    excess_steam_kg = max(0.0, obs_past_steam - reference_pasteurizer_steam_kg)
    recovered_steam_kg = excess_steam_kg * rec_frac
    recovered_heat_kwh = recovered_steam_kg * kwh_per_kg
    gas_saved_kwh = recovered_heat_kwh / boiler_eff if boiler_eff > 0 else 0.0

    # Clamp gas saved so projected gas never goes below 0
    gas_saved_kwh = min(obs_gas, gas_saved_kwh)

    # Optional electrical idle reduction (strictly separate from steam recovery)
    grid_saved_kwh = min(obs_grid, max(0.0, excess_filler_idle_kwh) * idle_frac)

    new_past_steam = obs_past_steam - recovered_steam_kg
    new_heat_kwh = max(0.0, obs_heat - recovered_heat_kwh)
    new_gas_kwh = max(0.0, obs_gas - gas_saved_kwh)
    new_grid_kwh = max(0.0, obs_grid - grid_saved_kwh)

    co2e_saved_gas_kg = gas_saved_kwh * gas_ef
    co2e_saved_grid_kg = grid_saved_kwh * grid_ef
    total_co2e_saved_kg = co2e_saved_gas_kg + co2e_saved_grid_kg

    cost_saved_gas_inr = gas_saved_kwh * gas_tariff
    cost_saved_grid_inr = grid_saved_kwh * grid_tariff
    total_cost_saved_inr = cost_saved_gas_inr + cost_saved_grid_inr

    new_co2e_kg = max(0.0, obs_co2e - total_co2e_saved_kg)
    new_cost_inr = max(0.0, obs_cost - total_cost_saved_inr)
    new_delivered = new_grid_kwh + new_heat_kwh

    return {
        "record_status": "HYPOTHETICAL",
        "disclaimer": "Advisory projection only. Does not overwrite observed run or modify equipment setpoints.",
        "assumptions": {
            "accepted_packs_held_fixed": packs,
            "modeled_boiler_efficiency": boiler_eff,
            "steam_delta_h_kj_per_kg": delta_h,
            "reference_pasteurizer_steam_kg": round(reference_pasteurizer_steam_kg, 4),
            "observed_pasteurizer_steam_kg": round(obs_past_steam, 4),
            "excess_pasteurizer_steam_kg": round(excess_steam_kg, 4),
            "recovery_pct": round(recovery_pct, 2),
            "idle_reduction_pct": round(idle_reduction_pct, 2),
            "excess_filler_idle_kwh": round(excess_filler_idle_kwh, 4),
            "gas_ef": gas_ef,
            "gas_tariff": gas_tariff,
            "grid_ef": grid_ef,
            "grid_tariff": grid_tariff,
            "factor_version_id": factors["version_id"],
        },
        "results": {
            "recovered_steam_kg": round(recovered_steam_kg, 4),
            "recovered_heat_kwh": round(recovered_heat_kwh, 4),
            "gas_saved_kwh_lhv": round(gas_saved_kwh, 4),
            "grid_saved_kwh": round(grid_saved_kwh, 4),
            "co2e_saved_kg": round(total_co2e_saved_kg, 4),
            "co2e_saved_gas_kg": round(co2e_saved_gas_kg, 4),
            "co2e_saved_grid_kg": round(co2e_saved_grid_kg, 4),
            "cost_saved_inr": round(total_cost_saved_inr, 2),
            "cost_saved_gas_inr": round(cost_saved_gas_inr, 2),
            "cost_saved_grid_inr": round(cost_saved_grid_inr, 2),
            "projected_mixer_steam_kg": round(obs_mix_steam, 4),
            "projected_pasteurizer_steam_kg": round(new_past_steam, 4),
            "projected_heat_kwh": round(new_heat_kwh, 4),
            "projected_gas_kwh_lhv": round(new_gas_kwh, 4),
            "projected_grid_kwh": round(new_grid_kwh, 4),
            "projected_sec_kwh_per_pack": None if packs <= 0 else round(new_delivered / packs, 4),
            "projected_total_kg_co2e": round(new_co2e_kg, 4),
            "projected_co2e_g_per_pack": None if packs <= 0 else round((new_co2e_kg * 1000.0) / packs, 2),
            "projected_cost_inr": round(new_cost_inr, 2),
            "baseline_total_kg_co2e": round(obs_co2e, 4),
            "baseline_cost_inr": round(obs_cost, 2),
        },
    }
