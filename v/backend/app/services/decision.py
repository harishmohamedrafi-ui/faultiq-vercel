from datetime import datetime, timezone
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ActionExecution, Incident, Service, SystemSetting
from .audit import append_audit_log


ALLOW_LIST_ACTIONS: dict[str, dict[str, Any]] = {
    "restart_pod": {
        "label": "Restart Single Pod",
        "base_risk": 0.22,
        "estimated_recovery_s": 8,
        "reversible": True,
        "blast_radius": "1 pod (rolling, zero-downtime)",
        "description": "Gracefully drain and recreate 1 unhealthy pod in target deployment.",
    },
    "flip_feature_flag": {
        "label": "Flip Feature Flag",
        "base_risk": 0.28,
        "estimated_recovery_s": 4,
        "reversible": True,
        "blast_radius": "Feature config scope on target service",
        "description": "Toggle a safe runtime configuration/feature flag without restarting pods.",
    },
    "scale_deployment": {
        "label": "Scale Deployment (+/- 1 Replica)",
        "base_risk": 0.34,
        "estimated_recovery_s": 12,
        "reversible": True,
        "blast_radius": "1 replica delta in single namespace",
        "description": "Adjust deployment replicas by 1 within blast-radius guardrail.",
    },
    "rollback_deployment": {
        "label": "Rollback Deployment",
        "base_risk": 0.42,
        "estimated_recovery_s": 14,
        "reversible": True,
        "blast_radius": "Target deployment ReplicaSet",
        "description": "Roll back deployment revision to the previous verified image/config.",
    },
    "isolate_service": {
        "label": "Isolate / Circuit-Break Service",
        "base_risk": 0.62,
        "estimated_recovery_s": 5,
        "reversible": True,
        "blast_radius": "Inbound traffic to target service",
        "description": "Enable circuit breaker or quarantine faulty pipeline batches.",
    },
    "drain_node": {
        "label": "Drain Node",
        "base_risk": 0.78,
        "estimated_recovery_s": 25,
        "reversible": True,
        "blast_radius": "All pods scheduled on target node",
        "description": "Cordon and evict pods from a degraded worker node.",
    },
}


def _get_setting(db: Session, key: str, default: Any) -> Any:
    row = db.get(SystemSetting, key)
    if row and isinstance(row.value_json, dict) and "value" in row.value_json:
        return row.value_json["value"]
    return default


def compute_risk_score(
    db: Session,
    svc: Service,
    action_type: str,
    parameters: dict[str, Any],
) -> tuple[float, list[str]]:
    if action_type not in ALLOW_LIST_ACTIONS:
        return 1.0, [f"Action '{action_type}' is NOT in allow-list."]

    spec = ALLOW_LIST_ACTIONS[action_type]
    risk = float(spec["base_risk"])
    factors = [f"Base action risk ({action_type}): {risk:.2f}"]

    if svc.criticality == "P0":
        risk += 0.25
        factors.append("P0 business-critical service (+0.25)")
    elif svc.criticality == "P1":
        risk += 0.08
        factors.append("P1 core service (+0.08)")

    services = db.execute(select(Service)).scalars().all()
    dependents = [s.name for s in services if svc.name in (s.dependencies or [])]
    if dependents:
        dep_penalty = min(0.18, len(dependents) * 0.05)
        risk += dep_penalty
        factors.append(f"{len(dependents)} downstream dependents ({', '.join(dependents)}) (+{dep_penalty:.2f})")

    if action_type == "scale_deployment" and abs(int(parameters.get("replica_delta", 1))) > 1:
        risk += 0.25
        factors.append("Multi-replica blast radius (>1 replica) (+0.25)")

    return round(min(1.0, risk), 2), factors


def simulate_digital_twin(
    db: Session,
    svc: Service,
    action_type: str,
    parameters: dict[str, Any],
    scenario_id: str | None = None,
) -> dict[str, Any]:
    """Lightweight sandbox prediction of recovery outcome before touching production."""
    cur_lat = svc.latency_ms
    cur_err = svc.error_rate
    replica_delta = int(parameters.get("replica_delta", 0)) if action_type == "scale_deployment" else 0
    monthly_cost_delta = round(replica_delta * svc.cost_per_replica_hour * 24 * 30, 2)

    # Determine expected efficacy against current fault pattern
    if action_type == "rollback_deployment" and scenario_id in ("bad_deployment", "cbse_scan_corruption", "checkout_payment_config"):
        outcome = "success"
        pred_err = 0.001
        pred_lat = 11.5
        note = "Sandbox confirms rollback restores clean handler/config and clears cascading 5xx errors."
    elif action_type == "restart_pod" and scenario_id == "memory_leak":
        outcome = "success"
        pred_err = 0.001
        pred_lat = 10.2
        note = "Sandbox confirms pod restart reclaims leaked heap memory (~92% -> 34%) without dropping sessions."
    elif action_type == "flip_feature_flag" and scenario_id in ("cbse_scan_corruption", "checkout_payment_config"):
        outcome = "success"
        pred_err = 0.002
        pred_lat = 13.0
        note = "Sandbox predicts config flag toggle resolves immediate failure mode within 4s."
    elif action_type == "scale_deployment":
        if scenario_id == "memory_leak":
            outcome = "success"
            pred_err = 0.004
            pred_lat = 18.0
            note = f"Sandbox shows +1 replica relieves pressure (+${monthly_cost_delta}/mo)."
        elif scenario_id in ("bad_deployment", "cbse_scan_corruption", "checkout_payment_config"):
            outcome = "partial_success"
            pred_err = round(cur_err * 0.85, 3)
            pred_lat = round(cur_lat * 0.7, 1)
            note = "Warning: scaling does NOT fix deterministic code/config regression; rollback recommended."
        else:
            outcome = "success"
            pred_err = 0.001
            pred_lat = 11.0
            note = "Sandbox confirms capacity adjustment stays within SLO."
    elif action_type == "restart_pod" and scenario_id == "bad_deployment":
        outcome = "failure"
        pred_err = cur_err
        pred_lat = cur_lat
        note = "Sandbox predicts restart will NOT fix deterministic Null/AttributeError in v2.4.1."
    else:
        outcome = "success"
        pred_err = 0.002
        pred_lat = 14.0
        note = "Sandbox simulation completed within safe operational bounds."

    return {
        "predicted_outcome": outcome,
        "pre_action": {"latency_ms": round(cur_lat, 2), "error_rate": round(cur_err, 4)},
        "post_action": {"latency_ms": pred_lat, "error_rate": pred_err},
        "monthly_cost_delta_usd": monthly_cost_delta,
        "note": note,
    }


def build_dry_run_preview(svc: Service, action_type: str, parameters: dict[str, Any]) -> str:
    ns = "faultiq-demo"
    if action_type == "rollback_deployment":
        ver = parameters.get("target_version", svc.prev_version)
        return (
            f"[DRY-RUN K8s AppsV1Api] Patch deployment/{svc.name} in ns={ns}: "
            f"image tag {svc.version} -> {ver} (rollingUpdate maxUnavailable=0, maxSurge=1)"
        )
    if action_type == "restart_pod":
        return (
            f"[DRY-RUN K8s CoreV1Api] Evict 1 pod from deployment/{svc.name} in ns={ns} "
            f"(PodDisruptionBudget respected, blast_radius=1 replica)"
        )
    if action_type == "scale_deployment":
        delta = int(parameters.get("replica_delta", 1))
        target = max(1, svc.replicas + delta)
        return f"[DRY-RUN K8s AppsV1Api] Scale deployment/{svc.name} replicas: {svc.replicas} -> {target} in ns={ns}"
    if action_type == "flip_feature_flag":
        return f"[DRY-RUN ConfigMap] Update {svc.name} runtime flag {parameters} (zero pod restart)"
    if action_type == "isolate_service":
        return f"[DRY-RUN NetworkPolicy] Enable circuit-breaker isolation on {svc.name} in ns={ns}"
    if action_type == "drain_node":
        return f"[DRY-RUN K8s CoreV1Api] Cordon and drain 1 node hosting {svc.name}"
    return "[DRY-RUN] Unknown"


def decide_and_create_action(
    db: Session,
    incident: Incident,
    investigation: dict[str, Any],
    *,
    simulate_regression: bool = False,
) -> ActionExecution | None:
    svc = db.execute(select(Service).where(Service.name == incident.service_name)).scalar_one()

    autonomy_level = int(_get_setting(db, "autonomy_level", 2))
    conf_thresh = float(_get_setting(db, "confidence_threshold", 0.70))
    risk_thresh = float(_get_setting(db, "risk_approval_threshold", 0.50))

    # Scope gate
    if not svc.in_autonomous_scope:
        incident.status = "escalated"
        incident.outcome = "escalated"
        incident.loop_stage = "decide"
        append_audit_log(
            db,
            actor_id="decision-engine",
            event_type="SCOPE_GATE_ESCALATION",
            service_name=svc.name,
            incident_id=incident.id,
            decision="ESCALATE",
            outcome="out_of_autonomous_scope",
            details={"reason": f"{svc.name} is marked out of autonomous scope."},
        )
        db.commit()
        return None

    # Business-aware autopilot: shed P2 load if a P0 service is degraded/critical
    if svc.criticality == "P0":
        p2_services = db.execute(select(Service).where(Service.criticality == "P2")).scalars().all()
        for p2 in p2_services:
            if not p2.shed_load:
                p2.shed_load = True
                append_audit_log(
                    db,
                    actor_id="business-autopilot",
                    event_type="P2_LOAD_SHEDDING_ENABLED",
                    service_name=p2.name,
                    incident_id=incident.id,
                    decision="SHED_P2_LOAD",
                    outcome="protecting_p0",
                    details={"protected_p0_service": svc.name},
                )

    candidates = investigation.get("recommended_actions") or []
    valid_candidates = [c for c in candidates if c.get("action_type") in ALLOW_LIST_ACTIONS]
    if not valid_candidates:
        incident.status = "escalated"
        incident.outcome = "escalated"
        append_audit_log(
            db,
            actor_id="decision-engine",
            event_type="ALLOW_LIST_BLOCKED",
            service_name=svc.name,
            incident_id=incident.id,
            decision="ESCALATE",
            outcome="no_allowlisted_action",
            details={"raw_candidates": candidates},
        )
        db.commit()
        return None

    # Score and test each candidate in Digital Twin
    scored = []
    for c in valid_candidates:
        atype = c["action_type"]
        params = c.get("parameters") or {}
        risk, factors = compute_risk_score(db, svc, atype, params)
        twin = simulate_digital_twin(db, svc, atype, params, scenario_id=incident.scenario_id)
        outcome_bonus = 0.0 if twin["predicted_outcome"] == "success" else (0.35 if twin["predicted_outcome"] == "partial_success" else 0.7)
        rank_score = risk + outcome_bonus
        scored.append((rank_score, atype, params, risk, factors, twin, c.get("rationale", "")))

    scored.sort(key=lambda x: x[0])
    _, best_action, best_params, best_risk, risk_factors, best_twin, rationale = scored[0]

    # Store digital twin summary on incident
    incident.digital_twin_json = best_twin

    # Rate limit check: max 1 action per minute per service
    now = datetime.now(timezone.utc)
    rate_limited = False
    if svc.last_action_at:
        last_dt = svc.last_action_at if svc.last_action_at.tzinfo else svc.last_action_at.replace(tzinfo=timezone.utc)
        if (now - last_dt).total_seconds() < 60.0:
            rate_limited = True

    confidence = float(investigation.get("confidence", 0.0))
    requires_approval = False
    gate_reasons: list[str] = []

    if rate_limited:
        requires_approval = True
        gate_reasons.append("Rate limit (max 1 action/min/service) triggered")
    if confidence < conf_thresh:
        requires_approval = True
        gate_reasons.append(f"Confidence {confidence:.2f} < {conf_thresh:.2f} threshold")
    if best_risk > risk_thresh:
        requires_approval = True
        gate_reasons.append(f"Risk score {best_risk:.2f} > {risk_thresh:.2f} threshold")
    if svc.criticality == "P0":
        requires_approval = True
        gate_reasons.append("Service is P0 (mandatory human approval)")
    if autonomy_level == 1:
        requires_approval = True
        gate_reasons.append("Autonomy Level 1 (Recommend-only)")
    elif autonomy_level == 2:
        requires_approval = True
        gate_reasons.append("Autonomy Level 2 (Approve-then-act)")
    elif autonomy_level == 3 and best_action not in ("restart_pod", "flip_feature_flag", "scale_deployment"):
        requires_approval = True
        gate_reasons.append(f"Autonomy Level 3 requires approval for {best_action}")

    dry_run = build_dry_run_preview(svc, best_action, best_params)
    gate_reason = "; ".join(gate_reasons) if gate_reasons else "Level 3 low-risk pre-approved autonomous gate passed"

    action_row = ActionExecution(
        incident_id=incident.id,
        service_name=svc.name,
        action_type=best_action,
        parameters_json={**best_params, "rationale": rationale, "risk_factors": risk_factors},
        risk_score=best_risk,
        confidence=confidence,
        requires_approval=requires_approval,
        gate_reason=gate_reason,
        dry_run_preview=dry_run,
        digital_twin_result_json=best_twin,
        status="pending_approval" if requires_approval else "approved",
        approved_by=None if requires_approval else "autonomous-policy:L3",
        simulate_regression=simulate_regression,
    )
    db.add(action_row)
    incident.loop_stage = "decide"
    incident.status = "awaiting_approval" if requires_approval else "executing"
    db.commit()
    db.refresh(action_row)

    append_audit_log(
        db,
        actor_id="decision-engine",
        event_type="ACTION_PROPOSED",
        service_name=svc.name,
        incident_id=incident.id,
        action_id=action_row.id,
        decision="REQUIRE_APPROVAL" if requires_approval else "AUTO_APPROVE",
        outcome=action_row.status,
        details={
            "action_type": best_action,
            "risk_score": best_risk,
            "confidence": confidence,
            "gate_reason": gate_reason,
        },
    )
    return action_row
