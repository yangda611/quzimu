import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import urljoin, urlsplit

from yt_dlp import YoutubeDL

from .media import MAX_BYTES, MediaError, normalize_link, playback_format


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def resolve_link(value):
    value = normalize_link(value)
    opener = build_opener(NoRedirect())
    for _ in range(4):
        if "/video/" in urlsplit(value).path:
            return value
        try:
            with opener.open(Request(value, headers={"User-Agent": "Mozilla/5.0"}), timeout=10):
                break
        except HTTPError as exc:
            with exc:
                if exc.code not in (301, 302, 303, 307, 308) or not exc.headers.get("Location"):
                    break
                value = normalize_link(urljoin(value, exc.headers["Location"]))
    raise MediaError("The TikTok short link did not resolve to a public single video.")


def main(value, destination, status):
    status = Path(status)

    def write(data):
        status.write_text(json.dumps(data), "utf-8")

    def choose(context):
        yield playback_format(context["formats"])

    def update(data):
        done = data.get("downloaded_bytes") or 0
        total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
        if done > MAX_BYTES:
            raise MediaError("The video exceeds 256 MiB.")
        if total:
            write({"progress": min(.95, done / total)})

    try:
        video = resolve_link(value)
        with YoutubeDL({
            "format": choose, "outtmpl": destination, "noplaylist": True, "max_filesize": MAX_BYTES,
            "quiet": True, "noprogress": True, "socket_timeout": 20, "retries": 1,
            "extractor_retries": 3, "progress_hooks": [update],
            "allowed_extractors": ["TikTok"], "fixup": "never", "cachedir": False,
        }) as engine:
            engine.extract_info(video, download=True, ie_key="TikTok")
        if not Path(destination).is_file():
            raise MediaError("No eligible source was saved. Import the original MP4 or try another link.")
        return 0
    except MediaError as exc:
        write({"error": str(exc)})
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        write({"error": "TikTok is unavailable for this video. It may be private, regional, or temporarily blocked."})
    return 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
