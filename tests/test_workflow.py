import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from quzimu.runtime import Runtime
from quzimu.store import Rejected, Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "jobs.sqlite"
        self.store = Store(self.path, capacity=4, owner_capacity=3)

    def test_owner_isolation_and_repair_requires_ready_source(self):
        original = self.store.enqueue("alice", "source", "https://example.test")
        with self.assertRaises(Rejected) as context:
            self.store.enqueue("bob", "repair", "", parent=original["id"])
        self.assertEqual(context.exception.status, 404)
        with self.assertRaises(Rejected) as context:
            self.store.enqueue("alice", "repair", "", parent=original["id"])
        self.assertEqual(context.exception.status, 409)
        claim = self.store.claim("source")
        self.assertTrue(self.store.finish(claim, "ready", {"width": 720}))
        repair = self.store.enqueue("alice", "repair", "", parent=original["id"])
        self.assertEqual(self.store.claim("repair")["id"], repair["id"])
        self.assertEqual(self.store.list("bob"), [])

    def test_fair_claims_and_owner_limit(self):
        first = self.store.enqueue("alice", "source", "a")
        second = self.store.enqueue("alice", "source", "b")
        self.store.enqueue("alice", "source", "c")
        with self.assertRaises(Rejected) as context:
            self.store.enqueue("alice", "source", "d")
        self.assertEqual(context.exception.status, 429)
        other = self.store.enqueue("bob", "source", "e")
        with self.assertRaises(Rejected) as context:
            self.store.enqueue("carol", "source", "f")
        self.assertEqual(context.exception.status, 429)
        self.assertEqual(self.store.claim("source")["id"], first["id"])
        self.assertEqual(self.store.claim("source")["id"], other["id"])
        self.assertEqual(self.store.claim("source")["id"], second["id"])

    def test_cancel_fences_late_finish_and_retry_is_distinct(self):
        job = self.store.enqueue("alice", "source", "a")
        claim = self.store.claim("source")
        self.assertEqual(self.store.cancel("alice", job["id"])["state"], "cancelled")
        self.assertFalse(self.store.finish(claim, "ready", {}))
        self.assertEqual(self.store.get("alice", job["id"])["state"], "cancelled")
        retry = self.store.retry("alice", job["id"])
        self.assertNotEqual(retry["id"], job["id"])
        self.assertEqual(self.store.claim("source")["id"], retry["id"])

    def test_recovery_fences_stale_claim(self):
        job = self.store.enqueue("alice", "source", "a")
        claim = self.store.claim("source")
        restarted = Store(self.path)
        self.assertEqual(restarted.recover(), 1)
        new_claim = restarted.claim("source")
        self.assertEqual(new_claim["id"], job["id"])
        self.assertFalse(self.store.finish(claim, "ready", {}))
        self.assertTrue(restarted.finish(new_claim, "ready", {}))

    def test_parallel_claims_never_claim_same_task(self):
        self.store.enqueue("alice", "source", "a")
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.store.claim("source"), range(8)))
        self.assertEqual(sum(item is not None for item in results), 1)

    def test_recovery_continues_if_an_orphan_is_locked(self):
        assets = self.path.parent / "assets"
        assets.mkdir()
        orphan = assets / "orphan.pending.mp4.log"
        orphan.touch()
        job = self.store.enqueue("alice", "source", "a")
        self.store.claim("source")
        runtime = Runtime(self.store, assets, None, None)
        with patch.object(Path, "unlink", side_effect=PermissionError()), patch.object(Runtime, "_loop"), self.assertLogs():
            runtime.start()
            runtime.close()
        self.assertEqual(self.store.get("alice", job["id"])["state"], "queued")

    def test_imports_respect_shared_capacity_across_sessions(self):
        first = self.store.reserve_import("alice", "first.mp4")
        for owner in ("bob", "carol", "dave"):
            self.store.reserve_import(owner, "first.mp4")
        with self.assertRaises(Rejected) as context:
            self.store.reserve_import("eve", "first.mp4")
        self.assertEqual(context.exception.status, 429)
        self.store.abandon_import("alice", first["id"])
        self.assertEqual(self.store.reserve_import("eve", "first.mp4")["state"], "uploading")


if __name__ == "__main__":
    unittest.main()
