import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select, text

from app.models import AuditLog


def _digest(previous, actor_id, action, outcome, target_id, logged_at):
    data = [previous, str(actor_id), action, outcome, str(target_id),
            logged_at.astimezone(timezone.utc).isoformat()]
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def write_audit(db, actor_id, action, outcome, target_id=None):
    db.execute(text("select pg_advisory_xact_lock(1001)"))  # one writer at a time
    last = select(AuditLog.entry_hash).order_by(AuditLog.log_id.desc()).limit(1)
    previous = db.scalar(last) or "0" * 64
    now = datetime.now(timezone.utc)
    db.add(AuditLog(
        actor_id=actor_id, action=action, outcome=outcome, target_id=target_id,
        logged_at=now, previous_hash=previous,
        entry_hash=_digest(previous, actor_id, action, outcome, target_id, now),
    ))
    db.flush()


def verify_chain(db):
    """Returns the first bad log_id, or None if the chain is intact."""
    previous = "0" * 64
    for e in db.scalars(select(AuditLog).order_by(AuditLog.log_id)):
        expected = _digest(previous, e.actor_id, e.action, e.outcome, e.target_id, e.logged_at)
        if e.previous_hash != previous or e.entry_hash != expected:
            return e.log_id
        previous = e.entry_hash
    return None