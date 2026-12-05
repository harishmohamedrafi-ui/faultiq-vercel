from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


class ServiceOut(BaseModel):
    id: int
    name: str
    display_name: str
    domain: str
    criticality: str
    version: str
    prev_version: str
    replicas: int
    optimal_replicas: int
    cpu_pct: float
    memory_pct: float
    latency_ms: float
    error_rate: float
    rps: float
    unreadable_scan_rate: float
    idempotency_conflict_rate: float
    status: str
    shed_load: bool
    in_autonomous_scope: bool
    cost_per_replica_hour: float
    dependencies: list[str]
    feature_flags: dict[str, Any]

    model_config = {"from_attributes": True}


class FaultInjectRequest(BaseModel):
    scenario_id: str = Field(..., description="bad_deployment | memory_leak | cbse_scan_corruption | checkout_payment_config")
    simulate_regression: bool = False


class ActionApprovalRequest(BaseModel):
    actor_id: str = "operator@faultiq.io"
    simulate_regression: Optional[bool] = None


class ActionRejectRequest(BaseModel):
    actor_id: str = "operator@faultiq.io"
    reason: str = "Rejected by operator"


class FeedbackRequest(BaseModel):
    rating: str = Field(..., pattern="^(up|down)$")
    correction_text: str = ""


class SettingsUpdateRequest(BaseModel):
    autonomy_level: Optional[int] = Field(None, ge=1, le=3)
    z_score_threshold: Optional[float] = Field(None, ge=1.5, le=6.0)
    ewma_alpha: Optional[float] = Field(None, ge=0.05, le=0.9)
    confidence_threshold: Optional[float] = Field(None, ge=0.4, le=0.95)
    risk_approval_threshold: Optional[float] = Field(None, ge=0.1, le=0.9)
    llm_mode: Optional[str] = Field(None, pattern="^(auto|anthropic|openai|fallback)$")
    slack_webhook_url: Optional[str] = None
    service_criticality_overrides: Optional[dict[str, str]] = None
    service_scope_overrides: Optional[dict[str, bool]] = None


class IncidentOut(BaseModel):
    id: int
    title: str
    scenario_id: Optional[str]
    service_name: str
    status: str
    severity: str
    loop_stage: str
    root_cause_summary: str
    plain_english_explanation: str
    confidence: float
    ai_mode: str
    fallback_reason: str
    judge_verdict_json: dict[str, Any]
    timeline_json: list[dict[str, Any]]
    evidence_json: dict[str, Any]
    hypotheses_json: list[dict[str, Any]]
    recommended_actions_json: list[dict[str, Any]]
    digital_twin_json: dict[str, Any]
    ground_truth_root_cause: str
    ground_truth_action: str
    detected_at: datetime
    investigated_at: Optional[datetime]
    resolved_at: Optional[datetime]
    mttd_seconds: float
    mtti_seconds: float
    mttr_seconds: float
    outcome: str
    cost_impact_monthly: float
    report_markdown: str

    model_config = {"from_attributes": True}


class ActionExecutionOut(BaseModel):
    id: int
    incident_id: int
    service_name: str
    action_type: str
    parameters_json: dict[str, Any]
    risk_score: float
    confidence: float
    requires_approval: bool
    gate_reason: str
    dry_run_preview: str
    digital_twin_result_json: dict[str, Any]
    status: str
    approved_by: Optional[str]
    rejected_reason: Optional[str]
    rollback_action_json: dict[str, Any]
    verification_result_json: dict[str, Any]
    simulate_regression: bool
    created_at: datetime
    executed_at: Optional[datetime]
    verified_at: Optional[datetime]

    model_config = {"from_attributes": True}
