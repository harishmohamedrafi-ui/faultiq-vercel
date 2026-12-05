from fastapi.testclient import TestClient

from app.main import app


def test_phase4_full_closed_loop_and_auto_rollback():
    with TestClient(app) as client:
        # 1. Healthy baseline
        r = client.post("/api/demo/reset")
        assert r.status_code == 200
        ov = client.get("/api/overview").json()
        assert ov["system_status"] == "healthy"

        # 2. Inject Scenario C (CBSE OSM scan corruption)
        inj = client.post("/api/demo/inject-fault", json={"scenario_id": "cbse_scan_corruption"})
        assert inj.status_code == 200
        inc_ids = inj.json()["incidents_created"]
        assert len(inc_ids) == 1
        inc_id = inc_ids[0]

        detail = client.get(f"/api/incidents/{inc_id}").json()
        inc = detail["incident"]
        actions = detail["actions"]
        assert inc["service_name"] == "osm-scan-processor"
        assert inc["status"] == "awaiting_approval"
        assert len(actions) == 1
        action_id = actions[0]["id"]

        # 3. Approve action -> Execute -> Verify -> Report
        ap = client.post(f"/api/actions/{action_id}/approve", json={"actor_id": "tester@faultiq.io"})
        assert ap.status_code == 200
        assert ap.json()["verification"]["slo_passed"] is True

        detail2 = client.get(f"/api/incidents/{inc_id}").json()
        assert detail2["incident"]["status"] == "resolved"
        assert detail2["incident"]["outcome"] == "success"

        rep = client.get(f"/api/incidents/{inc_id}/report").json()
        assert "FAULTIQ Incident Forensic Report" in rep["markdown"]

        fb = client.post(
            f"/api/incidents/{inc_id}/feedback",
            json={"rating": "up", "correction_text": "Spot on for CBSE OCR regression"},
        )
        assert fb.status_code == 200

        # 4. Test Auto-Rollback on Regression (Scenario A)
        client.post("/api/demo/reset")
        inj2 = client.post(
            "/api/demo/inject-fault",
            json={"scenario_id": "bad_deployment", "simulate_regression": True},
        )
        assert inj2.status_code == 200
        inc2_id = inj2.json()["incidents_created"][0]
        act2_id = client.get(f"/api/incidents/{inc2_id}").json()["actions"][0]["id"]

        ap2 = client.post(f"/api/actions/{act2_id}/approve", json={"actor_id": "tester@faultiq.io"})
        assert ap2.status_code == 200
        ver2 = ap2.json()["verification"]
        assert ver2["regression_detected"] is True
        assert ver2["auto_rollback_executed"] is True
        assert ver2["decision"] == "AUTO_ROLLED_BACK"

        detail3 = client.get(f"/api/incidents/{inc2_id}").json()
        assert detail3["incident"]["status"] == "auto_rolled_back"

        # 5. Audit Hash Chain integrity
        audit = client.get("/api/audit-log").json()
        assert audit["chain_verification"]["valid"] is True

        # 6. Ground-truth evaluation metrics
        ev = client.post("/api/evaluation/run").json()
        assert ev["scenarios_tested"] == 4
        assert ev["top1_accuracy"] == 1.0
        assert ev["top3_accuracy"] == 1.0
        assert ev["false_positive_rate"] == 0.0
        assert ev["false_action_rate"] == 0.0
