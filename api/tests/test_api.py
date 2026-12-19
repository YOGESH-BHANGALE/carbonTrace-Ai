"""End-to-end FastAPI integration tests."""
import io

from fastapi.testclient import TestClient

from app.main import app


def test_api_end_to_end_workflow():
    with TestClient(app) as client:
        # 1. Health
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # 2. Fixed fixture verification endpoint
        fx = client.get("/fixture/verify").json()
        assert fx["reference"]["total_kg_co2e"] == 13.0
        assert fx["steam_loss"]["total_kg_co2e"] == 14.5
        assert fx["recovery_50"]["results"]["cost_saved_inr"] == 15.0
        assert fx["recovery_50"]["results"]["co2e_saved_kg"] == 0.75

        # 3. Create / Reset run returns new run_id
        r1 = client.post("/runs", json={"scenario": "excess_pasteurizer_steam", "seed": 42, "start_at_end": True})
        assert r1.status_code == 200
        run_id_1 = r1.json()["run_id"]

        r2 = client.post("/runs", json={"scenario": "normal", "seed": 42, "start_at_end": True})
        assert r2.status_code == 200
        run_id_2 = r2.json()["run_id"]
        assert run_id_1 != run_id_2

        # 4. Snapshot contains KPIs, series, baseline, rankings, alerts
        snap = client.get(f"/runs/{run_id_1}/snapshot")
        assert snap.status_code == 200
        body = snap.json()
        assert body["data_label"] == "SIMULATED"
        assert body["advisory_only"] is True
        assert body["kpis"]["accepted_packs"] == 100
        assert len(body["series"]) > 0

        # 5. What-if sandbox does NOT overwrite observed run
        orig_co2e = body["kpis"]["total_kg_co2e"]
        wi = client.post(
            f"/runs/{run_id_1}/what-if",
            json={"recovery_pct": 50.0, "reference_pasteurizer_steam_kg": 30.0},
        )
        assert wi.status_code == 200
        assert wi.json()["record_status"] == "HYPOTHETICAL"

        snap_after = client.get(f"/runs/{run_id_1}/snapshot").json()
        assert snap_after["kpis"]["total_kg_co2e"] == orig_co2e
        assert len(snap_after["what_if_history"]) >= 1

        # 6. Evidence CSV download
        ev = client.get(f"/runs/{run_id_1}/evidence.csv")
        assert ev.status_code == 200
        text = ev.text
        assert "ASSUMPTION" in text
        assert "LEDGER" in text
        assert "WHAT_IF" in text
        assert "HYPOTHETICAL" in text

        # 7. Duplicate CSV import rejected with 422
        bad_csv = (
            "timestamp_utc,line_id,batch_id,recipe,main_kw,gas_kwh_lhv,mixer_steam_kg,pasteurizer_steam_kg,good_units_delta\n"
            "2026-12-19T06:00:00Z,L1,B001,milk_A,18,0.05,0.01,0.05,0\n"
            "2026-12-19T06:00:00Z,L1,B001,milk_A,18,0.05,0.01,0.05,0\n"
        )
        imp_bad = client.post(
            "/import", files={"file": ("dup.csv", io.BytesIO(bad_csv.encode("utf-8")), "text/csv")}
        )
        assert imp_bad.status_code == 422

        # 8. Valid sample CSV import succeeds
        sample_csv = client.get("/sample-csv").text
        imp_ok = client.post(
            "/import", files={"file": ("sample.csv", io.BytesIO(sample_csv.encode("utf-8")), "text/csv")}
        )
        assert imp_ok.status_code == 200
        assert imp_ok.json()["run_id"].startswith("run-")

        # 9. Model metrics endpoint
        mm = client.get("/model-metrics")
        assert mm.status_code == 200
        assert "nilm_random_forest" in mm.json()
        assert "isolation_forest" in mm.json()
        assert mm.json()["golden_batch_pool_size"] >= 10
