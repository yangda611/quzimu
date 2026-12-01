import json
import os
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from launcher.supervisor import _rollback_update, _swap_in_update
from launcher.write_windows_scripts import write_windows_scripts
from quzimu.updater import EXIT_APPLY_UPDATE, is_newer_version, parse_version, sha256_file
from quzimu.web import create_app


def _make_update_zip(path, version="1.2.0", nested_prefix="", requirements_text=None, extra_files=None):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{nested_prefix}quzimu/__init__.py", f'"""Quzimu."""\n__version__ = "{version}"\n')
        zf.writestr(f"{nested_prefix}quzimu/hello.py", "VALUE = 1\n")
        if requirements_text is not None:
            zf.writestr(f"{nested_prefix}requirements.txt", requirements_text)
        for name, content in (extra_files or {}).items():
            zf.writestr(name, content)
    return Path(path)


class UpdaterAndDeployTests(unittest.TestCase):
    def test_version_parsing_and_comparison(self):
        self.assertEqual(parse_version("v1.2.3"), (1, 2, 3))
        self.assertTrue(is_newer_version("1.0.1", "1.0.0"))
        self.assertTrue(is_newer_version("v2.0.0", "1.9.9"))
        self.assertFalse(is_newer_version("1.0.0", "1.0.0"))
        self.assertFalse(is_newer_version("0.9.9", "1.0.0"))

    def test_local_vs_lan_admin_auth_and_config(self):
        origin = {"Origin": "http://testserver"}
        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp) / "data"
            app = create_app(data_dir, home=Path(temp), hosts=["testserver"])
            with TestClient(app) as local_client:
                local_client.get("/")
                # Local access is admin automatically
                st = local_client.get("/api/system/update").json()
                self.assertTrue(st["admin"]["is_local"])
                self.assertTrue(st["admin"]["is_admin"])
                self.assertIn("config", st)

                # Set LAN admin password from local machine
                pw_res = local_client.post(
                    "/api/system/admin/password",
                    json={"password": "team-secret-88"},
                    headers=origin,
                )
                self.assertEqual(pw_res.status_code, 200)
                self.assertTrue(pw_res.json()["admin"]["password_configured"])

                # Simulate LAN colleague (non-local via X-Forwarded-For)
                lan_headers = {"Origin": "http://testserver", "X-Forwarded-For": "192.168.1.55"}
                lan_client = TestClient(app)
                lan_client.get("/", headers={"X-Forwarded-For": "192.168.1.55"})

                lan_st = lan_client.get("/api/system/update", headers={"X-Forwarded-For": "192.168.1.55"}).json()
                self.assertFalse(lan_st["admin"]["is_local"])
                self.assertFalse(lan_st["admin"]["is_admin"])
                self.assertNotIn("config", lan_st)

                # Blocked before unlock
                self.assertEqual(
                    lan_client.patch("/api/system/update/config", json={"github_proxy": "https://gh-proxy.com/"}, headers=lan_headers).status_code,
                    403,
                )
                self.assertEqual(
                    lan_client.patch("/api/system/concurrency", json={"dedup_workers": 3}, headers=lan_headers).status_code,
                    403,
                )

                # Wrong password rejected
                self.assertEqual(
                    lan_client.post("/api/system/admin/unlock", json={"password": "wrong"}, headers=lan_headers).status_code,
                    403,
                )

                # Correct password unlocks admin cookie
                unlock = lan_client.post("/api/system/admin/unlock", json={"password": "team-secret-88"}, headers=lan_headers)
                self.assertEqual(unlock.status_code, 200)
                self.assertTrue(unlock.json()["admin"]["is_admin"])

                # Now LAN admin can update config and concurrency
                cfg = lan_client.patch(
                    "/api/system/update/config",
                    json={"github_proxy": "https://gh-proxy.com/"},
                    headers=lan_headers,
                )
                self.assertEqual(cfg.status_code, 200)
                self.assertEqual(cfg.json()["config"]["github_proxy"], "https://gh-proxy.com/")

                # Logout revokes LAN admin privilege
                lan_client.post("/api/system/admin/logout", json={}, headers=lan_headers)
                self.assertEqual(
                    lan_client.patch("/api/system/update/config", json={"github_proxy": ""}, headers=lan_headers).status_code,
                    403,
                )
                lan_client.close()

    def test_local_manifest_check_zip_validation_and_graceful_drain(self):
        origin = {"Origin": "http://testserver"}
        held = threading.Event()
        started = threading.Event()
        shutdown_codes = []

        def slow_source(link, out, check, progress):
            started.set()
            while not held.wait(0.02):
                check()
            out.write_bytes(b"mp4-bytes")
            return {"width": 1280, "height": 720}

        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            data_dir = home / "data"
            share_dir = home / "lan_share"
            share_dir.mkdir()

            # Build a nested GitHub-style zipball and local manifest
            zip_file = _make_update_zip(
                share_dir / "quzimu-app-v1.5.0.zip",
                version="1.5.0",
                nested_prefix="yangda611-quzimu-abc123/",
                requirements_text="fastapi>=0.115,<1\n",
            )
            manifest_path = share_dir / "latest.json"
            manifest_path.write_text(json.dumps({
                "version": "1.5.0",
                "notes": "Fix TikTok download & faster OCR",
                "download_url": "quzimu-app-v1.5.0.zip",
                "sha256": sha256_file(zip_file),
            }), encoding="utf-8")

            # Also create a malicious zip-slip archive
            bad_zip = _make_update_zip(
                share_dir / "evil.zip",
                version="9.9.9",
                extra_files={"quzimu/../../escape.txt": "nope"},
            )

            with patch.dict(os.environ, {"QUZIMU_SUPERVISED": "1"}):
                app = create_app(data_dir, source=slow_source, home=home, hosts=["testserver"])
                app.state.request_shutdown = lambda code=0: shutdown_codes.append(code)
                with TestClient(app) as client:
                    client.get("/")
                    health = client.get("/api/health").json()
                    self.assertTrue(health["ok"])
                    self.assertTrue(health["supervised"])

                    # Reject malicious zip upload
                    bad_res = client.post(
                        "/api/system/update/upload?name=evil.zip",
                        content=bad_zip.read_bytes(),
                        headers=origin,
                    )
                    self.assertEqual(bad_res.status_code, 422)

                    # Point updater to local/UNC manifest and check
                    client.patch(
                        "/api/system/update/config",
                        json={"manifest_url": str(manifest_path)},
                        headers=origin,
                    )
                    chk = client.post("/api/system/update/check", json={}, headers=origin)
                    self.assertEqual(chk.status_code, 200)
                    latest = chk.json()["latest"]
                    self.assertEqual(latest["version"], "1.5.0")
                    self.assertTrue(latest["has_update"])

                    # Start a running job, then trigger update -> should enter draining instead of cutting job
                    job = client.post(
                        "/api/sources",
                        json={"url": "https://www.tiktok.com/@u/video/123456789"},
                        headers=origin,
                    )
                    self.assertEqual(job.status_code, 202)
                    self.assertTrue(started.wait(3.0))

                    apply_res = client.post("/api/system/update/apply", json={"force": False}, headers=origin)
                    self.assertEqual(apply_res.status_code, 200)
                    self.assertEqual(apply_res.json()["status"], "draining")
                    self.assertTrue(client.get("/api/health").json()["draining"])

                    # Cancel draining -> resumes normal mode
                    cancel_res = client.post("/api/system/update/cancel", json={}, headers=origin)
                    self.assertTrue(cancel_res.json()["cancelled"])
                    self.assertFalse(client.get("/api/health").json()["draining"])

                    # Trigger again, then finish running job -> drain waiter fires EXIT_APPLY_UPDATE (42)
                    apply_res2 = client.post("/api/system/update/apply", json={"force": False}, headers=origin)
                    self.assertEqual(apply_res2.json()["status"], "draining")
                    held.set()

                    deadline = time.monotonic() + 5.0
                    while not shutdown_codes and time.monotonic() < deadline:
                        time.sleep(0.05)
                    self.assertEqual(shutdown_codes, [EXIT_APPLY_UPDATE])
                    sig_file = data_dir / "update.signal.json"
                    self.assertTrue(sig_file.is_file())
                    sig = json.loads(sig_file.read_text(encoding="utf-8"))
                    self.assertEqual(sig["target_version"], "1.5.0")
                    self.assertTrue(Path(sig["staged_dir"], "quzimu", "__init__.py").is_file())

    def test_supervisor_swap_and_rollback_and_windows_scripts(self):
        import logging

        logger = logging.getLogger("test.supervisor")
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            cur = home / "app" / "current" / "quzimu"
            staged = home / "app" / "staging" / "v2" / "quzimu"
            cur.mkdir(parents=True)
            staged.mkdir(parents=True)
            (cur / "__init__.py").write_text('__version__ = "1.0.0"\n', encoding="utf-8")
            (staged / "__init__.py").write_text('__version__ = "2.0.0"\n', encoding="utf-8")

            _swap_in_update(home, staged.parent, logger)
            self.assertIn("2.0.0", (home / "app" / "current" / "quzimu" / "__init__.py").read_text(encoding="utf-8"))
            self.assertIn("1.0.0", (home / "app" / "backup" / "quzimu" / "__init__.py").read_text(encoding="utf-8"))

            self.assertTrue(_rollback_update(home, logger))
            self.assertIn("1.0.0", (home / "app" / "current" / "quzimu" / "__init__.py").read_text(encoding="utf-8"))

            # Verify Windows helper script generation
            write_windows_scripts(home, port=8765, admin_password="demo")
            for name in (
                "server.env",
                "server.env.example",
                "启动去字幕服务端.bat",
                "后台静默启动.vbs",
                "停止服务.bat",
                "放行局域网防火墙.bat",
                "安装开机自启.bat",
                "卸载开机自启.bat",
            ):
                self.assertTrue((home / name).is_file(), f"Missing generated script: {name}")


if __name__ == "__main__":
    unittest.main()
