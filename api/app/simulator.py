"""Seeded 1-second dairy processing line simulator and fixed regression fixture."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .config_loader import load_equipment_config

BASE_START = datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc)


@dataclass
class SimulatedBatch:
    readings: List[Dict[str, Any]]  # Canonical telemetry ONLY (safe for ingestion & inference)
    ground_truth: List[Dict[str, Any]]  # Evaluation-only machine states & kW (NEVER passed to inference)
    scenario: str
    seed: int
    batch_id: str
    line_id: str
    recipe: str
    is_healthy: bool
    source_type: str = "simulated"


def _draw_kw(rng: np.random.Generator, machine_cfg: Dict[str, Any], state: str) -> float:
    spec = machine_cfg["states_kw"][state]
    if spec["mean"] == 0.0:
        return 0.0
    val = float(rng.normal(spec["mean"], spec["std"]))
    return max(0.05, round(val, 4))


def generate_batch(
    scenario: str = "normal",
    seed: int = 42,
    batch_id: Optional[str] = None,
    recipe: str = "milk_A",
    duration_s: int = 600,
    start_time: Optional[datetime] = None,
    include_ambiguous: bool = True,
    target_packs: int = 100,
) -> SimulatedBatch:
    """Generate a reproducible 1-second batch on line L1.

    Supported scenarios:
    - normal: healthy reference-like dairy batch
    - filler_idle: extended filler idle window (> 60 s) after production stops
    - excess_pasteurizer_steam: same 100 packs and ~same grid kWh as normal, but +33% pasteurizer steam
    - degraded_pump: brief suspected_degraded high draw on pasteurizer pump (for training/eval)
    - fixture_reference: exact noise-free regression fixture (100 packs, 10 grid kWh, 10/30 steam kg, 30 gas kWh)
    - fixture_steam_loss: exact noise-free regression fixture (100 packs, 10 grid kWh, 10/40 steam kg, 37.5 gas kWh)
    """
    if scenario == "fixture_reference":
        return generate_fixed_fixture(is_steam_loss=False, batch_id=batch_id or "FIX-REF-001")
    if scenario == "fixture_steam_loss":
        return generate_fixed_fixture(is_steam_loss=True, batch_id=batch_id or "FIX-LOSS-001")

    equip = load_equipment_config()
    line_id = equip["line_id"]
    bg_cfg = equip["background_load"]
    machines = equip["machines"]

    rng = np.random.default_rng(seed)
    t0 = start_time or BASE_START
    bid = batch_id or f"B-{scenario[:4].upper()}-{seed:04d}"

    # Vary timing slightly across batches so ML cannot memorize fixed timestamps
    jitter = lambda lo, hi: int(rng.integers(lo, hi + 1))

    # --- Mixer schedule (blending with steam jacket) ---
    mix_start = jitter(15, 45)
    mix_dur = jitter(110, 150)
    mix_end = mix_start + mix_dur
    mix_post_idle = jitter(12, 28)

    # --- Pasteurizer pump schedule (overlaps mixer briefly for realistic aggregate overlap!) ---
    pump_start = mix_end - jitter(15, 40)
    pump_dur = jitter(220, 270)
    pump_end = min(duration_s - 40, pump_start + pump_dur)
    pump_idle_lead = jitter(8, 18)

    # --- Filler schedule (cycles of productive + brief indexing + optional long idle) ---
    fill_start = pump_start + jitter(45, 75)
    n_cycles = 10  # calibrated 10 packs/cycle → 100 packs nominal
    cycle_len = jitter(18, 22)
    inter_gap = jitter(4, 7)

    filler_intervals: List[Tuple[int, int, str]] = []
    cur = fill_start
    cycle_ends: List[int] = []
    for c_idx in range(n_cycles):
        c_dur = cycle_len + jitter(-2, 2)
        end = min(duration_s - 20, cur + c_dur)
        if end - cur >= 10:
            filler_intervals.append((cur, end, "productive"))
            cycle_ends.append(end)
        # In filler_idle scenario, pause filler idle for 95 seconds after cycle 4!
        if scenario == "filler_idle" and c_idx == 3:
            idle_end = min(duration_s - 15, end + 95)
            filler_intervals.append((end, idle_end, "idle"))
            cur = idle_end
        else:
            gap_end = min(duration_s - 10, end + inter_gap)
            if c_idx < n_cycles - 1:
                filler_intervals.append((end, gap_end, "idle"))
            cur = gap_end
    # Ensure trailing idle if filler_idle scenario didn't fit a post-cycle pause
    if scenario == "filler_idle" and cycle_ends and cur < duration_s - 65:
        filler_intervals.append((cur, min(duration_s, cur + 85), "idle"))

    # Optional suspected_degraded windows (never hard-coded to alert; machine draws higher kW)
    degraded_pump_win: Optional[Tuple[int, int]] = None
    if scenario == "degraded_pump":
        ds = pump_start + 50
        degraded_pump_win = (ds, min(pump_end, ds + 55))
    elif scenario == "normal" and include_ambiguous and rng.random() < 0.08:
        # Rare short spike in simulated training pool
        ds = pump_start + jitter(40, 120)
        degraded_pump_win = (ds, min(pump_end, ds + jitter(10, 20)))

    # Thermal totals — match realistic dairy ratios
    # Note: for excess_pasteurizer_steam, keep output = target_packs and electrical profile
    # closely matched to a normal batch while increasing pasteurizer steam from ~30 kg to ~40 kg
    # and boiler gas LHV proportionally (30 -> 37.5 kWh at 80% modeled efficiency)!
    if scenario == "excess_pasteurizer_steam":
        mixer_steam_total = 10.0 * float(rng.uniform(0.98, 1.02))
        past_steam_total = 40.0 * float(rng.uniform(0.98, 1.02))
    else:
        mixer_steam_total = 10.0 * float(rng.uniform(0.95, 1.05))
        past_steam_total = 30.0 * float(rng.uniform(0.95, 1.05))

    boiler_eff = 0.80
    delta_h_kwh_per_kg = 2160.0 / 3600.0  # 0.60 kWh_th/kg

    # Pre-compute per-second state arrays
    mixer_states = ["off"] * duration_s
    pump_states = ["off"] * duration_s
    filler_states = ["off"] * duration_s
    filler_cycle_markers = [0] * duration_s

    for t in range(duration_s):
        # Mixer
        if mix_start <= t < mix_end:
            mixer_states[t] = "productive"
        elif mix_end <= t < min(duration_s, mix_end + mix_post_idle):
            mixer_states[t] = "idle"
        # Pump
        if max(0, pump_start - pump_idle_lead) <= t < pump_start:
            pump_states[t] = "idle"
        elif pump_start <= t < pump_end:
            if degraded_pump_win and degraded_pump_win[0] <= t < degraded_pump_win[1]:
                pump_states[t] = "suspected_degraded"
            else:
                pump_states[t] = "productive"

    for s, e, st in filler_intervals:
        for t in range(max(0, s), min(duration_s, e)):
            filler_states[t] = st
        if st == "productive" and 0 <= e - 1 < duration_s:
            filler_cycle_markers[e - 1] = 1

    # Distribute good units evenly across completed productive filler cycles
    packs_per_interval = [0] * duration_s
    n_completed = sum(filler_cycle_markers)
    if n_completed > 0:
        base_packs = target_packs // n_completed
        rem = target_packs % n_completed
        c_seen = 0
        for t in range(duration_s):
            if filler_cycle_markers[t] == 1:
                packs_per_interval[t] = base_packs + (1 if c_seen < rem else 0)
                c_seen += 1

    # Distribute steam smoothly across active thermal windows (with realistic jitter)
    mix_active = [t for t in range(duration_s) if mixer_states[t] in ("productive", "idle")]
    pump_active = [t for t in range(duration_s) if pump_states[t] in ("productive", "suspected_degraded")]
    if not mix_active:
        mix_active = list(range(60, 180))
    if not pump_active:
        pump_active = list(range(150, 420))

    mix_weights = rng.uniform(0.85, 1.15, size=len(mix_active))
    mix_weights /= mix_weights.sum()
    mix_steam_arr = np.zeros(duration_s)
    for idx, t in enumerate(mix_active):
        mix_steam_arr[t] = mixer_steam_total * mix_weights[idx]

    pump_weights = rng.uniform(0.85, 1.15, size=len(pump_active))
    pump_weights /= pump_weights.sum()
    past_steam_arr = np.zeros(duration_s)
    for idx, t in enumerate(pump_active):
        past_steam_arr[t] = past_steam_total * pump_weights[idx]

    # Ambiguous transient spikes on aggregate meter (unknown auxiliary noise)
    ambig_windows: List[Tuple[int, int, float]] = []
    if include_ambiguous:
        for _ in range(3):
            at = jitter(50, duration_s - 40)
            adur = jitter(3, 8)
            ambig_windows.append((at, at + adur, float(rng.uniform(1.0, 2.6))))

    readings: List[Dict[str, Any]] = []
    ground_truth: List[Dict[str, Any]] = []

    for t in range(duration_s):
        ts = (t0 + timedelta(seconds=t)).isoformat().replace("+00:00", "Z")
        bg_kw = max(0.5, float(rng.normal(bg_cfg["nominal_kw"], bg_cfg["noise_std_kw"])))
        m_kw = _draw_kw(rng, machines["mixer"], mixer_states[t])
        p_kw = _draw_kw(rng, machines["pasteurizer_pump"], pump_states[t])
        f_kw = _draw_kw(rng, machines["filler"], filler_states[t])

        extra_kw = 0.0
        for s, e, amp in ambig_windows:
            if s <= t < e:
                extra_kw += amp

        main_kw = round(max(0.0, bg_kw + m_kw + p_kw + f_kw + extra_kw), 4)

        m_stm = round(float(mix_steam_arr[t]), 6)
        p_stm = round(float(past_steam_arr[t]), 6)
        # Boiler gas corresponds to useful heat divided by modeled boiler efficiency
        useful_th = (m_stm + p_stm) * delta_h_kwh_per_kg
        gas_noise = float(rng.uniform(0.99, 1.01)) if useful_th > 0 else 1.0
        gas_lhv = round((useful_th / boiler_eff) * gas_noise, 6)

        readings.append(
            {
                "seq_idx": t,
                "timestamp_utc": ts,
                "dt_s": 1.0,
                "is_gap_before": False,
                "gap_missing_s": 0.0,
                "line_id": line_id,
                "batch_id": bid,
                "recipe": recipe,
                "main_kw": main_kw,
                "gas_kwh_lhv": gas_lhv,
                "mixer_steam_kg": m_stm,
                "pasteurizer_steam_kg": p_stm,
                "good_units_delta": int(packs_per_interval[t]),
            }
        )

        ground_truth.append(
            {
                "seq_idx": t,
                "timestamp_utc": ts,
                "mixer_kw_true": m_kw,
                "mixer_state_true": mixer_states[t],
                "pump_kw_true": p_kw,
                "pump_state_true": pump_states[t],
                "filler_kw_true": f_kw,
                "filler_state_true": filler_states[t],
                "background_kw_true": round(bg_kw, 4),
                "filler_cycles_true": int(filler_cycle_markers[t]),
            }
        )

    return SimulatedBatch(
        readings=readings,
        ground_truth=ground_truth,
        scenario=scenario,
        seed=seed,
        batch_id=bid,
        line_id=line_id,
        recipe=recipe,
        is_healthy=(scenario == "normal"),
        source_type="simulated",
    )


def generate_fixed_fixture(is_steam_loss: bool = False, batch_id: str = "FIX-REF-001") -> SimulatedBatch:
    """Exact deterministic regression fixture matching Section 2 of the build brief.

    Reference:
      100 packs, 10 grid kWh, 10 mixer steam kg, 30 pasteurizer steam kg, 30 gas kWh LHV
      -> delivered heat 24 kWh_th, SEC 0.34 kWh/pack, 13 kg CO2e (130 g/pack), INR 200.
      -> mixer gas 7.5 kWh, pasteurizer gas 22.5 kWh.

    Steam loss:
      100 packs, 10 grid kWh, 10 mixer steam kg, 40 pasteurizer steam kg, 37.5 gas kWh LHV
      -> delivered heat 30 kWh_th, SEC 0.40 kWh/pack, 14.5 kg CO2e (145 g/pack), INR 230.
      -> mixer gas 7.5 kWh, pasteurizer gas 30.0 kWh.
    """
    n = 600  # 10-minute batch at 1s intervals
    # 10 kWh over 600s = 60 kW average main power
    main_kw_const = (10.0 * 3600.0) / n  # 60.0 kW
    mix_steam_total = 10.0
    past_steam_total = 40.0 if is_steam_loss else 30.0
    gas_total = 37.5 if is_steam_loss else 30.0

    readings: List[Dict[str, Any]] = []
    ground_truth: List[Dict[str, Any]] = []

    for t in range(n):
        ts = (BASE_START + timedelta(seconds=t)).isoformat().replace("+00:00", "Z")
        units = 1 if (t % 6 == 5) else 0  # Exactly 100 packs across 600s
        readings.append(
            {
                "seq_idx": t,
                "timestamp_utc": ts,
                "dt_s": 1.0,
                "is_gap_before": False,
                "gap_missing_s": 0.0,
                "line_id": "L1",
                "batch_id": batch_id,
                "recipe": "milk_A",
                "main_kw": round(main_kw_const, 6),
                "gas_kwh_lhv": gas_total / n,
                "mixer_steam_kg": mix_steam_total / n,
                "pasteurizer_steam_kg": past_steam_total / n,
                "good_units_delta": units,
            }
        )
        ground_truth.append(
            {
                "seq_idx": t,
                "timestamp_utc": ts,
                "mixer_kw_true": 18.0,
                "mixer_state_true": "productive",
                "pump_kw_true": 12.0,
                "pump_state_true": "productive",
                "filler_kw_true": 28.0,
                "filler_state_true": "productive",
                "background_kw_true": 2.0,
                "filler_cycles_true": 0,
            }
        )

    return SimulatedBatch(
        readings=readings,
        ground_truth=ground_truth,
        scenario="fixture_steam_loss" if is_steam_loss else "fixture_reference",
        seed=0,
        batch_id=batch_id,
        line_id="L1",
        recipe="milk_A",
        is_healthy=not is_steam_loss,
        source_type="fixture",
    )
