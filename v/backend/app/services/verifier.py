from datetime import datetime, timezone
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ActionExecution, Incident, Service
from .audit import append_audit_log
from .telemetry import apply_action_effect


SLO_THRESHOLDS = {
    "latency_ms_max": 45.0,
    "error_rate_max": 0.02,
    "memory_pct_max": 85.0,
    "unreadable_scan_rate_max": 0.02,
    "idempotency_conflict_rate_max": 0.01,
}


def check_slo_pass(svc: Service) -> tuple[bool, list[str]]:
    violations: list[str] = []
    if svc.latency_ms > SLO_THRESHOLDS["latency_ms_max"]:
        violations.append(f"latency_ms={svc.latency_ms} > {SLO_THRESHOLDS['latency_ms_max']}")
    if svc.error_rate > SLO_THRESHOLDS["error_rate_max"]:
        violations.append(f"error_rate={svc.error_rate:.4f} > {SLO_THRESHOLDS['error_rate_max']}")
    if svc.memory_pct > SLO_THRESHOLDS["memory_pct_max"]:
        violations.append(f"memory_pct={svc.memory_pct} > {SLO_THRESHOLDS['memory_pct_max']}")
    if svc.unreadable_scan_rate > SLO_THRESHOLDS["unreadable_scan_rate_max"]:
        violations.append(f"unreadable_scan_rate={svc.unreadable_scan_rate:.3f} > {SLO_THRESHOLDS['unreadable_scan_rate_max']}")
    if svc.idempotency_conflict_rate > SLO_THRESHOLDS["idempotency_conflict_rate_max"]:
        violations.append(f"idempotency_conflict_rate={svc.idempotency_conflict_rate:.3f} > {SLO_THRESHOLDS['idempotency_conflict_rate_max']}")
    return len(violations) == 0, violations


def verify_action_and_recover(db: Session, action: ActionExecution) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    svc = db.execute(select(Service).where(Service.name == action.service_name)).scalar_one()
    incident = db.get(Incident, action.incident_id)

    passed, violations = check_slo_pass(svc)
    action.verified_at = now

    if passed:
        ver_result = {
            "slo_passed": True,
            "violations": [],
            "metrics_snapshot": {
                "latency_ms": svc.latency_ms,
                "error_rate": svc.error_rate,
                "memory_pct": svc.memory_pct,
                "unreadable_scan_rate": svc.unreadable_scan_rate,
                "idempotency_conflict_rate": svc.idempotency_conflict_rate,
            },
            "decision": "SLO_RESTORED",
        }
        action.verification_result_json = ver_result
        if incident:
            incident.status = "resolved"
            incident.outcome = "success"
            incident.loop_stage = "learn"
            incident.resolved_at = now
            det = incident.detected_at if incident.detected_at.tzinfo else incident.detected_at.replace(tzinfo=timezone.utc)
            incident.mttr_seconds = round(max(1.5, (now - det).total_seconds() + incident.mttd_seconds), 2)
            timeline = list(incident.timeline_json or [])
            timeline.append(
                {
                    "stage": "verify",
                    "ts": now.isoformat(),
                    "detail": f"SLO check PASSED on {svc.name} (latency={svc.latency_ms}ms, err={svc.error_rate:.3f}).",
                }
            )
            incident.timeline_json = timeline
        db.commit()
        append_audit_log(
            db,
            actor_id="verifier-agent",
            event_type="SLO_VERIFICATION_PASSED",
            service_name=svc.name,
            incident_id=action.incident_id,
            action_id=action.id,
            decision="VERIFY_PASS",
            outcome="success",
            details=ver_result,
        )
        return ver_result

    # Regression detected -> Trigger automatic rollback!
    rollback_spec = action.rollback_action_json or {"action_type": "rollback_deployment", "parameters": {"target_version": svc.prev_version}}
    rb_type = rollback_spec.get("action_type", "rollback_deployment")
    rb_params = rollback_spec.get("parameters", {})

    apply_action_effect(db, svc.name, rb_type, rb_params, simulate_regression=False)
    db.refresh(svc)
    rb_passed, rb_violations = check_slo_pass(svc)

    if rb_passed:
        ver_result = {
            "slo_passed": False,
            "regression_detected": True,
            "initial_violations": violations,
            "auto_rollback_executed": True,
            "rollback_action": rollback_spec,
            "post_rollback_slo_passed": True,
            "decision": "AUTO_ROLLED_BACK",
        }
        action.status = "rolled_back"
        action.verification_result_json = ver_result
        if incident:
            incident.status = "auto_rolled_back"
            incident.outcome = "auto_rolled_back"
            incident.loop_stage = "learn"
            incident.resolved_at = now
            det = incident.detected_at if incident.detected_at.tzinfo else incident.detected_at.replace(tzinfo=timezone.utc)
            incident.mttr_seconds = round(max(2.0, (now - det).total_seconds() + incident.mttd_seconds), 2)
            timeline = list(incident.timeline_json or [])
            timeline.append(
                {
                    "stage": "verify",
                    "ts": now.isoformat(),
                    "detail": f"REGRESSION detected ({'; '.join(violations)}). Executed automatic rollback ({rb_type}); SLOs restored!",
                }
            )
            incident.timeline_json = timeline
        db.commit()
        append_audit_log(
            db,
            actor_id="verifier-agent",
            event_type="AUTO_ROLLBACK_SUCCEEDED",
            service_name=svc.name,
            incident_id=action.incident_id,
            action_id=action.id,
            decision="AUTO_ROLLBACK",
            outcome="auto_rolled_back",
            details=ver_result,
        )
        return ver_result

    # Both fix and rollback failed -> escalate to human
    ver_result = {
        "slo_passed": False,
        "regression_detected": True,
        "initial_violations": violations,
        "auto_rollback_executed": True,
        "post_rollback_slo_passed": False,
        "post_rollback_violations": rb_violations,
        "decision": "ESCALATE_HUMAN",
    }
    action.status = "failed"
    action.verification_result_json = ver_result
    if incident:
        incident.status = "escalated"
        incident.outcome = "escalated"
        incident.loop_stage = "verify"
    db.commit()
    append_audit_log(
        db,
        actor_id="verifier-agent",
        event_type="AUTO_ROLLBACK_FAILED_ESCALATED",
        service_name=svc.name,
        incident_id=action.incident_id,
        action_id=action.id,
        decision="ESCALATE",
        outcome="escalated",
        details=ver_result,
    )
    return ver_result
