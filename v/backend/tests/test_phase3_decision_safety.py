import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import ActionExecution, Incident, Service, SystemSetting
from app.seed import seed_database
from app.services.ai_engine import investigate_incident
from app.services.anomaly import detect_anomalies
from app.services.decision import decide_and_create_action, simulate_digital_twin
from app.services.executor import SecurityPolicyError, execute_action
from app.services.telemetry import inject_fault, reset_cluster_to_healthy


def _make_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_phase3_safety_gates_and_allowlist():
    db = _make_session()
    seed_database(db)

    # Switch to Autonomy Level 3
    row = db.get(SystemSetting, "autonomy_level")
    row.value_json = {"value": 3}
    db.commit()

    # 1. P1 low-risk restart_pod (memory_leak on auth-service) -> auto-approved in L3
    inject_fault(db, "memory_leak")
    anomalies = detect_anomalies(db)
    inv = investigate_incident(db, "auth-service", anomalies[0])
    inc = Incident(
        title="Memory leak on auth-service",
        scenario_id="memory_leak",
        service_name="auth-service",
        confidence=inv["confidence"],
        recommended_actions_json=inv["recommended_actions"],
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)

    action = decide_and_create_action(db, inc, inv)
    assert action is not None
    assert action.action_type == "restart_pod"
    assert action.requires_approval is False
    assert action.status == "approved"

    # 2. P0 service (checkout_payment_config on payment-gateway) -> MUST require approval even in L3
    reset_cluster_to_healthy(db)
    inject_fault(db, "checkout_payment_config")
    anomalies2 = detect_anomalies(db)
    inv2 = investigate_incident(db, "payment-gateway", anomalies2[0])
    inc2 = Incident(
        title="Payment config regression",
        scenario_id="checkout_payment_config",
        service_name="payment-gateway",
        confidence=inv2["confidence"],
        recommended_actions_json=inv2["recommended_actions"],
    )
    db.add(inc2)
    db.commit()
    db.refresh(inc2)

    action2 = decide_and_create_action(db, inc2, inv2)
    assert action2 is not None
    assert action2.requires_approval is True
    assert "P0" in action2.gate_reason

    # P2 shedding should have activated to protect P0
    rec = db.execute(select(Service).where(Service.name == "recommendation-engine")).scalar_one()
    assert rec.shed_load is True

    # 3. Digital Twin distinguishes bad vs good action
    order_svc = db.execute(select(Service).where(Service.name == "order-service")).scalar_one()
    bad_twin = simulate_digital_twin(db, order_svc, "restart_pod", {}, scenario_id="bad_deployment")
    good_twin = simulate_digital_twin(db, order_svc, "rollback_deployment", {"target_version": "v2.4.0"}, scenario_id="bad_deployment")
    assert bad_twin["predicted_outcome"] == "failure"
    assert good_twin["predicted_outcome"] == "success"

    # 4. Non-allowlisted shell command is blocked with SecurityPolicyError
    bad_exec = ActionExecution(
        incident_id=inc2.id,
        service_name="payment-gateway",
        action_type="sh -c rm -rf /",
        parameters_json={},
        status="approved",
    )
    db.add(bad_exec)
    db.commit()
    db.refresh(bad_exec)
    with pytest.raises(SecurityPolicyError):
        execute_action(db, bad_exec)
    assert bad_exec.status == "blocked"
