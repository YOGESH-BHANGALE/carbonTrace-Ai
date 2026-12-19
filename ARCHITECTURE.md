# CarbonTrace AI — Architecture, Data Contracts & Implementation Plan

> **Thermax InnoMax 2.0 Hackathon Prototype**  
> All generated telemetry, emission factors, and tariffs in this prototype are **SIMULATED / ILLUSTRATIVE** assumptions for demonstration purposes. The platform is **advisory only** and never performs automated machine control or alters food-safety parameters.

## 1. System Architecture

```mermaid
flowchart TD
    A["Main Meter (kW avg)"] --> D["Validation & Timestamp Alignment"]
    B["Gas (kWh LHV) & Branch Steam (kg)"] --> D
    C["Batch, Recipe & Good Units Delta"] --> D
    D --> E["ML NILM Engine (Per-Machine RF + State Smoothing + Filler Cycle Counter)"]
    D --> F["Thermal & Multi-Vector Accounting (Enthalpy + Boiler Fuel Split)"]
    D --> G["Production Attribution & Denominator Guard"]
    E --> H["SQLite Process Ledger & Provenance Store"]
    F --> H
    G --> H
    I["Versioned Factors, Tariffs & Equipment Config"] --> H
    H --> J["Golden Batch Median + Isolation Forest + Timed Idle Rule"]
    J --> K["Loss Ranking & Separate What-If Sandbox"]
    K --> L["FastAPI REST Service (/runs, /import, /what-if, /evidence.csv)"]
    L --> M["Next.js Control-Room Dashboard (1s Polling)"]
    H --> N["Downloadable Evidence CSV"]
```

## 2. Repository Layout

```text
carbontrace-ai/
├── ARCHITECTURE.md          # Complete architecture, data contracts, schema & plan
├── README.md                # Setup, launch commands, demo script & pilot notes
├── start.sh                 # Single local startup script (API + Web)
├── api/
│   ├── config/
│   │   ├── equipment.json   # Constant background + machine draw signatures (off/idle/normal/high)
│   │   └── factors.json     # Illustrative emission factors, tariffs, steam Δh (versioned)
│   ├── data/                # Generated DB, trained model artifacts, sample CSVs & eval truth
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py          # FastAPI routes & startup bootstrap
│   │   ├── config_loader.py # Load/version equipment & factor configs
│   │   ├── db.py            # SQLite schema & repository helpers
│   │   ├── simulator.py     # Seeded 1s dairy-line simulator + fixed regression fixture
│   │   ├── validation.py    # Canonical CSV parser & strict ingestion validator
│   │   ├── accounting.py    # Energy, thermal enthalpy, fuel split, Scope 1/2, SEC, reconciliation
│   │   ├── nilm.py          # Feature extraction (aggregate-only), RF training, smoothing, cycles
│   │   ├── anomaly.py       # Golden Batch median baseline + Isolation Forest + timed idle rule
│   │   ├── service.py       # Orchestration: runs, replay cursor, snapshots, what-if, evidence CSV
│   │   └── schemas.py       # Pydantic request/response data contracts
│   ├── tests/
│   │   ├── test_fixture.py       # Exact fixed regression fixture & 50% recovery
│   │   ├── test_accounting.py    # Conservation, over-allocation cap, partial/zero coverage, zero units
│   │   ├── test_validation.py    # Duplicate timestamps, negatives, gaps, missing thermal streams
│   │   ├── test_ml.py            # Leakage check (batch-grouped split), F1, Isolation Forest, idle rule
│   │   └── test_api.py           # End-to-end API workflow, reset isolation, CSV import, evidence export
│   ├── requirements.txt
│   └── requirements.lock
└── web/
    ├── package.json
    ├── package-lock.json
    ├── src/
    │   ├── app/
    │   │   ├── layout.tsx
    │   │   ├── globals.css
    │   │   └── page.tsx
    │   ├── lib/
    │   │   ├── api.ts       # Typed FastAPI client
    │   │   └── types.ts     # TypeScript interfaces matching Pydantic contracts
    │   └── components/
    │       ├── HeaderBar.tsx
    │       ├── KpiStrip.tsx
    │       ├── FactorySchematic.tsx  # Interactive animated SVG dairy line
    │       ├── EnergyCharts.tsx      # Electrical NILM stack + separate aligned thermal chart
    │       ├── StageInspector.tsx    # Arithmetic drill-down & provenance card
    │       ├── LossAndSandbox.tsx    # Ranked losses, rule/ML alerts, 0-100% what-if slider
    │       ├── DemoComparisonModal.tsx
    │       ├── ModelMetricsModal.tsx
    │       ├── ImportCsvModal.tsx
    │       └── FactorsModal.tsx
```

## 3. Canonical Data Contracts

### 3.1 Canonical Input CSV (`timestamp_utc,line_id,batch_id,recipe,...`)

| Column | Type | Semantics | Validation Rule |
|---|---|---|---|
| `timestamp_utc` | ISO-8601 UTC | Interval end/tick timestamp | Required; no duplicates within `(line_id)`; detect gaps > `dt_s` without forward-filling power |
| `line_id` | string | Production line (`L1`) | Required |
| `batch_id` | string | Batch identifier (`B001`) | Required |
| `recipe` | string | Product recipe (`milk_A`) | Required |
| `main_kw` | float | Interval average main meter power (kW) | Required; finite; `>= 0` |
| `gas_kwh_lhv` | float? | Interval boiler gas input (kWh LHV) | Finite; `>= 0`; null marks incomplete thermal coverage |
| `mixer_steam_kg` | float? | Interval mixer steam mass (kg) | Finite; `>= 0`; null marks incomplete thermal coverage |
| `pasteurizer_steam_kg` | float? | Interval pasteurizer steam mass (kg) | Finite; `>= 0`; null marks incomplete thermal coverage |
| `good_units_delta` | int | Accepted finished packs in interval | Required; integer; `>= 0` |

### 3.2 Separation of Ground Truth
- Simulated ground-truth machine power and state labels (`mixer_kw`, `mixer_state`, `pump_kw`, `pump_state`, `filler_kw`, `filler_state`) are written ONLY to a separate evaluation file (`api/data/eval_ground_truth.jsonl` / separate table `eval_ground_truth`).
- Inference (`nilm.py`) receives strictly `timestamp_utc`, `dt_s`, and `main_kw` (plus configured background kW). No scenario names, ground truth, or per-machine columns are ever passed to inference.

## 4. SQLite Database Schema

- `config_versions`: versioned emission factors, tariffs, steam enthalpy difference `delta_h_kj_per_kg`, source notes, and applicable dates.
- `runs`: each simulation run, imported batch, or regression fixture run (`run_id`, `source_type` [`simulated` | `imported` | `fixture`], `scenario`, `seed`, `status`, `cursor_idx`, `total_rows`, `is_playing`, `replay_speed`, `config_version_id`, `line_id`, `batch_id`, `recipe`, `coverage_status`, `created_at`).
- `raw_readings`: preserved canonical interval inputs (`run_id`, `seq_idx`, `timestamp_utc`, `dt_s`, `is_gap_after`, `line_id`, `batch_id`, `recipe`, `main_kw`, `gas_kwh_lhv`, `mixer_steam_kg`, `pasteurizer_steam_kg`, `good_units_delta`, `raw_source`).
- `interval_estimates`: aggregate-only NILM predictions, probabilities, uncertain flags, smoothed states, allocated kW/kWh, residual kW/kWh, over-allocation conflict/correction flags, thermal useful heat, and allocated boiler gas per interval.
- `process_ledger`: stage-level accounting ledger with provenance (`input_ids`, `batch_id`, `stage`, `rule_id`, `factor_id`, `unit`, `source`, `applicable_date`, `coverage_status`, `measurement_status`).
- `alerts`: persisted `RULE` (timed idle alert with avoidable INR/hr) and `ML` (Isolation Forest anomaly score + largest stage deltas) alerts.
- `what_if_scenarios`: strictly separate hypothetical sandbox simulations (`what_if_id`, `run_id`, `mode`, `recovery_pct`, `assumptions_json`, `results_json`, `created_at`). Never mutates `runs`, `raw_readings`, or `process_ledger`.
- `eval_ground_truth`: separate evaluation-only table storing simulated per-machine true states/kW for held-out scoring. Never queried by inference endpoints.
- `golden_batch_history`: completed healthy simulated batch summaries (≥ 10 matched batches for golden median, larger set for Isolation Forest).

## 5. Accounting Rules Summary

1. **Electricity integration**: `interval_kwh = kw × dt_s / 3600`.
2. **Reconciliation**: `background_kwh + mixer_kwh + pump_kwh + filler_kwh + residual_kwh == main_kwh`.
   - If `background_kw + sum(machine_kw) > main_kw`, flag `over_allocated_conflict = true`, scale machine estimates proportionally to `max(0, main_kw - background_kw)`, and record `allocation_correction_kwh`.
3. **Useful thermal heat**: `kWh_th = steam_kg × delta_h_kj_per_kg / 3600` (`delta_h_kj_per_kg = 2160` illustrative → `0.60 kWh_th/kg`).
4. **Boiler gas split**:
   - Full coverage & `total_heat > 0`: `stage_gas = gas_kwh_lhv × (stage_heat / total_heat)` (distribution losses included proportionally).
   - Partial coverage (one branch missing): require `unassigned_thermal` bucket; do not assign 100% to the single known branch.
   - Zero total heat or unknown shares: keep boiler fuel in `unallocated_gas_kwh`.
5. **Scope 1 & 2 (no double counting)**:
   - Scope 1 = `gas_kwh_lhv × gas_factor` (on-site fuel counted ONCE; steam never adds Scope 1 again).
   - Scope 2 = `grid_kwh × grid_factor`.
6. **Intensities**:
   - Delivered SEC = `(grid_kwh + useful_thermal_kwh) / accepted_packs`.
   - Operational intensity = `(Scope 1 + Scope 2) / accepted_packs` (same finished-pack denominator for every stage; never sum stage counts).
   - Zero accepted packs → intensity is `null`, display absolute waste only.

## 6. Development Plan & Checklist

- [x] Architecture, data contracts, schema, and implementation checklist
- [x] Equipment signature config & versioned illustrative factors config
- [x] Deterministic 1s dairy-line simulator & exact fixed regression fixture
- [x] Strict canonical CSV validator (duplicates, negatives, bad units, gaps, missing streams)
- [x] Multi-vector accounting engine with reconciliation & full provenance
- [x] NILM RandomForest pipeline (aggregate-only features, batch-grouped split, smoothing, filler cycles)
- [x] Golden Batch median baseline + Isolation Forest anomaly detector + timed idle RULE alert
- [x] SQLite persistence & FastAPI backend (`/runs`, `/control`, `/snapshot`, `/import`, `/what-if`, `/evidence.csv`, `/model-metrics`, `/fixture/verify`, `/config`)
- [x] Comprehensive `pytest` test suite passing
- [x] Next.js control-room dashboard with interactive factory schematic, live charts, stage arithmetic inspector, loss ranking, what-if sandbox, modals
- [x] End-to-end verification (backend tests, frontend build, browser smoke test, launch script & README)
