import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .database import Base, SessionLocal, engine, get_db
from .models import (
    ActionExecution,
    AuditLogEntry,
    DeploymentEvent,
    EvaluationRun,
    Incident,
    IncidentFeedback,
    LogEntry,
    MetricPoint,
    Service,
    SystemSetting,
)
from .schemas import (
    ActionApprovalRequest,
    ActionRejectRequest,
    FaultInjectRequest,
    FeedbackRequest,
    SettingsUpdateRequest,
)
from .seed import seed_database
from .services.anomaly import forecast_service_risks
from .services.audit import append_audit_log, verify_audit_chain
from .services.decision import ALLOW_LIST_ACTIONS
from .services.loop_worker import (
    approve_and_execute_action,
    background_loop_task,
    live_broker,
    process_closed_loop_step,
    reject_pending_action,
)
from .services.reporting import generate_incident_report_markdown, run_ground_truth_evaluation
from .services.telemetry import (
    get_scenario_catalog,
    inject_fault,
    render_prometheus_metrics,
    reset_cluster_to_healthy,
    telemetry_state,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("VERCEL") == "1" and settings.database_url.startswith("sqlite"):
        raise RuntimeError("Set DATABASE_URL to a hosted PostgreSQL database in Vercel project settings.")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    # Vercel Functions are request-driven. A loop cannot stay alive between invocations.
    task = None
    if os.getenv("VERCEL") != "1":
        task = asyncio.create_task(background_loop_task(settings.telemetry_interval_seconds))
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="FAULTIQ Control Plane", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "FAULTIQ", "executor_mode": settings.executor_mode}


@app.get("/metrics", response_class=PlainTextResponse)
def prometheus_metrics(db: Session = Depends(get_db)):
    return render_prometheus_metrics(db)


@app.get("/api/overview")
def get_overview(db: Session = Depends(get_db)):
    services = db.execute(select(Service).order_by(Service.criticality.asc(), Service.name.asc())).scalars().all()
    active_incidents = (
        db.execute(
            select(Incident)
            .where(Incident.status.in_(["detected", "investigating", "awaiting_approval", "executing", "verifying"]))
            .order_by(Incident.detected_at.desc())
        )
        .scalars()
        .all()
    )
    pending_actions = (
        db.execute(select(ActionExecution).where(ActionExecution.status == "pending_approval"))
        .scalars()
        .all()
    )
    forecasts = forecast_service_risks(db)
    unhealthy = [s for s in services if s.status != "healthy"]
    system_status = "healthy" if not unhealthy and not active_incidents else ("critical" if any(s.status == "critical" for s in unhealthy) else "degraded")
    return {
        "system_status": system_status,
        "status_label": "System Healthy" if system_status == "healthy" else f"{len(active_incidents)} Active Incident(s)",
        "active_faults": list(telemetry_state.active_faults.keys()),
        "services": services,
        "active_incidents": active_incidents,
        "pending_approvals_count": len(pending_actions),
        "forecasts": forecasts,
        "scenarios": get_scenario_catalog(),
    }


@app.get("/api/services")
def list_services(db: Session = Depends(get_db)):
    return db.execute(select(Service).order_by(Service.criticality.asc(), Service.name.asc())).scalars().all()


@app.get("/api/metrics/timeseries")
def get_metrics_timeseries(service_name: str | None = None, limit: int = 30, db: Session = Depends(get_db)):
    stmt = select(MetricPoint).order_by(MetricPoint.timestamp.desc(), MetricPoint.id.desc()).limit(limit * 10)
    if service_name:
        stmt = (
            select(MetricPoint)
            .where(MetricPoint.service_name == service_name)
            .order_by(MetricPoint.timestamp.desc(), MetricPoint.id.desc())
            .limit(limit)
        )
    rows = list(reversed(db.execute(stmt).scalars().all()))
    return [
        {
            "id": r.id,
            "service_name": r.service_name,
            "timestamp": r.timestamp.isoformat(),
            "latency_ms": r.latency_ms,
            "error_rate": r.error_rate,
            "cpu_pct": r.cpu_pct,
            "memory_pct": r.memory_pct,
            "rps": r.rps,
            "unreadable_scan_rate": r.unreadable_scan_rate,
            "idempotency_conflict_rate": r.idempotency_conflict_rate,
        }
        for r in rows
    ]


@app.get("/api/incidents")
def list_incidents(db: Session = Depends(get_db)):
    return db.execute(select(Incident).order_by(Incident.id.desc())).scalars().all()


@app.get("/api/incidents/{incident_id}")
def get_incident(incident_id: int, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    actions = (
        db.execute(select(ActionExecution).where(ActionExecution.incident_id == incident_id).order_by(ActionExecution.id.desc()))
        .scalars()
        .all()
    )
    feedbacks = (
        db.execute(select(IncidentFeedback).where(IncidentFeedback.incident_id == incident_id).order_by(IncidentFeedback.id.desc()))
        .scalars()
        .all()
    )
    return {"incident": inc, "actions": actions, "feedbacks": feedbacks}


@app.post("/api/incidents/{incident_id}/feedback")
def submit_feedback(incident_id: int, body: FeedbackRequest, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    fb = IncidentFeedback(incident_id=incident_id, rating=body.rating, correction_text=body.correction_text)
    db.add(fb)
    db.commit()
    db.refresh(fb)
    generate_incident_report_markdown(db, inc)
    append_audit_log(
        db,
        actor_id="operator@faultiq.io",
        event_type="HUMAN_FEEDBACK_RECORDED",
        service_name=inc.service_name,
        incident_id=inc.id,
        decision=body.rating.upper(),
        outcome="stored_for_learning",
        details={"correction_text": body.correction_text},
    )
    return fb


@app.get("/api/incidents/{incident_id}/report")
def export_report(incident_id: int, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    md = generate_incident_report_markdown(db, inc)
    return {"incident_id": inc.id, "markdown": md}


@app.get("/api/actions")
def list_actions(status: str | None = None, db: Session = Depends(get_db)):
    stmt = select(ActionExecution).order_by(ActionExecution.id.desc())
    if status:
        stmt = stmt.where(ActionExecution.status == status)
    return db.execute(stmt).scalars().all()


@app.post("/api/actions/{action_id}/approve")
def approve_action(action_id: int, body: ActionApprovalRequest, db: Session = Depends(get_db)):
    try:
        res = approve_and_execute_action(
            db,
            action_id,
            actor_id=body.actor_id,
            simulate_regression=body.simulate_regression,
        )
        return {"status": "ok", "action": res["action"], "verification": res["verification"]}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/actions/{action_id}/reject")
def reject_action(action_id: int, body: ActionRejectRequest, db: Session = Depends(get_db)):
    try:
        action = reject_pending_action(db, action_id, actor_id=body.actor_id, reason=body.reason)
        return {"status": "rejected", "action": action}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/audit-log")
def get_audit_log(limit: int = 100, db: Session = Depends(get_db)):
    rows = db.execute(select(AuditLogEntry).order_by(AuditLogEntry.seq.desc()).limit(limit)).scalars().all()
    chain = verify_audit_chain(db)
    return {"chain_verification": chain, "entries": rows}


@app.get("/api/live-events")
def get_live_events(db: Session = Depends(get_db)):
    # Read from the durable audit chain so the live view works across serverless instances.
    rows = db.execute(select(AuditLogEntry).order_by(AuditLogEntry.seq.desc()).limit(200)).scalars().all()
    events = [
        {
            "ts": row.timestamp.isoformat(),
            "event_type": row.event_type,
            "message": f"{row.decision or row.event_type} · {row.service_name or 'platform'} ({row.outcome})",
            "data": {
                "incident_id": row.incident_id,
                "action_id": row.action_id,
                **(row.details_json or {}),
            },
        }
        for row in reversed(rows)
    ]
    return {"events": events}


@app.websocket("/ws/live-log")
async def ws_live_log(websocket: WebSocket):
    await websocket.accept()
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
    live_broker.subscribers.add(queue)
    try:
        for ev in live_broker.recent_events[-20:]:
            await websocket.send_text(json.dumps(ev))
        while True:
            msg = await queue.get()
            await websocket.send_text(msg)
    except WebSocketDisconnect:
        live_broker.subscribers.discard(queue)
    except Exception:
        live_broker.subscribers.discard(queue)


@app.get("/api/stream/logs")
async def sse_live_logs():
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
    live_broker.subscribers.add(queue)

    async def event_gen():
        try:
            for ev in live_broker.recent_events[-15:]:
                yield f"data: {json.dumps(ev)}\n\n"
            while True:
                msg = await queue.get()
                yield f"data: {msg}\n\n"
        finally:
            live_broker.subscribers.discard(queue)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.post("/api/demo/inject-fault")
def demo_inject_fault(body: FaultInjectRequest, db: Session = Depends(get_db)):
    try:
        inj = inject_fault(db, body.scenario_id)
        live_broker.publish(
            "FAULT_INJECT",
            f"Injected scenario '{body.scenario_id}' on {inj['target_service']}",
            inj,
        )
        incidents = process_closed_loop_step(db, simulate_regression=body.simulate_regression)
        return {"injected": inj, "incidents_created": [i.id for i in incidents]}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/demo/reset")
def demo_reset(db: Session = Depends(get_db)):
    # Close any lingering open incidents cleanly when resetting demo state
    open_incs = (
        db.execute(
            select(Incident).where(
                Incident.status.in_(["detected", "investigating", "awaiting_approval", "executing", "verifying"])
            )
        )
        .scalars()
        .all()
    )
    for inc in open_incs:
        inc.status = "resolved"
        inc.outcome = "reset"
        inc.resolved_at = datetime.now(timezone.utc)
    db.commit()
    res = reset_cluster_to_healthy(db)
    live_broker.publish("RESET", "Demo cluster reset to healthy baseline.", res)
    return res


@app.get("/api/evaluation/metrics")
def get_evaluation_metrics(db: Session = Depends(get_db)):
    runs = db.execute(select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(10)).scalars().all()
    if not runs:
        latest = run_ground_truth_evaluation(db)
        runs = [latest]
    return {"latest": runs[0], "history": runs}


@app.post("/api/evaluation/run")
def trigger_evaluation(db: Session = Depends(get_db)):
    run = run_ground_truth_evaluation(db)
    live_broker.publish(
        "EVALUATION",
        f"Evaluation complete: Top-1={run.top1_accuracy:.0%}, FAR={run.false_action_rate:.0%}, MTTR={run.mttr_avg_s:.2f}s",
    )
    return run


@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    rows = db.execute(select(SystemSetting)).scalars().all()
    cfg = {r.key: r.value_json.get("value") for r in rows}
    services = db.execute(select(Service).order_by(Service.criticality.asc(), Service.name.asc())).scalars().all()
    return {
        "config": cfg,
        "allow_list": ALLOW_LIST_ACTIONS,
        "services": [
            {
                "name": s.name,
                "display_name": s.display_name,
                "criticality": s.criticality,
                "domain": s.domain,
                "in_autonomous_scope": s.in_autonomous_scope,
                "replicas": s.replicas,
                "optimal_replicas": s.optimal_replicas,
            }
            for s in services
        ],
    }


@app.put("/api/settings")
def update_settings(body: SettingsUpdateRequest, db: Session = Depends(get_db)):
    mapping = {
        "autonomy_level": body.autonomy_level,
        "z_score_threshold": body.z_score_threshold,
        "ewma_alpha": body.ewma_alpha,
        "confidence_threshold": body.confidence_threshold,
        "risk_approval_threshold": body.risk_approval_threshold,
        "llm_mode": body.llm_mode,
        "slack_webhook_url": body.slack_webhook_url,
    }
    now = datetime.now(timezone.utc)
    for k, v in mapping.items():
        if v is not None:
            row = db.get(SystemSetting, k)
            if row:
                row.value_json = {"value": v}
                row.updated_at = now
            else:
                db.add(SystemSetting(key=k, value_json={"value": v}, updated_at=now))

    if body.service_criticality_overrides:
        for svc_name, crit in body.service_criticality_overrides.items():
            if crit in ("P0", "P1", "P2"):
                svc = db.execute(select(Service).where(Service.name == svc_name)).scalar_one_or_none()
                if svc:
                    svc.criticality = crit

    if body.service_scope_overrides:
        for svc_name, in_scope in body.service_scope_overrides.items():
            svc = db.execute(select(Service).where(Service.name == svc_name)).scalar_one_or_none()
            if svc:
                svc.in_autonomous_scope = in_scope

    db.commit()
    append_audit_log(
        db,
        actor_id="operator@faultiq.io",
        event_type="SETTINGS_UPDATED",
        service_name="platform",
        decision="UPDATE_POLICY",
        outcome="applied",
        details=body.model_dump(exclude_none=True),
    )
    return get_settings(db)


@app.get("/api/topology")
def get_topology(db: Session = Depends(get_db)):
    services = db.execute(select(Service)).scalars().all()
    nodes = [
        {
            "id": s.name,
            "display_name": s.display_name,
            "criticality": s.criticality,
            "domain": s.domain,
            "status": s.status,
            "latency_ms": s.latency_ms,
            "error_rate": s.error_rate,
            "shed_load": s.shed_load,
            "replicas": s.replicas,
            "optimal_replicas": s.optimal_replicas,
        }
        for s in services
    ]
    edges = []
    for s in services:
        for dep in s.dependencies or []:
            edges.append({"id": f"{s.name}->{dep}", "source": s.name, "target": dep})
    return {"nodes": nodes, "edges": edges}


if os.getenv("VERCEL") == "1":
    frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    frontend_assets = frontend_dist / "assets"

    if frontend_assets.is_dir():
        app.mount("/assets", StaticFiles(directory=frontend_assets), name="frontend-assets")

    @app.get("/{frontend_path:path}", include_in_schema=False)
    def frontend_route(frontend_path: str):
        # Keep React Router deep links working on direct loads and page refreshes.
        if frontend_path == "api" or frontend_path.startswith(("api/", "ws/")):
            raise HTTPException(status_code=404, detail="Not found")
        index_file = frontend_dist / "index.html"
        if not index_file.is_file():
            raise HTTPException(status_code=404, detail="Frontend build not found")
        requested_file = (frontend_dist / frontend_path).resolve()
        if requested_file.is_file() and frontend_dist.resolve() in requested_file.parents:
            return FileResponse(requested_file)
        return FileResponse(index_file)
