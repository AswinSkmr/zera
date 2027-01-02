from fastapi import FastAPI
from fastapi import Depends
from sqlalchemy import text

from app.database import engine
from app.auth import current_user, require_role
from app.profiles import router as profile_router
from app.consents import router as consent_router
from app.admin import router as admin_router
from app.records import router as record_router
from app.labs import router as lab_router


app = FastAPI(title="Zera API")
app.include_router(admin_router)
app.include_router(profile_router)
app.include_router(consent_router)
app.include_router(record_router)
app.include_router(lab_router)


@app.get("/health")
def health():
    return {"status": "ok"}





@app.get("/health/db")
def health_db():
    with engine.connect() as conn:
        conn.execute(text("select 1"))
    return {"database": "ok"}


@app.get("/me")
def me(user: dict = Depends(current_user)):
    return {
        "username": user.get("preferred_username"),
        "roles": user.get("realm_access", {}).get("roles", []),
    }


@app.get("/doctor-only")
def doctor_only(user: dict = Depends(require_role("doctor"))):
    return {"message": "Welcome, doctor"}


@app.get("/admin-only")
def admin_only(user: dict = Depends(require_role("admin"))):
    return {"message": "Welcome, admin"}