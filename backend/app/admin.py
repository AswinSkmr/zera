import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.audit import write_audit
from app.auth import require_role
from app.crypto import decrypt, encrypt
from app.database import SessionLocal
from app.models import Doctor, User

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