from datetime import datetime, timezone
from typing import Any
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Incident, MetricPoint, Service, SystemSetting


def _get_setting_float(db: Session, key: str, default: float) -> float:
    row = db.get(SystemSetting, key)
    if row and isinstance(row.value_json, dict) and "value" in row.value_json:
        return float(row.value_json["value"])
    return default


def _compute_z_and_ewma(values: list[float], alpha: float) -> tuple[float, float, float, float]:
    if len(values) < 4:
        cur = values[-1] if values else 0.0
        return 0.0, cur, cur, 0.0
    baseline = np.array(values[:-1], dtype=float)
    current = float(values[-1])
    mean = float(np.mean(baseline))
    std = float(np.std(baseline))
    # Floor std so tiny baseline jitter doesn't trigger false positives
    effective_std = max(std, abs(mean) * 0.08, 0.005)
    z_score = (current - mean) / effective_std

    ewma = float(values[0])
    for v in values[1:]:
        ewma = alpha * float(v) + (1.0 - alpha) * ewma
    return round(z_score, 2), round(ewma, 4), round(mean, 4), round(current, 4)


def detect_anomalies(db: Session) -> list[dict[str, Any]]:
    """Run Z-score + EWMA anomaly detection across all services."""
    z_thresh = _get_setting_float(db, "z_score_threshold", 2.8)
    ewma_alpha = _get_setting_float(db, "ewma_alpha", 0.35)

    services = db.execute(select(Service)).scalars().all()
    svc_map = {s.name: s for s in services}

    raw_anomalies: list[dict[str, Any]] = []
    for svc in services:
        if svc.status == "isolated":
            continue
        pts = (
            db.execute(
                select(MetricPoint)
                .where(MetricPoint.service_name == svc.name)
                .order_by(MetricPoint.timestamp.desc(), MetricPoint.id.desc())
                .limit(24)
            )
            .scalars()
            .all()
        )
        if len(pts) < 5:
            continue
        pts = list(reversed(pts))

        checks = [
            ("error_rate", [p.error_rate for p in pts], 0.025),
            ("latency_ms", [p.latency_ms for p in pts], 45.0),
            ("memory_pct", [p.memory_pct for p in pts], 82.0),
            ("unreadable_scan_rate", [p.unreadable_scan_rate for p in pts], 0.05),
            ("idempotency_conflict_rate", [p.idempotency_conflict_rate for p in pts], 0.02),
        ]

        triggered_signals: list[dict[str, Any]] = []
        max_z = 0.0
        for metric_name, series, abs_floor in checks:
            z, ewma, base_mean, current = _compute_z_and_ewma(series, ewma_alpha)
            if current >= abs_floor and (z >= z_thresh or current >= abs_floor * 2.5):
                triggered_signals.append(
                    {
                        "metric": metric_name,
                        "z_score": z,
                        "ewma": ewma,
                        "baseline_mean": base_mean,
                        "current": current,
                    }
                )
                max_z = max(max_z, z)

        if triggered_signals:
            raw_anomalies.append(
                {
                    "service_name": svc.name,
                    "criticality": svc.criticality,
                    "domain": svc.domain,
                    "max_z_score": round(max_z, 2),
                    "signals": triggered_signals,
                    "dependencies": list(svc.dependencies or []),
                }
            )

    # Filter out pure downstream cascading victims if their upstream root dependency is also anomalous
    anomalous_names = {a["service_name"] for a in raw_anomalies}
    open_incident_services = set(
        db.execute(
            select(Incident.service_name).where(
                Incident.status.in_(["detected", "investigating", "awaiting_approval", "executing", "verifying"])
            )
        )
        .scalars()
        .all()
    )

    filtered: list[dict[str, Any]] = []
    for item in raw_anomalies:
        deps = set(item["dependencies"])
        upstream_faulty = deps & (anomalous_names | open_incident_services)
        if upstream_faulty:
            # Skip opening a duplicate incident on cascading downstream victim
            continue
        if item["service_name"] in open_incident_services:
            continue
        # Attach impacted downstream dependents for blast-radius context
        downstream = [
            s.name for s in svc_map.values() if item["service_name"] in (s.dependencies or [])
        ]
        item["impacted_dependents"] = downstream
        filtered.append(item)

    return filtered


def forecast_service_risks(db: Session) -> list[dict[str, Any]]:
    """Predict memory/CPU/latency exhaustion 10-60 minutes ahead via linear trend slope."""
    services = db.execute(select(Service)).scalars().all()
    forecasts: list[dict[str, Any]] = []

    for svc in services:
        pts = (
            db.execute(
                select(MetricPoint)
                .where(MetricPoint.service_name == svc.name)
                .order_by(MetricPoint.timestamp.desc(), MetricPoint.id.desc())
                .limit(12)
            )
            .scalars()
            .all()
        )
        if len(pts) < 6:
            continue
        pts = list(reversed(pts))
        mem = np.array([p.memory_pct for p in pts], dtype=float)
        x = np.arange(len(mem), dtype=float)
        slope, _ = np.polyfit(x, mem, 1)  # % per tick (~10s/tick in baseline, ~2s live)
        current_mem = float(mem[-1])

        # Threshold = 90% memory
        if slope > 0.35 and current_mem < 95.0:
            ticks_to_90 = max(1.0, (90.0 - current_mem) / slope)
            minutes_ahead = round(min(58.0, max(6.0, ticks_to_90 * 0.5)), 1)
            forecasts.append(
                {
                    "service_name": svc.name,
                    "criticality": svc.criticality,
                    "metric": "memory_pct",
                    "current_value": round(current_mem, 1),
                    "predicted_threshold": 90.0,
                    "eta_minutes": minutes_ahead,
                    "slope_per_tick": round(float(slope), 2),
                    "recommended_preventive_action": "restart_pod" if current_mem > 75 else "scale_deployment",
                    "summary": f"{svc.name} memory trending +{slope:.2f}%/tick; projected to breach 90% in ~{minutes_ahead} min.",
                }
            )
        elif svc.replicas > svc.optimal_replicas:
            excess = svc.replicas - svc.optimal_replicas
            monthly_savings = round(excess * svc.cost_per_replica_hour * 24 * 30, 2)
            forecasts.append(
                {
                    "service_name": svc.name,
                    "criticality": svc.criticality,
                    "metric": "over_provisioned_replicas",
                    "current_value": float(svc.replicas),
                    "predicted_threshold": float(svc.optimal_replicas),
                    "eta_minutes": 0.0,
                    "slope_per_tick": 0.0,
                    "recommended_preventive_action": "scale_deployment",
                    "summary": (
                        f"Cost optimization: {svc.name} running {svc.replicas} replicas "
                        f"(optimal {svc.optimal_replicas} at {svc.cpu_pct:.0f}% CPU) -> save ~${monthly_savings}/mo."
                    ),
                }
            )

    return forecasts
