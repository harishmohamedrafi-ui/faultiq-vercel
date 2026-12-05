from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import AuditLogEntry, MetricPoint, Service
from app.seed import seed_database
from app.services.audit import verify_audit_chain
from app.services.telemetry import (
    inject_fault,
    render_prometheus_metrics,
    reset_cluster_to_healthy,
    telemetry_state,
    tick_telemetry,
)


def _make_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)()


def test_phase1_seed_telemetry_and_fault_injection():
    db = _make_session()
    seed_database(db)
    services = db.execute(select(Service)).scalars().all()
    assert len(services) == 10

    tick_telemetry(db)
    points = db.execute(select(MetricPoint)).scalars().all()
    assert len(points) >= 210

    res = inject_fault(db, "cbse_scan_corruption")
    assert res["target_service"] == "osm-scan-processor"
    scan_svc = db.execute(select(Service).where(Service.name == "osm-scan-processor")).scalar_one()
    assert scan_svc.unreadable_scan_rate >= 0.3
    assert scan_svc.status == "critical"

    prom = render_prometheus_metrics(db)
    assert "faultiq_unreadable_scan_rate" in prom

    chain = verify_audit_chain(db)
    assert chain["valid"] is True
    assert chain["checked_entries"] >= 2

    reset_cluster_to_healthy(db)
    scan_svc = db.execute(select(Service).where(Service.name == "osm-scan-processor")).scalar_one()
    assert scan_svc.status == "healthy"
    assert len(telemetry_state.active_faults) == 0
