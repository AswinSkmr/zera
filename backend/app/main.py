from fastapi import FastAPI

app = FastAPI(title="Zera API")


@app.get("/health")
def health():
    return {"status": "ok"}