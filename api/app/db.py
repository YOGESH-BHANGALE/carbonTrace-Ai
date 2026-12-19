"""SQLite database schema and connection management for CarbonTrace AI."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

from .config_loader import DATA_DIR, load_default_factors

DEFAULT_DB_PATH = DATA_DIR / "carbontrace.db"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS config_versions (
    version_id TEXT PRIMARY KEY,
    config_json TEXT NOT NULL,
    applicable_date TEXT NOT NULL,
    status TEXT NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    source_type TEXT NOT NULL CHECK(source_type IN ('simulated','imported','fixture')),
    scenario TEXT NOT NULL,
    seed INTEGER,
    line_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    recipe TEXT NOT NULL,
    config_version_id TEXT NOT NULL,
    status TEXT NOT NULL,
    cursor_idx INTEGER NOT NULL,
    total_rows INTEGER NOT NULL,
    is_playing INTEGER NOT NULL DEFAULT 0,
    replay_speed REAL NOT NULL DEFAULT 20.0,
    last_tick_at TEXT,
    coverage_status TEXT NOT NULL,
    has_gaps INTEGER NOT NULL DEFAULT 0,
    gap_count INTEGER NOT NULL DEFAULT 0,
    missing_thermal_count INTEGER NOT NULL DEFAULT 0,
    over_allocated_count INTEGER NOT NULL DEFAULT 0,
    validation_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(config_version_id) REFERENCES config_versions(version_id)
);

CREATE TABLE IF NOT EXISTS raw_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    seq_idx INTEGER NOT NULL,
    timestamp_utc TEXT NOT NULL,
    dt_s REAL NOT NULL,
    is_gap_before INTEGER NOT NULL DEFAULT 0,
    gap_missing_s REAL NOT NULL DEFAULT 0.0,
    line_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    recipe TEXT NOT NULL,
    main_kw REAL NOT NULL,
    gas_kwh_lhv REAL,
    mixer_steam_kg REAL,
    pasteurizer_steam_kg REAL,
    good_units_delta INTEGER NOT NULL,
    raw_source TEXT NOT NULL,
    UNIQUE(run_id, seq_idx),
    FOREIGN KEY(run_id) REFERENCES runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_raw_run_seq ON raw_readings(run_id, seq_idx);

CREATE TABLE IF NOT EXISTS interval_estimates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    seq_idx INTEGER NOT NULL,
    raw_reading_id INTEGER NOT NULL,
    timestamp_utc TEXT NOT NULL,
    dt_s REAL NOT NULL,
    main_kw REAL NOT NULL,
    main_kwh REAL NOT NULL,
    background_kw REAL NOT NULL,
    background_kwh REAL NOT NULL,
    mixer_kw REAL NOT NULL,
    mixer_kwh REAL NOT NULL,
    mixer_state TEXT NOT NULL,
    mixer_conf REAL NOT NULL,
    pump_kw REAL NOT NULL,
    pump_kwh REAL NOT NULL,
    pump_state TEXT NOT NULL,
    pump_conf REAL NOT NULL,
    filler_kw REAL NOT NULL,
    filler_kwh REAL NOT NULL,
    filler_state TEXT NOT NULL,
    filler_conf REAL NOT NULL,
    residual_kw REAL NOT NULL,
    residual_kwh REAL NOT NULL,
    is_uncertain INTEGER NOT NULL DEFAULT 0,
    over_allocated_conflict INTEGER NOT NULL DEFAULT 0,
    allocation_correction_kwh REAL NOT NULL DEFAULT 0.0,
    mixer_heat_kwh REAL,
    pasteurizer_heat_kwh REAL,
    total_heat_kwh REAL,
    gas_mixer_kwh REAL,
    gas_pasteurizer_kwh REAL,
    gas_unallocated_kwh REAL,
    gas_unassigned_thermal_kwh REAL,
    thermal_coverage TEXT NOT NULL,
    filler_cycle_completed INTEGER NOT NULL DEFAULT 0,
    UNIQUE(run_id, seq_idx),
    FOREIGN KEY(run_id) REFERENCES runs(run_id) ON DELETE CASCADE,
    FOREIGN KEY(raw_reading_id) REFERENCES raw_readings(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_est_run_seq ON interval_estimates(run_id, seq_idx);

CREATE TABLE IF NOT EXISTS process_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    scope_type TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    value REAL,
    unit TEXT NOT NULL,
    input_ids_json TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    factor_id TEXT,
    source TEXT NOT NULL,
    applicable_date TEXT NOT NULL,
    coverage_status TEXT NOT NULL,
    measurement_status TEXT NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_ledger_run ON process_ledger(run_id);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    alert_type TEXT NOT NULL CHECK(alert_type IN ('RULE','ML')),
    code TEXT NOT NULL,
    severity TEXT NOT NULL,
    stage TEXT,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    recommendation TEXT NOT NULL,
    triggered_at_seq INTEGER,
    triggered_at_ts TEXT,
    metrics_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_alerts_run ON alerts(run_id);

CREATE TABLE IF NOT EXISTS what_if_scenarios (
    what_if_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    record_status TEXT NOT NULL DEFAULT 'HYPOTHETICAL',
    mode TEXT NOT NULL,
    recovery_pct REAL NOT NULL,
    idle_reduction_pct REAL NOT NULL DEFAULT 0.0,
    assumptions_json TEXT NOT NULL,
    results_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_whatif_run ON what_if_scenarios(run_id);

-- Strictly separated evaluation ground truth (NEVER queried by NILM inference)
CREATE TABLE IF NOT EXISTS eval_ground_truth (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    seq_idx INTEGER NOT NULL,
    timestamp_utc TEXT NOT NULL,
    mixer_kw_true REAL NOT NULL,
    mixer_state_true TEXT NOT NULL,
    pump_kw_true REAL NOT NULL,
    pump_state_true TEXT NOT NULL,
    filler_kw_true REAL NOT NULL,
    filler_state_true TEXT NOT NULL,
    background_kw_true REAL NOT NULL,
    filler_cycles_true INTEGER NOT NULL DEFAULT 0,
    UNIQUE(run_id, seq_idx),
    FOREIGN KEY(run_id) REFERENCES runs(run_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS golden_batch_history (
    batch_id TEXT PRIMARY KEY,
    line_id TEXT NOT NULL,
    recipe TEXT NOT NULL,
    is_healthy INTEGER NOT NULL,
    accepted_packs INTEGER NOT NULL,
    grid_kwh REAL NOT NULL,
    mixer_kwh REAL NOT NULL,
    pump_kwh REAL NOT NULL,
    filler_kwh REAL NOT NULL,
    background_kwh REAL NOT NULL,
    residual_kwh REAL NOT NULL,
    mixer_heat_kwh REAL NOT NULL,
    pasteurizer_heat_kwh REAL NOT NULL,
    gas_kwh_lhv REAL NOT NULL,
    gas_mixer_kwh REAL NOT NULL,
    gas_pasteurizer_kwh REAL NOT NULL,
    sec_kwh_per_pack REAL NOT NULL,
    co2e_kg REAL NOT NULL,
    co2e_g_per_pack REAL NOT NULL,
    cost_inr REAL NOT NULL,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS model_registry (
    model_name TEXT PRIMARY KEY,
    metrics_json TEXT NOT NULL,
    artifact_path TEXT,
    trained_at TEXT NOT NULL
);
"""


def init_db(db_path: Path = DEFAULT_DB_PATH) -> Path:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(SCHEMA_SQL)
        # Seed default illustrative config version if absent
        default_factors = load_default_factors()
        conn.execute(
            """
            INSERT OR IGNORE INTO config_versions
            (version_id, config_json, applicable_date, status, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                default_factors["version_id"],
                json.dumps(default_factors),
                default_factors["applicable_date"],
                default_factors["status"],
                default_factors.get("disclaimer", ""),
                utc_now_iso(),
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return db_path


@contextmanager
def get_conn(db_path: Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_latest_config(conn: sqlite3.Connection, version_id: Optional[str] = None) -> Dict[str, Any]:
    if version_id:
        row = conn.execute(
            "SELECT config_json FROM config_versions WHERE version_id = ?", (version_id,)
        ).fetchone()
        if row:
            return json.loads(row["config_json"])
    row = conn.execute(
        "SELECT config_json FROM config_versions ORDER BY created_at DESC, rowid DESC LIMIT 1"
    ).fetchone()
    if row:
        return json.loads(row["config_json"])
    return load_default_factors()
