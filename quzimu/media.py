import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit


CODE_ROOT = Path(__file__).resolve().parent.parent
ROOT = Path(os.getenv("QUZIMU_HOME", "")).resolve() if os.getenv("QUZIMU_HOME", "").strip() else CODE_ROOT
MAX_BYTES = 256 * 1024**2
MAX_PIXELS = 2_211_840


class MediaError(Exception):
    pass


class Cancelled(MediaError):
    pass


def normalize_link(value):
    short_hosts = {"vm.tiktok.com", "vt.tiktok.com"}
    main_hosts = {"tiktok.com", "www.tiktok.com", "m.tiktok.com"}
    try:
        parts = urlsplit(value.strip())
        if (parts.scheme != "https" or parts.username is not None or parts.password is not None
                or parts.port is not None or not parts.hostname):
            raise ValueError
        host = parts.hostname
        if host in short_hosts and re.fullmatch(r"/[A-Za-z0-9]{3,32}/?", parts.path):
            return f"https://{host}/{parts.path.strip('/')}/"
        if host in main_hosts and re.fullmatch(r"/@[A-Za-z0-9_.]{1,32}/video/[0-9]{6,25}/?", parts.path):
            return f"https://www.tiktok.com{parts.path.rstrip('/')}"
        if host in main_hosts and re.fullmatch(r"/t/[A-Za-z0-9]{3,32}/?", parts.path):
            return f"https://www.tiktok.com/{parts.path.strip('/')}/"
    except (ValueError, AttributeError):
        pass
    raise MediaError("Use an HTTPS TikTok video link or a TikTok short link.")


def playback_format(formats):
    candidates = []
    for item in formats:
        note = (item.get("format_note") or "").lower()
        key = (item.get("format_id") or "").lower()
        size = item.get("filesize") or item.get("filesize_approx") or 0
        if (not key or "download" in key or "watermark" in note or "unplayable" in note
                or item.get("ext") != "mp4" or item.get("acodec") == "none"
                or item.get("vcodec") == "none" or size > MAX_BYTES
                or not (item.get("url") or "").startswith("https://")):
            continue
        candidates.append(item)
    if not candidates:
        raise MediaError("TikTok did not expose an eligible MP4 playback format. Import the original video instead.")

    def rank(item):
        height, width = item.get("height") or 0, item.get("width") or 0
        codec = (item.get("vcodec") or "").lower()
        return (
            width * height <= MAX_PIXELS, codec.startswith(("avc", "h264")),
            "play" in (item.get("format_id") or "").lower(), height * width or height,
            item.get("tbr") or 0,
        )

    return max(candidates, key=rank)


def tool(name):
    configured = os.getenv(f"QUZIMU_{name.upper()}")
    if configured:
        return configured
    found = shutil.which(name)
    if found:
        return found
    direct = ROOT / ".runtime" / "ffmpeg" / "bin" / f"{name}.exe"
    if direct.is_file():
        return str(direct)
    candidates = sorted((ROOT / ".runtime" / "ffmpeg").glob(f"*/bin/{name}.exe"), reverse=True)
    return str(candidates[0]) if candidates else None


def probe(path):
    exe = tool("ffprobe")
    if not exe:
        raise MediaError("FFprobe is not installed. Run tools/setup.ps1.")
    if not path.is_file() or path.stat().st_size > MAX_BYTES + 64 * 1024**2:
        raise MediaError("The output is missing or exceeds the allowed size.")
    try:
        result = subprocess.run(
            [exe, "-v", "error", "-protocol_whitelist", "file", "-show_streams", "-show_format",
             "-of", "json", str(path)], check=True, capture_output=True, timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        data = json.loads(result.stdout)
        video = next(s for s in data["streams"] if s["codec_type"] == "video"
                     and not s.get("disposition", {}).get("attached_pic"))
        width, height = int(video["width"]), int(video["height"])
        duration = float(video.get("duration") or data["format"]["duration"])
        if not (0 < duration and math.isfinite(duration)
                and 32 <= width <= 2560 and 32 <= height <= 2560 and width * height <= MAX_PIXELS):
            raise MediaError("Use a readable video up to approximately 1080p.")
        if "mp4" not in data["format"].get("format_name", "").split(","):
            raise MediaError("Import an MP4 video.")
        return {
            "width": width, "height": height, "duration": round(duration, 3),
            "bytes": path.stat().st_size,
            "audio": any(s["codec_type"] == "audio" for s in data["streams"]),
            "codec": video["codec_name"],
        }
    except (OSError, subprocess.SubprocessError, StopIteration, ValueError, KeyError, TypeError):
        raise MediaError("The file is not a readable MP4 video.") from None


@contextmanager
def media_process(args, **options):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if os.name != "nt":
        with subprocess.Popen(args, start_new_session=True, **options) as proc:
            try:
                yield proc
            finally:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
        return

    import pywintypes
    import win32api
    import win32con
    import win32job

    job = win32job.CreateJobObject(None, "")
    try:
        limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
        with subprocess.Popen(args, creationflags=flags, **options) as proc:
            try:
                try:
                    child = win32api.OpenProcess(win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, proc.pid)
                    try:
                        win32job.AssignProcessToJobObject(job, child)
                    finally:
                        child.Close()
                except pywintypes.error:
                    if proc.poll() is None:
                        proc.kill()
                        raise MediaError("Windows could not supervise the media process.") from None
                yield proc
            finally:
                job.Close()
    finally:
        if job:
            job.Close()


def wait_for_process(proc, timeout, check, message):
    deadline = time.monotonic() + timeout
    while True:
        check()
        try:
            return proc.wait(timeout=.25)
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                raise MediaError(message) from None


_NVENC_LOCK = threading.Lock()
_NVENC_AVAILABLE = None


def nvenc_available():
    global _NVENC_AVAILABLE
    if os.getenv("QUZIMU_NVENC", "1").strip().lower() in ("0", "false", "no"):
        return False
    with _NVENC_LOCK:
        if _NVENC_AVAILABLE is not None:
            return _NVENC_AVAILABLE
        exe = tool("ffmpeg")
        if not exe:
            _NVENC_AVAILABLE = False
            return False
        try:
            res = subprocess.run(
                [
                    exe, "-v", "error", "-nostdin",
                    "-f", "lavfi", "-i", "color=c=black:s=256x256:r=30:d=0.1",
                    "-frames:v", "1", "-c:v", "h264_nvenc", "-preset", "p4",
                    "-pix_fmt", "yuv420p", "-f", "null", "-",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            _NVENC_AVAILABLE = (res.returncode == 0)
        except (OSError, subprocess.SubprocessError):
            _NVENC_AVAILABLE = False
        return _NVENC_AVAILABLE


def h264_encode_args(width, height, *, crf=17, preset="fast", allow_nvenc=True):
    if allow_nvenc and width >= 256 and height >= 256 and nvenc_available():
        return [
            "-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr",
            "-cq", str(crf + 1), "-b:v", "0", "-pix_fmt", "yuv420p",
        ]
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-pix_fmt", "yuv420p"]


def validate_media(path, check=lambda: None):
    check()
    info = probe(path)
    exe = tool("ffmpeg")
    if not exe:
        raise MediaError("FFmpeg is not installed. Run tools/setup.ps1.")
    command = [
        exe, "-v", "error", "-xerror", "-nostdin", "-err_detect", "explode", "-threads", "0",
        "-protocol_whitelist", "file", "-i", str(path), "-map", "0:V:0", "-map", "0:a:0?",
        "-f", "null", "-",
    ]
    with media_process(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        if wait_for_process(proc, 600, check, "Video integrity verification timed out."):
            raise MediaError("The MP4 contains missing or unreadable video or audio frames.")
    return info


def fetch_video(link, destination, check, progress):
    status = destination.with_name(destination.name + ".status.json")
    log = destination.with_name(destination.name + ".log")
    try:
        with log.open("wb") as output, media_process(
            [sys.executable, "-m", "quzimu.source_worker", link, str(destination), str(status)],
            stdin=subprocess.DEVNULL, stdout=output, stderr=output,
        ) as proc:
            deadline = time.monotonic() + 600
            while proc.poll() is None:
                check()
                if time.monotonic() > deadline:
                    raise MediaError("TikTok timed out. Retry later or import the original video.")
                try:
                    progress(json.loads(status.read_text("utf-8")).get("progress", 0))
                except (OSError, ValueError):
                    pass
                time.sleep(.5)
            if proc.returncode:
                try:
                    message = json.loads(status.read_text("utf-8")).get("error")
                except (OSError, ValueError):
                    message = None
                raise MediaError(message or "TikTok download failed. Retry or import the original video.")
        if destination.stat().st_size > MAX_BYTES:
            raise MediaError("The video exceeds 256 MiB.")
        info = validate_media(destination, check)
        info["watermark"] = "not_verified"
        return info
    finally:
        status.unlink(missing_ok=True)
        log.unlink(missing_ok=True)
        destination.with_name(destination.name + ".part").unlink(missing_ok=True)
        destination.with_name(destination.name + ".ytdl").unlink(missing_ok=True)
