from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.seed import seed_database
from app.services.ai_engine import investigate_incident, run_judge_agent
from app.services.anomaly import detect_anomalies, forecast_service_risks
from app.services.telemetry import inject_fault, reset_cluster_to_healthy


def _make_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_phase2_detection_and_rca_all_scenarios():
    db = _make_session()
    seed_database(db)

    # Healthy baseline -> 0 anomalies (0 false positives)
    assert detect_anomalies(db) == []

    # Cost optimization forecast should spot over-provisioned services
    forecasts = forecast_service_risks(db)
    assert any(f["metric"] == "over_provisioned_replicas" for f in forecasts)

    expected = [
        ("bad_deployment", "order-service", "rollback_deployment"),
        ("memory_leak", "auth-service", "restart_pod"),
        ("cbse_scan_corruption", "osm-scan-processor", "rollback_deployment"),
        ("checkout_payment_config", "payment-gateway", "rollback_deployment"),
    ]
    for scenario_id, expected_svc, expected_action in expected:
        reset_cluster_to_healthy(db)
        inject_fault(db, scenario_id)
        anomalies = detect_anomalies(db)
        assert len(anomalies) == 1, f"{scenario_id} produced {anomalies}"
        assert anomalies[0]["service_name"] == expected_svc

        inv = investigate_incident(db, expected_svc, anomalies[0])
        assert inv["confidence"] >= 0.85
        assert inv["judge_verdict"]["approved"] is True
        assert inv["recommended_actions"][0]["action_type"] == expected_action
        assert len(inv["evidence"]["query_metrics"]) > 0
        assert len(inv["evidence"]["fetch_logs"]["snippets"]) > 0


def test_phase2_judge_catches_hallucination():
    bogus = {
        "evidence": {},
        "hypotheses": [{"cause": "Solar flare corrupted RAM", "confidence": 0.99, "evidence_citations": []}],
    }
    verdict = run_judge_agent(bogus)
    assert verdict["approved"] is False
    assert len(verdict["hallucination_flags"]) >= 2
    assert verdict["calibrated_confidence"] < 0.70
