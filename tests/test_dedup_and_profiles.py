import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from quzimu.dedup import DEFAULT_DEDUP_OPTIONS, DedupEngine, normalize_dedup_options
from quzimu.repair import recommended_gpu_concurrency
from quzimu.web import create_app


class DedupAndProfileTests(unittest.TestCase):
    @staticmethod
    def wait(client, job_id, state):
        for _ in range(100):
            for job in client.get("/api/jobs").json():
                if job["id"] == job_id and job["state"] == state:
                    return job
            time.sleep(0.03)
        raise AssertionError(f"{job_id} did not reach {state}")

    def test_profile_claim_switch_isolation_and_dedup_queue(self):
        captured_dedup = {}

        def source(link, out, check, progress):
            out.write_bytes(b"source-video")
            return {"width": 1080, "height": 1920, "duration": 10.0, "bytes": 12}

        def repair(original, out, options, check, progress):
            out.write_bytes(original.read_bytes() + b"-clean")
            return {"width": 1080, "height": 1920, "duration": 10.0, "bytes": 18, "engine": "fixture"}

        def dedup(original, out, options, check, progress):
            captured_dedup.clear()
            captured_dedup.update(options)
            out.write_bytes(original.read_bytes() + b"-dedup")
            return {"width": 1080, "height": 1920, "duration": 9.6, "bytes": 24, "engine": "FFmpeg 二创去重"}

        origin = {"Origin": "http://testserver"}
        with (tempfile.TemporaryDirectory() as temp,
              patch("quzimu.web.cuda_status", return_value={"ready": True, "device": "Test GPU"}),
              patch("quzimu.web.subtitle_detector_installed", return_value=True)):
            app = create_app(Path(temp), source=source, repair=repair, dedup=dedup, hosts=["testserver"])
            with TestClient(app) as alice:
                bob = TestClient(app)
                alice.get("/")
                bob.get("/")

                # 1. Passwordless workspace creation (方案 A)
                res_a = alice.post("/api/profiles", json={"name": "张三"}, headers=origin)
                self.assertEqual(res_a.status_code, 201)
                alice_prof = res_a.json()["current"]
                self.assertEqual(alice_prof["name"], "张三")
                self.assertEqual(alice_prof["default_watermark"], "@张三")

                res_b = bob.post("/api/profiles", json={"name": "李四"}, headers=origin)
                self.assertEqual(res_b.status_code, 201)
                self.assertEqual(len(res_b.json()["profiles"]), 2)

                # 2. Submit source -> repair -> dedup pipeline for 张三
                src = alice.post("/api/sources", json={
                    "url": "https://www.tiktok.com/@acct/video/123456789",
                    "note": "美妆口播01",
                }, headers=origin).json()
                self.assertEqual(src["note"], "美妆口播01")
                self.wait(alice, src["id"], "ready")

                rep = alice.post(f"/api/jobs/{src['id']}/repair", json={"auto": True}, headers=origin).json()
                self.wait(alice, rep["id"], "ready")

                # Validation: cannot submit all-disabled dedup or watermark without text
                all_off = {k: {"enabled": False} for k in DEFAULT_DEDUP_OPTIONS}
                self.assertEqual(alice.post(f"/api/jobs/{rep['id']}/dedup", json=all_off, headers=origin).status_code, 422)
                bad_wm = {"watermark": {"enabled": True, "text": "   "}}
                self.assertEqual(alice.post(f"/api/jobs/{rep['id']}/dedup", json=bad_wm, headers=origin).status_code, 422)

                # Default dedup submission (1,2,5,6 ON; 3,4,7 OFF)
                ded = alice.post(f"/api/jobs/{rep['id']}/dedup", json={}, headers=origin)
                self.assertEqual(ded.status_code, 202)
                ded_job = self.wait(alice, ded.json()["id"], "ready")
                self.assertTrue(captured_dedup["pip"]["enabled"])
                self.assertEqual(captured_dedup["pip"]["opacity"], 2)
                self.assertTrue(captured_dedup["frame_drop"]["enabled"])
                self.assertTrue(captured_dedup["transitions"]["enabled"])
                self.assertTrue(captured_dedup["sharpen"]["enabled"])
                self.assertFalse(captured_dedup["watermark"]["enabled"])
                self.assertFalse(captured_dedup["sweep"]["enabled"])
                self.assertFalse(captured_dedup["mirror"]["enabled"])
                self.assertEqual(ded_job["note"], "美妆口播01")
                self.assertEqual(alice.get(f"/api/files/{ded_job['id']}").content, b"source-video-clean-dedup")

                # Repair job should report dedup_count = 1
                rep_after = [j for j in alice.get("/api/jobs").json() if j["id"] == rep["id"]][0]
                self.assertEqual(rep_after["dedup_count"], 1)

                # 3. Isolation: 李四 cannot see or download 张三's videos
                self.assertEqual(bob.get("/api/jobs").json(), [])
                self.assertEqual(bob.get(f"/api/files/{ded_job['id']}").status_code, 404)

                # 4. Cross-device profile selection: another client picks 张三 -> sees all jobs immediately!
                phone = TestClient(app)
                phone.get("/")
                sel = phone.post(f"/api/profiles/{alice_prof['id']}/select", json={}, headers=origin)
                self.assertEqual(sel.status_code, 200)
                self.assertEqual(len(phone.get("/api/jobs").json()), 3)

                # 5. Update note & delete dedup job
                updated = phone.patch(f"/api/jobs/{ded_job['id']}", json={"note": "最终版"}, headers=origin).json()
                self.assertEqual(updated["note"], "最终版")
                deleted = phone.delete(f"/api/jobs/{ded_job['id']}", headers=origin)
                self.assertEqual(deleted.status_code, 200)
                self.assertEqual(len(phone.get("/api/jobs").json()), 2)

                # 6. Status includes team monitor telemetry
                status = bob.get("/api/status").json()
                self.assertIn("team", status)
                self.assertIn("dedup", status["team"]["channels"])
                self.assertEqual(len(status["team"]["members"]), 2)

                phone.close()
                bob.close()

    def test_direct_dedup_from_source_and_import_without_repair(self):
        def source(link, out, check, progress):
            out.write_bytes(b"downloaded-source")
            return {"width": 1280, "height": 720, "duration": 12.0, "bytes": 17}

        def dedup(original, out, options, check, progress):
            out.write_bytes(original.read_bytes() + b"-direct-dedup")
            return {"width": 1280, "height": 720, "duration": 11.5, "bytes": 30, "engine": "FFmpeg 二创去重"}

        origin = {"Origin": "http://testserver"}
        with (tempfile.TemporaryDirectory() as temp,
              patch("quzimu.web.cuda_status", return_value={"ready": False, "device": "None"}),
              patch("quzimu.web.subtitle_detector_installed", return_value=False),
              patch("quzimu.web.validate_media", return_value={"width": 1280, "height": 720, "duration": 8.0, "bytes": 14}),
              patch("quzimu.web.extract_thumbnail", return_value=False),
              patch("quzimu.runtime.extract_thumbnail", return_value=False)):
            app = create_app(Path(temp), source=source, dedup=dedup, hosts=["testserver"])
            with TestClient(app) as client:
                client.get("/")

                # 1. Uploaded MP4 (import) can directly enter dedup without repair or CUDA
                imp = client.post(
                    "/api/imports?name=ep002_final.mp4&note=本地素材",
                    content=b"uploaded-video",
                    headers=origin,
                )
                self.assertEqual(imp.status_code, 201)
                imp_job = imp.json()

                ded_imp = client.post(f"/api/jobs/{imp_job['id']}/dedup", json={}, headers=origin)
                self.assertEqual(ded_imp.status_code, 202)
                ded_imp_done = self.wait(client, ded_imp.json()["id"], "ready")
                self.assertEqual(ded_imp_done["parent"], imp_job["id"])
                self.assertEqual(ded_imp_done["note"], "本地素材")
                self.assertEqual(client.get(f"/api/files/{ded_imp_done['id']}").content, b"uploaded-video-direct-dedup")

                # 2. Downloaded TikTok (source) can directly enter dedup without repair or CUDA
                src = client.post("/api/sources", json={
                    "url": "https://www.tiktok.com/@acct/video/987654321",
                    "note": "下载素材",
                }, headers=origin).json()
                self.wait(client, src["id"], "ready")

                ded_src = client.post(f"/api/jobs/{src['id']}/dedup", json={}, headers=origin)
                self.assertEqual(ded_src.status_code, 202)
                ded_src_done = self.wait(client, ded_src.json()["id"], "ready")
                self.assertEqual(ded_src_done["parent"], src["id"])
                self.assertEqual(ded_src_done["note"], "下载素材")
                self.assertEqual(client.get(f"/api/files/{ded_src_done['id']}").content, b"downloaded-source-direct-dedup")

                # 3. Both import and source jobs report dedup_count = 1
                all_jobs = {j["id"]: j for j in client.get("/api/jobs").json()}
                self.assertEqual(all_jobs[imp_job["id"]]["dedup_count"], 1)
                self.assertEqual(all_jobs[src["id"]]["dedup_count"], 1)

    def test_dedup_defaults_match_spec(self):
        opts = normalize_dedup_options({})
        self.assertTrue(opts["pip"]["enabled"])
        self.assertTrue(opts["frame_drop"]["enabled"])
        self.assertFalse(opts["watermark"]["enabled"])
        self.assertFalse(opts["sweep"]["enabled"])
        self.assertTrue(opts["transitions"]["enabled"])
        self.assertTrue(opts["sharpen"]["enabled"])
        self.assertFalse(opts["mirror"]["enabled"])

    def test_vram_recommendation_and_dynamic_concurrency_hot_reload(self):
        self.assertEqual(recommended_gpu_concurrency(8192), 1)
        self.assertEqual(recommended_gpu_concurrency(16384), 2)
        self.assertEqual(recommended_gpu_concurrency(24576), 3)
        self.assertEqual(recommended_gpu_concurrency(32768), 4)

        origin = {"Origin": "http://testserver"}
        cuda_mock = {"ready": True, "device": "RTX 3060 Ti", "total_mb": 8192, "free_mb": 6000,
                     "used_mb": 2192, "recommended_concurrency": 1}
        with (tempfile.TemporaryDirectory() as temp,
              patch("quzimu.web.cuda_status", return_value=cuda_mock),
              patch("quzimu.runtime.cuda_status", return_value=cuda_mock),
              patch("quzimu.web.subtitle_detector_installed", return_value=True)):
            app = create_app(Path(temp), hosts=["testserver"])
            with TestClient(app) as client:
                client.get("/")
                st = client.get("/api/status").json()
                conc = st["concurrency"]
                self.assertEqual(conc["mode"], "auto")
                self.assertEqual(conc["effective_gpu_limit"], 1)
                self.assertTrue(conc["pipeline_overlap"])
                self.assertEqual(conc["effective_pipeline_limit"], 2)

                # Hot-switch to manual=2 and dedup=3 without restart
                res = client.patch("/api/system/concurrency", json={
                    "mode": "manual", "manual_concurrency": 2, "pipeline_overlap": False, "dedup_workers": 3
                }, headers=origin)
                self.assertEqual(res.status_code, 200)
                updated = res.json()["concurrency"]
                self.assertEqual(updated["mode"], "manual")
                self.assertEqual(updated["effective_gpu_limit"], 2)
                self.assertEqual(updated["effective_pipeline_limit"], 2)
                self.assertEqual(updated["dedup_workers"], 3)

                # Switch back to auto + pipeline_overlap=True
                res2 = client.patch("/api/system/concurrency", json={
                    "mode": "auto", "pipeline_overlap": True
                }, headers=origin)
                self.assertEqual(res2.status_code, 200)
                self.assertEqual(res2.json()["concurrency"]["effective_gpu_limit"], 1)
                self.assertEqual(res2.json()["concurrency"]["effective_pipeline_limit"], 2)


if __name__ == "__main__":
    unittest.main()
