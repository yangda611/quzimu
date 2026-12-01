import asyncio
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from . import __version__
from .dedup import DEFAULT_DEDUP_OPTIONS, DedupEngine, ensure_pip_assets, extract_thumbnail, normalize_dedup_options
from .media import MAX_BYTES, ROOT, MediaError, fetch_video, normalize_link, validate_media
from .repair import MAX_REGIONS, ROI, RepairEngine, cuda_status, subtitle_detector_installed
from .runtime import Runtime, instance_lock
from .store import Rejected, Store
from .updater import ADMIN_COOKIE, MAX_UPDATE_BYTES, UpdateManager


STATIC = Path(__file__).resolve().parent / "static"
COOKIE = "quzimu_session"


class SourceInput(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    note: str = Field(default="", max_length=120)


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


class PipOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    opacity: int = Field(default=2, ge=1, le=5)
    preset: str = Field(default="auto", max_length=64)


class FrameDropOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    interval: int = Field(default=45, ge=20, le=120)


class WatermarkOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False
    text: str = Field(default="", max_length=40)
    opacity: int = Field(default=20, ge=5, le=60)
    size: int = Field(default=28, ge=16, le=64)
    direction: Literal["tl_br", "tr_bl", "drift"] = "tl_br"


class SweepOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False
    interval: float = Field(default=4.0, ge=2.0, le=10.0)
    intensity: int = Field(default=30, ge=10, le=80)


class TransitionsOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    interval: float = Field(default=5.0, ge=2.0, le=15.0)
    duration: float = Field(default=0.12, ge=0.08, le=0.28)


class SharpenOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    strength: int = Field(default=20, ge=5, le=50)


class MirrorOption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False


class DedupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pip: PipOption = Field(default_factory=PipOption)
    frame_drop: FrameDropOption = Field(default_factory=FrameDropOption)
    watermark: WatermarkOption = Field(default_factory=WatermarkOption)
    sweep: SweepOption = Field(default_factory=SweepOption)
    transitions: TransitionsOption = Field(default_factory=TransitionsOption)
    sharpen: SharpenOption = Field(default_factory=SharpenOption)
    mirror: MirrorOption = Field(default_factory=MirrorOption)

    @model_validator(mode="after")
    def at_least_one(self):
        active = (
            self.pip.enabled,
            self.frame_drop.enabled,
            self.watermark.enabled,
            self.sweep.enabled,
            self.transitions.enabled,
            self.sharpen.enabled,
            self.mirror.enabled,
        )
        if not any(active):
            raise ValueError("请至少开启一项去重策略。")
        if self.watermark.enabled and not self.watermark.text.strip():
            raise ValueError("开启移动水印时请输入水印文字。")
        return self


class ProfileCreateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=24)


class ProfileUpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=24)
    default_watermark: str | None = Field(default=None, max_length=40)


class NoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(default="", max_length=120)


class ConcurrencyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["auto", "manual"] | None = None
    manual_concurrency: int | None = Field(default=None, ge=1, le=6)
    pipeline_overlap: bool | None = None
    dedup_workers: int | None = Field(default=None, ge=1, le=6)


class AdminPasswordInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(default="", max_length=64)


class UpdateConfigInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    github_repo: str | None = Field(default=None, max_length=120)
    github_proxy: str | None = Field(default=None, max_length=240)
    manifest_url: str | None = Field(default=None, max_length=512)
    pypi_index: str | None = Field(default=None, max_length=240)


class UpdateApplyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    force: bool = False


def public(job):
    data = {key: job[key] for key in (
        "id", "kind", "source", "parent", "options", "state", "info",
        "error", "progress", "created",
    )}
    data["note"] = job.get("note", "")
    if "queue_position" in job:
        data["queue_position"] = job["queue_position"]
        data["queue_ahead"] = job.get("queue_ahead", 0)
    if "dedup_count" in job:
        data["dedup_count"] = job["dedup_count"]
    return data


def owner(request):
    value = request.cookies.get(COOKIE, "")
    if not re.fullmatch(r"[a-f0-9]{64}", value):
        raise Rejected(403, "Open the workbench to start a local session.")
    return value


def _set_session_cookie(response, request, token):
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    response.set_cookie(
        COOKIE, token, max_age=365 * 86400,
        httponly=True, samesite="lax", secure=(proto == "https"),
    )


def _set_admin_cookie(response, request, token):
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    response.set_cookie(
        ADMIN_COOKIE, token, max_age=30 * 86400,
        httponly=True, samesite="lax", secure=(proto == "https"),
    )


def _safe_filename(prefix, job):
    note = re.sub(r'[\\/:*?"<>|\r\n]+', "_", (job.get("note") or "").strip()).strip(" ._")
    if note:
        return f"{prefix}-{note[:40]}-{job['id'][:6]}.mp4"
    return f"{prefix}-{job['id'][:8]}.mp4"


def create_app(data=None, source=None, repair=None, dedup=None, hosts=None, home=None):
    data = Path(data or os.getenv("QUZIMU_DATA", ROOT / "data")).resolve()
    assets = data / "assets"
    pip_dir = data / "pip_assets"
    assets.mkdir(parents=True, exist_ok=True)
    pip_dir.mkdir(parents=True, exist_ok=True)
    store = Store(data / "jobs.sqlite")
    repair_engine = RepairEngine() if repair is None else None
    dedup_runner = dedup or DedupEngine(extra_pip_dir=pip_dir).run
    runtime = Runtime(
        store,
        assets,
        source or fetch_video,
        repair or repair_engine.run,
        dedup=dedup_runner,
        repair_engine=repair_engine,
    )
    updater = UpdateManager(store, data, home_dir=home)

    @asynccontextmanager
    async def lifespan(app):
        with instance_lock(data / "server.lock"):
            runtime.start()
            try:
                yield
            finally:
                await run_in_threadpool(runtime.close)

    app = FastAPI(title="Quzimu", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.updater = updater
    app.state.runtime = runtime
    env_hosts = [item.strip() for item in os.getenv("QUZIMU_HOSTS", "").split(",") if item.strip()]
    default_hosts = ["*"] if os.getenv("QUZIMU_HOST") == "0.0.0.0" else ["localhost", "127.0.0.1", "[::1]"]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts or env_hosts or default_hosts)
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
            host = request.headers.get("host", "")
            forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip()
            allowed_origins = {f"{request.url.scheme}://{host}"}
            if forwarded_proto:
                allowed_origins.add(f"{forwarded_proto}://{host}")
            if request.headers.get("origin") not in allowed_origins:
                return JSONResponse({"detail": "This request must come from the workbench."}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; media-src 'self' blob:; "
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
            _set_session_cookie(response, request, secrets.token_hex(32))
        return response

    @app.get("/api/profiles")
    def get_profiles(request: Request):
        who = owner(request)
        return {
            "current": store.get_profile(who),
            "profiles": store.list_profiles(),
        }

    @app.post("/api/profiles", status_code=201)
    def create_profile(request: Request, body: ProfileCreateInput):
        who = owner(request)
        profile = store.create_or_claim_profile(body.name, current_owner=who)
        response = JSONResponse({"current": profile, "profiles": store.list_profiles()}, status_code=201)
        _set_session_cookie(response, request, profile["id"])
        return response

    @app.post("/api/profiles/{profile_id}/select")
    def select_profile(request: Request, profile_id: str):
        owner(request)
        profile = store.select_profile(profile_id)
        response = JSONResponse({"current": profile, "profiles": store.list_profiles()})
        _set_session_cookie(response, request, profile["id"])
        return response

    @app.patch("/api/profiles/me")
    def update_my_profile(request: Request, body: ProfileUpdateInput):
        who = owner(request)
        profile = store.update_profile(who, name=body.name, default_watermark=body.default_watermark)
        return {"current": profile, "profiles": store.list_profiles()}

    @app.get("/api/dedup/defaults")
    def dedup_defaults(request: Request):
        owner(request)
        presets = [
            {"id": "auto", "label": "随机精选风景"},
            {"id": "meadow_sky", "label": "晴空草甸"},
            {"id": "ocean_sunset", "label": "落日海面"},
            {"id": "alpine_mist", "label": "云雾山峦"},
        ]
        if pip_dir.is_dir():
            for item in sorted(pip_dir.iterdir()):
                if item.is_file() and item.suffix.lower() in (".mp4", ".mov", ".mkv"):
                    presets.append({"id": item.stem, "label": f"自定义 · {item.stem}"})
        return {"defaults": DEFAULT_DEDUP_OPTIONS, "pip_presets": presets}

    @app.get("/api/health")
    def api_health():
        return {
            "ok": True,
            "version": __version__,
            "draining": runtime.is_draining(),
            "supervised": updater.is_supervised(),
        }

    @app.get("/api/status")
    def health(request: Request):
        who = owner(request)
        cuda = cuda_status()
        conc = runtime.concurrency_snapshot(cuda_info=cuda)
        upd = updater.snapshot(request, runtime)
        return {
            "version": __version__,
            "supervised": upd["supervised"],
            "draining": upd["draining"],
            "admin": upd["admin"],
            "pending_update": upd["pending"],
            "cuda": cuda,
            "subtitle_detector": {"ready": subtitle_detector_installed()},
            "downloads": 2,
            "repairs": conc["effective_pipeline_limit"],
            "dedups": conc["dedup_workers"],
            "concurrency": conc,
            "team": store.team_monitor(who, worker_caps={
                "source": 2,
                "repair": conc["effective_pipeline_limit"],
                "dedup": conc["dedup_workers"],
            }),
        }

    @app.patch("/api/system/concurrency")
    def update_concurrency(request: Request, body: ConcurrencyInput):
        owner(request)
        updater.require_admin(request)
        conc = runtime.update_concurrency(
            mode=body.mode,
            manual_concurrency=body.manual_concurrency,
            pipeline_overlap=body.pipeline_overlap,
            dedup_workers=body.dedup_workers,
        )
        return {"concurrency": conc, "cuda": cuda_status()}

    @app.get("/api/system/update")
    def get_update_status(request: Request):
        owner(request)
        return updater.snapshot(request, runtime)

    @app.post("/api/system/admin/unlock")
    def unlock_admin(request: Request, body: AdminPasswordInput):
        owner(request)
        if not updater.password_configured():
            raise Rejected(409, "服务器尚未设置局域网管理员口令，请先在服务器本机（127.0.0.1）设置口令。")
        if not updater.verify_password(body.password):
            raise Rejected(403, "管理员口令不正确。")
        token = updater.issue_admin_cookie_value()
        snap = updater.snapshot(request, runtime)
        snap["admin"]["is_admin"] = True
        snap["config"] = updater.get_config()
        response = JSONResponse(snap)
        _set_admin_cookie(response, request, token)
        return response

    @app.post("/api/system/admin/logout")
    def logout_admin(request: Request):
        owner(request)
        response = JSONResponse({"ok": True})
        response.delete_cookie(ADMIN_COOKIE)
        return response

    @app.post("/api/system/admin/password")
    def set_admin_password(request: Request, body: AdminPasswordInput):
        owner(request)
        updater.require_admin(request)
        if updater.admin_summary(request)["env_password_locked"]:
            raise Rejected(409, "当前由环境变量 QUZIMU_ADMIN_PASSWORD 托管口令，请在启动配置中修改。")
        configured = updater.set_admin_password(body.password)
        snap = updater.snapshot(request, runtime)
        response = JSONResponse(snap)
        if configured:
            _set_admin_cookie(response, request, updater.issue_admin_cookie_value())
        else:
            response.delete_cookie(ADMIN_COOKIE)
        return response

    @app.patch("/api/system/update/config")
    def update_updater_config(request: Request, body: UpdateConfigInput):
        owner(request)
        updater.require_admin(request)
        cfg = updater.update_config(
            github_repo=body.github_repo,
            github_proxy=body.github_proxy,
            manifest_url=body.manifest_url,
            pypi_index=body.pypi_index,
        )
        return {"config": cfg}

    @app.post("/api/system/update/check")
    async def check_for_updates(request: Request):
        owner(request)
        updater.require_admin(request)
        latest = await run_in_threadpool(updater.check_for_updates)
        return {"latest": latest, "current_version": __version__}

    @app.post("/api/system/update/apply")
    async def apply_remote_update(request: Request, body: UpdateApplyInput):
        owner(request)
        updater.require_admin(request)
        staged = await run_in_threadpool(updater.download_and_stage)
        return updater.apply_staged(
            staged,
            runtime,
            getattr(app.state, "request_shutdown", None),
            force=body.force,
        )

    @app.post("/api/system/update/upload")
    async def upload_offline_update(request: Request, name: str = "update.zip", force: bool = False):
        owner(request)
        updater.require_admin(request)
        filename = name.replace("\\", "/").rsplit("/", 1)[-1]
        if not filename.lower().endswith(".zip") or len(filename) > 160:
            raise Rejected(422, "请选择 .zip 格式的更新包文件。")
        content_length = request.headers.get("content-length", "")
        if content_length.isdecimal() and int(content_length) > MAX_UPDATE_BYTES:
            raise Rejected(413, "更新包超过 64 MB 限制。")
        updater.staging_root.mkdir(parents=True, exist_ok=True)
        temp_zip = updater.staging_root / f"upload-{secrets.token_hex(6)}.zip"
        try:
            size = 0
            with temp_zip.open("wb") as handle:
                async with asyncio.timeout(120):
                    async for block in request.stream():
                        size += len(block)
                        if size > MAX_UPDATE_BYTES:
                            raise Rejected(413, "更新包超过 64 MB 限制。")
                        await run_in_threadpool(handle.write, block)
            staged = await run_in_threadpool(updater.stage_zip_file, temp_zip, "", "upload")
            return updater.apply_staged(
                staged,
                runtime,
                getattr(app.state, "request_shutdown", None),
                force=force,
            )
        except ClientDisconnect:
            raise Rejected(400, "更新包上传已中断。") from None
        except TimeoutError:
            raise Rejected(408, "更新包上传超时。") from None
        finally:
            temp_zip.unlink(missing_ok=True)

    @app.post("/api/system/update/cancel")
    def cancel_pending_update(request: Request):
        owner(request)
        updater.require_admin(request)
        return updater.cancel_pending(runtime)

    @app.post("/api/system/restart")
    def restart_server(request: Request, body: UpdateApplyInput):
        owner(request)
        updater.require_admin(request)
        return updater.request_restart(
            runtime,
            getattr(app.state, "request_shutdown", None),
            force=body.force,
        )

    @app.get("/api/jobs")
    def jobs(request: Request):
        return [public(job) for job in store.list(owner(request))]

    @app.post("/api/sources", status_code=202)
    def submit(request: Request, body: SourceInput):
        job = store.enqueue(owner(request), "source", normalize_link(body.url), note=body.note)
        runtime.notify("source")
        return public(job)

    @app.post("/api/imports", status_code=201)
    async def upload(request: Request, name: str = "original.mp4", note: str = ""):
        who = owner(request)
        filename = name.replace("\\", "/").rsplit("/", 1)[-1]
        if not filename.lower().endswith(".mp4") or len(filename) > 160:
            raise Rejected(422, "Choose an MP4 file.")
        content_length = request.headers.get("content-length", "")
        if content_length.isdecimal() and int(content_length) > MAX_BYTES:
            raise Rejected(413, "The file exceeds 256 MiB.")
        job = await run_in_threadpool(store.reserve_import, who, filename, note)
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
            await run_in_threadpool(extract_thumbnail, final, runtime.thumb_path(job["id"]))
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

    @app.post("/api/jobs/{job_id}/dedup", status_code=202)
    def enqueue_dedup(request: Request, job_id: str, body: DedupInput):
        who = owner(request)
        original = store.get(who, job_id)
        if original["state"] != "ready" or original["kind"] not in ("repair", "source", "import"):
            raise Rejected(409, "请等待视频处理完成后再发起去重。")
        options = normalize_dedup_options(body.model_dump())
        job = store.enqueue(who, "dedup", original["source"], parent=job_id, options=options)
        runtime.notify("dedup")
        return public(job)

    @app.patch("/api/jobs/{job_id}")
    def update_job_note(request: Request, job_id: str, body: NoteInput):
        return public(store.update_note(owner(request), job_id, body.note))

    @app.delete("/api/jobs/{job_id}")
    def delete_job(request: Request, job_id: str):
        deleted = store.delete(owner(request), job_id)
        runtime.path(job_id).unlink(missing_ok=True)
        runtime.thumb_path(job_id).unlink(missing_ok=True)
        return {"deleted": deleted["id"]}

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

    @app.get("/api/thumbnails/{job_id}")
    async def thumbnail(request: Request, job_id: str):
        job = store.get(owner(request), job_id)
        if job["state"] != "ready":
            raise Rejected(409, "Thumbnail is not ready.")
        thumb = runtime.thumb_path(job_id)
        if not thumb.is_file():
            video = runtime.path(job_id)
            if not video.is_file():
                raise Rejected(404, "Media file is missing.")
            ok = await run_in_threadpool(extract_thumbnail, video, thumb)
            if not ok or not thumb.is_file():
                raise Rejected(404, "Thumbnail unavailable.")
        return FileResponse(thumb, media_type="image/jpeg")

    @app.get("/api/files/{job_id}")
    def file(request: Request, job_id: str, download: bool = False):
        job = store.get(owner(request), job_id)
        if job["state"] != "ready":
            raise Rejected(409, "The output is not ready.")
        path = runtime.path(job_id)
        if not path.is_file():
            raise Rejected(404, "The output file is missing.")
        prefix = {"repair": "clean", "dedup": "dedup"}.get(job["kind"], "source")
        filename = _safe_filename(prefix, job) if download else None
        return FileResponse(path, media_type="video/mp4", filename=filename)

    return app
