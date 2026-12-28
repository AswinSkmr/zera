from fastapi import FastAPI

app = FastAPI(title="Zera API")


@app.get("/health")
def health():
    return {"status": "ok"}


from sqlalchemy import text

from app.database import engine


@app.get("/health/db")
def health_db():
    with engine.connect() as conn:
        conn.execute(text("select 1"))
    return {"database": "ok"}