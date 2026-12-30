import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth import current_user
from app.crypto import decrypt, encrypt
from app.database import SessionLocal
from app.models import Doctor, Patient, User

router = APIRouter()


class ProfileIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    date_of_birth: date | None = None
    registration_no: str | None = Field(default=None, min_length=3, max_length=50)


@router.post("/profile", status_code=201)
def create_profile(data: ProfileIn, claims: dict = Depends(current_user)):
    roles = claims.get("realm_access", {}).get("roles", [])
    matches = [r for r in ("patient", "doctor") if r in roles]
    if len(matches) != 1:
        raise HTTPException(403, "Only a patient or a doctor account can register here")
    role = matches[0]

    if role == "patient":
        dob = data.date_of_birth
        if dob is None:
            raise HTTPException(422, "date_of_birth is required")
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if age < 18:
            raise HTTPException(403, "A child's account needs a parent or guardian")
    elif not data.registration_no:
        raise HTTPException(422, "registration_no is required")

    user_id = uuid.uuid4()
    try:
        with SessionLocal.begin() as db:
            db.add(User(
                user_id=user_id,
                keycloak_id=uuid.UUID(claims["sub"]),
                role=role,
                full_name=encrypt(data.full_name, f"users.full_name:{user_id}"),
                status="active" if role == "patient" else "pending",
            ))
            db.flush()  # the user row must exist before the child row
            if role == "patient":
                db.add(Patient(
                    patient_id=user_id,
                    date_of_birth=encrypt(data.date_of_birth.isoformat(),
                                          f"patients.date_of_birth:{user_id}"),
                ))
            else:
                db.add(Doctor(doctor_id=user_id, registration_no=data.registration_no))
    except IntegrityError:
        raise HTTPException(409, "Account or registration number already exists")
    return {"user_id": user_id, "role": role}


@router.get("/profile")
def get_profile(claims: dict = Depends(current_user)):
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.keycloak_id == uuid.UUID(claims["sub"])))
        if user is None:
            raise HTTPException(404, "No profile yet")
        return {
            "user_id": user.user_id,
            "full_name": decrypt(user.full_name, f"users.full_name:{user.user_id}"),
            "role": user.role,
            "status": user.status,
        }