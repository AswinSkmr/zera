import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.audit import write_audit
from app.auth import require_role
from app.crypto import decrypt, encrypt
from app.database import SessionLocal
from app.models import Doctor, User, Institution

from typing import Literal

from pydantic import BaseModel, Field

router = APIRouter(prefix="/admin")
admin_only = require_role("admin")


def admin_user(db, claims):
    user = db.scalar(select(User).where(User.keycloak_id == uuid.UUID(claims["sub"])))
    if user is None:
        user_id = uuid.uuid4()
        user = User(user_id=user_id, keycloak_id=uuid.UUID(claims["sub"]), role="admin",
                    full_name=encrypt(claims["preferred_username"], f"users.full_name:{user_id}"),
                    status="active")
        db.add(user)
        db.flush()
    elif user.role != "admin" or user.status != "active":
        raise HTTPException(403, "You do not have access")
    return user


@router.get("/pending-doctors")
def pending_doctors(claims: dict = Depends(admin_only)):
    with SessionLocal.begin() as db:
        admin_user(db, claims)
        rows = db.execute(
            select(User, Doctor).join(Doctor, Doctor.doctor_id == User.user_id)
            .where(User.status == "pending")
        ).all()
        return [{"doctor_id": u.user_id,
                 "full_name": decrypt(u.full_name, f"users.full_name:{u.user_id}"),
                 "registration_no": d.registration_no} for u, d in rows]


@router.post("/doctors/{doctor_id}/approve")
def approve_doctor(doctor_id: uuid.UUID, claims: dict = Depends(admin_only)):
    with SessionLocal.begin() as db:
        actor = admin_user(db, claims)
        doctor = db.get(User, doctor_id)
        if doctor is None or doctor.role != "doctor":
            raise HTTPException(404, "Doctor not found")
        if doctor.status != "pending":
            raise HTTPException(409, "Doctor is not pending")
        doctor.status = "active"
        write_audit(db, actor.user_id, "change", "allowed", doctor_id)
    return {"status": "active"}


class InstitutionIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    type: Literal["hospital", "clinic", "lab"]


@router.post("/institutions", status_code=201)
def create_institution(data: InstitutionIn, claims: dict = Depends(admin_only)):
    with SessionLocal.begin() as db:
        actor = admin_user(db, claims)
        inst = Institution(institution_id=uuid.uuid4(), name=data.name,
                           type=data.type, is_verified=True)
        db.add(inst)
        db.flush()
        write_audit(db, actor.user_id, "change", "allowed", inst.institution_id)
        return {"institution_id": inst.institution_id}


@router.post("/doctors/{doctor_id}/institution/{institution_id}")
def assign_institution(doctor_id: uuid.UUID, institution_id: uuid.UUID,
                       claims: dict = Depends(admin_only)):
    with SessionLocal.begin() as db:
        actor = admin_user(db, claims)
        doctor = db.get(User, doctor_id)
        if doctor is None or doctor.role != "doctor" or db.get(Institution, institution_id) is None:
            raise HTTPException(404, "Doctor or institution not found")
        doctor.institution_id = institution_id
        write_audit(db, actor.user_id, "change", "allowed", doctor_id)
    return {"status": "assigned"}