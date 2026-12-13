"""Single-user loopback server for MigrationProof Studio."""

import asyncio
import json
import logging
import os
import secrets
import shutil
import socket
import threading
import time
import webbrowser
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import studio_engine as engine
from .artifacts import atomic_text
from .repository_tools import ToolRefusal, digest

HOST = "127.0.0.1:8765"
TOKEN = secrets.token_urlsafe(32)
app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
active = None
unsaved = []
lock = threading.Lock()


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["engineering", "demo", "verify", "apply"]
    caseId: Literal["8541", "8946", "8315"]
    mode: Literal["none", "lexical", "sie_embeddings", "sie_rerank"] = "sie_rerank"
    paid: bool = False
    report: str = Field(default="", max_length=120, pattern=r"^[a-z0-9_-]*$")
    approve: bool = False
    digest: str = Field(default="", pattern=r"^([a-f0-9]{64})?$")


def clean(value):
    key = os.getenv("SIE_API_KEY")
    if not key:
        return value
    if isinstance(value, str):
        return value.replace(key, "[redacted]")
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, dict):
        return {clean(k): clean(v) for k, v in value.items()}
    return value


@app.middleware("http")
async def guard(request, call_next):
    h = request.headers
    if (
        h.get("host") != HOST
        or h.get("origin", "http://" + HOST) != "http://" + HOST
        or h.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({}, 403)
    if request.url.path.startswith("/api/"):
        if not secrets.compare_digest(h.get("x-studio", "").encode(), TOKEN.encode()):
            return JSONResponse({}, 403)
        if request.method == "POST" and (
            h.get("origin") != "http://" + HOST
            or not h.get("content-length", "").isdigit()
            or int(h["content-length"]) > 2048
        ):
            return JSONResponse({}, 403)
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; img-src 'self' data:; font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid Studio request"}, 422)


@app.get("/api/state")
def state():
    safety = engine.BENCH / "safety-demo-20261203-184950"
    return clean(
        {
            "reports": [*engine.saved(), *unsaved],
            "active": dict(current) if (current := active) else None,
            "cases": {k: v.symptom for k, v in engine.CASES.items()},
            "controls": [
                engine.read(safety / name)
                for name in ("unapproved-apply.json", "approved-apply.json")
            ],
        }
    )


@app.get("/api/health")
def health():
    return clean(
        {
            "key": bool(os.getenv("SIE_API_KEY")),
            "docker": engine.docker("version", "--format", "{{.Server.Version}}"),
            "image": engine.image(),
            "git": bool(shutil.which("git")),
        }
    )


def worker(req, proposal, job, lease):
    global active
    parent = engine.WORK / job["id"]
    try:
        parent.mkdir(parents=True, mode=0o700)

        def emit(event):
            job["events"].append(
                clean(dict(event, elapsed=round(time.monotonic() - start, 3)))
            )

        start = time.monotonic()
        try:
            result = engine.execute(req, parent, proposal, emit)
        except ToolRefusal as e:
            result = {"status": "blocked", "error": str(e)}
        except TimeoutError:
            result = {"status": "failed", "error": "timeout"}
        except Exception:  # noqa: BLE001 - provider messages can contain secrets
            result = {
                "status": "failed",
                "error": "Provider or execution failure. Check environment and request availability.",
            }
        result.setdefault("seconds", round(time.monotonic() - start, 3))
        job.update(clean(result))
        atomic_text(parent / "result.json", json.dumps(job, allow_nan=False))
    except (OSError, TypeError, ValueError):
        job.update(status="failed", error="Cannot save execution evidence")
        unsaved.append(job)
    finally:
        lease.close()
        with lock:
            active = None


@app.post("/api/jobs", status_code=202)
def launch(req: Job):
    global active
    proposal = None
    if req.kind in ("engineering", "demo"):
        if req.kind == "demo" and (req.caseId != "8946" or req.mode != "sie_rerank"):
            raise HTTPException(422, "Demo requires #8946 and SIE reranking")
        if not req.paid:
            raise HTTPException(403, "Confirm paid inference")
        if not os.getenv("SIE_API_KEY"):
            raise HTTPException(409, "SIE key unavailable")
    else:
        proposal = next(
            (
                d
                for d in engine.saved()
                if d["id"] == req.report
                and d["caseId"] == req.caseId
                and d["kind"] in ("historical", "engineering")
            ),
            None,
        )
        if not proposal or proposal["status"] != "verified_repair":
            raise HTTPException(422, "No matching verified proposal")
        if req.kind == "apply" and req.approve:
            if (proposal.get("replay") or proposal)["status"] != "verified_repair":
                raise HTTPException(
                    403, "Independent verification rejected this proposal"
                )
            if not req.digest or req.digest != digest(proposal["patch"]):
                raise HTTPException(403, "Reviewed diff digest mismatch")
    with lock:
        if active:
            raise HTTPException(409, "Execution already active")
        lease = socket.socket()
        try:
            lease.bind(("127.0.0.1", 8766))
            lease.listen(1)
        except OSError:
            lease.close()
            raise HTTPException(409, "Host execution lock occupied")
        active = job = dict(
            id=uuid4().hex,
            started=datetime.now(UTC).isoformat(),
            events=[],
            status="running",
            **req.model_dump(),
        )
        threading.Thread(target=worker, args=(req, proposal, job, lease)).start()
    return {"id": job["id"]}


@app.get("/api/events/{identity}")
async def events(identity: str):
    job = active

    async def stream():
        cursor = 0
        if job and job["id"] == identity:
            while True:
                while cursor < len(job["events"]):
                    yield "data: " + json.dumps(job["events"][cursor]) + "\n\n"
                    cursor += 1
                if active is not job:
                    break
                await asyncio.sleep(0.25)
        yield "data: null\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


app.mount(
    "/", StaticFiles(directory=engine.ROOT / "studio/dist", html=True, check_dir=False)
)

if __name__ == "__main__":
    import uvicorn

    logging.disable(logging.CRITICAL)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 8765))
    sock.listen()
    key = os.environ.pop("SIE_API_KEY", None)
    webbrowser.open("http://" + HOST + "/#" + TOKEN)
    if key:
        os.environ["SIE_API_KEY"] = key
    uvicorn.Server(uvicorn.Config(app, access_log=False)).run(sockets=[sock])
