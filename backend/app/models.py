import uuid

from sqlalchemy import CheckConstraint, ForeignKey, LargeBinary, String, false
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