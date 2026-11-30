import asyncio
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from .media import MAX_BYTES, ROOT, MediaError, fetch_video, normalize_link, validate_media
from .repair import MAX_REGIONS, ROI, RepairEngine, cuda_status, subtitle_detector_installed
from .runtime import Runtime, instance_lock
from .store import Rejected, Store


STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "quzimu_session"


class SourceInput(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


class Region(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float = Field(ge=0, le=.975)
    y: float = Field(ge=0, le=.975)
    w: float = Field(ge=.025, le=1)
    h: float = Field(ge=.025, le=1)

    @model_validator(mode="after")
    def fits(self):
        if self.x + self.w > 1.0000001 or self.y + self.h > 1.0000001:
            raise ValueError("The region must fit within the video.")
        return self


class RepairInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roi: Region | None = None
    regions: list[Region] | None = Field(default=None, min_length=1, max_length=MAX_REGIONS)
    auto: bool | None = None

    @model_validator(mode="after")
    def one_mode(self):
        modes = self.model_fields_set
        if len(modes) > 1 or any(getattr(self, key) is None for key in modes):
            raise ValueError("Provide one subtitle region specification.")
        if self.auto is False:
            raise ValueError("Automatic mode must be true when selected.")
        return self


def public(job):
    return {key: job[key] for key in ("id", "kind", "source", "parent", "options", "state", "info",
                                        "error", "progress", "created")}


def owner(request):
    value = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[a-f0-9]{64}", value):
        raise Rejected(403, "Open the workbench to start a local session.")
    return value


def create_app(data=None, source=None, repair=None, hosts=None):
    data = Path(data or os.getenv("QUZIMU_DATA", ROOT / "data")).resolve()
    assets = data / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    store = Store(data / "jobs.sqlite")
    runtime = Runtime(store, assets, source or fetch_video, repair or RepairEngine().run)

    @asynccontextmanager
    async def lifespan(app):
        with instance_lock(data / "server.lock"):
            runtime.start()
            try:
                yield
            finally:
                await run_in_threadpool(runtime.close)

    app = FastAPI(title="Quzimu", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    env_hosts = [item.strip() for item in os.getenv("QUZIMU_HOSTS", "").split(",") if item.strip()]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts or env_hosts or ["localhost", "127.0.0.1", "[::1]"])
    if STATIC.exists():
        app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.exception_handler(Rejected)
    async def reject(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.exception_handler(MediaError)
    async def invalid_media(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.middleware("http")
    async def safety(request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            expected = f"{request.url.scheme}://{request.headers.get('host', '')}"
            if request.headers.get("origin") != expected:
                return JSONResponse({"detail": "This request must come from the workbench."}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        )
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/")
    def dashboard(request: Request):
        page = STATIC / "index.html"
        response = FileResponse(page) if page.is_file() else JSONResponse({"app": "Quzimu"})
        if not re.fullmatch(r"[a-f0-9]{64}", request.cookies.get(COOKIE, "")):
            response.set_cookie(COOKIE, secrets.token_hex(32), max_age=365 * 86400,
                                httponly=True, samesite="strict", secure=request.url.scheme == "https")
        return response

    @app.get("/api/status")
    def health(request: Request):
        owner(request)
        return {"cuda": cuda_status(), "subtitle_detector": {"ready": subtitle_detector_installed()},
                "downloads": 2, "repairs": 1}

    @app.get("/api/jobs")
    def jobs(request: Request):
        return [public(job) for job in store.list(owner(request))]

    @app.post("/api/sources", status_code=202)
    def submit(request: Request, body: SourceInput):
        job = store.enqueue(owner(request), "source", normalize_link(body.url))
        runtime.notify("source")
        return public(job)

    @app.post("/api/imports", status_code=201)
    async def upload(request: Request, name: str = "original.mp4"):
        who = owner(request)
        filename = name.replace("\\", "/").rsplit("/", 1)[-1]
        if not filename.lower().endswith(".mp4") or len(filename) > 160:
            raise Rejected(422, "Choose an MP4 file.")
        content_length = request.headers.get("content-length", "")
        if content_length.isdecimal() and int(content_length) > MAX_BYTES:
            raise Rejected(413, "The file exceeds 256 MiB.")
        job = await run_in_threadpool(store.reserve_import, who, filename)
        final = runtime.path(job["id"])
        pending = final.with_suffix(".pending.mp4")
        published = False
        try:
            size = 0
            with pending.open("xb") as handle:
                async with asyncio.timeout(180):
                    async for block in request.stream():
                        size += len(block)
                        if size > MAX_BYTES:
                            raise Rejected(413, "The file exceeds 256 MiB.")
                        await run_in_threadpool(handle.write, block)
            info = await run_in_threadpool(validate_media, pending)
            os.replace(pending, final)
            result = await run_in_threadpool(store.finalize_import, who, job["id"], info)
            published = True
            return public(result)
        except ClientDisconnect:
            raise Rejected(400, "The upload was interrupted.") from None
        except TimeoutError:
            raise Rejected(408, "The upload took too long.") from None
        finally:
            pending.unlink(missing_ok=True)
            if not published:
                final.unlink(missing_ok=True)
                await run_in_threadpool(store.abandon_import, who, job["id"])

    @app.post("/api/jobs/{job_id}/repair", status_code=202)
    def enqueue_repair(request: Request, job_id: str, body: RepairInput):
        who = owner(request)
        original = store.get(who, job_id)
        if original["state"] != "ready" or original["kind"] not in ("source", "import"):
            raise Rejected(409, "Wait for the original video to be ready.")
        if (body.auto or body.regions is not None) and not subtitle_detector_installed():
            raise Rejected(503, "The subtitle detector is unavailable. Run tools/setup.ps1.")
        if not cuda_status()["ready"]:
            raise Rejected(503, "The CUDA repair engine is unavailable. Run tools/setup.ps1 and retry.")
        if body.auto:
            options = {"auto": True}
        elif body.regions is not None:
            options = {"regions": [region.model_dump() for region in body.regions]}
        else:
            options = {"roi": body.roi.model_dump() if body.roi is not None else ROI}
        job = store.enqueue(who, "repair", original["source"], parent=job_id, options=options)
        runtime.notify("repair")
        return public(job)

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel(request: Request, job_id: str):
        return public(store.cancel(owner(request), job_id))

    @app.post("/api/jobs/{job_id}/retry", status_code=202)
    def retry(request: Request, job_id: str):
        who = owner(request)
        original = store.get(who, job_id)
        if (original["kind"] == "repair"
                and (original["options"].get("auto") or original["options"].get("regions"))
                and not subtitle_detector_installed()):
            raise Rejected(503, "The subtitle detector is unavailable. Run tools/setup.ps1.")
        if original["kind"] == "repair" and not cuda_status()["ready"]:
            raise Rejected(503, "The CUDA repair engine is unavailable.")
        job = store.retry(who, job_id)
        runtime.notify(job["kind"])
        return public(job)

    @app.get("/api/files/{job_id}")
    def file(request: Request, job_id: str, download: bool = False):
        job = store.get(owner(request), job_id)
        if job["state"] != "ready":
            raise Rejected(409, "The output is not ready.")
        path = runtime.path(job_id)
        if not path.is_file():
            raise Rejected(404, "The output file is missing.")
        filename = f"{'clean' if job['kind'] == 'repair' else 'source'}-{job['id'][:8]}.mp4" if download else None
        return FileResponse(path, media_type="video/mp4", filename=filename)

    return app
