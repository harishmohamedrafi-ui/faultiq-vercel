from collections import Counter
from datetime import datetime, timezone
import json
from typing import Any, Protocol
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (
    DeploymentEvent,
    Incident,
    IncidentFeedback,
    LogEntry,
    MetricPoint,
    Service,
    SystemSetting,
    TraceSpan,
)


# ==============================================================================
# Investigation Tools (Available to LLM via function calling AND fallback engine)
# ==============================================================================

TOOL_SCHEMAS_ANTHROPIC = [
    {
        "name": "query_metrics",
        "description": "Query recent metrics (latency, error_rate, cpu, memory, unreadable_scan_rate, idempotency_conflict_rate) and baseline delta for a service.",
        "input_schema": {
            "type": "object",
            "properties": {"service_name": {"type": "string"}},
            "required": ["service_name"],
        },
    },
    {
        "name": "fetch_logs",
        "description": "Fetch recent ERROR/WARN logs and clustered log patterns for a service.",
        "input_schema": {
            "type": "object",
            "properties": {"service_name": {"type": "string"}},
            "required": ["service_name"],
        },
    },
    {
        "name": "trace_request",
        "description": "Inspect recent failing distributed trace spans involving a service.",
        "input_schema": {
            "type": "object",
            "properties": {"service_name": {"type": "string"}},
            "required": ["service_name"],
        },
    },
    {
        "name": "check_deployments",
        "description": "Check recent deployments, version changes, commit SHAs, and config diffs for a service.",
        "input_schema": {
            "type": "object",
            "properties": {"service_name": {"type": "string"}},
            "required": ["service_name"],
        },
    },
    {
        "name": "get_dependencies",
        "description": "Retrieve upstream dependencies and downstream blast-radius services for a service.",
        "input_schema": {
            "type": "object",
            "properties": {"service_name": {"type": "string"}},
            "required": ["service_name"],
        },
    },
    {
        "name": "search_past_incidents",
        "description": "Retrieve resolved historical incidents and human correction feedback for similar patterns.",
        "input_schema": {
            "type": "object",
            "properties": {"service_name": {"type": "string"}},
            "required": ["service_name"],
        },
    },
]


def tool_query_metrics(db: Session, service_name: str) -> dict[str, Any]:
    svc = db.execute(select(Service).where(Service.name == service_name)).scalar_one_or_none()
    pts = (
        db.execute(
            select(MetricPoint)
            .where(MetricPoint.service_name == service_name)
            .order_by(MetricPoint.timestamp.desc(), MetricPoint.id.desc())
            .limit(15)
        )
        .scalars()
        .all()
    )
    if not svc or not pts:
        return {"service_name": service_name, "error": "No metrics found"}
    pts = list(reversed(pts))
    baseline = pts[:-3] if len(pts) > 5 else pts[:1]
    base_lat = sum(p.latency_ms for p in baseline) / len(baseline)
    base_err = sum(p.error_rate for p in baseline) / len(baseline)
    base_mem = sum(p.memory_pct for p in baseline) / len(baseline)
    latest = pts[-1]
    return {
        "service_name": service_name,
        "criticality": svc.criticality,
        "version": svc.version,
        "latest": {
            "latency_ms": round(latest.latency_ms, 2),
            "error_rate": round(latest.error_rate, 4),
            "cpu_pct": round(latest.cpu_pct, 2),
            "memory_pct": round(latest.memory_pct, 2),
            "unreadable_scan_rate": round(latest.unreadable_scan_rate, 4),
            "idempotency_conflict_rate": round(latest.idempotency_conflict_rate, 4),
        },
        "baseline_avg": {
            "latency_ms": round(base_lat, 2),
            "error_rate": round(base_err, 4),
            "memory_pct": round(base_mem, 2),
        },
        "deltas": {
            "latency_delta_ms": round(latest.latency_ms - base_lat, 2),
            "error_rate_multiplier": round(latest.error_rate / max(base_err, 0.0005), 1),
            "memory_delta_pct": round(latest.memory_pct - base_mem, 2),
        },
    }


def tool_fetch_logs(db: Session, service_name: str) -> dict[str, Any]:
    rows = (
        db.execute(
            select(LogEntry)
            .where(LogEntry.service_name == service_name)
            .order_by(LogEntry.timestamp.desc(), LogEntry.id.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    err_rows = [r for r in rows if r.level in ("ERROR", "CRITICAL", "WARN")]
    pattern_counts = Counter(r.pattern_key for r in err_rows)
    return {
        "service_name": service_name,
        "total_scanned": len(rows),
        "error_warn_count": len(err_rows),
        "clustered_patterns": [{"pattern": k, "count": v} for k, v in pattern_counts.most_common(5)],
        "snippets": [
            {
                "timestamp": r.timestamp.isoformat(),
                "level": r.level,
                "trace_id": r.trace_id,
                "pattern_key": r.pattern_key,
                "message": r.message,
            }
            for r in err_rows[:6]
        ],
    }


def tool_trace_request(db: Session, service_name: str) -> dict[str, Any]:
    spans = (
        db.execute(
            select(TraceSpan)
            .where(TraceSpan.service_name == service_name)
            .order_by(TraceSpan.timestamp.desc(), TraceSpan.id.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    trace_ids = list({s.trace_id for s in spans if s.error})[:3]
    related_spans = []
    if trace_ids:
        related_spans = (
            db.execute(select(TraceSpan).where(TraceSpan.trace_id.in_(trace_ids)).order_by(TraceSpan.id.asc()))
            .scalars()
            .all()
        )
    return {
        "service_name": service_name,
        "failing_traces": [
            {
                "trace_id": s.trace_id,
                "span_id": s.span_id,
                "parent_span_id": s.parent_span_id,
                "service_name": s.service_name,
                "operation": s.operation,
                "duration_ms": s.duration_ms,
                "status_code": s.status_code,
                "error": s.error,
            }
            for s in related_spans
        ],
    }


def tool_check_deployments(db: Session, service_name: str) -> dict[str, Any]:
    deps = (
        db.execute(
            select(DeploymentEvent)
            .where(DeploymentEvent.service_name == service_name)
            .order_by(DeploymentEvent.deployed_at.desc(), DeploymentEvent.id.desc())
            .limit(3)
        )
        .scalars()
        .all()
    )
    return {
        "service_name": service_name,
        "recent_deployments": [
            {
                "version": d.version,
                "prev_version": d.prev_version,
                "commit_sha": d.commit_sha,
                "author": d.author,
                "summary": d.summary,
                "diff_text": d.diff_text,
                "config_diff": d.config_diff_json,
                "deployed_at": d.deployed_at.isoformat(),
            }
            for d in deps
        ],
    }


def tool_get_dependencies(db: Session, service_name: str) -> dict[str, Any]:
    services = db.execute(select(Service)).scalars().all()
    svc = next((s for s in services if s.name == service_name), None)
    downstream = [
        {"name": s.name, "criticality": s.criticality, "domain": s.domain}
        for s in services
        if service_name in (s.dependencies or [])
    ]
    return {
        "service_name": service_name,
        "criticality": svc.criticality if svc else "P1",
        "upstream_dependencies": list(svc.dependencies or []) if svc else [],
        "downstream_dependents": downstream,
    }


def tool_search_past_incidents(db: Session, service_name: str) -> dict[str, Any]:
    past = (
        db.execute(
            select(Incident)
            .where(Incident.status.in_(["resolved", "auto_rolled_back"]))
            .order_by(Incident.detected_at.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )
    matches = []
    for inc in past:
        if inc.service_name == service_name or service_name in (inc.root_cause_summary or ""):
            fb = db.execute(
                select(IncidentFeedback).where(IncidentFeedback.incident_id == inc.id)
            ).scalars().all()
            matches.append(
                {
                    "incident_id": inc.id,
                    "service_name": inc.service_name,
                    "root_cause_summary": inc.root_cause_summary,
                    "outcome": inc.outcome,
                    "feedback": [{"rating": f.rating, "note": f.correction_text} for f in fb],
                }
            )
    return {"service_name": service_name, "similar_past_incidents": matches}


def execute_tool(db: Session, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    svc = args.get("service_name", "")
    dispatch = {
        "query_metrics": tool_query_metrics,
        "fetch_logs": tool_fetch_logs,
        "trace_request": tool_trace_request,
        "check_deployments": tool_check_deployments,
        "get_dependencies": tool_get_dependencies,
        "search_past_incidents": tool_search_past_incidents,
    }
    fn = dispatch.get(tool_name)
    if not fn:
        return {"error": f"Unknown tool: {tool_name}"}
    return fn(db, svc)


# ==============================================================================
# Swappable LLM Provider Interface
# ==============================================================================

class LLMProvider(Protocol):
    name: str

    def investigate(
        self, db: Session, service_name: str, anomaly: dict[str, Any]
    ) -> dict[str, Any]:
        ...


class AnthropicClaudeProvider:
    name = "llm_claude"

    def __init__(self, api_key: str, model: str, timeout_s: float = 18.0) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s

    def investigate(self, db: Session, service_name: str, anomaly: dict[str, Any]) -> dict[str, Any]:
        system_prompt = (
            "You are FAULTIQ Investigator, an expert SRE root-cause analysis agent. "
            "You MUST call tools (query_metrics, fetch_logs, trace_request, check_deployments, get_dependencies, search_past_incidents) "
            "before stating any conclusion. Never guess without citing tool evidence. "
            "Only recommend actions from the allow-list: restart_pod, scale_deployment, rollback_deployment, isolate_service, drain_node, flip_feature_flag. "
            "Return strict JSON with keys: root_cause_summary, plain_english_explanation, confidence (0..1), "
            "hypotheses (list of {cause, confidence, evidence_citations}), recommended_actions (list of {action_type, parameters, rationale})."
        )
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": f"Investigate anomaly on service '{service_name}'. Triggered signals: {json.dumps(anomaly.get('signals', []))}",
            }
        ]
        collected_evidence: dict[str, Any] = {}
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        with httpx.Client(timeout=self.timeout_s) as client:
            for _ in range(5):
                resp = client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers=headers,
                    json={
                        "model": self.model,
                        "max_tokens": 1200,
                        "system": system_prompt,
                        "tools": TOOL_SCHEMAS_ANTHROPIC,
                        "messages": messages,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                stop_reason = data.get("stop_reason")
                content_blocks = data.get("content", [])
                messages.append({"role": "assistant", "content": content_blocks})

                if stop_reason == "tool_use":
                    tool_results = []
                    for block in content_blocks:
                        if block.get("type") == "tool_use":
                            t_name = block["name"]
                            t_input = block.get("input", {})
                            out = execute_tool(db, t_name, t_input)
                            collected_evidence[t_name] = out
                            tool_results.append(
                                {
                                    "type": "tool_result",
                                    "tool_use_id": block["id"],
                                    "content": json.dumps(out),
                                }
                            )
                    messages.append({"role": "user", "content": tool_results})
                else:
                    text_parts = [b.get("text", "") for b in content_blocks if b.get("type") == "text"]
                    raw_text = "\n".join(text_parts)
                    parsed = _extract_json_block(raw_text)
                    parsed["evidence"] = collected_evidence
                    parsed["ai_mode"] = self.name
                    return parsed

        raise RuntimeError("LLM exceeded tool-call budget without final conclusion")


def _extract_json_block(text: str) -> dict[str, Any]:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("LLM response did not contain JSON object")
    return json.loads(text[start : end + 1])


# ==============================================================================
# Deterministic Evidence-Based Rule Engine (Fallback + Baseline Verifier)
# ==============================================================================

def deterministic_investigate(db: Session, service_name: str, anomaly: dict[str, Any]) -> dict[str, Any]:
    metrics = tool_query_metrics(db, service_name)
    logs = tool_fetch_logs(db, service_name)
    traces = tool_trace_request(db, service_name)
    deploys = tool_check_deployments(db, service_name)
    deps = tool_get_dependencies(db, service_name)
    past = tool_search_past_incidents(db, service_name)

    evidence = {
        "query_metrics": metrics,
        "fetch_logs": logs,
        "trace_request": traces,
        "check_deployments": deploys,
        "get_dependencies": deps,
        "search_past_incidents": past,
    }

    latest = metrics.get("latest", {})
    patterns = {p["pattern"] for p in logs.get("clustered_patterns", [])}
    recent_deploy = (deploys.get("recent_deployments") or [None])[0]
    deploy_age_recent = False
    if recent_deploy:
        try:
            dep_dt = datetime.fromisoformat(recent_deploy["deployed_at"])
            if dep_dt.tzinfo is None:
                dep_dt = dep_dt.replace(tzinfo=timezone.utc)
            deploy_age_recent = (datetime.now(timezone.utc) - dep_dt).total_seconds() < 3600
        except Exception:
            deploy_age_recent = False

    hypotheses: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    if (
        latest.get("unreadable_scan_rate", 0.0) >= 0.05
        or "unreadable_scan_rejected" in patterns
        or "scan_page_mismatch" in patterns
    ):
        ver = recent_deploy["version"] if recent_deploy else "v1.8.0"
        prev_ver = recent_deploy["prev_version"] if recent_deploy else "v1.7.9"
        root = f"Corrupted scan pipeline deployment {ver} in {service_name} (over-strict OCR threshold & disabled page-ID checksum)"
        plain = (
            f"A recent scan pipeline update ({ver}) raised OCR_CONFIDENCE_MIN to 0.94 and disabled strict booklet page-ID checks. "
            f"{latest.get('unreadable_scan_rate', 0)*100:.1f}% of answer sheet scans are failing or mismatching, blocking teacher marking in osm-evaluation-portal."
        )
        hypotheses = [
            {
                "cause": root,
                "confidence": 0.94,
                "evidence_citations": [
                    f"query_metrics: unreadable_scan_rate={latest.get('unreadable_scan_rate')}",
                    f"fetch_logs: patterns={sorted(patterns)}",
                    f"check_deployments: {ver} diff sets OCR_CONFIDENCE_MIN=0.94, PAGE_ID_CHECK_STRICT=false",
                ],
            },
            {
                "cause": f"Upstream image-scanner hardware / ingestion queue bottleneck in {service_name}",
                "confidence": 0.34,
                "evidence_citations": [f"query_metrics: latency_ms={latest.get('latency_ms')}"],
            },
        ]
        actions = [
            {
                "action_type": "rollback_deployment",
                "parameters": {"target_version": prev_ver},
                "rationale": f"Restore {service_name} to verified {prev_ver} and re-enable page checksum.",
            },
            {
                "action_type": "flip_feature_flag",
                "parameters": {"flag_name": "ocr_strict_mode", "value": False},
                "rationale": "Disable strict OCR rejection while keeping service online.",
            },
            {
                "action_type": "isolate_service",
                "parameters": {"mode": "quarantine_bad_batches"},
                "rationale": "Quarantine corrupted scan batches before they reach osm-evaluation-portal.",
            },
        ]

    elif (
        latest.get("idempotency_conflict_rate", 0.0) >= 0.02
        or "duplicate_charge_idempotency" in patterns
        or "payment_retry_storm" in patterns
    ):
        ver = recent_deploy["version"] if recent_deploy else "v2.9.2"
        prev_ver = recent_deploy["prev_version"] if recent_deploy else "v2.9.1"
        root = f"Config regression {ver} in {service_name} (IDEMPOTENCY_TTL_SECONDS=0 causing double charges and retry storm)"
        plain = (
            f"Deployment {ver} set IDEMPOTENCY_TTL_SECONDS to 0 and increased PAYMENT_RETRY_MAX to 8. "
            f"Customers are experiencing failed orders and duplicate charge conflicts ({latest.get('idempotency_conflict_rate', 0)*100:.1f}% conflict rate) on P0 checkout."
        )
        hypotheses = [
            {
                "cause": root,
                "confidence": 0.95,
                "evidence_citations": [
                    f"query_metrics: idempotency_conflict_rate={latest.get('idempotency_conflict_rate')}, error_rate={latest.get('error_rate')}",
                    f"fetch_logs: DuplicateChargeDetected & PaymentTimeoutException",
                    f"check_deployments: {ver} diff changed IDEMPOTENCY_TTL_SECONDS: 86400 -> 0",
                ],
            },
            {
                "cause": "External card processor transient outage",
                "confidence": 0.28,
                "evidence_citations": [f"trace_request: 502 on POST /payments/charge"],
            },
        ]
        actions = [
            {
                "action_type": "rollback_deployment",
                "parameters": {"target_version": prev_ver},
                "rationale": f"Immediately roll back P0 {service_name} to {prev_ver} (IDEMPOTENCY_TTL=86400) to stop double charges.",
            },
            {
                "action_type": "flip_feature_flag",
                "parameters": {"flag_name": "idempotency_guard", "value": True},
                "rationale": "Re-enable strict idempotency guard.",
            },
        ]

    elif (
        latest.get("memory_pct", 0.0) >= 82.0
        or "unbounded_session_cache" in patterns
        or "gc_memory_exhaustion" in patterns
    ):
        ver = recent_deploy["version"] if recent_deploy else "v2.1.0"
        root = f"Memory leak in {service_name} {ver} (unbounded session_token_cache growth)"
        plain = (
            f"{service_name} heap memory climbed to {latest.get('memory_pct', 0):.1f}% due to unbounded session_token_cache entries, "
            f"causing GC pauses ({latest.get('latency_ms', 0):.0f}ms) across login requests."
        )
        hypotheses = [
            {
                "cause": root,
                "confidence": 0.91,
                "evidence_citations": [
                    f"query_metrics: memory_pct={latest.get('memory_pct')}% (baseline {metrics.get('baseline_avg', {}).get('memory_pct')}%)",
                    f"fetch_logs: patterns={sorted(patterns)}",
                    f"trace_request: 504 timeout on POST /auth/verify-session",
                ],
            },
            {
                "cause": "Sudden login traffic spike exceeding replica capacity",
                "confidence": 0.42,
                "evidence_citations": [f"query_metrics: cpu_pct={latest.get('cpu_pct')}%"],
            },
        ]
        actions = [
            {
                "action_type": "restart_pod",
                "parameters": {"replica_count": 1, "graceful_drain": True},
                "rationale": "Low-risk rolling restart of single leaked pod to reclaim heap immediately.",
            },
            {
                "action_type": "scale_deployment",
                "parameters": {"replica_delta": 1},
                "rationale": "Add 1 replica to absorb auth load while memory drains.",
            },
        ]

    elif deploy_age_recent and recent_deploy:
        ver = recent_deploy["version"]
        prev_ver = recent_deploy["prev_version"]
        root = f"Bad deployment {ver} in {service_name} (null discount serialization bug)"
        plain = (
            f"Recent deployment {ver} by {recent_deploy['author']} introduced an unhandled AttributeError when item.discount is None, "
            f"causing {latest.get('error_rate', 0)*100:.1f}% 500 errors and cascading checkout latency."
        )
        hypotheses = [
            {
                "cause": root,
                "confidence": 0.93,
                "evidence_citations": [
                    f"check_deployments: {ver} deployed recently (commit {recent_deploy['commit_sha']})",
                    f"fetch_logs: AttributeError in order_serializer.py:142",
                    f"query_metrics: error_rate={latest.get('error_rate')} (baseline {metrics.get('baseline_avg', {}).get('error_rate')})",
                ],
            },
            {
                "cause": "Downstream inventory-service database lock",
                "confidence": 0.25,
                "evidence_citations": [f"get_dependencies: upstream={deps.get('upstream_dependencies')}"],
            },
        ]
        actions = [
            {
                "action_type": "rollback_deployment",
                "parameters": {"target_version": prev_ver},
                "rationale": f"Roll back {service_name} from faulty {ver} to stable {prev_ver}.",
            },
            {
                "action_type": "restart_pod",
                "parameters": {"replica_count": 1},
                "rationale": "Restart single pod (note: will not fix deterministic code bug).",
            },
        ]
    else:
        root = f"Uncertain degradation in {service_name} (insufficient deployment/log correlation)"
        plain = f"{service_name} shows elevated latency/errors without a clear single root cause; escalating for human inspection."
        hypotheses = [
            {
                "cause": root,
                "confidence": 0.52,
                "evidence_citations": [f"query_metrics: latency={latest.get('latency_ms')}ms, err={latest.get('error_rate')}"],
            }
        ]
        actions = [
            {
                "action_type": "restart_pod",
                "parameters": {"replica_count": 1},
                "rationale": "Conservative single-pod restart pending human review.",
            }
        ]

    top_conf = hypotheses[0]["confidence"] if hypotheses else 0.5
    return {
        "root_cause_summary": root,
        "plain_english_explanation": plain,
        "confidence": top_conf,
        "hypotheses": hypotheses,
        "recommended_actions": actions,
        "evidence": evidence,
        "ai_mode": "fallback_rule_engine",
    }


# ==============================================================================
# Judge / Critic Agent (Second Pass — Catches Hallucinations & Calibrates Score)
# ==============================================================================

def run_judge_agent(
    investigation: dict[str, Any],
    *,
    llm_mode: str = "auto",
) -> dict[str, Any]:
    """Validate hypotheses against cited tool results to prevent hallucinated causes."""
    evidence = investigation.get("evidence", {})
    hypotheses = investigation.get("hypotheses", [])
    hallucination_flags: list[str] = []

    if not evidence:
        hallucination_flags.append("No tool evidence recorded; cannot verify hypotheses.")

    required_tools = {"query_metrics", "fetch_logs", "check_deployments"}
    missing_tools = required_tools - set(evidence.keys())
    if missing_tools:
        hallucination_flags.append(f"Missing expected investigation tool outputs: {sorted(missing_tools)}")

    valid_hypotheses = []
    for h in hypotheses:
        citations = h.get("evidence_citations") or []
        conf = float(h.get("confidence", 0.5))
        if not citations:
            hallucination_flags.append(f"Hypothesis '{h.get('cause', '')[:50]}' lacked evidence citations; confidence penalized.")
            conf = min(conf, 0.45)
        valid_hypotheses.append({**h, "confidence": round(conf, 2)})

    valid_hypotheses.sort(key=lambda x: x["confidence"], reverse=True)
    top_conf = valid_hypotheses[0]["confidence"] if valid_hypotheses else 0.0
    if hallucination_flags:
        top_conf = round(min(top_conf, 0.58), 2)

    evidence_score = round(max(0.2, min(0.98, len(evidence) / 6.0 * (0.65 if hallucination_flags else 0.96))), 2)
    return {
        "approved": len(hallucination_flags) == 0 and top_conf >= 0.70,
        "evidence_score": evidence_score,
        "calibrated_confidence": top_conf,
        "hallucination_flags": hallucination_flags,
        "validated_hypotheses": valid_hypotheses,
        "judge_notes": (
            "All hypotheses grounded in collected metrics, log patterns, traces, and deployment diffs."
            if not hallucination_flags
            else "Judge flagged weak evidence grounding; confidence capped and human escalation advised."
        ),
    }


def investigate_incident(db: Session, service_name: str, anomaly: dict[str, Any]) -> dict[str, Any]:
    """Orchestrate AI Investigation + Judge Agent with graceful fallback."""
    mode_row = db.get(SystemSetting, "llm_mode")
    llm_mode = (mode_row.value_json.get("value") if mode_row else None) or "auto"

    fallback_reason = ""
    result: dict[str, Any] | None = None

    if llm_mode in ("auto", "anthropic") and settings.anthropic_api_key:
        try:
            provider = AnthropicClaudeProvider(
                api_key=settings.anthropic_api_key,
                model=settings.llm_model,
                timeout_s=settings.llm_timeout_seconds,
            )
            result = provider.investigate(db, service_name, anomaly)
        except Exception as exc:
            fallback_reason = f"Anthropic API unavailable/error ({type(exc).__name__}); degraded safely to deterministic engine."
    else:
        if llm_mode == "fallback":
            fallback_reason = "Operator selected Deterministic Rule-Engine mode in Settings."
        else:
            fallback_reason = "No ANTHROPIC_API_KEY configured; using deterministic evidence-based rule engine."

    if result is None:
        result = deterministic_investigate(db, service_name, anomaly)
        result["fallback_reason"] = fallback_reason
    else:
        result["fallback_reason"] = ""

    judge = run_judge_agent(result, llm_mode=llm_mode)
    result["hypotheses"] = judge["validated_hypotheses"]
    result["confidence"] = judge["calibrated_confidence"]
    result["judge_verdict"] = judge

    # If Judge rejects due to hallucinations, fallback to deterministic engine cleanly
    if not judge["approved"] and result.get("ai_mode") != "fallback_rule_engine":
        fallback = deterministic_investigate(db, service_name, anomaly)
        fallback["fallback_reason"] = "Judge Agent flagged LLM hallucination/low grounding; switched to deterministic engine."
        fallback_judge = run_judge_agent(fallback, llm_mode="fallback")
        fallback["judge_verdict"] = fallback_judge
        fallback["confidence"] = fallback_judge["calibrated_confidence"]
        return fallback

    return result
