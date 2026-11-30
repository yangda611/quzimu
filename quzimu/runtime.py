import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from .media import Cancelled, MediaError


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
    def __init__(self, store, assets, source, repair):
        self.store, self.assets = store, assets
        self.adapters = {"source": source, "repair": repair}
        self.stopping = threading.Event()
        self.wake = {"source": threading.Event(), "repair": threading.Event()}
        self.pools = []

    def path(self, job_id):
        return self.assets / f"{job_id}.mp4"

    def start(self):
        self.store.recover()
        for leftover in self.assets.glob("*.pending.mp4*"):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:
                logging.warning("Could not clear stale media file %s", leftover.name)
        for kind, size in (("source", 2), ("repair", 1)):
            pool = ThreadPoolExecutor(max_workers=size, thread_name_prefix=kind)
            self.pools.append(pool)
            for _ in range(size):
                pool.submit(self._loop, kind)

    def notify(self, kind):
        self.wake[kind].set()

    def close(self):
        self.stopping.set()
        for event in self.wake.values():
            event.set()
        for pool in self.pools:
            pool.shutdown(wait=True)

    def _loop(self, kind):
        while not self.stopping.is_set():
            try:
                claim = self.store.claim(kind)
                if claim:
                    self._handle(claim)
                    continue
            except Exception:
                logging.exception("Queue error in %s worker", kind)
            self.wake[kind].wait(.5)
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
            if claim["kind"] == "source":
                info = self.adapters["source"](claim["source"], temp, check, progress)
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
        except Cancelled:
            pass
        except MediaError as exc:
            self.store.finish(claim, "failed", error=str(exc))
        except Exception:
            logging.exception("Failed to run %s job %s", claim["kind"], claim["id"])
            self.store.finish(claim, "failed", error="An internal error stopped this job. Check the server log.")
        finally:
            temp.unlink(missing_ok=True)
