import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AuditLogEntry


GENESIS_HASH = "0" * 64


def _canonical_payload(
    seq: int,
    timestamp_iso: str,
    actor_id: str,
    event_type: str,
    service_name: str,
    incident_id: int | None,
    action_id: int | None,
    decision: str,
    outcome: str,
    details_json: dict[str, Any],
    prev_hash: str,
) -> str:
    payload = {
        "seq": seq,
        "timestamp": timestamp_iso,
        "actor_id": actor_id,
        "event_type": event_type,
        "service_name": service_name,
        "incident_id": incident_id,
        "action_id": action_id,
        "decision": decision,
        "outcome": outcome,
        "details_json": details_json,
        "prev_hash": prev_hash,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def compute_entry_hash(
    seq: int,
    timestamp: datetime,
    actor_id: str,
    event_type: str,
    service_name: str,
    incident_id: int | None,
    action_id: int | None,
    decision: str,
    outcome: str,
    details_json: dict[str, Any],
    prev_hash: str,
) -> str:
    ts = timestamp.astimezone(timezone.utc).isoformat()
    raw = _canonical_payload(
        seq=seq,
        timestamp_iso=ts,
        actor_id=actor_id,
        event_type=event_type,
        service_name=service_name,
        incident_id=incident_id,
        action_id=action_id,
        decision=decision,
        outcome=outcome,
        details_json=details_json,
        prev_hash=prev_hash,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def append_audit_log(
    db: Session,
    *,
    actor_id: str,
    event_type: str,
    service_name: str = "",
    incident_id: int | None = None,
    action_id: int | None = None,
    decision: str = "",
    outcome: str = "",
    details: dict[str, Any] | None = None,
) -> AuditLogEntry:
    last_entry = db.execute(
        select(AuditLogEntry).order_by(AuditLogEntry.seq.desc()).limit(1)
    ).scalar_one_or_none()

    next_seq = (last_entry.seq + 1) if last_entry else 1
    prev_hash = last_entry.entry_hash if last_entry else GENESIS_HASH
    ts = datetime.now(timezone.utc).replace(microsecond=0)
    details_json = details or {}

    entry_hash = compute_entry_hash(
        seq=next_seq,
        timestamp=ts,
        actor_id=actor_id,
        event_type=event_type,
        service_name=service_name,
        incident_id=incident_id,
        action_id=action_id,
        decision=decision,
        outcome=outcome,
        details_json=details_json,
        prev_hash=prev_hash,
    )

    row = AuditLogEntry(
        seq=next_seq,
        timestamp=ts,
        actor_id=actor_id,
        event_type=event_type,
        service_name=service_name,
        incident_id=incident_id,
        action_id=action_id,
        decision=decision,
        outcome=outcome,
        details_json=details_json,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def verify_audit_chain(db: Session) -> dict[str, Any]:
    rows = db.execute(select(AuditLogEntry).order_by(AuditLogEntry.seq.asc())).scalars().all()
    if not rows:
        return {"valid": True, "checked_entries": 0, "broken_seq": None, "message": "Audit log empty (genesis valid)."}

    expected_prev = GENESIS_HASH
    for row in rows:
        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "checked_entries": row.seq,
                "broken_seq": row.seq,
                "message": f"Chain link broken at seq={row.seq}: prev_hash mismatch.",
            }
        ts = row.timestamp
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        recomputed = compute_entry_hash(
            seq=row.seq,
            timestamp=ts,
            actor_id=row.actor_id,
            event_type=row.event_type,
            service_name=row.service_name,
            incident_id=row.incident_id,
            action_id=row.action_id,
            decision=row.decision,
            outcome=row.outcome,
            details_json=row.details_json or {},
            prev_hash=row.prev_hash,
        )
        if recomputed != row.entry_hash:
            return {
                "valid": False,
                "checked_entries": row.seq,
                "broken_seq": row.seq,
                "message": f"Tamper detected at seq={row.seq}: entry_hash mismatch.",
            }
        expected_prev = row.entry_hash

    return {
        "valid": True,
        "checked_entries": len(rows),
        "broken_seq": None,
        "head_hash": expected_prev,
        "message": f"All {len(rows)} audit entries verified with unbroken SHA-256 chain.",
    }
