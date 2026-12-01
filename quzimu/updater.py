import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import shutil
import socket
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import httpx

from . import __version__
from .media import CODE_ROOT, ROOT
from .store import Rejected


ADMIN_COOKIE = "quzimu_admin"
EXIT_APPLY_UPDATE = 42
EXIT_RESTART = 43
MAX_UPDATE_BYTES = 64 * 1024**2
DEFAULT_GITHUB_REPO = os.getenv("QUZIMU_UPDATE_REPO", "yangda611/quzimu")
DEFAULT_PYPI_INDEX = os.getenv("QUZIMU_PYPI_INDEX", "https://pypi.tuna.tsinghua.edu.cn/simple")


def parse_version(value):
    text = str(value or "").strip().lstrip("vV")
    if not text:
        return (0, 0, 0)
    match = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:[-.]?(?:rc|a|b|alpha|beta|dev)(\d*))?", text, re.I)
    if not match:
        nums = [int(n) for n in re.findall(r"\d+", text)[:4]]
        return tuple(nums) if nums else (0, 0, 0)
    major = int(match.group(1) or 0)
    minor = int(match.group(2) or 0)
    patch = int(match.group(3) or 0)
    return (major, minor, patch)


def is_newer_version(candidate, current=__version__):
    c_ver = parse_version(candidate)
    cur_ver = parse_version(current)
    if c_ver != cur_ver:
        return c_ver > cur_ver
    c_clean = str(candidate or "").strip().lstrip("vV")
    cur_clean = str(current or "").strip().lstrip("vV")
    return bool(c_clean and cur_clean and c_clean != cur_clean and "-" in cur_clean and "-" not in c_clean)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().lower()


def discover_lan_urls(port=8765):
    configured = (os.getenv("QUZIMU_LAN_URLS") or os.getenv("QUZIMU_PUBLIC_URL") or "").strip()
    if configured:
        urls = [item.strip().rstrip("/") for item in configured.split(",") if item.strip()]
        if urls:
            return urls

    found = []
    seen = set()

    def add_ip(raw):
        try:
            ip = ipaddress.ip_address(raw)
        except ValueError:
            return
        if ip.version != 4 or ip.is_loopback or ip.is_link_local or ip.is_unspecified:
            return
        text = str(ip)
        if text not in seen:
            seen.add(text)
            found.append(text)

    # Primary outbound interface IP (does not send actual packets)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            add_ip(sock.getsockname()[0])
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for entry in socket.getaddrinfo(hostname, None, socket.AF_INET):
            add_ip(entry[4][0])
    except OSError:
        pass

    # Prefer RFC1918 private LAN addresses first
    def rank(raw):
        ip = ipaddress.ip_address(raw)
        if raw.startswith("192.168."):
            return (0, raw)
        if raw.startswith("10."):
            return (1, raw)
        if ip.is_private:
            return (2, raw)
        return (3, raw)

    found.sort(key=rank)
    return [f"http://{ip}:{port}" for ip in found]


def is_local_request(request):
    if request.headers.get("x-forwarded-for"):
        return False
    client_host = (request.client.host if request.client else "") or ""
    return client_host in ("127.0.0.1", "::1", "localhost", "testclient")


def _hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"pbkdf2_sha256${salt}${derived}"


def _verify_password(password, encoded):
    if not password or not encoded:
        return False
    parts = str(encoded).split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    expected = _hash_password(password, salt=parts[1])
    return hmac.compare_digest(expected, encoded)


def _apply_github_proxy(url, proxy_prefix):
    proxy = (proxy_prefix or "").strip()
    if not proxy or not url:
        return url
    if url.startswith(proxy):
        return url
    if not proxy.endswith("/"):
        proxy += "/"
    return f"{proxy}{url}"


def _extract_version_from_init(init_path):
    text = Path(init_path).read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"""__version__\s*=\s*["']([^"']+)["']""", text)
    return match.group(1).strip() if match else "0.0.0"


def _safe_extract_update_zip(zip_path, dest_dir):
    zip_path = Path(zip_path)
    dest_dir = Path(dest_dir)
    if not zip_path.is_file():
        raise Rejected(400, "更新包文件不存在。")
    if zip_path.stat().st_size > MAX_UPDATE_BYTES:
        raise Rejected(413, "更新包超过 64 MB 大小限制。")

    try:
        zf = zipfile.ZipFile(zip_path, "r")
    except zipfile.BadZipFile:
        raise Rejected(422, "上传的文件不是有效的 ZIP 更新包。") from None

    with zf:
        members = zf.infolist()
        if not members:
            raise Rejected(422, "更新包为空。")

        # Detect whether files are directly under quzimu/ or nested under a single root dir (e.g. GitHub zipball)
        prefix = ""
        names = [m.filename.replace("\\", "/") for m in members if m.filename]
        if not any(name == "quzimu/__init__.py" for name in names):
            init_matches = [name for name in names if name.endswith("/quzimu/__init__.py")]
            if len(init_matches) == 1:
                prefix = init_matches[0][: -len("quzimu/__init__.py")]
            else:
                raise Rejected(422, "更新包结构无效：未找到 quzimu/__init__.py。")

        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_resolved = dest_dir.resolve()
        total_unpacked = 0

        for info in members:
            raw_name = info.filename.replace("\\", "/")
            if prefix:
                if not raw_name.startswith(prefix):
                    continue
                rel = raw_name[len(prefix):]
            else:
                rel = raw_name
            rel = rel.lstrip("/")
            if not rel or rel.endswith("/"):
                continue

            # Only allow business code & requirements/metadata files (never touch .runtime/ or data/)
            top = rel.split("/", 1)[0]
            allowed_tops = {"quzimu", "requirements.txt", "manifest.json", "launcher", "tools", "README.md"}
            if top not in allowed_tops:
                continue
            if "__pycache__" in rel.split("/"):
                continue

            # Guard against zip slip and symlinks
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise Rejected(422, "更新包包含不安全的符号链接。")
            parts = Path(rel).parts
            if any(p in ("..", "") or ":" in p for p in parts):
                raise Rejected(422, f"更新包包含非法路径：{rel}")

            total_unpacked += info.file_size
            if total_unpacked > MAX_UPDATE_BYTES * 3:
                raise Rejected(422, "更新包解压体积异常过大。")

            target = (dest_resolved / rel).resolve()
            if dest_resolved not in target.parents and target != dest_resolved:
                raise Rejected(422, f"更新包路径越界：{rel}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)

    init_file = dest_dir / "quzimu" / "__init__.py"
    if not init_file.is_file():
        raise Rejected(422, "更新包缺少 quzimu/__init__.py。")
    return _extract_version_from_init(init_file)


class UpdateManager:
    def __init__(self, store, data_dir, home_dir=None, code_root=None):
        self.store = store
        self.data_dir = Path(data_dir).resolve()
        self.home_dir = Path(home_dir).resolve() if home_dir else ROOT
        self.code_root = Path(code_root).resolve() if code_root else CODE_ROOT
        self.staging_root = self.home_dir / "app" / "staging"
        self.signal_path = self.data_dir / "update.signal.json"
        self.state_path = self.data_dir / "update_state.json"

        self._lock = threading.Lock()
        self._latest_check = None
        self._pending_update = None
        self._drain_cancel = threading.Event()
        self._drain_thread = None

        self._signing_key = self._load_or_create_signing_key()

    def _load_or_create_signing_key(self):
        saved = self.store.get_setting("admin_signing_key")
        if isinstance(saved, str) and len(saved) >= 32:
            return saved
        key = secrets.token_hex(32)
        self.store.set_setting("admin_signing_key", key)
        return key

    # ---------- Admin Authentication ----------

    def _env_admin_password(self):
        return (os.getenv("QUZIMU_ADMIN_PASSWORD") or "").strip()

    def _stored_password_hash(self):
        val = self.store.get_setting("admin_password_hash")
        return val if isinstance(val, str) and val.startswith("pbkdf2_sha256$") else None

    def password_configured(self):
        return bool(self._env_admin_password() or self._stored_password_hash())

    def _password_fingerprint(self):
        env_pw = self._env_admin_password()
        if env_pw:
            return hashlib.sha256(f"env:{env_pw}".encode("utf-8")).hexdigest()[:16]
        stored = self._stored_password_hash()
        if stored:
            return hashlib.sha256(f"db:{stored}".encode("utf-8")).hexdigest()[:16]
        return "none"

    def issue_admin_cookie_value(self):
        fp = self._password_fingerprint()
        nonce = secrets.token_hex(12)
        payload = f"{fp}.{nonce}"
        sig = hmac.new(self._signing_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def _verify_admin_cookie(self, value):
        if not value or not self.password_configured():
            return False
        parts = str(value).split(".")
        if len(parts) != 3:
            return False
        fp, nonce, sig = parts
        if not hmac.compare_digest(fp, self._password_fingerprint()):
            return False
        expected = hmac.new(
            self._signing_key.encode("utf-8"),
            f"{fp}.{nonce}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(sig, expected)

    def verify_password(self, candidate):
        candidate = (candidate or "").strip()
        if not candidate:
            return False
        env_pw = self._env_admin_password()
        if env_pw and hmac.compare_digest(candidate, env_pw):
            return True
        stored = self._stored_password_hash()
        if stored and _verify_password(candidate, stored):
            return True
        return False

    def set_admin_password(self, new_password):
        cleaned = (new_password or "").strip()
        if not cleaned:
            self.store.set_setting("admin_password_hash", "")
            return False
        if len(cleaned) < 4 or len(cleaned) > 64:
            raise Rejected(422, "管理员口令长度需在 4~64 个字符之间。")
        self.store.set_setting("admin_password_hash", _hash_password(cleaned))
        return True

    def is_admin(self, request):
        if is_local_request(request):
            return True
        header_token = (request.headers.get("x-admin-token") or "").strip()
        if header_token and self.verify_password(header_token):
            return True
        cookie_val = request.cookies.get(ADMIN_COOKIE, "")
        return self._verify_admin_cookie(cookie_val)

    def require_admin(self, request):
        if self.is_admin(request):
            return True
        if self.password_configured():
            raise Rejected(403, "此操作需要管理员权限，请先输入局域网管理员口令解锁。")
        if self.is_docker():
            raise Rejected(403, "Docker 模式下请在 .env 或 docker-compose.yml 中配置 QUZIMU_ADMIN_PASSWORD 后解锁管理权限。")
        raise Rejected(403, "此操作仅限服务器本机访问，或请先在服务器本机设置局域网管理员口令。")

    def admin_summary(self, request):
        local = is_local_request(request)
        authorized = self.is_admin(request)
        return {
            "is_local": local,
            "is_admin": authorized,
            "password_configured": self.password_configured(),
            "env_password_locked": bool(self._env_admin_password()),
        }

    # ---------- Update Configuration ----------

    def get_config(self):
        saved = self.store.get_setting("update_config") or {}
        return {
            "github_repo": str(saved.get("github_repo") or DEFAULT_GITHUB_REPO).strip(),
            "github_proxy": str(saved.get("github_proxy") or os.getenv("QUZIMU_GITHUB_PROXY", "")).strip(),
            "manifest_url": str(saved.get("manifest_url") or os.getenv("QUZIMU_UPDATE_MANIFEST", "")).strip(),
            "pypi_index": str(saved.get("pypi_index") or DEFAULT_PYPI_INDEX).strip(),
        }

    def update_config(self, *, github_repo=None, github_proxy=None, manifest_url=None, pypi_index=None):
        cfg = self.get_config()
        if github_repo is not None:
            cleaned = github_repo.strip()
            if cleaned and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", cleaned):
                raise Rejected(422, "GitHub 仓库格式应为 owner/repo，例如 yangda611/quzimu。")
            cfg["github_repo"] = cleaned or DEFAULT_GITHUB_REPO
        if github_proxy is not None:
            proxy = github_proxy.strip()
            if proxy and not proxy.startswith(("http://", "https://")):
                raise Rejected(422, "镜像加速前缀需以 http:// 或 https:// 开头。")
            cfg["github_proxy"] = proxy
        if manifest_url is not None:
            cfg["manifest_url"] = manifest_url.strip()
        if pypi_index is not None:
            idx = pypi_index.strip()
            if idx and not idx.startswith(("http://", "https://")):
                raise Rejected(422, "PyPI 镜像地址需以 http:// 或 https:// 开头。")
            cfg["pypi_index"] = idx
        self.store.set_setting("update_config", cfg)
        return cfg

    # ---------- Runtime / Last State ----------

    @staticmethod
    def is_supervised():
        return os.getenv("QUZIMU_SUPERVISED", "0") == "1"

    @staticmethod
    def is_docker():
        return os.getenv("QUZIMU_IN_DOCKER", "0") == "1" or Path("/.dockerenv").exists()

    def last_state(self):
        if not self.state_path.is_file():
            return None
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def snapshot(self, request, runtime=None, port=None):
        port = int(port or os.getenv("QUZIMU_PORT", "8765"))
        admin = self.admin_summary(request)
        with self._lock:
            latest = dict(self._latest_check) if self._latest_check else None
            pending = dict(self._pending_update) if self._pending_update else None
        draining = bool(runtime.is_draining()) if runtime is not None else False
        running_total = runtime.running_counts()["total"] if runtime is not None else 0
        payload = {
            "version": __version__,
            "supervised": self.is_supervised(),
            "in_docker": self.is_docker(),
            "draining": draining,
            "running_jobs": running_total,
            "admin": admin,
            "pending": pending,
            "last_result": self.last_state(),
            "lan_urls": discover_lan_urls(port),
            "port": port,
        }
        if admin["is_admin"]:
            payload["config"] = self.get_config()
            payload["latest"] = latest
        return payload

    # ---------- Check Remote Releases / Custom Manifest ----------

    def _fetch_manifest(self, manifest_url, timeout=15):
        if manifest_url.startswith(("http://", "https://")):
            resp = httpx.get(manifest_url, follow_redirects=True, timeout=timeout, headers={"User-Agent": f"Quzimu/{__version__}"})
            resp.raise_for_status()
            data = resp.json()
            base_url = manifest_url
            is_local_file = False
        else:
            path = Path(manifest_url)
            if not path.is_file():
                raise Rejected(404, f"未找到自定义更新清单文件：{manifest_url}")
            data = json.loads(path.read_text(encoding="utf-8"))
            base_url = str(path.parent)
            is_local_file = True

        version = str(data.get("version") or "").strip().lstrip("vV")
        download_url = str(data.get("download_url") or data.get("url") or "").strip()
        if not version or not download_url:
            raise Rejected(422, "更新清单缺少 version 或 download_url 字段。")
        if is_local_file and not download_url.startswith(("http://", "https://")):
            dl_path = Path(download_url)
            if not dl_path.is_absolute():
                dl_path = Path(base_url) / dl_path
            download_url = str(dl_path)
        elif not is_local_file and not download_url.startswith(("http://", "https://")):
            download_url = urljoin(base_url, download_url)

        return {
            "source": "manifest",
            "version": version,
            "tag": f"v{version}",
            "notes": str(data.get("notes") or data.get("body") or "").strip(),
            "published_at": str(data.get("published_at") or ""),
            "download_url": download_url,
            "sha256": str(data.get("sha256") or "").strip().lower(),
            "checked_at": time.time(),
            "has_update": is_newer_version(version, __version__),
        }

    def _github_api_headers(self):
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Quzimu/{__version__}",
        }
        token = (os.getenv("QUZIMU_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN") or "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    @staticmethod
    def _format_github_api_error(resp):
        detail = ""
        try:
            body = resp.json()
            if isinstance(body, dict):
                detail = str(body.get("message") or "").strip()
        except Exception:
            pass
        remaining = str(resp.headers.get("x-ratelimit-remaining", "")).strip()
        if resp.status_code in (403, 429) and (remaining == "0" or "rate limit" in detail.lower()):
            return (
                f"GitHub API 触发匿名限流（HTTP {resp.status_code}，同 IP 每小时上限 60 次），且网页降级检查失败。"
                "可稍后重试、配置环境变量 QUZIMU_GITHUB_TOKEN、配置自定义更新源或上传离线更新包。"
            )
        if detail:
            return f"GitHub API 返回异常（HTTP {resp.status_code}：{detail}）。"
        return f"GitHub API 返回异常（HTTP {resp.status_code}）。"

    def _fetch_github_release_via_web(self, repo, proxy_prefix="", timeout=15):
        """Fallback without api.github.com (avoids 60 req/hr IP rate limit and supports github_proxy)."""
        headers = {"User-Agent": f"Quzimu/{__version__}"}

        # 1. Try release latest.json directly (supports github_proxy, zero API rate limit)
        manifest_raw = f"https://github.com/{repo}/releases/latest/download/latest.json"
        manifest_url = _apply_github_proxy(manifest_raw, proxy_prefix)
        try:
            m_resp = httpx.get(manifest_url, follow_redirects=True, timeout=timeout, headers=headers)
            if m_resp.is_success:
                data = m_resp.json()
                if isinstance(data, dict):
                    version = str(data.get("version") or "").strip().lstrip("vV")
                    if version:
                        tag = str(data.get("tag") or f"v{version}").strip()
                        raw_dl = str(data.get("download_url") or data.get("url") or "").strip()
                        if not raw_dl:
                            raw_dl = f"https://github.com/{repo}/releases/download/{tag}/quzimu-app-v{version}.zip"
                        elif not raw_dl.startswith(("http://", "https://")):
                            raw_dl = f"https://github.com/{repo}/releases/download/{tag}/{raw_dl.lstrip('/')}"
                        return {
                            "source": "github",
                            "repo": repo,
                            "version": version,
                            "tag": tag or f"v{version}",
                            "notes": str(data.get("notes") or data.get("body") or "").strip(),
                            "published_at": str(data.get("published_at") or ""),
                            "download_url": _apply_github_proxy(raw_dl, proxy_prefix),
                            "sha256": str(data.get("sha256") or "").strip().lower(),
                            "checked_at": time.time(),
                            "has_update": is_newer_version(version, __version__),
                        }
        except Exception:
            pass

        # 2. Probe https://github.com/{repo}/releases/latest redirect (no API rate limit)
        latest_page_url = f"https://github.com/{repo}/releases/latest"
        try:
            resp = httpx.head(latest_page_url, follow_redirects=True, timeout=timeout, headers=headers)
            if resp.status_code == 405:
                resp = httpx.get(latest_page_url, follow_redirects=True, timeout=timeout, headers=headers)
        except httpx.HTTPError:
            return None

        if resp.status_code == 404:
            raise Rejected(404, f"仓库 {repo} 不存在、为私有仓库或尚未发布任何 Release。")
        if resp.status_code >= 400:
            return None

        final_path = urlsplit(str(resp.url)).path.rstrip("/")
        if "/releases/tag/" in final_path:
            tag = unquote(final_path.split("/releases/tag/", 1)[1].split("/", 1)[0]).strip()
            version = tag.lstrip("vV")
            if not version:
                return None

            asset_raw = f"https://github.com/{repo}/releases/download/{tag}/quzimu-app-v{version}.zip"
            asset_url = _apply_github_proxy(asset_raw, proxy_prefix)
            sha256_expected = ""
            download_url = _apply_github_proxy(f"https://github.com/{repo}/archive/refs/tags/{tag}.zip", proxy_prefix)
            try:
                asset_head = httpx.head(asset_url, follow_redirects=True, timeout=timeout, headers=headers)
                if asset_head.is_success:
                    download_url = asset_url
                    sha_url = _apply_github_proxy(f"{asset_raw}.sha256", proxy_prefix)
                    sha_resp = httpx.get(sha_url, follow_redirects=True, timeout=timeout, headers=headers)
                    if sha_resp.is_success:
                        token = sha_resp.text.strip().split()[0].lower() if sha_resp.text.strip() else ""
                        if re.fullmatch(r"[a-f0-9]{64}", token):
                            sha256_expected = token
            except Exception:
                pass

            return {
                "source": "github",
                "repo": repo,
                "version": version,
                "tag": tag or f"v{version}",
                "notes": "",
                "published_at": "",
                "download_url": download_url,
                "sha256": sha256_expected,
                "checked_at": time.time(),
                "has_update": is_newer_version(version, __version__),
            }

        if final_path.endswith("/releases"):
            raise Rejected(404, f"仓库 {repo} 尚未发布任何 Release。")
        return None

    def _fetch_github_release(self, repo, proxy_prefix="", timeout=15):
        # When a GitHub proxy is configured, prefer direct web/latest.json check first
        # so environments that cannot reach api.github.com directly still work.
        if (proxy_prefix or "").strip():
            web_result = self._fetch_github_release_via_web(repo, proxy_prefix=proxy_prefix, timeout=timeout)
            if web_result is not None:
                return web_result

        api_url = f"https://api.github.com/repos/{repo}/releases/latest"
        headers = self._github_api_headers()
        resp = None
        api_exc = None
        try:
            resp = httpx.get(api_url, follow_redirects=True, timeout=timeout, headers=headers)
        except httpx.HTTPError as exc:
            api_exc = exc

        if api_exc is not None:
            if not (proxy_prefix or "").strip():
                web_result = self._fetch_github_release_via_web(repo, proxy_prefix=proxy_prefix, timeout=timeout)
                if web_result is not None:
                    return web_result
            raise Rejected(502, f"连接 GitHub 检查更新失败（可配置镜像加速或自定义更新源）：{api_exc}") from None

        if resp.status_code == 404:
            raise Rejected(404, f"仓库 {repo} 尚未发布任何 Release。")
        if resp.status_code >= 400:
            if not (proxy_prefix or "").strip():
                web_result = self._fetch_github_release_via_web(repo, proxy_prefix=proxy_prefix, timeout=timeout)
                if web_result is not None:
                    return web_result
            raise Rejected(502, self._format_github_api_error(resp))

        release = resp.json()
        tag = str(release.get("tag_name") or "").strip()
        version = tag.lstrip("vV") or str(release.get("name") or "").strip().lstrip("vV")
        assets = release.get("assets") or []

        zip_asset = None
        manifest_asset = None
        sha_asset = None
        for asset in assets:
            name = str(asset.get("name") or "")
            lower = name.lower()
            if lower == "latest.json":
                manifest_asset = asset
            elif lower.startswith("quzimu-app-") and lower.endswith(".zip"):
                zip_asset = asset
            elif lower.endswith(".zip") and zip_asset is None:
                zip_asset = asset
            elif lower.endswith(".sha256"):
                sha_asset = asset

        sha256_expected = ""
        download_url = ""
        if manifest_asset and manifest_asset.get("browser_download_url"):
            try:
                m_url = _apply_github_proxy(manifest_asset["browser_download_url"], proxy_prefix)
                m_resp = httpx.get(m_url, follow_redirects=True, timeout=timeout)
                if m_resp.is_success:
                    m_data = m_resp.json()
                    sha256_expected = str(m_data.get("sha256") or "").strip().lower()
            except Exception:
                pass

        if zip_asset and zip_asset.get("browser_download_url"):
            download_url = _apply_github_proxy(zip_asset["browser_download_url"], proxy_prefix)
            if not sha256_expected and sha_asset and sha_asset.get("browser_download_url"):
                try:
                    s_url = _apply_github_proxy(sha_asset["browser_download_url"], proxy_prefix)
                    s_resp = httpx.get(s_url, follow_redirects=True, timeout=timeout)
                    if s_resp.is_success:
                        token = s_resp.text.strip().split()[0].lower()
                        if re.fullmatch(r"[a-f0-9]{64}", token):
                            sha256_expected = token
                except Exception:
                    pass
        elif release.get("zipball_url"):
            download_url = _apply_github_proxy(release["zipball_url"], proxy_prefix)
        else:
            raise Rejected(422, "该 Release 未包含可用的更新包资产。")

        return {
            "source": "github",
            "repo": repo,
            "version": version,
            "tag": tag or f"v{version}",
            "notes": str(release.get("body") or "").strip(),
            "published_at": str(release.get("published_at") or ""),
            "download_url": download_url,
            "sha256": sha256_expected,
            "checked_at": time.time(),
            "has_update": is_newer_version(version, __version__),
        }

    def check_for_updates(self):
        cfg = self.get_config()
        if cfg["manifest_url"]:
            try:
                result = self._fetch_manifest(cfg["manifest_url"])
            except Rejected:
                raise
            except Exception as exc:
                raise Rejected(502, f"读取自定义更新源失败：{exc}") from None
        else:
            result = self._fetch_github_release(cfg["github_repo"], proxy_prefix=cfg["github_proxy"])
        with self._lock:
            self._latest_check = result
        return result

    # ---------- Download / Stage / Apply ----------

    def _requirements_changed(self, staged_dir):
        new_req = Path(staged_dir) / "requirements.txt"
        if not new_req.is_file():
            return False
        cur_req = self.code_root / "requirements.txt"
        if not cur_req.is_file():
            return True
        return sha256_file(new_req) != sha256_file(cur_req)

    def stage_zip_file(self, zip_path, expected_sha256="", source_label="upload"):
        zip_path = Path(zip_path)
        if expected_sha256:
            actual = sha256_file(zip_path)
            if not hmac.compare_digest(actual, expected_sha256.lower()):
                raise Rejected(422, f"更新包 SHA-256 校验失败（期望 {expected_sha256[:12]}…，实际 {actual[:12]}…）。")

        self.staging_root.mkdir(parents=True, exist_ok=True)
        stamp = f"{int(time.time())}-{secrets.token_hex(4)}"
        staged_dir = self.staging_root / f"stage-{stamp}"
        try:
            new_version = _safe_extract_update_zip(zip_path, staged_dir)
        except Exception:
            shutil.rmtree(staged_dir, ignore_errors=True)
            raise

        req_changed = self._requirements_changed(staged_dir)
        return {
            "staged_dir": str(staged_dir),
            "target_version": new_version,
            "from_version": __version__,
            "requirements_changed": req_changed,
            "source": source_label,
            "staged_at": time.time(),
        }

    def download_and_stage(self, release_info=None):
        info = release_info
        if info is None:
            with self._lock:
                info = dict(self._latest_check) if self._latest_check else None
        if info is None:
            info = self.check_for_updates()

        url = info["download_url"]
        self.staging_root.mkdir(parents=True, exist_ok=True)
        temp_zip = self.staging_root / f"download-{secrets.token_hex(6)}.zip"
        try:
            if url.startswith(("http://", "https://")):
                with httpx.stream(
                    "GET",
                    url,
                    follow_redirects=True,
                    timeout=60,
                    headers={"User-Agent": f"Quzimu/{__version__}"},
                ) as resp:
                    resp.raise_for_status()
                    size = 0
                    with temp_zip.open("wb") as handle:
                        for chunk in resp.iter_bytes(65536):
                            size += len(chunk)
                            if size > MAX_UPDATE_BYTES:
                                raise Rejected(413, "远端更新包超过 64 MB 限制。")
                            handle.write(chunk)
            else:
                src = Path(url)
                if not src.is_file():
                    raise Rejected(404, f"找不到更新包文件：{url}")
                shutil.copy2(src, temp_zip)

            return self.stage_zip_file(
                temp_zip,
                expected_sha256=info.get("sha256", ""),
                source_label=info.get("source", "release"),
            )
        except Rejected:
            raise
        except Exception as exc:
            raise Rejected(502, f"下载更新包失败：{exc}") from None
        finally:
            temp_zip.unlink(missing_ok=True)

    def _write_signal(self, payload):
        self.signal_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.signal_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.signal_path)

    def _schedule_shutdown(self, request_shutdown, exit_code, delay=0.5):
        if request_shutdown is None:
            return

        def _fire():
            time.sleep(delay)
            try:
                request_shutdown(exit_code)
            except Exception:
                logging.exception("Failed to trigger graceful shutdown")

        threading.Thread(target=_fire, name="update-shutdown", daemon=True).start()

    def apply_staged(self, staged, runtime, request_shutdown=None, *, force=False):
        cfg = self.get_config()
        signal_payload = {
            "action": "apply_update",
            "staged_dir": staged["staged_dir"],
            "target_version": staged["target_version"],
            "from_version": staged["from_version"],
            "requirements_changed": bool(staged.get("requirements_changed", False)),
            "pypi_index": cfg["pypi_index"],
            "requested_at": time.time(),
        }

        if not self.is_supervised():
            self._write_signal(signal_payload)
            with self._lock:
                self._pending_update = {
                    "state": "staged_manual",
                    "target_version": staged["target_version"],
                    "staged_dir": staged["staged_dir"],
                    "requirements_changed": signal_payload["requirements_changed"],
                }
            return {
                "status": "staged_manual",
                "supervised": False,
                "target_version": staged["target_version"],
                "requirements_changed": signal_payload["requirements_changed"],
                "message": "更新包已校验并暂存，但当前为手动调试模式未启用守护启动器。请通过「启动去字幕服务端.bat」运行服务端以支持一键自动热更新。",
            }

        running = runtime.running_counts()["total"] if runtime is not None else 0
        if running > 0 and not force:
            self._start_drain(signal_payload, runtime, request_shutdown)
            return {
                "status": "draining",
                "supervised": True,
                "target_version": staged["target_version"],
                "running_jobs": running,
                "message": f"正在等待当前 {running} 个进行中的任务完成后自动升级至 v{staged['target_version']}（已暂停接收新任务）。",
            }

        if runtime is not None:
            runtime.set_draining(True)
        self._write_signal(signal_payload)
        with self._lock:
            self._pending_update = {
                "state": "restarting",
                "target_version": staged["target_version"],
            }
        self._schedule_shutdown(request_shutdown, EXIT_APPLY_UPDATE)
        return {
            "status": "restarting",
            "supervised": True,
            "target_version": staged["target_version"],
            "message": f"正在切换至 v{staged['target_version']} 并重启服务，页面将在数秒后自动重连。",
        }

    def _start_drain(self, signal_payload, runtime, request_shutdown):
        with self._lock:
            self._drain_cancel.set()
            cancel_event = threading.Event()
            self._drain_cancel = cancel_event
            self._pending_update = {
                "state": "draining",
                "target_version": signal_payload["target_version"],
                "action": signal_payload.get("action", "apply_update"),
            }
        runtime.set_draining(True)

        def _wait_and_fire():
            while not cancel_event.is_set() and not runtime.stopping.is_set():
                if runtime.running_counts()["total"] <= 0:
                    if cancel_event.is_set():
                        return
                    if signal_payload.get("action") == "apply_update":
                        self._write_signal(signal_payload)
                        code = EXIT_APPLY_UPDATE
                    else:
                        code = EXIT_RESTART
                    with self._lock:
                        if self._pending_update:
                            self._pending_update["state"] = "restarting"
                    self._schedule_shutdown(request_shutdown, code, delay=0.2)
                    return
                cancel_event.wait(0.25)

        t = threading.Thread(target=_wait_and_fire, name="update-drain", daemon=True)
        self._drain_thread = t
        t.start()

    def cancel_pending(self, runtime):
        with self._lock:
            self._drain_cancel.set()
            was_pending = self._pending_update is not None
            self._pending_update = None
        if runtime is not None:
            runtime.set_draining(False)
        self.signal_path.unlink(missing_ok=True)
        return {"cancelled": was_pending}

    def request_restart(self, runtime, request_shutdown=None, *, force=False):
        if not self.is_supervised():
            raise Rejected(409, "当前未通过守护启动器运行，无法自动重启。请使用「启动去字幕服务端.bat」启动服务。")
        running = runtime.running_counts()["total"] if runtime is not None else 0
        if running > 0 and not force:
            self._start_drain({"action": "restart", "target_version": __version__}, runtime, request_shutdown)
            return {
                "status": "draining",
                "running_jobs": running,
                "message": f"已进入维护状态，等待当前 {running} 个任务完成后自动重启。",
            }
        if runtime is not None:
            runtime.set_draining(True)
        with self._lock:
            self._pending_update = {"state": "restarting", "target_version": __version__}
        self._schedule_shutdown(request_shutdown, EXIT_RESTART)
        return {
            "status": "restarting",
            "message": "服务正在重启，页面将在数秒后自动重连。",
        }
