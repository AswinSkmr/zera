import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select

from app.audit import write_audit
from app.auth import require_role
from app.consents import active_user
from app.crypto import decrypt, encrypt
from app.database import SessionLocal
from app.models import Alert, AlertObservation, MedicalRecord, Observation
from app.records import permitted_types
from app.rules import out_of_range, trend

router = APIRouter()
Number = Decimal | None


class Result(BaseModel):
    test_name: str = Field(min_length=2, max_length=80)
    value: Decimal = Field(max_digits=12, decimal_places=4)
    unit: str = Field(min_length=1, max_length=30)
    ref_low: Number = Field(default=None, max_digits=12, decimal_places=4)
    ref_high: Number = Field(default=None, max_digits=12, decimal_places=4)


class LabReportIn(BaseModel):
    patient_id: uuid.UUID
    recorded_at: AwareDatetime
    results: list[Result] = Field(min_length=1, max_length=50)


def raise_alert(db, patient_id, rule_name, message, observations):
    alert = db.scalar(select(Alert).where(
        Alert.patient_id == patient_id, Alert.rule_name == rule_name, Alert.status == "open"))
    if alert is None:
        alert_id = uuid.uuid4()
        alert = Alert(alert_id=alert_id, patient_id=patient_id, rule_name=rule_name,
                      explanation=encrypt(message, f"alerts.explanation:{alert_id}"),
                      status="open", created_at=datetime.now(timezone.utc))
        db.add(alert)
        db.flush()
    else:
        alert.explanation = encrypt(message, f"alerts.explanation:{alert.alert_id}")
    for o in observations:
        if db.get(AlertObservation, (alert.alert_id, o.observation_id)) is None:
            db.add(AlertObservation(alert_id=alert.alert_id, observation_id=o.observation_id))
    db.flush()


def analyse(db, patient_id, new):
    if out_of_range(new.value, new.ref_low, new.ref_high):
        raise_alert(db, patient_id, f"out_of_range:{new.test_name}",
                    f"{new.test_name} was {new.value} {new.unit}; reference "
                    f"{new.ref_low} to {new.ref_high}", [new])
    rows = db.scalars(
        select(Observation)
        .join(MedicalRecord, MedicalRecord.record_id == Observation.record_id)
        .where(MedicalRecord.patient_id == patient_id,
               Observation.test_name == new.test_name,
               Observation.unit == new.unit, Observation.value.is_not(None))
        .order_by(MedicalRecord.recorded_at.desc()).limit(3)
    ).all()[::-1]
    direction = trend([o.value for o in rows])
    if direction and new in rows:
        values = ", ".join(f"{o.value:.2f}" for o in rows)
        raise_alert(db, patient_id, f"{direction}:{new.test_name}",
                    f"{new.test_name} is {direction} over 3 results: {values} {new.unit}", rows)


@router.post("/lab-reports", status_code=201)
def add_report(data: LabReportIn, claims: dict = Depends(require_role("doctor"))):
    record_id = uuid.uuid4()
    with SessionLocal.begin() as db:
        doctor = active_user(db, claims, "doctor")
        if doctor.institution_id is None:
            raise HTTPException(409, "No institution assigned")
        allowed = "report" in permitted_types(db, doctor.user_id, data.patient_id)
        if allowed:
            db.add(MedicalRecord(
                record_id=record_id, patient_id=data.patient_id, author_id=doctor.user_id,
                institution_id=doctor.institution_id, record_type="report",
                details=encrypt("Lab report", f"medical_records.details:{record_id}"),
                recorded_at=data.recorded_at))
            db.flush()
            for item in data.results:
                values = item.model_dump()
                values["test_name"] = item.test_name.strip().lower()
                observation = Observation(record_id=record_id, **values)
                db.add(observation)
                db.flush()
                analyse(db, data.patient_id, observation)
        write_audit(db, doctor.user_id, "change", "allowed" if allowed else "denied",
                    record_id if allowed else data.patient_id)
    if not allowed:
        raise HTTPException(403, "No valid consent")
    return {"record_id": record_id}


@router.get("/patients/{patient_id}/alerts")
def patient_alerts(patient_id: uuid.UUID, claims: dict = Depends(require_role("doctor"))):
    with SessionLocal.begin() as db:
        doctor = active_user(db, claims, "doctor")
        allowed = "report" in permitted_types(db, doctor.user_id, patient_id)
        result = []
        if allowed:
            for a in db.scalars(select(Alert).where(Alert.patient_id == patient_id)):
                evidence = db.scalars(select(AlertObservation.observation_id)
                                      .where(AlertObservation.alert_id == a.alert_id)).all()
                result.append({
                    "alert_id": a.alert_id, "rule": a.rule_name, "status": a.status,
                    "explanation": decrypt(a.explanation, f"alerts.explanation:{a.alert_id}"),
                    "observation_ids": evidence})
        write_audit(db, doctor.user_id, "view", "allowed" if allowed else "denied", patient_id)
    if not allowed:
        raise HTTPException(403, "No valid consent")
    return result


class Review(BaseModel):
    comment: str = Field(min_length=2, max_length=1000)


@router.post("/alerts/{alert_id}/{decision}")
def review_alert(alert_id: uuid.UUID, decision: Literal["acknowledge", "dismiss"],
                 data: Review, claims: dict = Depends(require_role("doctor"))):
    with SessionLocal.begin() as db:
        doctor = active_user(db, claims, "doctor")
        a = db.get(Alert, alert_id, with_for_update=True)
        if a is None or "report" not in permitted_types(db, doctor.user_id, a.patient_id):
            raise HTTPException(404, "Alert not found")
        if a.status != "open":
            raise HTTPException(409, f"Alert is {a.status}")
        a.status = "acknowledged" if decision == "acknowledge" else "dismissed"
        a.reviewed_by = doctor.user_id
        a.comment = encrypt(data.comment, f"alerts.comment:{alert_id}")
        write_audit(db, doctor.user_id, "change", "allowed", alert_id)
        return {"status": a.status}