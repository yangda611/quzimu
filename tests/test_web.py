import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from quzimu.web import create_app


class WebTests(unittest.TestCase):
    @staticmethod
    def wait(client, job_id, state):
        for _ in range(80):
            for job in client.get("/api/jobs").json():
                if job["id"] == job_id and job["state"] == state:
                    return job
            time.sleep(.035)
        raise AssertionError(f"{job_id} did not reach {state}")

    def test_queue_transitions_and_download_isolation(self):
        held = threading.Event()
        captured = {}

        def source(link, out, check, progress):
            while not held.wait(.02):
                check()
            out.write_bytes(b"video data")
            return {"width": 1920, "height": 1080}

        def repair(original, out, options, check, progress):
            captured.update(options)
            out.write_bytes(original.read_bytes() + b" repaired")
            return {"engine": "fixture"}

        with (tempfile.TemporaryDirectory() as temp,
              patch("quzimu.web.cuda_status", return_value={"ready": True}),
              patch("quzimu.web.subtitle_detector_installed", return_value=True) as detector):
            app = create_app(Path(temp), source=source, repair=repair, hosts=["testserver"])
            with TestClient(app) as alice:
                bob = TestClient(app)
                alice.get("/")
                bob.get("/")
                valid = {"url": "https://www.tiktok.com/@acct/video/123456789"}
                origin = {"Origin": "http://testserver"}
                self.assertEqual(alice.post("/api/sources", json=valid).status_code, 403)
                self.assertEqual(alice.post("/api/sources", json={"url": "https://example.com"}, headers=origin).status_code, 422)
                job_id = alice.post("/api/sources", json=valid, headers=origin).json()["id"]
                self.wait(alice, job_id, "running")
                self.assertEqual(alice.get(f"/api/files/{job_id}").status_code, 409)
                self.assertEqual(bob.get(f"/api/files/{job_id}").status_code, 404)
                self.assertEqual(alice.post(f"/api/jobs/{job_id}/repair", headers=origin, json={}).status_code, 409)
                held.set()
                self.wait(alice, job_id, "ready")
                self.assertEqual(alice.get(f"/api/files/{job_id}?download=1").content, b"video data")
                roi = {"x": .10, "y": .70, "w": .75, "h": .21}
                invalid_roi = dict(roi, w=1)
                self.assertEqual(alice.post(f"/api/jobs/{job_id}/repair", headers=origin,
                                            json={"roi": invalid_roi}).status_code, 422)
                output = alice.post(f"/api/jobs/{job_id}/repair", headers=origin, json={"roi": roi}).json()
                self.wait(alice, output["id"], "ready")
                self.assertEqual(captured["roi"], roi)
                self.assertEqual(alice.get(f"/api/files/{output['id']}").content, b"video data repaired")

                seeds = [roi, {"x": .47, "y": .36, "w": .055, "h": .045}]
                endpoint = f"/api/jobs/{job_id}/repair"
                for invalid in ({"regions": []}, {"regions": [roi] * 7}, {"regions": [invalid_roi]},
                                {"roi": roi, "regions": seeds}, {"regions": None},
                                {"auto": False}, {"auto": None}, {"auto": True, "regions": seeds}):
                    self.assertEqual(alice.post(endpoint, headers=origin, json=invalid).status_code, 422, invalid)
                detector.return_value = False
                self.assertFalse(alice.get("/api/status").json()["subtitle_detector"]["ready"])
                self.assertEqual(alice.post(endpoint, headers=origin, json={"regions": seeds}).status_code, 503)
                self.assertEqual(alice.post(endpoint, headers=origin, json={"auto": True}).status_code, 503)
                detector.return_value = True
                adaptive = alice.post(endpoint, headers=origin, json={"regions": seeds})
                self.assertEqual(adaptive.status_code, 202)
                self.assertEqual(adaptive.json()["options"], {"regions": seeds})
                self.wait(alice, adaptive.json()["id"], "ready")
                self.assertEqual(captured["regions"], seeds)
                auto_job = alice.post(endpoint, headers=origin, json={"auto": True})
                self.assertEqual(auto_job.status_code, 202)
                self.assertEqual(auto_job.json()["options"], {"auto": True})
                self.wait(alice, auto_job.json()["id"], "ready")
                self.assertTrue(captured["auto"])
                self.assertEqual(bob.get("/api/jobs").json(), [])
                bob.close()


if __name__ == "__main__":
    unittest.main()
