import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (BigInteger, CHAR, CheckConstraint, DateTime, ForeignKey,
                        LargeBinary, Numeric, String, false)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Institution(Base):
    __tablename__ = "institutions"
    __table_args__ = (CheckConstraint("type in ('hospital','clinic','lab')"),)

    institution_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150))
    type: Mapped[str] = mapped_column(String(20))
    is_verified: Mapped[bool] = mapped_column(server_default=false())


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role in ('patient','doctor','staff','admin')"),
        CheckConstraint("status in ('pending','active','locked')"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    keycloak_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    institution_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("institutions.institution_id"))
    role: Mapped[str] = mapped_column(String(20))
    full_name: Mapped[bytes] = mapped_column(LargeBinary)
    phone: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(15))


class Patient(Base):
    __tablename__ = "patients"

    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    date_of_birth: Mapped[bytes] = mapped_column(LargeBinary)
    guardian_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.user_id"))
    pseudonym_id: Mapped[uuid.UUID] = mapped_column(unique=True, default=uuid.uuid4)


class Doctor(Base):
    __tablename__ = "doctors"

    doctor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    registration_no: Mapped[str] = mapped_column(String(50), unique=True)
    specialisation: Mapped[str | None] = mapped_column(String(80))

TZ = DateTime(timezone=True)
RECORD_TYPES = "('diagnosis','prescription','symptom','report','visit','outcome')"


def pk():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def fk(target, **kwargs):
    return mapped_column(ForeignKey(target), **kwargs)


class MedicalRecord(Base):
    __tablename__ = "medical_records"
    __table_args__ = (CheckConstraint(f"record_type in {RECORD_TYPES}"),)

    record_id: Mapped[uuid.UUID] = pk()
    patient_id: Mapped[uuid.UUID] = fk("patients.patient_id")
    author_id: Mapped[uuid.UUID] = fk("users.user_id")
    institution_id: Mapped[uuid.UUID] = fk("institutions.institution_id")
    record_type: Mapped[str] = mapped_column(String(20))
    details: Mapped[bytes | None] = mapped_column(LargeBinary)
    file_path: Mapped[str | None] = mapped_column(String(255))
    version: Mapped[int | None] = mapped_column(server_default="1")
    previous_record_id: Mapped[uuid.UUID | None] = fk("medical_records.record_id", unique=True)
    recorded_at: Mapped[datetime] = mapped_column(TZ)


class Observation(Base):
    __tablename__ = "observations"

    observation_id: Mapped[uuid.UUID] = pk()
    record_id: Mapped[uuid.UUID] = fk("medical_records.record_id")
    test_name: Mapped[str] = mapped_column(String(100))
    value: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    value_text: Mapped[str | None] = mapped_column(String(100))
    unit: Mapped[str | None] = mapped_column(String(30))
    ref_low: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    ref_high: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))


class Consent(Base):
    __tablename__ = "consents"
    __table_args__ = (CheckConstraint("status in ('pending','approved','rejected','revoked')"),)

    consent_id: Mapped[uuid.UUID] = pk()
    patient_id: Mapped[uuid.UUID] = fk("patients.patient_id")
    doctor_id: Mapped[uuid.UUID] = fk("doctors.doctor_id")
    purpose: Mapped[str] = mapped_column(String(255))
    is_emergency: Mapped[bool] = mapped_column(server_default=false())
    duration_days: Mapped[int]
    status: Mapped[str] = mapped_column(String(15))
    requested_at: Mapped[datetime] = mapped_column(TZ)
    expires_at: Mapped[datetime | None] = mapped_column(TZ)


class ConsentRecordType(Base):
    __tablename__ = "consent_record_types"
    __table_args__ = (CheckConstraint(f"record_type in {RECORD_TYPES}"),)

    consent_id: Mapped[uuid.UUID] = fk("consents.consent_id", primary_key=True)
    record_type: Mapped[str] = mapped_column(String(20), primary_key=True)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (CheckConstraint("status in ('open','acknowledged','dismissed')"),)

    alert_id: Mapped[uuid.UUID] = pk()
    patient_id: Mapped[uuid.UUID] = fk("patients.patient_id")
    rule_name: Mapped[str] = mapped_column(String(100))
    explanation: Mapped[bytes] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(15))
    reviewed_by: Mapped[uuid.UUID | None] = fk("doctors.doctor_id")
    comment: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(TZ)


class AlertRecord(Base):
    __tablename__ = "alert_records"

    alert_id: Mapped[uuid.UUID] = fk("alerts.alert_id", primary_key=True)
    record_id: Mapped[uuid.UUID] = fk("medical_records.record_id", primary_key=True)


class AlertObservation(Base):
    __tablename__ = "alert_observations"

    alert_id: Mapped[uuid.UUID] = fk("alerts.alert_id", primary_key=True)
    observation_id: Mapped[uuid.UUID] = fk("observations.observation_id", primary_key=True)


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        CheckConstraint("action in ('login','view','change','export','consent')"),
        CheckConstraint("outcome in ('allowed','denied','failed')"),
    )

    log_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    actor_id: Mapped[uuid.UUID | None] = fk("users.user_id")
    action: Mapped[str] = mapped_column(String(30))
    outcome: Mapped[str] = mapped_column(String(10))
    target_id: Mapped[uuid.UUID | None]
    logged_at: Mapped[datetime] = mapped_column(TZ)
    previous_hash: Mapped[str] = mapped_column(CHAR(64))
    entry_hash: Mapped[str] = mapped_column(CHAR(64))


class QrToken(Base):
    __tablename__ = "qr_tokens"

    token_hash: Mapped[str] = mapped_column(CHAR(64), primary_key=True)
    patient_id: Mapped[uuid.UUID] = fk("patients.patient_id")
    created_at: Mapped[datetime] = mapped_column(TZ)
    expires_at: Mapped[datetime] = mapped_column(TZ)


class DataRequest(Base):
    __tablename__ = "data_requests"
    __table_args__ = (
        CheckConstraint("request_type in ('correction','erasure')"),
        CheckConstraint("status in ('open','completed','refused')"),
    )

    request_id: Mapped[uuid.UUID] = pk()
    record_id: Mapped[uuid.UUID] = fk("medical_records.record_id")
    requested_by: Mapped[uuid.UUID] = fk("users.user_id")
    request_type: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(12))
    requested_at: Mapped[datetime] = mapped_column(TZ)
    resolved_at: Mapped[datetime | None] = mapped_column(TZ)