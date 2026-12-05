from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    domain: Mapped[str] = mapped_column(String(40), default="platform")  # cbse_osm | ecommerce | platform
    criticality: Mapped[str] = mapped_column(String(4), default="P1")  # P0 | P1 | P2
    version: Mapped[str] = mapped_column(String(40), default="v1.0.0")
    prev_version: Mapped[str] = mapped_column(String(40), default="v0.9.9")
    replicas: Mapped[int] = mapped_column(Integer, default=2)
    optimal_replicas: Mapped[int] = mapped_column(Integer, default=2)
    cpu_pct: Mapped[float] = mapped_column(Float, default=18.0)
    memory_pct: Mapped[float] = mapped_column(Float, default=32.0)
    latency_ms: Mapped[float] = mapped_column(Float, default=11.0)
    error_rate: Mapped[float] = mapped_column(Float, default=0.001)
    rps: Mapped[float] = mapped_column(Float, default=120.0)
    unreadable_scan_rate: Mapped[float] = mapped_column(Float, default=0.0)
    idempotency_conflict_rate: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(24), default="healthy")  # healthy | degraded | critical | isolated
    shed_load: Mapped[bool] = mapped_column(Boolean, default=False)
    in_autonomous_scope: Mapped[bool] = mapped_column(Boolean, default=True)
    cost_per_replica_hour: Mapped[float] = mapped_column(Float, default=0.14)
    dependencies: Mapped[list] = mapped_column(JSON, default=list)
    feature_flags: Mapped[dict] = mapped_column(JSON, default=dict)
    last_action_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MetricPoint(Base):
    __tablename__ = "metric_points"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_name: Mapped[str] = mapped_column(String(80), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    latency_ms: Mapped[float] = mapped_column(Float)
    error_rate: Mapped[float] = mapped_column(Float)
    cpu_pct: Mapped[float] = mapped_column(Float)
    memory_pct: Mapped[float] = mapped_column(Float)
    rps: Mapped[float] = mapped_column(Float)
    unreadable_scan_rate: Mapped[float] = mapped_column(Float, default=0.0)
    idempotency_conflict_rate: Mapped[float] = mapped_column(Float, default=0.0)


class LogEntry(Base):
    __tablename__ = "log_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_name: Mapped[str] = mapped_column(String(80), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    level: Mapped[str] = mapped_column(String(16), default="INFO")
    trace_id: Mapped[str] = mapped_column(String(64), default="")
    message: Mapped[str] = mapped_column(Text)
    pattern_key: Mapped[str] = mapped_column(String(120), default="normal_request")
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class TraceSpan(Base):
    __tablename__ = "trace_spans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trace_id: Mapped[str] = mapped_column(String(64), index=True)
    span_id: Mapped[str] = mapped_column(String(64))
    parent_span_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    service_name: Mapped[str] = mapped_column(String(80), index=True)
    operation: Mapped[str] = mapped_column(String(120))
    duration_ms: Mapped[float] = mapped_column(Float)
    status_code: Mapped[int] = mapped_column(Integer, default=200)
    error: Mapped[bool] = mapped_column(Boolean, default=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    attributes_json: Mapped[dict] = mapped_column(JSON, default=dict)


class DeploymentEvent(Base):
    __tablename__ = "deployment_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_name: Mapped[str] = mapped_column(String(80), index=True)
    version: Mapped[str] = mapped_column(String(40))
    prev_version: Mapped[str] = mapped_column(String(40))
    commit_sha: Mapped[str] = mapped_column(String(24))
    author: Mapped[str] = mapped_column(String(80))
    summary: Mapped[str] = mapped_column(String(255))
    diff_text: Mapped[str] = mapped_column(Text)
    config_diff_json: Mapped[dict] = mapped_column(JSON, default=dict)
    deployed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200))
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    service_name: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(32), default="detected", index=True)
    severity: Mapped[str] = mapped_column(String(16), default="high")
    loop_stage: Mapped[str] = mapped_column(String(24), default="detect")
    root_cause_summary: Mapped[str] = mapped_column(Text, default="")
    plain_english_explanation: Mapped[str] = mapped_column(Text, default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    ai_mode: Mapped[str] = mapped_column(String(40), default="fallback_rule_engine")
    fallback_reason: Mapped[str] = mapped_column(String(255), default="")
    judge_verdict_json: Mapped[dict] = mapped_column(JSON, default=dict)
    timeline_json: Mapped[list] = mapped_column(JSON, default=list)
    evidence_json: Mapped[dict] = mapped_column(JSON, default=dict)
    hypotheses_json: Mapped[list] = mapped_column(JSON, default=list)
    recommended_actions_json: Mapped[list] = mapped_column(JSON, default=list)
    digital_twin_json: Mapped[dict] = mapped_column(JSON, default=dict)
    ground_truth_root_cause: Mapped[str] = mapped_column(String(200), default="")
    ground_truth_action: Mapped[str] = mapped_column(String(80), default="")
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    investigated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mttd_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    mtti_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    mttr_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    outcome: Mapped[str] = mapped_column(String(32), default="open")
    cost_impact_monthly: Mapped[float] = mapped_column(Float, default=0.0)
    report_markdown: Mapped[str] = mapped_column(Text, default="")


class ActionExecution(Base):
    __tablename__ = "action_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), index=True)
    service_name: Mapped[str] = mapped_column(String(80), index=True)
    action_type: Mapped[str] = mapped_column(String(48))
    parameters_json: Mapped[dict] = mapped_column(JSON, default=dict)
    risk_score: Mapped[float] = mapped_column(Float, default=0.5)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    gate_reason: Mapped[str] = mapped_column(String(255), default="")
    dry_run_preview: Mapped[str] = mapped_column(Text, default="")
    digital_twin_result_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="pending_approval", index=True)
    approved_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    rejected_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rollback_action_json: Mapped[dict] = mapped_column(JSON, default=dict)
    verification_result_json: Mapped[dict] = mapped_column(JSON, default=dict)
    simulate_regression: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLogEntry(Base):
    __tablename__ = "audit_log_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seq: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    actor_id: Mapped[str] = mapped_column(String(80))
    event_type: Mapped[str] = mapped_column(String(64))
    service_name: Mapped[str] = mapped_column(String(80), default="")
    incident_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decision: Mapped[str] = mapped_column(String(64), default="")
    outcome: Mapped[str] = mapped_column(String(64), default="")
    details_json: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))


class IncidentFeedback(Base):
    __tablename__ = "incident_feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), index=True)
    rating: Mapped[str] = mapped_column(String(16))  # up | down
    correction_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    scenarios_tested: Mapped[int] = mapped_column(Integer, default=0)
    mttd_avg_s: Mapped[float] = mapped_column(Float, default=0.0)
    mtti_avg_s: Mapped[float] = mapped_column(Float, default=0.0)
    mttr_avg_s: Mapped[float] = mapped_column(Float, default=0.0)
    top1_accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    top3_accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    false_positive_rate: Mapped[float] = mapped_column(Float, default=0.0)
    false_action_rate: Mapped[float] = mapped_column(Float, default=0.0)
    details_json: Mapped[list] = mapped_column(JSON, default=list)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value_json: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
