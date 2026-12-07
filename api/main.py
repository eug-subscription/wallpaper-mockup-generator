"""REST API (HANDOVER §4.5). Phase 0: health check only."""

from fastapi import FastAPI

app = FastAPI(title="Mockup Generator API")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
