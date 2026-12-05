from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    DeploymentEvent,
    Incident,
    IncidentFeedback,
    LogEntry,
    MetricPoint,
    Service,
    SystemSetting,
    TraceSpan,
)
from .services.audit import append_audit_log


DEFAULT_SETTINGS = {
    "autonomy_level": 2,
    "z_score_threshold": 2.8,
    "ewma_alpha": 0.35,
    "confidence_threshold": 0.70,
    "risk_approval_threshold": 0.50,
    "llm_mode": "auto",
    "slack_webhook_url": "",
}

SEED_SERVICES = [
    {
        "name": "osm-evaluation-portal",
        "display_name": "CBSE OSM Evaluation Portal",
        "domain": "cbse_osm",
        "criticality": "P0",
        "version": "v3.1.2",
        "prev_version": "v3.1.1",
        "replicas": 3,
        "optimal_replicas": 3,
        "cpu_pct": 21.0,
        "memory_pct": 38.0,
        "latency_ms": 11.5,
        "error_rate": 0.001,
        "rps": 240.0,
        "cost_per_replica_hour": 0.18,
        "dependencies": ["auth-service", "osm-answer-sheet-ingest", "osm-scan-processor"],
        "feature_flags": {"strict_checksum": True, "auto_save_marks": True},
    },
    {
        "name": "osm-answer-sheet-ingest",
        "display_name": "Answer Sheet Upload & Ingest",
        "domain": "cbse_osm",
        "criticality": "P0",
        "version": "v2.4.0",
        "prev_version": "v2.3.9",
        "replicas": 2,
        "optimal_replicas": 2,
        "cpu_pct": 19.0,
        "memory_pct": 34.0,
        "latency_ms": 12.0,
        "error_rate": 0.001,
        "rps": 180.0,
        "cost_per_replica_hour": 0.16,
        "dependencies": ["auth-service", "osm-scan-processor"],
        "feature_flags": {"chunked_upload": True},
    },
    {
        "name": "osm-scan-processor",
        "display_name": "Answer Sheet Scan & OCR Pipeline",
        "domain": "cbse_osm",
        "criticality": "P1",
        "version": "v1.7.9",
        "prev_version": "v1.7.8",
        "replicas": 2,
        "optimal_replicas": 2,
        "cpu_pct": 24.0,
        "memory_pct": 40.0,
        "latency_ms": 14.0,
        "error_rate": 0.001,
        "rps": 140.0,
        "cost_per_replica_hour": 0.20,
        "dependencies": [],
        "feature_flags": {"ocr_strict_mode": False, "page_id_checksum": True},
    },
    {
        "name": "checkout-service",
        "display_name": "E-Commerce Checkout API",
        "domain": "ecommerce",
        "criticality": "P0",
        "version": "v4.2.0",
        "prev_version": "v4.1.9",
        "replicas": 3,
        "optimal_replicas": 3,
        "cpu_pct": 22.0,
        "memory_pct": 36.0,
        "latency_ms": 10.8,
        "error_rate": 0.001,
        "rps": 310.0,
        "cost_per_replica_hour": 0.18,
        "dependencies": ["auth-service", "order-service", "payment-gateway"],
        "feature_flags": {"express_checkout": True},
    },
    {
        "name": "payment-gateway",
        "display_name": "Payment & Idempotency Gateway",
        "domain": "ecommerce",
        "criticality": "P0",
        "version": "v2.9.1",
        "prev_version": "v2.9.0",
        "replicas": 2,
        "optimal_replicas": 2,
        "cpu_pct": 17.0,
        "memory_pct": 30.0,
        "latency_ms": 13.2,
        "error_rate": 0.001,
        "rps": 195.0,
        "cost_per_replica_hour": 0.18,
        "dependencies": [],
        "feature_flags": {"idempotency_guard": True, "retry_circuit_breaker": True},
    },
    {
        "name": "order-service",
        "display_name": "Order Processing Service",
        "domain": "ecommerce",
        "criticality": "P1",
        "version": "v2.4.0",
        "prev_version": "v2.3.8",
        "replicas": 3,
        "optimal_replicas": 2,
        "cpu_pct": 18.0,
        "memory_pct": 33.0,
        "latency_ms": 10.5,
        "error_rate": 0.001,
        "rps": 210.0,
        "cost_per_replica_hour": 0.14,
        "dependencies": ["inventory-service"],
        "feature_flags": {"bundle_discounts": True},
    },
    {
        "name": "inventory-service",
        "display_name": "Stock & Reservation Service",
        "domain": "ecommerce",
        "criticality": "P1",
        "version": "v1.5.3",
        "prev_version": "v1.5.2",
        "replicas": 2,
        "optimal_replicas": 2,
        "cpu_pct": 16.0,
        "memory_pct": 29.0,
        "latency_ms": 9.4,
        "error_rate": 0.001,
        "rps": 160.0,
        "cost_per_replica_hour": 0.12,
        "dependencies": [],
        "feature_flags": {},
    },
    {
        "name": "auth-service",
        "display_name": "Identity & Session Auth",
        "domain": "platform",
        "criticality": "P1",
        "version": "v2.1.0",
        "prev_version": "v2.0.4",
        "replicas": 2,
        "optimal_replicas": 2,
        "cpu_pct": 20.0,
        "memory_pct": 35.0,
        "latency_ms": 9.8,
        "error_rate": 0.001,
        "rps": 420.0,
        "cost_per_replica_hour": 0.14,
        "dependencies": [],
        "feature_flags": {"session_cache_lru": True},
    },
    {
        "name": "recommendation-engine",
        "display_name": "Product Recommendations",
        "domain": "ecommerce",
        "criticality": "P2",
        "version": "v1.3.0",
        "prev_version": "v1.2.7",
        "replicas": 4,
        "optimal_replicas": 2,
        "cpu_pct": 15.0,
        "memory_pct": 28.0,
        "latency_ms": 14.5,
        "error_rate": 0.001,
        "rps": 280.0,
        "cost_per_replica_hour": 0.15,
        "dependencies": ["inventory-service"],
        "feature_flags": {"personalized_rerank": True},
    },
    {
        "name": "analytics-collector",
        "display_name": "Telemetry & Usage Analytics",
        "domain": "platform",
        "criticality": "P2",
        "version": "v1.1.4",
        "prev_version": "v1.1.3",
        "replicas": 2,
        "optimal_replicas": 1,
        "cpu_pct": 12.0,
        "memory_pct": 24.0,
        "latency_ms": 8.2,
        "error_rate": 0.001,
        "rps": 350.0,
        "cost_per_replica_hour": 0.10,
        "dependencies": [],
        "feature_flags": {"async_batching": True},
    },
]


def seed_database(db: Session) -> None:
    existing_services = db.execute(select(Service)).scalars().all()
    if not existing_services:
        for svc in SEED_SERVICES:
            db.add(Service(**svc))
        db.commit()

    # Ensure default settings exist
    for key, val in DEFAULT_SETTINGS.items():
        row = db.get(SystemSetting, key)
        if not row:
            db.add(SystemSetting(key=key, value_json={"value": val}))
    db.commit()

    # Seed baseline telemetry history if empty (last 20 minutes, 20 points per service)
    has_metrics = db.execute(select(MetricPoint.id).limit(1)).scalar_one_or_none()
    if not has_metrics:
        now = datetime.now(timezone.utc)
        services = db.execute(select(Service)).scalars().all()
        for svc in services:
            for i in range(20, 0, -1):
                ts = now - timedelta(seconds=i * 10)
                jitter = ((i % 5) - 2) * 0.4
                db.add(
                    MetricPoint(
                        service_name=svc.name,
                        timestamp=ts,
                        latency_ms=max(4.0, round(svc.latency_ms + jitter, 2)),
                        error_rate=svc.error_rate,
                        cpu_pct=round(svc.cpu_pct + jitter, 2),
                        memory_pct=round(svc.memory_pct + jitter * 0.3, 2),
                        rps=round(svc.rps + jitter * 4, 1),
                        unreadable_scan_rate=0.001 if "osm" in svc.name else 0.0,
                        idempotency_conflict_rate=0.0,
                    )
                )
            db.add(
                DeploymentEvent(
                    service_name=svc.name,
                    version=svc.version,
                    prev_version=svc.prev_version,
                    commit_sha=f"base{svc.id:03d}a",
                    author="platform-ci",
                    summary=f"Stable baseline release {svc.version}",
                    diff_text=f"Release {svc.version} verified against SLO baseline.",
                    config_diff_json={"replicas": svc.replicas},
                    deployed_at=now - timedelta(hours=12),
                )
            )
            db.add(
                LogEntry(
                    service_name=svc.name,
                    timestamp=now - timedelta(seconds=30),
                    level="INFO",
                    trace_id=f"tr-base-{svc.name[:8]}",
                    message=f"{svc.name} health check OK (p95={svc.latency_ms}ms, err=0.1%)",
                    pattern_key="healthcheck_ok",
                    metadata_json={"version": svc.version},
                )
            )
        db.commit()

    # Seed 2 historical resolved incidents so Learning / Reports have prior context
    has_incidents = db.execute(select(Incident.id).limit(1)).scalar_one_or_none()
    if not has_incidents:
        now = datetime.now(timezone.utc)
        hist1 = Incident(
            title="[Historical] Elevated session memory growth in auth-service",
            scenario_id="memory_leak",
            service_name="auth-service",
            status="resolved",
            severity="high",
            loop_stage="learn",
            root_cause_summary="Memory leak in auth-service v2.0.4 from unbounded token cache",
            plain_english_explanation="Unbounded in-memory token cache caused memory usage to exceed 90%, slowing teacher and shopper logins.",
            confidence=0.91,
            ai_mode="fallback_rule_engine",
            fallback_reason="Historical seed record",
            judge_verdict_json={"approved": True, "hallucination_flags": [], "evidence_score": 0.92},
            timeline_json=[
                {"stage": "detect", "ts": (now - timedelta(days=2)).isoformat(), "detail": "Z-score > 3.2 on auth-service memory_pct"},
                {"stage": "investigate", "ts": (now - timedelta(days=2) + timedelta(seconds=3)).isoformat(), "detail": "Correlated heap warnings with token_store.py"},
                {"stage": "act", "ts": (now - timedelta(days=2) + timedelta(seconds=12)).isoformat(), "detail": "Executed restart_pod on auth-service"},
                {"stage": "verify", "ts": (now - timedelta(days=2) + timedelta(seconds=18)).isoformat(), "detail": "Memory dropped to 34%; latency restored to 10ms"},
            ],
            evidence_json={"log_patterns": ["unbounded session_token_cache"], "metric_peak": {"memory_pct": 92.4}},
            hypotheses_json=[{"cause": "Unbounded session cache memory leak in auth-service", "confidence": 0.91}],
            recommended_actions_json=[{"action_type": "restart_pod", "risk_score": 0.22}],
            ground_truth_root_cause="Memory leak in auth-service",
            ground_truth_action="restart_pod",
            detected_at=now - timedelta(days=2),
            investigated_at=now - timedelta(days=2) + timedelta(seconds=4),
            resolved_at=now - timedelta(days=2) + timedelta(seconds=18),
            mttd_seconds=3.8,
            mtti_seconds=4.1,
            mttr_seconds=18.2,
            outcome="success",
            cost_impact_monthly=0.0,
            report_markdown="# Historical Incident Report\n\nResolved via pod restart on `auth-service`.",
        )
        hist2 = Incident(
            title="[Historical] OSM scan batch timeout during trial upload",
            scenario_id="cbse_scan_corruption",
            service_name="osm-scan-processor",
            status="resolved",
            severity="critical",
            loop_stage="learn",
            root_cause_summary="Corrupted OCR threshold config in osm-scan-processor v1.7.7",
            plain_english_explanation="Strict OCR contrast threshold rejected valid answer sheet scans, causing marking portal errors.",
            confidence=0.94,
            ai_mode="fallback_rule_engine",
            fallback_reason="Historical seed record",
            judge_verdict_json={"approved": True, "hallucination_flags": [], "evidence_score": 0.95},
            timeline_json=[
                {"stage": "detect", "ts": (now - timedelta(days=1)).isoformat(), "detail": "Unreadable scan rate surged to 34%"},
                {"stage": "act", "ts": (now - timedelta(days=1) + timedelta(seconds=15)).isoformat(), "detail": "Rolled back osm-scan-processor to v1.7.6"},
                {"stage": "verify", "ts": (now - timedelta(days=1) + timedelta(seconds=21)).isoformat(), "detail": "Scan rejection rate returned to 0.1%"},
            ],
            evidence_json={"log_patterns": ["UnreadableScanError", "ScanPageMismatchException"]},
            hypotheses_json=[{"cause": "Over-strict OCR threshold in osm-scan-processor", "confidence": 0.94}],
            recommended_actions_json=[{"action_type": "rollback_deployment", "risk_score": 0.42}],
            ground_truth_root_cause="Corrupted OCR threshold config in osm-scan-processor",
            ground_truth_action="rollback_deployment",
            detected_at=now - timedelta(days=1),
            investigated_at=now - timedelta(days=1) + timedelta(seconds=4),
            resolved_at=now - timedelta(days=1) + timedelta(seconds=21),
            mttd_seconds=3.5,
            mtti_seconds=4.2,
            mttr_seconds=21.0,
            outcome="success",
            cost_impact_monthly=0.0,
            report_markdown="# Historical Incident Report\n\nRolled back `osm-scan-processor` to restore valid answer-sheet scanning.",
        )
        db.add_all([hist1, hist2])
        db.commit()
        db.refresh(hist1)
        db.refresh(hist2)
        db.add(
            IncidentFeedback(
                incident_id=hist2.id,
                rating="up",
                correction_text="Accurate catch. Always verify page_id_checksum alongside OCR_CONFIDENCE_MIN.",
            )
        )
        db.commit()

        append_audit_log(
            db,
            actor_id="system:bootstrap",
            event_type="PLATFORM_INITIALIZED",
            service_name="platform",
            decision="ALLOW",
            outcome="healthy",
            details={"services_seeded": len(SEED_SERVICES)},
        )
