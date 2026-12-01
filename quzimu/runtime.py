import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from .dedup import extract_thumbnail
from .media import Cancelled, MediaError
from .repair import cuda_status


MAX_REPAIR_WORKERS = 6
MAX_DEDUP_WORKERS = 6


@contextmanager
def instance_lock(path):
    with path.open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError("This data directory already has an active server.") from exc
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Runtime:
    def __init__(self, store, assets, source, repair, dedup=None, repair_engine=None):
        self.store, self.assets = store, assets
        self.thumbs = assets / "thumbs"
        self.thumbs.mkdir(parents=True, exist_ok=True)
        self.adapters = {"source": source, "repair": repair, "dedup": dedup}
        self.repair_engine = repair_engine
        self.stopping = threading.Event()
        self.draining = threading.Event()
        self.wake = {
            "source": threading.Event(),
            "repair": threading.Event(),
            "dedup": threading.Event(),
        }
        self._slot_lock = threading.Lock()
        self._active_counts = {"source": 0, "repair": 0, "dedup": 0}
        self._running_counts = {"source": 0, "repair": 0, "dedup": 0}
        self._load_concurrency_settings()
        if self.repair_engine is not None and hasattr(self.repair_engine, "set_gpu_budget"):
            self.repair_engine.set_gpu_budget(self.gpu_budget)
        self.pools = []

    def _load_concurrency_settings(self):
        env_repair = (os.getenv("QUZIMU_REPAIR_WORKERS", "auto") or "auto").strip().lower()
        default_mode = "manual" if env_repair.isdigit() else "auto"
        default_manual = max(1, min(MAX_REPAIR_WORKERS, int(env_repair))) if env_repair.isdigit() else 1
        default_overlap = (os.getenv("QUZIMU_PIPELINE_OVERLAP", "1").strip().lower() not in ("0", "false", "no"))
        default_dedup = max(1, min(MAX_DEDUP_WORKERS, int(os.getenv("QUZIMU_DEDUP_WORKERS", "2"))))

        saved = self.store.get_setting("concurrency") or {}
        mode = saved.get("mode", default_mode)
        self.repair_mode = mode if mode in ("auto", "manual") else "auto"
        self.repair_manual_concurrency = max(1, min(MAX_REPAIR_WORKERS, int(saved.get("manual_concurrency", default_manual))))
        self.pipeline_overlap = bool(saved.get("pipeline_overlap", default_overlap))
        self.dedup_workers = max(1, min(MAX_DEDUP_WORKERS, int(saved.get("dedup_workers", default_dedup))))

    def effective_gpu_limit(self, cuda_info=None):
        with self._slot_lock:
            mode = self.repair_mode
            manual = self.repair_manual_concurrency
        if mode == "manual":
            return manual
        info = cuda_info if cuda_info is not None else cuda_status()
        return max(1, min(MAX_REPAIR_WORKERS, int(info.get("recommended_concurrency", 1))))

    def effective_pipeline_limit(self, cuda_info=None):
        gpu_lim = self.effective_gpu_limit(cuda_info=cuda_info)
        with self._slot_lock:
            overlap = self.pipeline_overlap
        return min(MAX_REPAIR_WORKERS, gpu_lim + (1 if overlap else 0))

    def gpu_budget(self):
        with self._slot_lock:
            mode = self.repair_mode
            manual = self.repair_manual_concurrency
        if mode == "manual":
            return manual, False
        info = cuda_status()
        rec = max(1, min(MAX_REPAIR_WORKERS, int(info.get("recommended_concurrency", 1))))
        return rec, True

    def update_concurrency(self, *, mode=None, manual_concurrency=None, pipeline_overlap=None, dedup_workers=None):
        with self._slot_lock:
            if mode is not None:
                self.repair_mode = "manual" if mode == "manual" else "auto"
            if manual_concurrency is not None:
                self.repair_manual_concurrency = max(1, min(MAX_REPAIR_WORKERS, int(manual_concurrency)))
            if pipeline_overlap is not None:
                self.pipeline_overlap = bool(pipeline_overlap)
            if dedup_workers is not None:
                self.dedup_workers = max(1, min(MAX_DEDUP_WORKERS, int(dedup_workers)))
            payload = {
                "mode": self.repair_mode,
                "manual_concurrency": self.repair_manual_concurrency,
                "pipeline_overlap": self.pipeline_overlap,
                "dedup_workers": self.dedup_workers,
            }
        self.store.set_setting("concurrency", payload)
        self.notify("repair")
        self.notify("dedup")
        if self.repair_engine is not None and hasattr(self.repair_engine, "set_gpu_budget"):
            self.repair_engine.set_gpu_budget(self.gpu_budget)
        return self.concurrency_snapshot()

    def concurrency_snapshot(self, cuda_info=None):
        info = cuda_info if cuda_info is not None else cuda_status()
        rec = max(1, min(MAX_REPAIR_WORKERS, int(info.get("recommended_concurrency", 1))))
        with self._slot_lock:
            mode = self.repair_mode
            manual = self.repair_manual_concurrency
            overlap = self.pipeline_overlap
            dedup_lim = self.dedup_workers
            active_repair = self._running_counts["repair"]
            active_dedup = self._running_counts["dedup"]
        gpu_lim = manual if mode == "manual" else rec
        pipe_lim = min(MAX_REPAIR_WORKERS, gpu_lim + (1 if overlap else 0))
        active_gpu = self.repair_engine.active_gpu if self.repair_engine is not None else min(active_repair, gpu_lim)
        return {
            "mode": mode,
            "manual_concurrency": manual,
            "pipeline_overlap": overlap,
            "recommended_gpu": rec,
            "effective_gpu_limit": gpu_lim,
            "effective_pipeline_limit": pipe_lim,
            "active_gpu": active_gpu,
            "active_pipeline": active_repair,
            "dedup_workers": dedup_lim,
            "active_dedup": active_dedup,
            "max_repair_workers": MAX_REPAIR_WORKERS,
            "max_dedup_workers": MAX_DEDUP_WORKERS,
        }

    def _kind_limit(self, kind):
        if kind == "source":
            return 2
        if kind == "repair":
            return self.effective_pipeline_limit()
        if kind == "dedup":
            with self._slot_lock:
                return self.dedup_workers
        return 1

    def path(self, job_id):
        return self.assets / f"{job_id}.mp4"

    def thumb_path(self, job_id):
        return self.thumbs / f"{job_id}.jpg"

    def start(self):
        self.store.recover()
        for leftover in self.assets.glob("*.pending.mp4*"):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:
                logging.warning("Could not clear stale media file %s", leftover.name)
        worker_specs = [("source", 2), ("repair", MAX_REPAIR_WORKERS)]
        if self.adapters.get("dedup") is not None:
            worker_specs.append(("dedup", MAX_DEDUP_WORKERS))
        for kind, size in worker_specs:
            pool = ThreadPoolExecutor(max_workers=size, thread_name_prefix=kind)
            self.pools.append(pool)
            for _ in range(size):
                pool.submit(self._loop, kind)

    def notify(self, kind):
        if kind in self.wake:
            self.wake[kind].set()

    def set_draining(self, enabled=True):
        if enabled:
            self.draining.set()
        else:
            self.draining.clear()
            for event in self.wake.values():
                event.set()

    def is_draining(self):
        return self.draining.is_set()

    def running_counts(self):
        with self._slot_lock:
            counts = dict(self._running_counts)
        counts["total"] = sum(counts.values())
        return counts

    def close(self):
        self.stopping.set()
        for event in self.wake.values():
            event.set()
        for pool in self.pools:
            pool.shutdown(wait=True)

    def _try_acquire_worker_slot(self, kind):
        limit = self._kind_limit(kind)
        with self._slot_lock:
            if self._active_counts[kind] < limit:
                self._active_counts[kind] += 1
                return True
            return False

    def _release_worker_slot(self, kind, woke_after_job=False):
        with self._slot_lock:
            self._active_counts[kind] = max(0, self._active_counts[kind] - 1)
        if woke_after_job:
            self.notify(kind)

    def _loop(self, kind):
        while not self.stopping.is_set():
            claimed = False
            try:
                if not self.draining.is_set() and self._try_acquire_worker_slot(kind):
                    try:
                        claim = self.store.claim(kind)
                        if claim:
                            claimed = True
                            with self._slot_lock:
                                self._running_counts[kind] += 1
                            try:
                                self._handle(claim)
                            finally:
                                with self._slot_lock:
                                    self._running_counts[kind] = max(0, self._running_counts[kind] - 1)
                    finally:
                        self._release_worker_slot(kind, woke_after_job=claimed)
                    if claimed:
                        continue
            except Exception:
                logging.exception("Queue error in %s worker", kind)
            self.wake[kind].wait(.35)
            self.wake[kind].clear()

    def _handle(self, claim):
        final = self.path(claim["id"])
        temp = final.with_name(f"{claim['id']}.{claim['lease']}.pending.mp4")

        def check():
            if self.stopping.is_set() or not self.store.active(claim):
                raise Cancelled()

        def progress(value):
            self.store.progress(claim, value)

        published = False
        try:
            check()
            kind = claim["kind"]
            if kind == "source":
                info = self.adapters["source"](claim["source"], temp, check, progress)
            elif kind == "dedup":
                adapter = self.adapters.get("dedup")
                if adapter is None:
                    raise MediaError("The deduplication engine is unavailable.")
                info = adapter(self.path(claim["parent"]), temp, claim["options"], check, progress)
            else:
                info = self.adapters["repair"](self.path(claim["parent"]), temp, claim["options"], check, progress)
            check()
            if not temp.is_file() or not temp.stat().st_size:
                raise MediaError("No valid output was produced.")
            os.replace(temp, final)
            try:
                published = self.store.finish(claim, "ready", info)
            finally:
                if not published:
                    final.unlink(missing_ok=True)
            if published:
                extract_thumbnail(final, self.thumb_path(claim["id"]))
        except Cancelled:
            pass
        except MediaError as exc:
            self.store.finish(claim, "failed", error=str(exc))
        except Exception:
            logging.exception("Failed to run %s job %s", claim["kind"], claim["id"])
            self.store.finish(claim, "failed", error="An internal error stopped this job. Check the server log.")
        finally:
            temp.unlink(missing_ok=True)
