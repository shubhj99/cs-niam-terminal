"""Read-only demo API. It exposes no private data or publication authority."""
import logging
import os
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError

from .gates import PROFILES
from .mcda import InvalidAssessment
from .replay import VERSION, make_bundle, verify_replay
from .schema import CompareInput, ScenarioInput

MAX_BYTES = 262144
DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
log = logging.getLogger("uvicorn.error")
app = FastAPI(title="CS-NIAM Research Terminal", version="0.1.0")

origins = [origin.strip() for origin in os.getenv(
    "CS_NIAM_ORIGINS", "null,http://localhost:8000,http://127.0.0.1:8000"
).split(",") if origin.strip() and origin.strip() != "*"]
class Guard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex

        async def send_headers(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []),
                                      (b"x-request-id", request_id.encode()),
                                      (b"x-content-type-options", b"nosniff")]
                if message["status"] >= 400:
                    log.warning("CS-NIAM request rejected id=%s status=%s", request_id, message["status"])
            await send(message)

        if scope["method"] != "POST":
            await self.app(scope, receive, send_headers)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_BYTES:
                response = JSONResponse({"detail": "Request exceeds 256 KiB"}, status_code=413)
                await response(scope, receive, send_headers)
                return
            if not message.get("more_body"):
                break
        delivered = False

        async def replay_body():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay_body, send_headers)

app.add_middleware(Guard)
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"], allow_credentials=False)

@app.exception_handler(InvalidAssessment)
@app.exception_handler(ValidationError)
@app.exception_handler(RequestValidationError)
async def invalid(_request: Request, exc: Exception):
    detail = str(exc) if isinstance(exc, InvalidAssessment) else "Input violates the replay contract"
    return JSONResponse({"detail": detail}, status_code=422)

@app.get("/health")
def health():
    return {"status": "ok", "version": VERSION, "catalog": "public-and-synthetic"}

@app.get("/records")
def records(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=50)):
    return {"items": list(PROFILES.values())[offset:offset + limit], "total": len(PROFILES)}

@app.post("/compare")
def compare_records(payload: CompareInput):
    return make_bundle("compare", payload.model_dump(mode="json"))

@app.post("/scenario/evaluate")
def scenario(payload: ScenarioInput):
    return make_bundle("scenario", payload.model_dump(mode="json"))

@app.get("/replay/validation")
def validation():
    return make_bundle("validation", {})

@app.post("/replay/verify")
def verify(payload: dict):
    return verify_replay(payload)

def page(name):
    filename = DIST / name
    if not filename.is_file():
        return JSONResponse({"detail": "Run python frontend/build.py"}, status_code=503)
    return FileResponse(filename, headers={"Cache-Control": "no-cache", "Referrer-Policy": "no-referrer"})

@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
def terminal():
    return page("index.html")

@app.get("/scenario-lab.html", include_in_schema=False)
def lab():
    return page("scenario-lab.html")
