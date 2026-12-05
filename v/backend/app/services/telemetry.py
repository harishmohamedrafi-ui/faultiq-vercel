from datetime import datetime, timezone
import random
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DeploymentEvent, LogEntry, MetricPoint, Service, TraceSpan
from .audit import append_audit_log
from ..seed import SEED_SERVICES


SCENARIO_CATALOG: dict[str, dict[str, Any]] = {
    "bad_deployment": {
        "id": "bad_deployment",
        "name": "Scenario A: Bad Deployment (Order Service)",
        "domain": "ecommerce",
        "target_service": "order-service",
        "cascading_services": ["checkout-service"],
        "ground_truth_root_cause": "Bad deployment v2.4.1 in order-service (null discount serialization bug)",
        "ground_truth_action": "rollback_deployment",
        "acceptable_actions": ["rollback_deployment"],
        "description": "order-service v2.4.1 removes a null guard on item.discount, spiking 500 errors to 21% and cascading latency to checkout-service.",
    },
    "memory_leak": {
        "id": "memory_leak",
        "name": "Scenario B: Memory Leak (Auth Service)",
        "domain": "platform",
        "target_service": "auth-service",
        "cascading_services": ["checkout-service", "osm-evaluation-portal"],
        "ground_truth_root_cause": "Memory leak in auth-service v2.1.0 (unbounded session_token_cache growth)",
        "ground_truth_action": "restart_pod",
        "acceptable_actions": ["restart_pod", "scale_deployment"],
        "description": "auth-service v2.1.0 accumulates unbounded session tokens in heap memory (>92%), triggering severe GC pauses across login flows.",
    },
    "cbse_scan_corruption": {
        "id": "cbse_scan_corruption",
        "name": "Scenario C: CBSE OSM Scan & Upload Pipeline Failure",
        "domain": "cbse_osm",
        "target_service": "osm-scan-processor",
        "cascading_services": ["osm-answer-sheet-ingest", "osm-evaluation-portal"],
        "ground_truth_root_cause": "Corrupted scan pipeline deployment v1.8.0 in osm-scan-processor (over-strict OCR threshold & disabled page-ID checksum)",
        "ground_truth_action": "rollback_deployment",
        "acceptable_actions": ["rollback_deployment", "isolate_service", "flip_feature_flag"],
        "description": "Mirrors the 2026 CBSE Class 12 OSM incident: osm-scan-processor v1.8.0 rejects blurred scans (38% unreadable) and mismatches booklet pages, breaking teacher marking.",
    },
    "checkout_payment_config": {
        "id": "checkout_payment_config",
        "name": "Scenario D: Checkout Double-Charge & Payment Failure (P0)",
        "domain": "ecommerce",
        "target_service": "payment-gateway",
        "cascading_services": ["checkout-service"],
        "ground_truth_root_cause": "Config regression v2.9.2 in payment-gateway (IDEMPOTENCY_TTL_SECONDS=0 causing double charges and retry storm)",
        "ground_truth_action": "rollback_deployment",
        "acceptable_actions": ["rollback_deployment", "flip_feature_flag"],
        "description": "Mirrors shopping outages: payment-gateway v2.9.2 sets IDEMPOTENCY_TTL_SECONDS=0 and retries=8, causing failed orders and double charges on P0 checkout.",
    },
}


class TelemetryState:
    def __init__(self) -> None:
        # active_faults: service_name -> dict(scenario_id, injected_at, severity, regression_active)
        self.active_faults: dict[str, dict[str, Any]] = {}
        self.tick_count: int = 0


telemetry_state = TelemetryState()


def get_scenario_catalog() -> list[dict[str, Any]]:
    return list(SCENARIO_CATALOG.values())


def inject_fault(db: Session, scenario_id: str) -> dict[str, Any]:
    if scenario_id not in SCENARIO_CATALOG:
        raise ValueError(f"Unknown scenario_id: {scenario_id}")

    meta = SCENARIO_CATALOG[scenario_id]
    target = meta["target_service"]
    now = datetime.now(timezone.utc)
    trace_id = f"tr-{uuid.uuid4().hex[:12]}"

    svc = db.execute(select(Service).where(Service.name == target)).scalar_one()

    telemetry_state.active_faults[target] = {
        "scenario_id": scenario_id,
        "injected_at": now,
        "tick_age": 0,
        "regression_active": False,
        "pre_action_snapshot": {
            "version": svc.version,
            "prev_version": svc.prev_version,
            "replicas": svc.replicas,
            "feature_flags": dict(svc.feature_flags or {}),
        },
    }

    if scenario_id == "bad_deployment":
        old_ver = svc.version
        svc.prev_version = old_ver
        svc.version = "v2.4.1"
        svc.error_rate = 0.21
        svc.latency_ms = 185.0
        svc.cpu_pct = 64.0
        svc.status = "critical"
        db.add(
            DeploymentEvent(
                service_name=target,
                version="v2.4.1",
                prev_version=old_ver,
                commit_sha="a91f3c8",
                author="ci-release-bot",
                summary="Refactor order item serialization for discount bundles",
                diff_text=(
                    "--- a/order_serializer.py\n"
                    "+++ b/order_serializer.py\n"
                    "- discount_amt = item.discount.amount if item.discount else 0.0\n"
                    "+ discount_amt = item.discount.amount  # assume discount object present\n"
                ),
                config_diff_json={"image": "faultiq/order-service:v2.4.1"},
                deployed_at=now,
            )
        )
        _emit_fault_logs_and_traces(
            db,
            now=now,
            trace_id=trace_id,
            service_name=target,
            caller="checkout-service",
            operation="POST /orders/create",
            duration_ms=184.0,
            status_code=500,
            logs=[
                ("ERROR", "AttributeError: 'NoneType' object has no attribute 'amount' in order_serializer.py:142", "null_discount_attribute_error"),
                ("ERROR", "HTTP 500 returned to checkout-service on /orders/create (bundle=standard)", "order_create_500"),
            ],
        )

    elif scenario_id == "memory_leak":
        svc.memory_pct = 92.5
        svc.cpu_pct = 81.0
        svc.latency_ms = 285.0
        svc.error_rate = 0.048
        svc.status = "critical"
        _emit_fault_logs_and_traces(
            db,
            now=now,
            trace_id=trace_id,
            service_name=target,
            caller="checkout-service",
            operation="POST /auth/verify-session",
            duration_ms=288.0,
            status_code=504,
            logs=[
                ("WARN", "Unbounded session_token_cache size=482190 entries (LRU eviction disabled)", "unbounded_session_cache"),
                ("ERROR", "GC overhead limit exceeded / MemoryError in token_store.py:88 (heap=92.5%)", "gc_memory_exhaustion"),
            ],
        )

    elif scenario_id == "cbse_scan_corruption":
        old_ver = svc.version
        svc.prev_version = old_ver
        svc.version = "v1.8.0"
        svc.unreadable_scan_rate = 0.38
        svc.error_rate = 0.16
        svc.latency_ms = 242.0
        svc.cpu_pct = 74.0
        svc.status = "critical"
        svc.feature_flags = {**(svc.feature_flags or {}), "ocr_strict_mode": True, "page_id_checksum": False}
        db.add(
            DeploymentEvent(
                service_name=target,
                version="v1.8.0",
                prev_version=old_ver,
                commit_sha="d44e19b",
                author="osm-pipeline-ci",
                summary="Update batch OCR threshold and parallel page splitter",
                diff_text=(
                    "--- a/scan_pipeline_config.yaml\n"
                    "+++ b/scan_pipeline_config.yaml\n"
                    "- OCR_CONFIDENCE_MIN: 0.65\n"
                    "+ OCR_CONFIDENCE_MIN: 0.94\n"
                    "- PAGE_ID_CHECK_STRICT: true\n"
                    "+ PAGE_ID_CHECK_STRICT: false\n"
                ),
                config_diff_json={"OCR_CONFIDENCE_MIN": 0.94, "PAGE_ID_CHECK_STRICT": False},
                deployed_at=now,
            )
        )
        _emit_fault_logs_and_traces(
            db,
            now=now,
            trace_id=trace_id,
            service_name=target,
            caller="osm-evaluation-portal",
            operation="POST /ocr/process-answer-sheet",
            duration_ms=245.0,
            status_code=422,
            logs=[
                ("ERROR", "UnreadableScanError: booklet=CBSE-XII-40921 contrast=0.21 < OCR_CONFIDENCE_MIN=0.94 (page rejected)", "unreadable_scan_rejected"),
                ("ERROR", "ScanPageMismatchException: booklet_id=CBSE-XII-40921 pages_uploaded=24 expected=32 checksum_skipped=true", "scan_page_mismatch"),
            ],
        )

    elif scenario_id == "checkout_payment_config":
        old_ver = svc.version
        svc.prev_version = old_ver
        svc.version = "v2.9.2"
        svc.idempotency_conflict_rate = 0.14
        svc.error_rate = 0.145
        svc.latency_ms = 265.0
        svc.cpu_pct = 76.0
        svc.status = "critical"
        svc.feature_flags = {**(svc.feature_flags or {}), "idempotency_guard": False}
        db.add(
            DeploymentEvent(
                service_name=target,
                version="v2.9.2",
                prev_version=old_ver,
                commit_sha="f82c01a",
                author="payments-ops",
                summary="Disable idempotency cache TTL to reduce Redis memory",
                diff_text=(
                    "--- a/payment_config.yaml\n"
                    "+++ b/payment_config.yaml\n"
                    "- IDEMPOTENCY_TTL_SECONDS: 86400\n"
                    "+ IDEMPOTENCY_TTL_SECONDS: 0\n"
                    "- PAYMENT_RETRY_MAX: 3\n"
                    "+ PAYMENT_RETRY_MAX: 8\n"
                ),
                config_diff_json={"IDEMPOTENCY_TTL_SECONDS": 0, "PAYMENT_RETRY_MAX": 8},
                deployed_at=now,
            )
        )
        _emit_fault_logs_and_traces(
            db,
            now=now,
            trace_id=trace_id,
            service_name=target,
            caller="checkout-service",
            operation="POST /payments/charge",
            duration_ms=268.0,
            status_code=502,
            logs=[
                ("CRITICAL", "DuplicateChargeDetected: order_id=ORD-99281 idempotency_key=missing_ttl_expired (TTL=0)", "duplicate_charge_idempotency"),
                ("ERROR", "PaymentTimeoutException: retry storm attempt=7/8 upstream=payment-gateway", "payment_retry_storm"),
            ],
        )

    # Apply cascading impact to downstream callers
    for dep_name in meta["cascading_services"]:
        dep = db.execute(select(Service).where(Service.name == dep_name)).scalar_one_or_none()
        if dep:
            dep.latency_ms = round(dep.latency_ms + 145.0, 2)
            dep.error_rate = round(max(dep.error_rate, 0.065), 4)
            dep.status = "degraded"

    db.commit()
    # Write immediate MetricPoints for target + cascading services so anomaly detector triggers right away
    _record_current_metrics(db, now)

    append_audit_log(
        db,
        actor_id="chaos-injector",
        event_type="FAULT_INJECTED",
        service_name=target,
        decision="INJECT",
        outcome=scenario_id,
        details={"scenario_id": scenario_id, "cascading": meta["cascading_services"]},
    )

    return {
        "scenario_id": scenario_id,
        "target_service": target,
        "cascading_services": meta["cascading_services"],
        "injected_at": now.isoformat(),
    }


def _emit_fault_logs_and_traces(
    db: Session,
    *,
    now: datetime,
    trace_id: str,
    service_name: str,
    caller: str,
    operation: str,
    duration_ms: float,
    status_code: int,
    logs: list[tuple[str, str, str]],
) -> None:
    root_span_id = f"sp-{uuid.uuid4().hex[:8]}"
    child_span_id = f"sp-{uuid.uuid4().hex[:8]}"
    db.add(
        TraceSpan(
            trace_id=trace_id,
            span_id=root_span_id,
            parent_span_id=None,
            service_name=caller,
            operation=f"EDGE->{service_name}",
            duration_ms=duration_ms + 18.0,
            status_code=status_code,
            error=True,
            timestamp=now,
            attributes_json={"downstream": service_name},
        )
    )
    db.add(
        TraceSpan(
            trace_id=trace_id,
            span_id=child_span_id,
            parent_span_id=root_span_id,
            service_name=service_name,
            operation=operation,
            duration_ms=duration_ms,
            status_code=status_code,
            error=True,
            timestamp=now,
            attributes_json={"fault": True},
        )
    )
    for level, msg, pattern in logs:
        db.add(
            LogEntry(
                service_name=service_name,
                timestamp=now,
                level=level,
                trace_id=trace_id,
                message=msg,
                pattern_key=pattern,
                metadata_json={"status_code": status_code},
            )
        )


def _record_current_metrics(db: Session, now: datetime) -> None:
    services = db.execute(select(Service)).scalars().all()
    for svc in services:
        db.add(
            MetricPoint(
                service_name=svc.name,
                timestamp=now,
                latency_ms=svc.latency_ms,
                error_rate=svc.error_rate,
                cpu_pct=svc.cpu_pct,
                memory_pct=svc.memory_pct,
                rps=svc.rps,
                unreadable_scan_rate=svc.unreadable_scan_rate,
                idempotency_conflict_rate=svc.idempotency_conflict_rate,
            )
        )
    db.commit()


def tick_telemetry(db: Session) -> None:
    telemetry_state.tick_count += 1
    now = datetime.now(timezone.utc)
    services = db.execute(select(Service)).scalars().all()
    baseline_map = {s["name"]: s for s in SEED_SERVICES}

    for svc in services:
        base = baseline_map.get(svc.name, {})
        fault = telemetry_state.active_faults.get(svc.name)
        if fault:
            fault["tick_age"] += 1
            if fault.get("regression_active"):
                svc.latency_ms = round(390.0 + random.uniform(-15, 25), 2)
                svc.error_rate = round(0.34 + random.uniform(-0.02, 0.03), 4)
                svc.cpu_pct = min(98.0, round(svc.cpu_pct + random.uniform(1, 3), 2))
                svc.status = "critical"
            elif fault["scenario_id"] == "memory_leak":
                svc.memory_pct = min(98.5, round(svc.memory_pct + random.uniform(0.4, 1.1), 2))
                svc.latency_ms = round(270.0 + random.uniform(-10, 20), 2)
                svc.error_rate = round(0.045 + random.uniform(0, 0.015), 4)
            else:
                svc.latency_ms = round(svc.latency_ms + random.uniform(-6, 8), 2)
                svc.error_rate = round(max(0.05, svc.error_rate + random.uniform(-0.01, 0.01)), 4)
        else:
            # Check if any dependency has an active fault
            dep_fault = any(d in telemetry_state.active_faults for d in (svc.dependencies or []))
            if dep_fault and svc.status != "isolated":
                svc.latency_ms = round(base.get("latency_ms", 12.0) + 135.0 + random.uniform(-8, 12), 2)
                svc.error_rate = round(0.065 + random.uniform(-0.01, 0.015), 4)
                svc.status = "degraded"
            elif svc.status != "isolated":
                svc.latency_ms = max(4.0, round(base.get("latency_ms", 11.0) + random.uniform(-1.1, 1.1), 2))
                svc.error_rate = round(max(0.0005, base.get("error_rate", 0.001) + random.uniform(-0.0003, 0.0004)), 4)
                svc.cpu_pct = round(base.get("cpu_pct", 18.0) + random.uniform(-1.5, 1.5), 2)
                svc.memory_pct = round(base.get("memory_pct", 32.0) + random.uniform(-0.8, 0.8), 2)
                svc.rps = round(base.get("rps", 180.0) * (0.45 if svc.shed_load else 1.0) + random.uniform(-6, 6), 1)
                svc.unreadable_scan_rate = 0.001 if "osm" in svc.name else 0.0
                svc.idempotency_conflict_rate = 0.0
                svc.status = "healthy"

        db.add(
            MetricPoint(
                service_name=svc.name,
                timestamp=now,
                latency_ms=svc.latency_ms,
                error_rate=svc.error_rate,
                cpu_pct=svc.cpu_pct,
                memory_pct=svc.memory_pct,
                rps=svc.rps,
                unreadable_scan_rate=svc.unreadable_scan_rate,
                idempotency_conflict_rate=svc.idempotency_conflict_rate,
            )
        )
    db.commit()


def apply_action_effect(
    db: Session,
    service_name: str,
    action_type: str,
    parameters: dict[str, Any],
    *,
    simulate_regression: bool = False,
) -> dict[str, Any]:
    svc = db.execute(select(Service).where(Service.name == service_name)).scalar_one()
    baseline = next((s for s in SEED_SERVICES if s["name"] == service_name), {})
    now = datetime.now(timezone.utc)
    svc.last_action_at = now

    if simulate_regression:
        fault = telemetry_state.active_faults.setdefault(
            service_name,
            {"scenario_id": "regression", "injected_at": now, "tick_age": 0},
        )
        fault["regression_active"] = True
        svc.latency_ms = 415.0
        svc.error_rate = 0.36
        svc.cpu_pct = 91.0
        svc.status = "critical"
        db.add(
            LogEntry(
                service_name=service_name,
                timestamp=now,
                level="CRITICAL",
                trace_id=f"tr-reg-{uuid.uuid4().hex[:8]}",
                message=f"Post-action regression detected on {service_name} after {action_type}: error_rate=36%, p95=415ms",
                pattern_key="post_action_regression",
                metadata_json={"action_type": action_type},
            )
        )
        db.commit()
        _record_current_metrics(db, now)
        return {"applied": action_type, "service": service_name, "regression_triggered": True}

    # Normal recovery path
    if action_type == "rollback_deployment":
        target_ver = parameters.get("target_version") or svc.prev_version
        svc.version = target_ver
        svc.feature_flags = dict(baseline.get("feature_flags", {}))
        telemetry_state.active_faults.pop(service_name, None)
        _restore_service_healthy(svc, baseline)
    elif action_type == "restart_pod":
        telemetry_state.active_faults.pop(service_name, None)
        _restore_service_healthy(svc, baseline)
    elif action_type == "scale_deployment":
        delta = int(parameters.get("replica_delta", 1))
        svc.replicas = max(1, svc.replicas + delta)
        # Scaling alleviates load/memory pressure but if bad deployment remains, partially helps
        fault = telemetry_state.active_faults.get(service_name)
        if fault and fault["scenario_id"] == "memory_leak":
            telemetry_state.active_faults.pop(service_name, None)
            _restore_service_healthy(svc, baseline)
        else:
            svc.latency_ms = round(svc.latency_ms * 0.55, 2)
            svc.cpu_pct = round(svc.cpu_pct * 0.6, 2)
            svc.error_rate = round(svc.error_rate * 0.4, 4)
            if svc.error_rate < 0.015:
                telemetry_state.active_faults.pop(service_name, None)
                _restore_service_healthy(svc, baseline)
    elif action_type == "isolate_service":
        svc.status = "isolated"
        telemetry_state.active_faults.pop(service_name, None)
        svc.error_rate = 0.002
        svc.latency_ms = 12.0
    elif action_type == "flip_feature_flag":
        flag_name = parameters.get("flag_name", "idempotency_guard")
        flag_val = parameters.get("value", True)
        flags = dict(svc.feature_flags or {})
        flags[flag_name] = flag_val
        if service_name == "osm-scan-processor":
            flags["ocr_strict_mode"] = False
            flags["page_id_checksum"] = True
        svc.feature_flags = flags
        telemetry_state.active_faults.pop(service_name, None)
        _restore_service_healthy(svc, baseline)
    elif action_type == "drain_node":
        telemetry_state.active_faults.pop(service_name, None)
        _restore_service_healthy(svc, baseline)

    # Also heal downstream services whose faulted dependency cleared
    all_services = db.execute(select(Service)).scalars().all()
    for other in all_services:
        if other.name == service_name:
            continue
        if other.name not in telemetry_state.active_faults:
            dep_still_bad = any(d in telemetry_state.active_faults for d in (other.dependencies or []))
            if not dep_still_bad and other.status != "isolated":
                other_base = next((s for s in SEED_SERVICES if s["name"] == other.name), {})
                _restore_service_healthy(other, other_base)

    db.add(
        LogEntry(
            service_name=service_name,
            timestamp=now,
            level="INFO",
            trace_id=f"tr-rec-{uuid.uuid4().hex[:8]}",
            message=f"Executed {action_type} on {service_name} -> version={svc.version}, status={svc.status}, err={svc.error_rate:.3f}",
            pattern_key="recovery_action_executed",
            metadata_json={"action_type": action_type, "parameters": parameters},
        )
    )
    db.commit()
    _record_current_metrics(db, now)
    return {"applied": action_type, "service": service_name, "version": svc.version, "status": svc.status}


def _restore_service_healthy(svc: Service, baseline: dict[str, Any]) -> None:
    svc.latency_ms = float(baseline.get("latency_ms", 11.0))
    svc.error_rate = float(baseline.get("error_rate", 0.001))
    svc.cpu_pct = float(baseline.get("cpu_pct", 18.0))
    svc.memory_pct = float(baseline.get("memory_pct", 32.0))
    svc.unreadable_scan_rate = 0.001 if "osm" in svc.name else 0.0
    svc.idempotency_conflict_rate = 0.0
    svc.shed_load = False
    svc.status = "healthy"


def reset_cluster_to_healthy(db: Session) -> dict[str, Any]:
    telemetry_state.active_faults.clear()
    services = db.execute(select(Service)).scalars().all()
    now = datetime.now(timezone.utc)
    for svc in services:
        base = next((s for s in SEED_SERVICES if s["name"] == svc.name), {})
        if base:
            svc.version = base["version"]
            svc.prev_version = base["prev_version"]
            svc.replicas = base["replicas"]
            svc.feature_flags = dict(base.get("feature_flags", {}))
            svc.last_action_at = None
            _restore_service_healthy(svc, base)
    db.commit()
    _record_current_metrics(db, now)
    append_audit_log(
        db,
        actor_id="demo-controller",
        event_type="CLUSTER_RESET_HEALTHY",
        service_name="platform",
        decision="RESET",
        outcome="healthy",
        details={"cleared_faults": True},
    )
    return {"status": "healthy", "services_reset": len(services)}


def render_prometheus_metrics(db: Session) -> str:
    services = db.execute(select(Service)).scalars().all()
    lines = [
        "# HELP faultiq_service_latency_ms Current p95 latency in milliseconds",
        "# TYPE faultiq_service_latency_ms gauge",
        "# HELP faultiq_service_error_rate Current HTTP 5xx error ratio",
        "# TYPE faultiq_service_error_rate gauge",
        "# HELP faultiq_service_memory_pct Current memory utilization percentage",
        "# TYPE faultiq_service_memory_pct gauge",
        "# HELP faultiq_unreadable_scan_rate CBSE OSM unreadable scan ratio",
        "# TYPE faultiq_unreadable_scan_rate gauge",
        "# HELP faultiq_idempotency_conflict_rate Payment double-charge / idempotency conflict ratio",
        "# TYPE faultiq_idempotency_conflict_rate gauge",
    ]
    for s in services:
        labels = f'service="{s.name}",criticality="{s.criticality}",domain="{s.domain}"'
        lines.append(f"faultiq_service_latency_ms{{{labels}}} {s.latency_ms}")
        lines.append(f"faultiq_service_error_rate{{{labels}}} {s.error_rate}")
        lines.append(f"faultiq_service_memory_pct{{{labels}}} {s.memory_pct}")
        lines.append(f"faultiq_unreadable_scan_rate{{{labels}}} {s.unreadable_scan_rate}")
        lines.append(f"faultiq_idempotency_conflict_rate{{{labels}}} {s.idempotency_conflict_rate}")
    return "\n".join(lines) + "\n"
