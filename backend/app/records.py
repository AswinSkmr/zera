import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select

from app.audit import write_audit
from app.auth import require_role
from app.consents import RecordType, active_user
from app.crypto import decrypt, encrypt
from app.database import SessionLocal
from app.models import Consent, ConsentRecordType, Institution, MedicalRecord, User

router = APIRouter()


class RecordIn(BaseModel):
    patient_id: uuid.UUID
    record_type: RecordType
    details: str = Field(min_length=1, max_length=5000)
    recorded_at: AwareDatetime


def permitted_types(db, doctor_id, patient_id):
    query = (
        select(ConsentRecordType.record_type)
        .join(Consent, Consent.consent_id == ConsentRecordType.consent_id)
        .where(Consent.doctor_id == doctor_id, Consent.patient_id == patient_id,
               Consent.status == "approved",
               Consent.expires_at > datetime.now(timezone.utc))
    )
    return set(db.scalars(query))


def serialise(db, r):
    author = db.get(User, r.author_id)
    return {
        "record_id": r.record_id,
        "record_type": r.record_type,
        "details": decrypt(r.details, f"medical_records.details:{r.record_id}"),
        "recorded_at": r.recorded_at,
        "author": decrypt(author.full_name, f"users.full_name:{author.user_id}"),
        "institution": db.get(Institution, r.institution_id).name,
    }


def timeline(db, patient_id, types=None):
    query = select(MedicalRecord).where(MedicalRecord.patient_id == patient_id)
    if types is not None:
        query = query.where(MedicalRecord.record_type.in_(types))
    return [serialise(db, r) for r in db.scalars(query.order_by(MedicalRecord.recorded_at))]


@router.post("/records", status_code=201)
def add_record(data: RecordIn, claims: dict = Depends(require_role("doctor"))):
    record_id = uuid.uuid4()
    with SessionLocal.begin() as db:
        doctor = active_user(db, claims, "doctor")
        if doctor.institution_id is None:
            raise HTTPException(409, "No institution assigned")
        allowed = data.record_type in permitted_types(db, doctor.user_id, data.patient_id)
        if allowed:
            db.add(MedicalRecord(
                record_id=record_id, patient_id=data.patient_id, author_id=doctor.user_id,
                institution_id=doctor.institution_id, record_type=data.record_type,
                details=encrypt(data.details, f"medical_records.details:{record_id}"),
                recorded_at=data.recorded_at,
            ))
            db.flush()
        write_audit(db, doctor.user_id, "change", "allowed" if allowed else "denied",
                    record_id if allowed else data.patient_id)
    if not allowed:  # raised after the commit, so the denial stays logged
        raise HTTPException(403, "No valid consent")
    return {"record_id": record_id}


@router.get("/patients/{patient_id}/records")
def patient_records(patient_id: uuid.UUID, claims: dict = Depends(require_role("doctor"))):
    with SessionLocal.begin() as db:
        doctor = active_user(db, claims, "doctor")
        types = permitted_types(db, doctor.user_id, patient_id)
        records = timeline(db, patient_id, types) if types else []
        write_audit(db, doctor.user_id, "view", "allowed" if types else "denied", patient_id)
    if not types:
        raise HTTPException(403, "No valid consent")
    return records


@router.get("/my-records")
def my_records(claims: dict = Depends(require_role("patient"))):
    with SessionLocal.begin() as db:
        patient = active_user(db, claims, "patient")
        records = timeline(db, patient.user_id)
        write_audit(db, patient.user_id, "view", "allowed", patient.user_id)
    return records