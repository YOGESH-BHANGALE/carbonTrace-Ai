"""Orchestration service connecting simulator, validation, NILM, accounting, ML anomalies, and SQLite."""
from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .accounting import compute_thermal_interval, compute_what_if, summarize_batch
from .anomaly import (
    build_golden_pool_and_train_iforest,
    compute_golden_baseline,
    detect_idle_rule_alerts,
    load_iforest_bundle,
    score_batch_anomaly,
)
from .config_loader import flatten_factors, load_equipment_config
from .db import get_conn, get_latest_config, init_db, utc_now_iso
from .nilm import load_nilm_bundle, infer_batch_nilm, train_and_evaluate_nilm
from .simulator import SimulatedBatch, generate_batch, generate_fixed_fixture
from .validation import ValidatedDataset, parse_canonical_csv


def _now_ts() -> float:
    return datetime.now(timezone.utc).timestamp()


def bootstrap_system() -> Dict[str, Any]:
    """Initialize SQLite schema, train/load models, populate golden batch pool, and seed demo runs."""
    init_db()
    nilm_bundle = load_nilm_bundle()
    nilm_metrics = nilm_bundle.get("metrics") or train_and_evaluate_nilm()

    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO model_registry (model_name, metrics_json, artifact_path, trained_at)
            VALUES (?, ?, ?, ?)
            """,
            ("nilm_random_forest", json.dumps(nilm_metrics), "data/nilm_models.pkl", utc_now_iso()),
        )

        # Build golden batch pool & Isolation Forest if missing
        gb_count = conn.execute("SELECT COUNT(*) AS c FROM golden_batch_history").fetchone()["c"]
        if_bundle = load_iforest_bundle()
        if gb_count < 10 or if_bundle is None:
            res = build_golden_pool_and_train_iforest()
            for row in res["healthy_records"]:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO golden_batch_history
                    (batch_id, line_id, recipe, is_healthy, accepted_packs, grid_kwh,
                     mixer_kwh, pump_kwh, filler_kwh, background_kwh, residual_kwh,
                     mixer_heat_kwh, pasteurizer_heat_kwh, gas_kwh_lhv,
                     gas_mixer_kwh, gas_pasteurizer_kwh, sec_kwh_per_pack,
                     co2e_kg, co2e_g_per_pack, cost_inr, source, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["batch_id"],
                        row["line_id"],
                        row["recipe"],
                        row["is_healthy"],
                        row["accepted_packs"],
                        row["grid_kwh"],
                        row["mixer_kwh"],
                        row["pump_kwh"],
                        row["filler_kwh"],
                        row["background_kwh"],
                        row["residual_kwh"],
                        row["mixer_heat_kwh"],
                        row["pasteurizer_heat_kwh"],
                        row["gas_kwh_lhv"],
                        row["gas_mixer_kwh"],
                        row["gas_pasteurizer_kwh"],
                        row["sec_kwh_per_pack"],
                        row["co2e_kg"],
                        row["co2e_g_per_pack"],
                        row["cost_inr"],
                        row["source"],
                        utc_now_iso(),
                    ),
                )
            conn.execute(
                """
                INSERT OR REPLACE INTO model_registry (model_name, metrics_json, artifact_path, trained_at)
                VALUES (?, ?, ?, ?)
                """,
                ("isolation_forest", json.dumps(res["metrics"]), "data/isolation_forest.pkl", utc_now_iso()),
            )
            if_bundle = res["bundle"]
        else:
            conn.execute(
                """
                INSERT OR REPLACE INTO model_registry (model_name, metrics_json, artifact_path, trained_at)
                VALUES (?, ?, ?, ?)
                """,
                ("isolation_forest", json.dumps(if_bundle["metrics"]), "data/isolation_forest.pkl", utc_now_iso()),
            )

        existing_runs = conn.execute("SELECT COUNT(*) AS c FROM runs").fetchone()["c"]

    # Seed initial demo runs if DB is brand new
    if existing_runs == 0:
        create_simulated_run(scenario="fixture_reference", seed=0, start_at_end=True, run_id="run-fixture-ref")
        create_simulated_run(scenario="fixture_steam_loss", seed=0, start_at_end=True, run_id="run-fixture-loss")
        create_simulated_run(scenario="normal", seed=42, start_at_end=True, run_id="run-demo-normal")
        create_simulated_run(
            scenario="excess_pasteurizer_steam",
            seed=42,
            start_at_end=True,
            run_id="run-demo-steam-loss",
        )
        create_simulated_run(scenario="filler_idle", seed=42, start_at_end=True, run_id="run-demo-filler-idle")

    return {"status": "ready", "nilm_metrics": nilm_metrics}


def _persist_and_process_run(
    readings: List[Dict[str, Any]],
    source_type: str,
    scenario: str,
    seed: Optional[int],
    line_id: str,
    batch_id: str,
    recipe: str,
    replay_speed: float = 20.0,
    auto_play: bool = False,
    start_at_end: bool = True,
    ground_truth: Optional[List[Dict[str, Any]]] = None,
    has_gaps: bool = False,
    gap_count: int = 0,
    missing_thermal_count: int = 0,
    coverage_status: str = "full",
    validation_meta: Optional[Dict[str, Any]] = None,
    run_id_override: Optional[str] = None,
) -> Dict[str, Any]:
    equip = load_equipment_config()
    nilm_bundle = load_nilm_bundle()
    if_bundle = load_iforest_bundle()

    run_id = run_id_override or f"run-{uuid.uuid4().hex[:10]}"
    total_rows = len(readings)
    cursor_idx = max(0, total_rows - 1) if start_at_end else 0
    created_at = utc_now_iso()

    # Run aggregate-only NILM inference — NEVER pass ground_truth or scenario!
    est_rows = infer_batch_nilm(readings, bundle=nilm_bundle, equip_cfg=equip)

    with get_conn() as conn:
        cfg = get_latest_config(conn)
        factors = flatten_factors(cfg)
        delta_h = factors["steam_delta_h"]

        # Enrich interval estimates with thermal accounting
        for e, r in zip(est_rows, readings):
            th = compute_thermal_interval(
                r.get("gas_kwh_lhv"),
                r.get("mixer_steam_kg"),
                r.get("pasteurizer_steam_kg"),
                delta_h,
            )
            e.update(th)

        over_alloc_count = sum(1 for e in est_rows if e["over_allocated_conflict"])
        if missing_thermal_count == 0:
            missing_thermal_count = sum(
                1
                for r in readings
                if r.get("gas_kwh_lhv") is None
                or r.get("mixer_steam_kg") is None
                or r.get("pasteurizer_steam_kg") is None
            )
        if missing_thermal_count == len(readings):
            coverage_status = "incomplete_no_thermal"
        elif missing_thermal_count > 0 or has_gaps:
            coverage_status = "incomplete"
        else:
            coverage_status = "full"

        conn.execute(
            """
            INSERT INTO runs
            (run_id, source_type, scenario, seed, line_id, batch_id, recipe, config_version_id,
             status, cursor_idx, total_rows, is_playing, replay_speed, last_tick_at,
             coverage_status, has_gaps, gap_count, missing_thermal_count, over_allocated_count,
             validation_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                source_type,
                scenario,
                seed,
                line_id,
                batch_id,
                recipe,
                factors["version_id"],
                "playing" if auto_play else ("completed" if start_at_end else "paused"),
                cursor_idx,
                total_rows,
                1 if auto_play else 0,
                replay_speed,
                str(_now_ts()),
                coverage_status,
                1 if has_gaps else 0,
                gap_count,
                missing_thermal_count,
                over_alloc_count,
                json.dumps(validation_meta or {}),
                created_at,
            ),
        )

        # Insert raw readings & capture DB IDs for provenance
        raw_ids: List[int] = []
        raw_source_label = "CANONICAL_CSV_IMPORT" if source_type == "imported" else (
            "FIXED_REGRESSION_FIXTURE" if source_type == "fixture" else "SIMULATED_GENERATOR"
        )
        for r in readings:
            cur = conn.execute(
                """
                INSERT INTO raw_readings
                (run_id, seq_idx, timestamp_utc, dt_s, is_gap_before, gap_missing_s,
                 line_id, batch_id, recipe, main_kw, gas_kwh_lhv,
                 mixer_steam_kg, pasteurizer_steam_kg, good_units_delta, raw_source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    int(r["seq_idx"]),
                    r["timestamp_utc"],
                    float(r.get("dt_s", 1.0)),
                    1 if r.get("is_gap_before") else 0,
                    float(r.get("gap_missing_s", 0.0)),
                    r["line_id"],
                    r["batch_id"],
                    r["recipe"],
                    float(r["main_kw"]),
                    r.get("gas_kwh_lhv"),
                    r.get("mixer_steam_kg"),
                    r.get("pasteurizer_steam_kg"),
                    int(r["good_units_delta"]),
                    raw_source_label,
                ),
            )
            raw_ids.append(int(cur.lastrowid))

        # Insert interval estimates
        est_tuples = []
        for raw_id, e in zip(raw_ids, est_rows):
            est_tuples.append(
                (
                    run_id,
                    int(e["seq_idx"]),
                    raw_id,
                    e["timestamp_utc"],
                    float(e["dt_s"]),
                    e["main_kw"],
                    e["main_kwh"],
                    e["background_kw"],
                    e["background_kwh"],
                    e["mixer_kw"],
                    e["mixer_kwh"],
                    e["mixer_state"],
                    e["mixer_conf"],
                    e["pump_kw"],
                    e["pump_kwh"],
                    e["pump_state"],
                    e["pump_conf"],
                    e["filler_kw"],
                    e["filler_kwh"],
                    e["filler_state"],
                    e["filler_conf"],
                    e["residual_kw"],
                    e["residual_kwh"],
                    1 if e["is_uncertain"] else 0,
                    1 if e["over_allocated_conflict"] else 0,
                    e["allocation_correction_kwh"],
                    e["mixer_heat_kwh"],
                    e["pasteurizer_heat_kwh"],
                    e["total_heat_kwh"],
                    e["gas_mixer_kwh"],
                    e["gas_pasteurizer_kwh"],
                    e["gas_unallocated_kwh"],
                    e["gas_unassigned_thermal_kwh"],
                    e["thermal_coverage"],
                    e["filler_cycle_completed"],
                )
            )
        conn.executemany(
            """
            INSERT INTO interval_estimates
            (run_id, seq_idx, raw_reading_id, timestamp_utc, dt_s,
             main_kw, main_kwh, background_kw, background_kwh,
             mixer_kw, mixer_kwh, mixer_state, mixer_conf,
             pump_kw, pump_kwh, pump_state, pump_conf,
             filler_kw, filler_kwh, filler_state, filler_conf,
             residual_kw, residual_kwh, is_uncertain,
             over_allocated_conflict, allocation_correction_kwh,
             mixer_heat_kwh, pasteurizer_heat_kwh, total_heat_kwh,
             gas_mixer_kwh, gas_pasteurizer_kwh, gas_unallocated_kwh,
             gas_unassigned_thermal_kwh, thermal_coverage, filler_cycle_completed)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            est_tuples,
        )

        # Save separate evaluation ground truth if provided (NEVER read by inference)
        if ground_truth:
            gt_tuples = [
                (
                    run_id,
                    int(g["seq_idx"]),
                    g["timestamp_utc"],
                    g["mixer_kw_true"],
                    g["mixer_state_true"],
                    g["pump_kw_true"],
                    g["pump_state_true"],
                    g["filler_kw_true"],
                    g["filler_state_true"],
                    g["background_kw_true"],
                    int(g.get("filler_cycles_true", 0)),
                )
                for g in ground_truth
            ]
            conn.executemany(
                """
                INSERT INTO eval_ground_truth
                (run_id, seq_idx, timestamp_utc, mixer_kw_true, mixer_state_true,
                 pump_kw_true, pump_state_true, filler_kw_true, filler_state_true,
                 background_kw_true, filler_cycles_true)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """,
                gt_tuples,
            )

        # Full-batch accounting ledger & alerts persisted in SQLite
        summary = summarize_batch(
            readings,
            est_rows,
            factors,
            batch_id=batch_id,
            input_ids=raw_ids,
            coverage_status_override=coverage_status,
        )
        ledger_tuples = [
            (
                run_id,
                lr["batch_id"],
                lr["stage"],
                lr["scope_type"],
                lr["metric_name"],
                lr["value"],
                lr["unit"],
                json.dumps(lr["input_ids"]),
                lr["rule_id"],
                lr["factor_id"],
                lr["source"],
                lr["applicable_date"],
                lr["coverage_status"],
                lr["measurement_status"],
                lr["notes"],
                created_at,
            )
            for lr in summary["ledger_rows"]
        ]
        conn.executemany(
            """
            INSERT INTO process_ledger
            (run_id, batch_id, stage, scope_type, metric_name, value, unit,
             input_ids_json, rule_id, factor_id, source, applicable_date,
             coverage_status, measurement_status, notes, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            ledger_tuples,
        )

        # Persist deterministic timed idle RULE alerts
        rule_alerts, _ = detect_idle_rule_alerts(est_rows, factors, equip_cfg=equip)
        for al in rule_alerts:
            conn.execute(
                """
                INSERT INTO alerts
                (run_id, alert_type, code, severity, stage, title, message, recommendation,
                 triggered_at_seq, triggered_at_ts, metrics_json, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    run_id,
                    al["alert_type"],
                    al["code"],
                    al["severity"],
                    al["stage"],
                    al["title"],
                    al["message"],
                    al["recommendation"],
                    al["triggered_at_seq"],
                    al["triggered_at_ts"],
                    json.dumps(al["metrics"]),
                    created_at,
                ),
            )

        # Persist ML Isolation Forest anomaly alert for completed comparable batches
        history_rows = [dict(r) for r in conn.execute("SELECT * FROM golden_batch_history").fetchall()]
        baseline = compute_golden_baseline(history_rows, line_id, recipe, summary["accepted_packs"])
        if source_type != "fixture":
            anom = score_batch_anomaly(summary, baseline, if_bundle, factors)
            if anom and anom["is_anomaly"]:
                top_delta = anom["largest_deltas"][0]
                rec = (
                    "Inspect steam traps, valve leakage, and condensate return line on pasteurizer header."
                    if top_delta["stage"] == "pasteurization" and top_delta["delta_heat_kwh"] > 1.0
                    else "Inspect top-ranked stage energy profile against Golden Batch median."
                )
                conn.execute(
                    """
                    INSERT INTO alerts
                    (run_id, alert_type, code, severity, stage, title, message, recommendation,
                     triggered_at_seq, triggered_at_ts, metrics_json, created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        run_id,
                        "ML",
                        "ML_IFOREST_BATCH_ANOMALY",
                        "critical",
                        top_delta["stage"],
                        f"ML Batch Anomaly Detected ({top_delta['label']} +{top_delta['delta_co2e_kg']:.2f} kg CO2e)",
                        (
                            f"Isolation Forest score {anom['anomaly_score']:.4f} fell below calibrated "
                            f"threshold {anom['threshold']:.4f}. Largest measured delta: {top_delta['label']}."
                        ),
                        rec,
                        total_rows - 1,
                        readings[-1]["timestamp_utc"],
                        json.dumps(anom),
                        created_at,
                    ),
                )

    return {"run_id": run_id, "scenario": scenario, "batch_id": batch_id, "total_rows": total_rows}


def create_simulated_run(
    scenario: str = "excess_pasteurizer_steam",
    seed: int = 42,
    replay_speed: float = 20.0,
    auto_play: bool = False,
    start_at_end: bool = True,
    batch_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    batch: SimulatedBatch = generate_batch(scenario=scenario, seed=seed, batch_id=batch_id)
    return _persist_and_process_run(
        readings=batch.readings,
        source_type=batch.source_type,
        scenario=batch.scenario,
        seed=batch.seed,
        line_id=batch.line_id,
        batch_id=batch.batch_id,
        recipe=batch.recipe,
        replay_speed=replay_speed,
        auto_play=auto_play,
        start_at_end=start_at_end,
        ground_truth=batch.ground_truth,
        run_id_override=run_id,
    )


def import_canonical_csv_run(csv_text: str, filename: str = "upload.csv") -> Dict[str, Any]:
    ds: ValidatedDataset = parse_canonical_csv(csv_text)
    meta = {
        "filename": filename,
        "rows_accepted": len(ds.rows),
        "has_gaps": ds.has_gaps,
        "gap_count": ds.gap_count,
        "gap_details": ds.gap_details,
        "missing_thermal_count": ds.missing_thermal_count,
        "warnings": ds.warnings,
    }
    res = _persist_and_process_run(
        readings=ds.rows,
        source_type="imported",
        scenario="csv_import",
        seed=None,
        line_id=ds.line_id,
        batch_id=ds.batch_id,
        recipe=ds.recipe,
        replay_speed=20.0,
        auto_play=False,
        start_at_end=True,
        ground_truth=None,
        has_gaps=ds.has_gaps,
        gap_count=ds.gap_count,
        missing_thermal_count=ds.missing_thermal_count,
        coverage_status=ds.coverage_status,
        validation_meta=meta,
    )
    res["validation"] = meta
    return res


def control_run(
    run_id: str,
    action: str,
    step_seconds: int = 1,
    cursor_idx: Optional[int] = None,
    replay_speed: Optional[float] = None,
) -> Dict[str, Any]:
    with get_conn() as conn:
        run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if not run:
            raise KeyError(f"Run '{run_id}' not found.")
        cur = int(run["cursor_idx"])
        total = int(run["total_rows"])
        playing = bool(run["is_playing"])
        speed = float(run["replay_speed"])

        if action == "play":
            if cur >= total - 1:
                cur = 0
            playing = True
        elif action == "pause":
            playing = False
        elif action == "step":
            playing = False
            cur = min(total - 1, cur + step_seconds)
        elif action == "seek":
            if cursor_idx is not None:
                cur = max(0, min(total - 1, cursor_idx))
        elif action == "speed":
            if replay_speed is not None:
                speed = max(0.5, min(120.0, replay_speed))

        status = "playing" if playing else ("completed" if cur >= total - 1 else "paused")
        conn.execute(
            """
            UPDATE runs SET cursor_idx = ?, is_playing = ?, replay_speed = ?, status = ?, last_tick_at = ?
            WHERE run_id = ?
            """,
            (cur, 1 if playing else 0, speed, status, str(_now_ts()), run_id),
        )
    return {"run_id": run_id, "cursor_idx": cur, "is_playing": playing, "replay_speed": speed, "status": status}


def _advance_cursor_if_playing(conn, run_row) -> int:
    cur = int(run_row["cursor_idx"])
    total = int(run_row["total_rows"])
    if not run_row["is_playing"]:
        return cur
    now = _now_ts()
    last = float(run_row["last_tick_at"] or now)
    elapsed = max(0.0, now - last)
    speed = float(run_row["replay_speed"] or 20.0)
    advance = int(elapsed * speed)
    if advance <= 0:
        return cur
    new_cur = min(total - 1, cur + advance)
    playing = 0 if new_cur >= total - 1 else 1
    status = "completed" if new_cur >= total - 1 else "playing"
    conn.execute(
        "UPDATE runs SET cursor_idx = ?, is_playing = ?, status = ?, last_tick_at = ? WHERE run_id = ?",
        (new_cur, playing, status, str(now), run_row["run_id"]),
    )
    return new_cur


def get_run_snapshot(run_id: str) -> Dict[str, Any]:
    equip = load_equipment_config()
    if_bundle = load_iforest_bundle()

    with get_conn() as conn:
        run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if not run:
            raise KeyError(f"Run '{run_id}' not found.")

        cursor_idx = _advance_cursor_if_playing(conn, run)
        # Re-read updated run status
        run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        cfg = get_latest_config(conn, run["config_version_id"])
        factors = flatten_factors(cfg)

        raw_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM raw_readings WHERE run_id = ? AND seq_idx <= ? ORDER BY seq_idx ASC",
                (run_id, cursor_idx),
            ).fetchall()
        ]
        est_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM interval_estimates WHERE run_id = ? AND seq_idx <= ? ORDER BY seq_idx ASC",
                (run_id, cursor_idx),
            ).fetchall()
        ]
        history_rows = [dict(r) for r in conn.execute("SELECT * FROM golden_batch_history").fetchall()]
        what_ifs = [
            {
                "what_if_id": w["what_if_id"],
                "record_status": w["record_status"],
                "mode": w["mode"],
                "recovery_pct": w["recovery_pct"],
                "idle_reduction_pct": w["idle_reduction_pct"],
                "assumptions": json.loads(w["assumptions_json"]),
                "results": json.loads(w["results_json"]),
                "created_at": w["created_at"],
            }
            for w in conn.execute(
                "SELECT * FROM what_if_scenarios WHERE run_id = ? ORDER BY created_at DESC LIMIT 10",
                (run_id,),
            ).fetchall()
        ]

    # Compute live accounting summary up to cursor
    summary = summarize_batch(
        raw_rows,
        est_rows,
        factors,
        batch_id=run["batch_id"],
        input_ids=[int(r["id"]) for r in raw_rows],
        coverage_status_override=run["coverage_status"] if cursor_idx == int(run["total_rows"]) - 1 else None,
    )

    is_complete = cursor_idx >= int(run["total_rows"]) - 1

    # Golden baseline: match against healthy pool (use target 100 packs when mid-replay so reference line exists!)
    target_for_baseline = summary["accepted_packs"] if is_complete and summary["accepted_packs"] > 0 else 100
    baseline = compute_golden_baseline(history_rows, run["line_id"], run["recipe"], target_for_baseline)

    # Live RULE alerts up to cursor
    rule_alerts, excess_filler_idle_kwh = detect_idle_rule_alerts(est_rows, factors, equip_cfg=equip)
    active_alerts = list(rule_alerts)

    # ML Isolation Forest anomaly score (ONLY when batch is completed & comparable!)
    ml_anomaly = None
    if is_complete:
        ml_anomaly = score_batch_anomaly(summary, baseline, if_bundle, factors)
        if ml_anomaly and ml_anomaly["is_anomaly"]:
            top_d = ml_anomaly["largest_deltas"][0]
            active_alerts.append(
                {
                    "alert_type": "ML",
                    "code": "ML_IFOREST_BATCH_ANOMALY",
                    "severity": "critical",
                    "stage": top_d["stage"],
                    "title": f"ML Anomaly Score {ml_anomaly['anomaly_score']:.3f} (< {ml_anomaly['threshold']:.3f})",
                    "message": (
                        f"Isolation Forest flagged this completed batch vs {baseline.get('matched_count', 0)} healthy "
                        f"reference batches. Largest delta: {top_d['label']} ({top_d['delta_co2e_kg']:+.2f} kg CO2e)."
                    ),
                    "recommendation": (
                        "Inspect steam traps, isolation valves, and condensate return on the pasteurizer branch."
                        if top_d["stage"] == "pasteurization" and top_d["delta_heat_kwh"] > 1.0
                        else "Inspect equipment load profile and thermal demand against Golden Batch median."
                    ),
                    "triggered_at_seq": cursor_idx,
                    "triggered_at_ts": est_rows[-1]["timestamp_utc"] if est_rows else None,
                    "metrics": ml_anomaly,
                }
            )

    # Rank stages by excess kg CO2e vs baseline reference
    stage_rankings: List[Dict[str, Any]] = []
    if baseline.get("status") == "available":
        ref_map = {
            "pasteurization": {
                "co2e": baseline["pump_kwh"] * factors["grid_ef"] + baseline["gas_pasteurizer_kwh"] * factors["gas_ef"],
                "heat": baseline["pasteurizer_heat_kwh"],
                "grid": baseline["pump_kwh"],
                "action": "Inspect steam traps, heat exchanger fouling, and condensate return loop. (Do not lower food-safety pasteurization temperature.)",
            },
            "mixing": {
                "co2e": baseline["mixer_kwh"] * factors["grid_ef"] + baseline["gas_mixer_kwh"] * factors["gas_ef"],
                "heat": baseline["mixer_heat_kwh"],
                "grid": baseline["mixer_kwh"],
                "action": "Verify jacket steam valve seating and agitator idle hold duration between batches.",
            },
            "packaging": {
                "co2e": baseline["filler_kwh"] * factors["grid_ef"],
                "heat": 0.0,
                "grid": baseline["filler_kwh"],
                "action": "Review waiting time and upstream buffer staging between filler cycles to cut idle draw.",
            },
        }
        for st in summary["stages"]:
            key = st["stage"]
            if key not in ref_map:
                continue
            ref = ref_map[key]
            excess_co2e = st["total_kg_co2e"] - ref["co2e"]
            excess_heat = (st["useful_heat_kwh"] or 0.0) - ref["heat"]
            excess_grid = st["grid_kwh"] - ref["grid"]
            excess_cost = (
                excess_grid * factors["grid_tariff"]
                + ((st["gas_allocated_kwh"] - (
                    baseline["gas_pasteurizer_kwh"] if key == "pasteurization" else (
                        baseline["gas_mixer_kwh"] if key == "mixing" else 0.0
                    )
                )) * factors["gas_tariff"])
            )
            stage_rankings.append(
                {
                    "stage": key,
                    "display_name": st["display_name"],
                    "actual_kg_co2e": round(st["total_kg_co2e"], 4),
                    "reference_kg_co2e": round(ref["co2e"], 4),
                    "excess_kg_co2e": round(excess_co2e, 4),
                    "excess_heat_kwh": round(excess_heat, 4),
                    "excess_grid_kwh": round(excess_grid, 4),
                    "excess_cost_inr": round(excess_cost, 2),
                    "advisory_action": ref["action"],
                    "status": "elevated" if excess_co2e > 0.15 else ("normal" if excess_co2e > -0.15 else "below_ref"),
                }
            )
        stage_rankings.sort(key=lambda x: x["excess_kg_co2e"], reverse=True)

    # Latest point for live equipment schematic
    latest = est_rows[-1] if est_rows else {}
    latest_raw = raw_rows[-1] if raw_rows else {}
    filler_cycles_so_far = int(sum(int(e["filler_cycle_completed"]) for e in est_rows))
    uncertain_count = int(sum(1 for e in est_rows if e["is_uncertain"]))

    # Downsample chart series lightly if > 300 pts (stride 2) to keep Recharts ultra-crisp & fast
    stride = 1 if len(est_rows) <= 300 else 2
    series = []
    for idx in range(0, len(est_rows), stride):
        e = est_rows[idx]
        r = raw_rows[idx]
        series.append(
            {
                "t": int(e["seq_idx"]),
                "ts": e["timestamp_utc"][11:19],
                "main_kw": round(float(e["main_kw"]), 3),
                "background_kw": round(float(e["background_kw"]), 3),
                "mixer_kw": round(float(e["mixer_kw"]), 3),
                "pump_kw": round(float(e["pump_kw"]), 3),
                "filler_kw": round(float(e["filler_kw"]), 3),
                "residual_kw": round(float(e["residual_kw"]), 3),
                "mixer_state": e["mixer_state"],
                "pump_state": e["pump_state"],
                "filler_state": e["filler_state"],
                "is_uncertain": bool(e["is_uncertain"]),
                "conflict": bool(e["over_allocated_conflict"]),
                "is_gap": bool(r["is_gap_before"]),
                "mixer_heat_kw_th": None if e["mixer_heat_kwh"] is None else round(float(e["mixer_heat_kwh"]) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "past_heat_kw_th": None if e["pasteurizer_heat_kwh"] is None else round(float(e["pasteurizer_heat_kwh"]) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "gas_mixer_kw": None if e["gas_mixer_kwh"] is None else round(float(e["gas_mixer_kwh"]) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "gas_past_kw": None if e["gas_pasteurizer_kwh"] is None else round(float(e["gas_pasteurizer_kwh"]) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "gas_unalloc_kw": None if (e["gas_unallocated_kwh"] is None and e["gas_unassigned_thermal_kwh"] is None) else round(((e["gas_unallocated_kwh"] or 0.0) + (e["gas_unassigned_thermal_kwh"] or 0.0)) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "good_units": int(r["good_units_delta"]),
            }
        )
    # Ensure last exact tick is always included
    if est_rows and series and series[-1]["t"] != int(est_rows[-1]["seq_idx"]):
        e = est_rows[-1]
        r = raw_rows[-1]
        series.append(
            {
                "t": int(e["seq_idx"]),
                "ts": e["timestamp_utc"][11:19],
                "main_kw": round(float(e["main_kw"]), 3),
                "background_kw": round(float(e["background_kw"]), 3),
                "mixer_kw": round(float(e["mixer_kw"]), 3),
                "pump_kw": round(float(e["pump_kw"]), 3),
                "filler_kw": round(float(e["filler_kw"]), 3),
                "residual_kw": round(float(e["residual_kw"]), 3),
                "mixer_state": e["mixer_state"],
                "pump_state": e["pump_state"],
                "filler_state": e["filler_state"],
                "is_uncertain": bool(e["is_uncertain"]),
                "conflict": bool(e["over_allocated_conflict"]),
                "is_gap": bool(r["is_gap_before"]),
                "mixer_heat_kw_th": None if e["mixer_heat_kwh"] is None else round(float(e["mixer_heat_kwh"]) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "past_heat_kw_th": None if e["pasteurizer_heat_kwh"] is None else round(float(e["pasteurizer_heat_kwh"]) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "gas_mixer_kw": None if e["gas_mixer_kwh"] is None else round(float(e["gas_mixer_kwh"]) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "gas_past_kw": None if e["gas_pasteurizer_kwh"] is None else round(float(e["gas_pasteurizer_kwh"]) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "gas_unalloc_kw": None if (e["gas_unallocated_kwh"] is None and e["gas_unassigned_thermal_kwh"] is None) else round(((e["gas_unallocated_kwh"] or 0.0) + (e["gas_unassigned_thermal_kwh"] or 0.0)) * 3600.0 / max(1.0, float(e["dt_s"])), 3),
                "good_units": int(r["good_units_delta"]),
            }
        )

    # Deltas vs Golden Batch baseline
    deltas = None
    if is_complete and baseline.get("status") == "available" and summary["accepted_packs"] > 0:
        deltas = {
            "accepted_packs": summary["accepted_packs"] - baseline["accepted_packs"],
            "grid_kwh": round(summary["grid_kwh"] - baseline["grid_kwh"], 3),
            "heat_kwh": None if summary["total_heat_kwh"] is None else round(summary["total_heat_kwh"] - baseline["total_heat_kwh"], 3),
            "co2e_g_per_pack": None if summary["co2e_g_per_pack"] is None else round(summary["co2e_g_per_pack"] - baseline["co2e_g_per_pack"], 2),
            "cost_inr": round(summary["total_cost_inr"] - baseline["cost_inr"], 2),
            "sec_kwh_per_pack": None if summary["sec_kwh_per_pack"] is None else round(summary["sec_kwh_per_pack"] - baseline["sec_kwh_per_pack"], 4),
            "co2e_kg": round(summary["total_kg_co2e"] - baseline["co2e_kg"], 3),
        }

    # Drop massive ledger_rows from live snapshot (served cleanly via stages + evidence.csv)
    summary_slim = {k: v for k, v in summary.items() if k != "ledger_rows"}

    return {
        "data_label": "SIMULATED" if run["source_type"] != "imported" else "IMPORTED_CSV",
        "advisory_only": True,
        "run": {
            "run_id": run["run_id"],
            "source_type": run["source_type"],
            "scenario": run["scenario"],
            "seed": run["seed"],
            "line_id": run["line_id"],
            "batch_id": run["batch_id"],
            "recipe": run["recipe"],
            "status": run["status"],
            "is_playing": bool(run["is_playing"]),
            "replay_speed": float(run["replay_speed"]),
            "cursor_idx": cursor_idx,
            "total_rows": int(run["total_rows"]),
            "is_complete": is_complete,
            "coverage_status": run["coverage_status"],
            "has_gaps": bool(run["has_gaps"]),
            "gap_count": int(run["gap_count"]),
            "missing_thermal_count": int(run["missing_thermal_count"]),
            "over_allocated_count": int(run["over_allocated_count"]),
            "config_version_id": run["config_version_id"],
            "validation": json.loads(run["validation_json"] or "{}"),
            "created_at": run["created_at"],
        },
        "kpis": summary_slim,
        "baseline": baseline,
        "deltas_vs_baseline": deltas,
        "live_equipment": {
            "timestamp_utc": latest.get("timestamp_utc"),
            "main_kw": round(float(latest.get("main_kw", 0.0)), 3),
            "background_kw": round(float(latest.get("background_kw", 0.0)), 3),
            "residual_kw": round(float(latest.get("residual_kw", 0.0)), 3),
            "mixer": {
                "kw": round(float(latest.get("mixer_kw", 0.0)), 3),
                "state": latest.get("mixer_state", "off"),
                "confidence": round(float(latest.get("mixer_conf", 0.0)), 3),
                "steam_kg_s": latest_raw.get("mixer_steam_kg"),
            },
            "pasteurizer_pump": {
                "kw": round(float(latest.get("pump_kw", 0.0)), 3),
                "state": latest.get("pump_state", "off"),
                "confidence": round(float(latest.get("pump_conf", 0.0)), 3),
                "steam_kg_s": latest_raw.get("pasteurizer_steam_kg"),
            },
            "filler": {
                "kw": round(float(latest.get("filler_kw", 0.0)), 3),
                "state": latest.get("filler_state", "off"),
                "confidence": round(float(latest.get("filler_conf", 0.0)), 3),
                "cycles_detected": filler_cycles_so_far,
                "calibrated_packs_est": filler_cycles_so_far * int(equip["machines"]["filler"]["cycle_detection"]["calibrated_packs_per_cycle"]),
            },
            "uncertain_intervals": uncertain_count,
            "uncertain_pct": round((uncertain_count / max(1, len(est_rows))) * 100.0, 2),
            "excess_filler_idle_kwh": excess_filler_idle_kwh,
        },
        "series": series,
        "stage_rankings": stage_rankings,
        "alerts": active_alerts,
        "ml_anomaly": ml_anomaly,
        "what_if_history": what_ifs,
        "factors": factors,
    }


def run_what_if(
    run_id: str,
    recovery_pct: float,
    idle_reduction_pct: float = 0.0,
    reference_pasteurizer_steam_kg: Optional[float] = None,
    mode: str = "steam_recovery",
) -> Dict[str, Any]:
    snap = get_run_snapshot(run_id)
    observed = snap["kpis"]
    factors = snap["factors"]
    baseline = snap["baseline"]
    excess_filler_idle_kwh = float(snap["live_equipment"]["excess_filler_idle_kwh"])

    # Determine reference pasteurizer steam kg
    if reference_pasteurizer_steam_kg is not None:
        ref_past_steam = reference_pasteurizer_steam_kg
    elif snap["run"]["source_type"] == "fixture":
        ref_past_steam = 30.0
    elif baseline.get("status") == "available":
        ref_past_steam = float(baseline["pasteurizer_steam_kg"])
    else:
        ref_past_steam = 30.0

    calc = compute_what_if(
        observed_summary=observed,
        reference_pasteurizer_steam_kg=ref_past_steam,
        recovery_pct=recovery_pct,
        factors=factors,
        idle_reduction_pct=idle_reduction_pct,
        excess_filler_idle_kwh=excess_filler_idle_kwh,
    )

    what_if_id = f"wi-{uuid.uuid4().hex[:10]}"
    created_at = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO what_if_scenarios
            (what_if_id, run_id, record_status, mode, recovery_pct, idle_reduction_pct,
             assumptions_json, results_json, created_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                what_if_id,
                run_id,
                "HYPOTHETICAL",
                mode,
                recovery_pct,
                idle_reduction_pct,
                json.dumps(calc["assumptions"]),
                json.dumps(calc["results"]),
                created_at,
            ),
        )

    return {
        "what_if_id": what_if_id,
        "run_id": run_id,
        "mode": mode,
        "created_at": created_at,
        **calc,
    }


def list_runs() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT run_id, source_type, scenario, seed, line_id, batch_id, recipe,
                   status, cursor_idx, total_rows, coverage_status, has_gaps, gap_count,
                   missing_thermal_count, over_allocated_count, config_version_id, created_at
            FROM runs
            ORDER BY created_at DESC, rowid DESC
            LIMIT 40
            """
        ).fetchall()
    return [dict(r) for r in rows]


def build_evidence_csv(run_id: str) -> str:
    """Export complete auditable evidence ledger, assumptions, residuals, alerts, and what-if rows."""
    with get_conn() as conn:
        run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if not run:
            raise KeyError(f"Run '{run_id}' not found.")
        cfg = get_latest_config(conn, run["config_version_id"])
        ledger = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM process_ledger WHERE run_id = ? ORDER BY id ASC", (run_id,)
            ).fetchall()
        ]
        alerts = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM alerts WHERE run_id = ? ORDER BY id ASC", (run_id,)
            ).fetchall()
        ]
        what_ifs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM what_if_scenarios WHERE run_id = ? ORDER BY created_at DESC", (run_id,)
            ).fetchall()
        ]

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "record_type",
        "record_status",
        "run_id",
        "source_type",
        "scenario",
        "batch_id",
        "stage",
        "scope_type",
        "metric_name",
        "value",
        "unit",
        "rule_id",
        "factor_id",
        "source",
        "applicable_date",
        "coverage_status",
        "measurement_status",
        "input_ids",
        "notes",
    ])

    factors = flatten_factors(cfg)
    # Write config assumptions header rows
    for k, v, unit, fid in [
        ("grid_emission_factor", factors["grid_ef"], "kg_CO2e_per_kWh", factors["grid_ef_id"]),
        ("gas_emission_factor", factors["gas_ef"], "kg_CO2e_per_kWh_LHV", factors["gas_ef_id"]),
        ("grid_tariff", factors["grid_tariff"], "INR_per_kWh", factors["grid_tariff_id"]),
        ("gas_tariff", factors["gas_tariff"], "INR_per_kWh_LHV", factors["gas_tariff_id"]),
        ("steam_delta_h_kj_per_kg", factors["steam_delta_h"], "kJ_per_kg", factors["steam_delta_h_id"]),
        ("boiler_efficiency", factors["boiler_efficiency"], "fraction", factors["boiler_efficiency_id"]),
    ]:
        writer.writerow([
            "ASSUMPTION",
            "ILLUSTRATIVE_TEST_ASSUMPTION",
            run_id,
            run["source_type"],
            run["scenario"],
            run["batch_id"],
            "config",
            "assumption",
            k,
            v,
            unit,
            "CONFIG-VERSIONED",
            fid,
            factors["source"],
            factors["applicable_date"],
            run["coverage_status"],
            "configured",
            "[]",
            cfg.get("disclaimer", ""),
        ])

    for lr in ledger:
        writer.writerow([
            "LEDGER",
            "OBSERVED_SIMULATED" if run["source_type"] != "imported" else "OBSERVED_IMPORTED",
            run_id,
            run["source_type"],
            run["scenario"],
            lr["batch_id"],
            lr["stage"],
            lr["scope_type"],
            lr["metric_name"],
            lr["value"],
            lr["unit"],
            lr["rule_id"],
            lr["factor_id"],
            lr["source"],
            lr["applicable_date"],
            lr["coverage_status"],
            lr["measurement_status"],
            lr["input_ids_json"],
            lr["notes"],
        ])

    for al in alerts:
        writer.writerow([
            "ALERT",
            al["alert_type"],
            run_id,
            run["source_type"],
            run["scenario"],
            run["batch_id"],
            al["stage"] or "",
            al["alert_type"],
            al["code"],
            al["severity"],
            "",
            al["code"],
            "",
            "CarbonTrace AI",
            factors["applicable_date"],
            run["coverage_status"],
            "rule_or_ml_output",
            "[]",
            f"{al['title']} | {al['recommendation']}",
        ])

    for wi in what_ifs:
        res = json.loads(wi["results_json"])
        for mname, unit in [
            ("recovered_steam_kg", "kg"),
            ("recovered_heat_kwh", "kWh_th"),
            ("gas_saved_kwh_lhv", "kWh_LHV"),
            ("co2e_saved_kg", "kg_CO2e"),
            ("cost_saved_inr", "INR"),
            ("projected_total_kg_co2e", "kg_CO2e"),
            ("projected_cost_inr", "INR"),
        ]:
            writer.writerow([
                "WHAT_IF",
                "HYPOTHETICAL",
                run_id,
                run["source_type"],
                run["scenario"],
                run["batch_id"],
                "pasteurization",
                "hypothetical_sandbox",
                mname,
                res.get(mname),
                unit,
                f"WHATIF-RECOVERY-{wi['recovery_pct']}PCT",
                factors["version_id"],
                "Hypothetical sandbox (does not overwrite observed run)",
                factors["applicable_date"],
                run["coverage_status"],
                "hypothetical",
                "[]",
                wi["assumptions_json"],
            ])

    return buf.getvalue()


def verify_fixed_fixture() -> Dict[str, Any]:
    """Run exact fixed regression fixture (Reference vs Steam Loss vs 50% vs 100% recovery)."""
    with get_conn() as conn:
        cfg = get_latest_config(conn)
    factors = flatten_factors(cfg)
    delta_h = factors["steam_delta_h"]

    def _run_fixture(is_loss: bool, bid: str) -> Dict[str, Any]:
        b = generate_fixed_fixture(is_steam_loss=is_loss, batch_id=bid)
        ests = []
        for r in b.readings:
            kwh = r["main_kw"] * r["dt_s"] / 3600.0
            th = compute_thermal_interval(
                r["gas_kwh_lhv"], r["mixer_steam_kg"], r["pasteurizer_steam_kg"], delta_h
            )
            ests.append(
                {
                    "seq_idx": r["seq_idx"],
                    "main_kwh": kwh,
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
        return summarize_batch(b.readings, ests, factors, batch_id=bid)

    ref = _run_fixture(False, "FIX-REF-001")
    loss = _run_fixture(True, "FIX-LOSS-001")
    rec_50 = compute_what_if(loss, reference_pasteurizer_steam_kg=30.0, recovery_pct=50.0, factors=factors)
    rec_100 = compute_what_if(loss, reference_pasteurizer_steam_kg=30.0, recovery_pct=100.0, factors=factors)

    return {
        "disclaimer": cfg.get("disclaimer"),
        "factors": {
            "grid_ef": factors["grid_ef"],
            "gas_ef": factors["gas_ef"],
            "grid_tariff": factors["grid_tariff"],
            "gas_tariff": factors["gas_tariff"],
            "steam_delta_h_kj_per_kg": factors["steam_delta_h"],
            "boiler_efficiency": factors["boiler_efficiency"],
        },
        "reference": {k: v for k, v in ref.items() if k != "ledger_rows"},
        "steam_loss": {k: v for k, v in loss.items() if k != "ledger_rows"},
        "recovery_50": rec_50,
        "recovery_100": rec_100,
    }


def get_model_metrics() -> Dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM model_registry").fetchall()
        gb_count = conn.execute("SELECT COUNT(*) AS c FROM golden_batch_history WHERE is_healthy = 1").fetchone()["c"]
    out: Dict[str, Any] = {"golden_batch_pool_size": gb_count}
    for r in rows:
        out[r["model_name"]] = {
            "metrics": json.loads(r["metrics_json"]),
            "trained_at": r["trained_at"],
            "artifact_path": r["artifact_path"],
        }
    return out


def update_factors_version(payload: Dict[str, Any]) -> Dict[str, Any]:
    with get_conn() as conn:
        base_cfg = get_latest_config(conn)
        ver_id = f"v-{uuid.uuid4().hex[:8]}-{utc_now_iso()[:10]}"
        new_cfg = json.loads(json.dumps(base_cfg))
        new_cfg["version_id"] = ver_id
        new_cfg["status"] = "USER_ILLUSTRATIVE_ASSUMPTION"
        new_cfg["applicable_date"] = utc_now_iso()[:10]
        new_cfg["grid_emission_factor"]["value"] = float(payload["grid_ef"])
        new_cfg["gas_emission_factor"]["value"] = float(payload["gas_ef"])
        new_cfg["grid_tariff"]["value"] = float(payload["grid_tariff"])
        new_cfg["gas_tariff"]["value"] = float(payload["gas_tariff"])
        new_cfg["steam_delta_h_kj_per_kg"]["value"] = float(payload["steam_delta_h_kj_per_kg"])
        new_cfg["boiler_efficiency"]["value"] = float(payload["boiler_efficiency"])
        conn.execute(
            """
            INSERT INTO config_versions (version_id, config_json, applicable_date, status, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                ver_id,
                json.dumps(new_cfg),
                new_cfg["applicable_date"],
                new_cfg["status"],
                payload.get("notes", ""),
                utc_now_iso(),
            ),
        )
    return new_cfg


def generate_sample_csv(scenario: str = "excess_pasteurizer_steam", seed: int = 77) -> str:
    b = generate_batch(scenario=scenario, seed=seed, batch_id=f"CSV-{scenario[:4].upper()}-{seed}")
    buf = io.StringIO()
    cols = [
        "timestamp_utc",
        "line_id",
        "batch_id",
        "recipe",
        "main_kw",
        "gas_kwh_lhv",
        "mixer_steam_kg",
        "pasteurizer_steam_kg",
        "good_units_delta",
    ]
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for r in b.readings:
        w.writerow({c: r[c] for c in cols})
    return buf.getvalue()
