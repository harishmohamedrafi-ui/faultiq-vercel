import asyncio
from datetime import datetime, timezone
import json
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import ActionExecution, Incident, Service
from .ai_engine import investigate_incident
from .anomaly import detect_anomalies
from .audit import append_audit_log
from .decision import decide_and_create_action
from .executor import execute_action
from .reporting import generate_incident_report_markdown
from .telemetry import SCENARIO_CATALOG, telemetry_state, tick_telemetry
from .verifier import verify_action_and_recover


class LiveEventBroker:
    def __init__(self) -> None:
        self.subscribers: set[asyncio.Queue[str]] = set()
        self.recent_events: list[dict[str, Any]] = []

    def publish(self, event_type: str, message: str, data: dict[str, Any] | None = None) -> None:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "message": message,
            "data": data or {},
        }
        self.recent_events.append(payload)
        if len(self.recent_events) > 200:
            self.recent_events = self.recent_events[-200:]
        serialized = json.dumps(payload)
        dead: list[asyncio.Queue[str]] = []
        for q in list(self.subscribers):
            try:
                q.put_nowait(serialized)
            except Exception:
                dead.append(q)
        for q in dead:
            self.subscribers.discard(q)


live_broker = LiveEventBroker()


def process_closed_loop_step(db: Session, *, simulate_regression: bool = False) -> list[Incident]:
    """Run one synchronous Monitor -> Detect -> Investigate -> Decide -> (Act/Verify if L3) step."""
    tick_telemetry(db)
    anomalies = detect_anomalies(db)
    created_incidents: list[Incident] = []

    for anomaly in anomalies:
        svc_name = anomaly["service_name"]
        fault_info = telemetry_state.active_faults.get(svc_name, {})
        scenario_id = fault_info.get("scenario_id")
        meta = SCENARIO_CATALOG.get(scenario_id, {})

        now = datetime.now(timezone.utc)
        injected_at = fault_info.get("injected_at") or now
        if injected_at.tzinfo is None:
            injected_at = injected_at.replace(tzinfo=timezone.utc)
        mttd = round(max(0.8, (now - injected_at).total_seconds()), 2)

        live_broker.publish(
            "DETECT",
            f"Anomaly detected on {svc_name} (z-score={anomaly['max_z_score']})",
            {"service_name": svc_name, "signals": anomaly["signals"]},
        )

        t_inv_start = datetime.now(timezone.utc)
        inv = investigate_incident(db, svc_name, anomaly)
        t_inv_end = datetime.now(timezone.utc)
        mtti = round(max(0.5, (t_inv_end - t_inv_start).total_seconds()), 2)

        live_broker.publish(
            "INVESTIGATE",
            f"Root cause diagnosed ({inv['ai_mode']}, conf={inv['confidence']:.0%}): {inv['root_cause_summary']}",
            {"service_name": svc_name, "judge_approved": inv["judge_verdict"]["approved"]},
        )

        # Reconstruct causal timeline
        timeline = [
            {"stage": "monitor", "ts": injected_at.isoformat(), "detail": f"Telemetry shift ingested on {svc_name}"},
            {"stage": "detect", "ts": now.isoformat(), "detail": f"Z-score/EWMA anomaly triggered (z={anomaly['max_z_score']})"},
            {"stage": "investigate", "ts": t_inv_end.isoformat(), "detail": f"Investigator + Judge completed ({inv['ai_mode']})"},
        ]

        svc = db.execute(select(Service).where(Service.name == svc_name)).scalar_one()
        severity = "critical" if svc.criticality == "P0" or anomaly["max_z_score"] >= 4.0 else "high"

        inc = Incident(
            title=meta.get("name") or f"Anomaly detected on {svc_name}",
            scenario_id=scenario_id,
            service_name=svc_name,
            status="investigating",
            severity=severity,
            loop_stage="investigate",
            root_cause_summary=inv["root_cause_summary"],
            plain_english_explanation=inv["plain_english_explanation"],
            confidence=inv["confidence"],
            ai_mode=inv["ai_mode"],
            fallback_reason=inv.get("fallback_reason", ""),
            judge_verdict_json=inv["judge_verdict"],
            timeline_json=timeline,
            evidence_json=inv["evidence"],
            hypotheses_json=inv["hypotheses"],
            recommended_actions_json=inv["recommended_actions"],
            ground_truth_root_cause=meta.get("ground_truth_root_cause", ""),
            ground_truth_action=meta.get("ground_truth_action", ""),
            detected_at=now,
            investigated_at=t_inv_end,
            mttd_seconds=mttd,
            mtti_seconds=mtti,
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)

        append_audit_log(
            db,
            actor_id="investigator-agent",
            event_type="INCIDENT_DIAGNOSED",
            service_name=svc_name,
            incident_id=inc.id,
            decision="DIAGNOSE",
            outcome=inc.ai_mode,
            details={"confidence": inc.confidence, "judge_approved": inv["judge_verdict"]["approved"]},
        )

        action = decide_and_create_action(db, inc, inv, simulate_regression=simulate_regression)
        if action:
            live_broker.publish(
                "DECIDE",
                f"Proposed {action.action_type} on {svc_name} (risk={action.risk_score:.2f}, approval_required={action.requires_approval})",
                {"incident_id": inc.id, "action_id": action.id, "gate_reason": action.gate_reason},
            )
            if not action.requires_approval and action.status == "approved":
                live_broker.publish(
                    "ACT",
                    f"Autonomy Level 3 executing {action.action_type} on {svc_name}",
                    {"incident_id": inc.id, "action_id": action.id},
                )
                execute_action(db, action, actor_id="autonomous-policy:L3")
                ver = verify_action_and_recover(db, action)
                generate_incident_report_markdown(db, inc)
                live_broker.publish(
                    "VERIFY",
                    f"Verification result for {svc_name}: {ver.get('decision')}",
                    ver,
                )

        created_incidents.append(inc)

    return created_incidents


def approve_and_execute_action(
    db: Session,
    action_id: int,
    *,
    actor_id: str = "operator@faultiq.io",
    simulate_regression: bool | None = None,
) -> dict[str, Any]:
    action = db.get(ActionExecution, action_id)
    if not action:
        raise ValueError(f"Action {action_id} not found")
    if action.status != "pending_approval":
        raise ValueError(f"Action {action_id} is not pending approval (status={action.status})")

    if simulate_regression is not None:
        action.simulate_regression = simulate_regression

    action.status = "approved"
    action.approved_by = actor_id
    db.commit()

    append_audit_log(
        db,
        actor_id=actor_id,
        event_type="HUMAN_ACTION_APPROVED",
        service_name=action.service_name,
        incident_id=action.incident_id,
        action_id=action.id,
        decision="APPROVE",
        outcome="approved",
        details={"action_type": action.action_type, "simulate_regression": action.simulate_regression},
    )
    live_broker.publish(
        "ACT",
        f"Human {actor_id} approved {action.action_type} on {action.service_name}; executing...",
        {"incident_id": action.incident_id, "action_id": action.id},
    )

    execute_action(db, action, actor_id=actor_id)
    ver = verify_action_and_recover(db, action)

    incident = db.get(Incident, action.incident_id)
    if incident:
        generate_incident_report_markdown(db, incident)

    live_broker.publish(
        "VERIFY",
        f"SLO verification finished for {action.service_name}: {ver.get('decision')}",
        ver,
    )
    return {"action": action, "verification": ver}


def reject_pending_action(
    db: Session,
    action_id: int,
    *,
    actor_id: str = "operator@faultiq.io",
    reason: str = "Rejected by operator",
) -> ActionExecution:
    action = db.get(ActionExecution, action_id)
    if not action:
        raise ValueError(f"Action {action_id} not found")
    action.status = "rejected"
    action.rejected_reason = reason
    incident = db.get(Incident, action.incident_id)
    if incident:
        incident.status = "escalated"
        incident.outcome = "escalated"
    db.commit()
    append_audit_log(
        db,
        actor_id=actor_id,
        event_type="HUMAN_ACTION_REJECTED",
        service_name=action.service_name,
        incident_id=action.incident_id,
        action_id=action.id,
        decision="REJECT",
        outcome="escalated",
        details={"reason": reason},
    )
    live_broker.publish(
        "DECIDE",
        f"Human {actor_id} rejected {action.action_type} on {action.service_name}: {reason}",
        {"incident_id": action.incident_id, "action_id": action.id},
    )
    return action


async def background_loop_task(interval_seconds: float) -> None:
    while True:
        try:
            with SessionLocal() as db:
                process_closed_loop_step(db)
        except Exception as exc:
            live_broker.publish("ERROR", f"Background loop tick error: {exc}")
        await asyncio.sleep(interval_seconds)
