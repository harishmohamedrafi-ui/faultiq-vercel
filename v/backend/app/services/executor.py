from datetime import datetime, timezone
from typing import Any
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import ActionExecution, Incident, Service, SystemSetting
from .audit import append_audit_log
from .decision import ALLOW_LIST_ACTIONS
from .telemetry import apply_action_effect


class SecurityPolicyError(ValueError):
    """Raised when an execution violates the strict allow-list or safety boundary."""


def _compute_rollback_spec(svc: Service, action_type: str, parameters: dict[str, Any]) -> dict[str, Any]:
    if action_type == "rollback_deployment":
        return {"action_type": "rollback_deployment", "parameters": {"target_version": svc.version}}
    if action_type == "scale_deployment":
        delta = int(parameters.get("replica_delta", 1))
        return {"action_type": "scale_deployment", "parameters": {"replica_delta": -delta}}
    if action_type == "flip_feature_flag":
        return {
            "action_type": "flip_feature_flag",
            "parameters": {"flag_name": parameters.get("flag_name", "idempotency_guard"), "value": not bool(parameters.get("value", True))},
        }
    return {"action_type": "restart_pod", "parameters": {"replica_count": 1}}


def _notify_slack_if_configured(db: Session, message: str) -> None:
    row = db.get(SystemSetting, "slack_webhook_url")
    url = (row.value_json.get("value") if row else "") or settings.slack_webhook_url
    if not url:
        return
    try:
        httpx.post(url, json={"text": message}, timeout=3.0)
    except Exception:
        pass


def execute_action(
    db: Session,
    action: ActionExecution,
    *,
    actor_id: str = "executor-agent",
) -> ActionExecution:
    if action.action_type not in ALLOW_LIST_ACTIONS:
        action.status = "blocked"
        append_audit_log(
            db,
            actor_id=actor_id,
            event_type="ACTION_BLOCKED_NOT_ALLOWLISTED",
            service_name=action.service_name,
            incident_id=action.incident_id,
            action_id=action.id,
            decision="BLOCK",
            outcome="security_policy_violation",
            details={"action_type": action.action_type},
        )
        db.commit()
        raise SecurityPolicyError(f"Action '{action.action_type}' is blocked by allow-list policy.")

    svc = db.execute(select(Service).where(Service.name == action.service_name)).scalar_one()

    # Enforce rate limit (max 1 action/min/service) unless operator explicitly overrides via UI approval
    now = datetime.now(timezone.utc)
    if action.approved_by == "autonomous-policy:L3" and svc.last_action_at:
        last_dt = svc.last_action_at if svc.last_action_at.tzinfo else svc.last_action_at.replace(tzinfo=timezone.utc)
        if (now - last_dt).total_seconds() < 60.0:
            action.status = "blocked"
            append_audit_log(
                db,
                actor_id=actor_id,
                event_type="ACTION_RATE_LIMITED",
                service_name=svc.name,
                incident_id=action.incident_id,
                action_id=action.id,
                decision="BLOCK",
                outcome="rate_limited",
                details={"seconds_since_last": (now - last_dt).total_seconds()},
            )
            db.commit()
            return action

    # Record reversible rollback spec BEFORE mutating state
    action.rollback_action_json = _compute_rollback_spec(svc, action.action_type, action.parameters_json or {})
    action.status = "executing"
    action.executed_at = now

    incident = db.get(Incident, action.incident_id)
    if incident:
        incident.loop_stage = "act"
        incident.status = "executing"
        timeline = list(incident.timeline_json or [])
        timeline.append(
            {
                "stage": "act",
                "ts": now.isoformat(),
                "detail": f"Executing {action.action_type} on {action.service_name} (approved_by={action.approved_by or actor_id})",
            }
        )
        incident.timeline_json = timeline

    db.commit()

    # Execute against simulated K8s/microservices engine (or real K8s API when running in-cluster)
    result = apply_action_effect(
        db,
        action.service_name,
        action.action_type,
        action.parameters_json or {},
        simulate_regression=action.simulate_regression,
    )

    action.status = "completed"
    db.commit()
    db.refresh(action)

    append_audit_log(
        db,
        actor_id=actor_id,
        event_type="ACTION_EXECUTED",
        service_name=action.service_name,
        incident_id=action.incident_id,
        action_id=action.id,
        decision="EXECUTE",
        outcome="completed",
        details={
            "action_type": action.action_type,
            "parameters": action.parameters_json,
            "executor_mode": settings.executor_mode,
            "result": result,
        },
    )
    _notify_slack_if_configured(
        db,
        f"[FAULTIQ] Executed `{action.action_type}` on `{action.service_name}` (Incident #{action.incident_id})",
    )
    return action
