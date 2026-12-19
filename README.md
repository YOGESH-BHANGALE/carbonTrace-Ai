# CarbonTrace AI

**Thermax InnoMax 2.0 Hackathon Prototype** — Local, zero-cloud multi-vector industrial energy & process-level carbon intelligence platform for a simulated dairy processing line (`L1`).

> **Disclaimer:** All generated telemetry, emission factors (`0.70 kg CO₂e/kWh` grid, `0.20 kg CO₂e/kWh` gas LHV), tariffs (`INR 8/kWh` grid, `INR 4/kWh` gas), and steam enthalpy difference (`2160 kJ/kg`) are **SIMULATED / ILLUSTRATIVE** assumptions for demonstration and regression testing — not official utility factors. The system is **advisory only** and never performs automated machine control or alters food-safety parameters.

## Two Primary Innovations

1. **Software-Only NILM (Non-Intrusive Load Monitoring):** Per-machine `RandomForestClassifier` models infer `off`, `idle`, `productive`, `suspected_degraded`, and `uncertain` states using **only aggregate `main_kw` features** (rolling means/stds, differences, step duration). Scenario names, ground truth, and per-machine readings are strictly excluded from inference. Train/test evaluation splits strictly by **entire unseen batches** (zero timestamp leakage).
2. **Multi-Vector Energy & Carbon Accounting:** Combines grid electricity (`kWh`), branch steam (`kg` → useful heat `kWh_th = steam_kg × Δh / 3600`), proportional shared-boiler gas LHV allocation, Scope 1 (fuel counted **once**) + Scope 2, delivered SEC (`kWh/pack`), and operational intensity (`g CO₂e/pack`) using a single shared finished-output denominator.

## Project Structure

- `ARCHITECTURE.md` — System diagram, data contracts, SQLite schema, accounting rules, and checklist.
- `api/` — Python FastAPI, pandas, NumPy, scikit-learn, SQLite, pytest.
  - `config/equipment.json` — Constant `2 kW` background + mixer, pasteurizer pump, and filler state signatures.
  - `config/factors.json` — Versioned illustrative emission factors, tariffs, and steam enthalpy.
- `web/` — Next.js (App Router), TypeScript, Tailwind CSS, Recharts industrial control-room UI.
- `start.sh` — Single local startup script launching both API (`:8000`) and Web (`:3000`).

## Quick Start

```bash
# Make executable (once) and start both backend and frontend
chmod +x start.sh
./start.sh
```

Or run manually in two terminals:

```bash
# Terminal 1 — FastAPI Backend
cd api
PYTHONPATH=. .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Next.js Frontend (uses local Node if installed under .runtime/node/bin)
export PATH="$(pwd)/.runtime/node/bin:$PATH"
cd web
npm run build && npm run start
```

Open **http://localhost:3000** (API docs at **http://127.0.0.1:8000/docs**).

## Running Tests

```bash
cd api
PYTHONPATH=. .venv/bin/pytest -v tests
```

## Key API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/runs` | Create/reset a simulated or fixture run (`scenario`, `seed`, `replay_speed`) |
| `POST` | `/runs/{id}/control` | `play`, `pause`, `step`, `seek`, `speed` |
| `GET` | `/runs/{id}/snapshot` | Live telemetry, KPIs, baseline deltas, stage breakdown, alerts, what-if history |
| `POST` | `/import` | Upload canonical CSV (strict validation, runs identical analytics pipeline) |
| `POST` | `/runs/{id}/what-if` | Separate `HYPOTHETICAL` recovery sandbox (0–100% steam recovery, idle reduction) |
| `GET` | `/runs/{id}/evidence.csv` | Downloadable provenance ledger CSV (assumptions, rules, factors, residuals, what-if) |
| `GET` | `/model-metrics` | Held-out unseen-batch NILM macro F1, kWh MAE, cycle MAE, Isolation Forest calibration |
| `GET` | `/fixture/verify` | Exact Reference vs Steam Loss vs 50% / 100% recovery fixture check |
| `GET`/`PUT` | `/config` / `/config/factors` | View/update versioned illustrative factors & tariffs |

## 3-Minute Demo Script (Thermax InnoMax 2.0)

1. **Steam Reveal:** Click **Steam Reveal** in the header. Show two batches with identical `100 packs` and `10 kWh` electricity. Ask: *"Which one emitted more?"* Click **Reveal Steam Layer** to expose the pasteurizer's `+10 kg` steam (`+7.5 kWh` boiler gas LHV → `130` vs `145 g CO₂e/pack`, `₹200` vs `₹230`).
2. **Stage Investigation:** On the main screen (`Excess Steam` run), click **Pasteurizer Pump & HX** in the interactive dairy line to show the exact step-by-step Scope 1 + Scope 2 arithmetic, rule/factor IDs, and steam-trap inspection advisory.
3. **What-If Recovery:** Slide **Excess Steam Recovery** to **50%**, click **Calculate & Save Hypothetical Scenario**, and note the saved `HYPOTHETICAL` record (never overwrites observed data!).
4. **Software-Only NILM Replay:** Switch to **Filler Idle** to replay at `20×` speed from a single main meter. Point out live state badges, residual reconciliation error, and the deterministic `RULE` timed idle alert (with avoidable `INR/hr`, explicitly labeled *NOT ML*).
5. **Proof & Audit:** Click **ML Metrics** to inspect held-out unseen-batch macro F1 and zero-leakage split verification, then click **Evidence CSV** to download the full auditable provenance export.

## What a Real Plant Pilot Needs

- Timestamped main electric meter data (`1–5 s` resolution) and validated clock sync
- Calibrated per-machine electrical state signatures (temporary clamp-on sub-meter campaign)
- Branch steam flow meters (or documented engineering proxies) plus condensate return enthalpy measurements
- Verified site-specific utility emission factors and tariffs
- Held-out comparison against temporary sub-meter readings and operator batch logs
