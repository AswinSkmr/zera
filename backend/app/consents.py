import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.audit import write_audit
from app.auth import require_role
from app.crypto import decrypt
from app.database import SessionLocal
from app.models import Consent, ConsentRecordType, User

router = APIRouter(prefix="/consents")

RecordType = Literal["diagnosis", "prescription", "symptom", "report", "visit", "outcome"]


class ConsentIn(BaseModel):
    patient_id: uuid.UUID
    purpose: str = Field(min_length=5, max_length=255)
    record_types: set[RecordType] = Field(min_length=1)
    duration_days: int = Field(ge=1, le=90)


def active_user(db, claims, role):
    user = db.scalar(select(User).where(User.keycloak_id == uuid.UUID(claims["sub"])))
    if user is None or user.role != role or user.status != "active":
        raise HTTPException(403, "You do not have access")
    return user


@router.post("", status_code=201)
def request_access(data: ConsentIn, claims: dict = Depends(require_role("doctor"))):
    with SessionLocal.begin() as db:
        doctor = active_user(db, claims, "doctor")
        patient = db.get(User, data.patient_id)
        if patient is None or patient.role != "patient":
            raise HTTPException(404, "Patient not found")
        consent = Consent(
            consent_id=uuid.uuid4(), patient_id=data.patient_id, doctor_id=doctor.user_id,
            purpose=data.purpose, duration_days=data.duration_days,
            status="pending", requested_at=datetime.now(timezone.utc),
        )
        db.add(consent)
        db.flush()
        db.add_all(ConsentRecordType(consent_id=consent.consent_id, record_type=t)
                   for t in data.record_types)
        write_audit(db, doctor.user_id, "consent", "allowed", consent.consent_id)
        return {"consent_id": consent.consent_id, "status": consent.status}


@router.get("")
def my_requests(claims: dict = Depends(require_role("patient"))):
    with SessionLocal() as db:
        patient = active_user(db, claims, "patient")
        rows = db.scalars(select(Consent).where(Consent.patient_id == patient.user_id)
                          .order_by(Consent.requested_at.desc())).all()
        result = []
        for c in rows:
            doctor = db.get(User, c.doctor_id)
            types = db.scalars(select(ConsentRecordType.record_type)
                               .where(ConsentRecordType.consent_id == c.consent_id)).all()
            expired = c.expires_at and c.expires_at <= datetime.now(timezone.utc)
            result.append({
                "consent_id": c.consent_id,
                "doctor": decrypt(doctor.full_name, f"users.full_name:{doctor.user_id}"),
                "purpose": c.purpose,
                "record_types": types,
                "duration_days": c.duration_days,
                "status": "expired" if c.status == "approved" and expired else c.status,
                "expires_at": c.expires_at,
            })
        return result


@router.post("/{consent_id}/{decision}")
def decide(consent_id: uuid.UUID, decision: Literal["approve", "reject", "revoke"],
           claims: dict = Depends(require_role("patient"))):
    with SessionLocal.begin() as db:
        patient = active_user(db, claims, "patient")
        c = db.get(Consent, consent_id, with_for_update=True)
        if c is None or c.patient_id != patient.user_id:
            raise HTTPException(404, "Request not found")
        needed = "approved" if decision == "revoke" else "pending"
        if c.status != needed:
            raise HTTPException(409, f"Request is {c.status}")
        c.status = {"approve": "approved", "reject": "rejected", "revoke": "revoked"}[decision]
        if decision == "approve":
            c.expires_at = datetime.now(timezone.utc) + timedelta(days=c.duration_days)
        write_audit(db, patient.user_id, "consent", "allowed", consent_id)
        return {"status": c.status}