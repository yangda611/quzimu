import copy
import json
import math
import os
import random
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .media import Cancelled, MediaError, h264_encode_args, media_process, probe, tool, validate_media


ASSETS_DIR = Path(__file__).resolve().parent / "assets"
PIP_ASSETS_DIR = ASSETS_DIR / "pip"
SWEEP_CACHE_DIR = ASSETS_DIR / "sweep"
_ASSET_LOCK = threading.Lock()


DEFAULT_DEDUP_OPTIONS = {
    "pip": {"enabled": True, "opacity": 2, "preset": "auto"},
    "frame_drop": {"enabled": True, "interval": 45},
    "watermark": {"enabled": False, "text": "", "opacity": 20, "size": 28, "direction": "tl_br"},
    "sweep": {"enabled": False, "interval": 4.0, "intensity": 30},
    "transitions": {"enabled": True, "interval": 5.0, "duration": 0.12},
    "sharpen": {"enabled": True, "strength": 20},
    "mirror": {"enabled": False},
}


def normalize_dedup_options(raw=None):
    opts = copy.deepcopy(DEFAULT_DEDUP_OPTIONS)
    if not isinstance(raw, dict):
        return opts
    if isinstance(raw.get("pip"), dict):
        p = raw["pip"]
        opts["pip"]["enabled"] = bool(p.get("enabled", True))
        opts["pip"]["opacity"] = max(1, min(5, int(round(float(p.get("opacity", 2))))))
        preset = str(p.get("preset", "auto") or "auto").strip()
        opts["pip"]["preset"] = preset[:64] if preset else "auto"
    if isinstance(raw.get("frame_drop"), dict):
        f = raw["frame_drop"]
        opts["frame_drop"]["enabled"] = bool(f.get("enabled", True))
        opts["frame_drop"]["interval"] = max(20, min(120, int(round(float(f.get("interval", 45))))))
    if isinstance(raw.get("watermark"), dict):
        w = raw["watermark"]
        opts["watermark"]["enabled"] = bool(w.get("enabled", False))
        opts["watermark"]["text"] = str(w.get("text", "") or "").strip()[:40]
        opts["watermark"]["opacity"] = max(5, min(60, int(round(float(w.get("opacity", 20))))))
        opts["watermark"]["size"] = max(16, min(64, int(round(float(w.get("size", 28))))))
        direction = str(w.get("direction", "tl_br") or "tl_br")
        opts["watermark"]["direction"] = direction if direction in ("tl_br", "tr_bl", "drift") else "tl_br"
    if isinstance(raw.get("sweep"), dict):
        s = raw["sweep"]
        opts["sweep"]["enabled"] = bool(s.get("enabled", False))
        opts["sweep"]["interval"] = round(max(2.0, min(10.0, float(s.get("interval", 4.0)))), 1)
        opts["sweep"]["intensity"] = max(10, min(80, int(round(float(s.get("intensity", 30))))))
    if isinstance(raw.get("transitions"), dict):
        t = raw["transitions"]
        opts["transitions"]["enabled"] = bool(t.get("enabled", True))
        opts["transitions"]["interval"] = round(max(2.0, min(15.0, float(t.get("interval", 5.0)))), 1)
        opts["transitions"]["duration"] = round(max(0.08, min(0.28, float(t.get("duration", 0.12)))), 2)
    if isinstance(raw.get("sharpen"), dict):
        sh = raw["sharpen"]
        opts["sharpen"]["enabled"] = bool(sh.get("enabled", True))
        opts["sharpen"]["strength"] = max(5, min(50, int(round(float(sh.get("strength", 20))))))
    if isinstance(raw.get("mirror"), dict):
        opts["mirror"]["enabled"] = bool(raw["mirror"].get("enabled", False))
    return opts


def _probe_detailed(path):
    base = probe(path)
    exe = tool("ffprobe")
    result = subprocess.run(
        [exe, "-v", "error", "-protocol_whitelist", "file", "-show_streams", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        timeout=20,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    data = json.loads(result.stdout)
    video = next(s for s in data["streams"] if s["codec_type"] == "video"
                 and not s.get("disposition", {}).get("attached_pic"))
    rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "30/1"
    try:
        num, den = rate.split("/")
        fps = float(num) / float(den) if float(den) else 30.0
    except (ValueError, ZeroDivisionError):
        fps = 30.0
    if not (5.0 <= fps <= 120.0 and math.isfinite(fps)):
        fps = 30.0
    base["fps"] = round(fps, 4)
    return base


def _write_frames_mp4(frames, fps, out_path):
    exe = tool("ffmpeg")
    if not exe:
        raise MediaError("FFmpeg is not installed.")
    h, w = frames[0].shape[:2]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.mp4")
    cmd = [
        exe, "-y", "-v", "error", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", f"{fps}",
        "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", "22",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp),
    ]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        for frame in frames:
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        stderr = proc.stderr.read()
        if proc.wait(timeout=60) != 0:
            raise MediaError(f"Failed to generate built-in asset: {stderr.decode(errors='ignore')[:160]}")
        os.replace(tmp, out_path)
    finally:
        tmp.unlink(missing_ok=True)


def _generate_scenic_loop(kind, out_path):
    """Synthesize a crisp, seamless scenic landscape loop (sky, clouds, hills, water/road) for PIP."""
    w, h, fps, total = 480, 270, 24, 72
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    frames = []
    for idx in range(total):
        phase = 2.0 * math.pi * idx / total
        img = np.zeros((h, w, 3), dtype=np.float32)
        if kind == "meadow_sky":
            # Blue sky + drifting white clouds + distant mountain + sunlit green hills (matching tutorial aesthetic)
            sky_t = np.clip(yn / 0.56, 0.0, 1.0)
            b = 225 - 45 * sky_t
            g = 155 + 65 * sky_t
            r = 85 + 125 * sky_t
            cloud = (
                np.sin(xn * 7.5 + phase) * 0.5
                + np.cos(xn * 13.0 - phase * 2.0 + yn * 8.0) * 0.35
                + np.sin((xn + yn) * 18.0 + phase) * 0.15
            )
            cloud_mask = np.clip((cloud - 0.15) * 1.4, 0.0, 1.0) * np.clip(1.0 - (yn / 0.52) ** 2, 0.0, 1.0)
            b = b * (1 - cloud_mask * 0.7) + 252 * cloud_mask * 0.7
            g = g * (1 - cloud_mask * 0.7) + 250 * cloud_mask * 0.7
            r = r * (1 - cloud_mask * 0.7) + 248 * cloud_mask * 0.7
            img[:, :, 0], img[:, :, 1], img[:, :, 2] = b, g, r

            mountain_y = 0.48 + 0.06 * np.sin(xn * 6.2 + phase * 0.25) + 0.03 * np.cos(xn * 15.0)
            m_mask = yn >= mountain_y
            img[:, :, 0] = np.where(m_mask, 118 + 20 * yn, img[:, :, 0])
            img[:, :, 1] = np.where(m_mask, 132 + 30 * yn, img[:, :, 1])
            img[:, :, 2] = np.where(m_mask, 102 + 20 * yn, img[:, :, 2])

            hill_y = 0.58 + 0.05 * np.sin(xn * 5.0 - 0.7 + phase * 0.5) + 0.02 * np.sin(xn * 11.0 + phase)
            h_mask = yn >= hill_y
            hill_shade = 0.75 + 0.25 * np.sin(xn * 9.0 + yn * 12.0 + phase)
            img[:, :, 0] = np.where(h_mask, 48 * hill_shade, img[:, :, 0])
            img[:, :, 1] = np.where(h_mask, 150 * hill_shade, img[:, :, 1])
            img[:, :, 2] = np.where(h_mask, 82 * hill_shade, img[:, :, 2])
        elif kind == "ocean_sunset":
            # Warm golden sunset sky + shimmering ocean waves
            sky_t = np.clip(yn / 0.55, 0.0, 1.0)
            img[:, :, 0] = 95 + 45 * (1 - sky_t)
            img[:, :, 1] = 125 + 85 * sky_t
            img[:, :, 2] = 190 + 55 * sky_t
            sun_d = np.hypot((xn - 0.52) * 1.4, yn - 0.42)
            glow = np.exp(-sun_d * 6.0)
            img[:, :, 0] += 40 * glow
            img[:, :, 1] += 70 * glow
            img[:, :, 2] += 85 * glow
            sea = yn >= 0.54
            wave = 0.5 + 0.5 * np.sin(xn * 22.0 + phase * 2.0 + yn * 35.0)
            shimmer = np.exp(-np.abs(xn - 0.52) * 5.5) * wave
            img[:, :, 0] = np.where(sea, 115 + 35 * wave + 60 * shimmer, img[:, :, 0])
            img[:, :, 1] = np.where(sea, 95 + 40 * wave + 110 * shimmer, img[:, :, 1])
            img[:, :, 2] = np.where(sea, 75 + 30 * wave + 140 * shimmer, img[:, :, 2])
        else:
            # Alpine mist & emerald forest ridge
            sky_t = np.clip(yn / 0.58, 0.0, 1.0)
            img[:, :, 0] = 210 - 20 * sky_t
            img[:, :, 1] = 225 - 10 * sky_t
            img[:, :, 2] = 205 - 15 * sky_t
            mist = 0.5 + 0.5 * np.sin(xn * 8.0 + phase + np.cos(yn * 10.0))
            ridge1 = 0.46 + 0.07 * np.sin(xn * 8.0 + 1.1) + 0.03 * np.cos(xn * 19.0)
            ridge2 = 0.62 + 0.05 * np.cos(xn * 6.0 - phase * 0.5)
            r1 = yn >= ridge1
            r2 = yn >= ridge2
            img[:, :, 0] = np.where(r1, 130 + 35 * mist, img[:, :, 0])
            img[:, :, 1] = np.where(r1, 155 + 30 * mist, img[:, :, 1])
            img[:, :, 2] = np.where(r1, 125 + 25 * mist, img[:, :, 2])
            img[:, :, 0] = np.where(r2, 55 + 25 * mist, img[:, :, 0])
            img[:, :, 1] = np.where(r2, 118 + 30 * mist, img[:, :, 1])
            img[:, :, 2] = np.where(r2, 65 + 20 * mist, img[:, :, 2])
        frames.append(np.clip(img, 0, 255).astype(np.uint8))
    _write_frames_mp4(frames, fps, out_path)


def ensure_pip_assets(extra_dir=None):
    """Ensure built-in scenic PIP loops exist and return all available PIP asset paths."""
    with _ASSET_LOCK:
        PIP_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        for kind in ("meadow_sky", "ocean_sunset", "alpine_mist"):
            target = PIP_ASSETS_DIR / f"{kind}.mp4"
            if not target.is_file() or target.stat().st_size == 0:
                _generate_scenic_loop(kind, target)
    found = []
    search_dirs = [PIP_ASSETS_DIR]
    if extra_dir:
        search_dirs.append(Path(extra_dir))
    for folder in search_dirs:
        if folder.is_dir():
            for p in sorted(folder.iterdir()):
                if p.is_file() and p.suffix.lower() in (".mp4", ".mov", ".mkv"):
                    found.append(p)
    return found


def ensure_sweep_asset(interval=4.0):
    """Ensure a cached diagonal soft light-sweep loop video on pure black background exists."""
    interval = round(max(2.0, min(10.0, float(interval))), 1)
    SWEEP_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    target = SWEEP_CACHE_DIR / f"sweep_{int(round(interval * 10))}.mp4"
    with _ASSET_LOCK:
        if target.is_file() and target.stat().st_size > 0:
            return target
        w, h, fps = 240, 240, 24
        total = max(24, int(round(interval * fps)))
        sweep_frames = max(16, int(round(min(1.4, interval * 0.45) * fps)))
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        diag = (xx / w) * 0.85 + (yy / h) * 0.65  # range [0, 1.5]
        frames = []
        for idx in range(total):
            if idx < sweep_frames:
                pos = -0.35 + (idx / max(1, sweep_frames - 1)) * 2.2
                dist = np.abs(diag - pos)
                beam = np.exp(-((dist / 0.14) ** 2))
                # Soft secondary halo
                halo = 0.32 * np.exp(-((dist / 0.32) ** 2))
                edge_fade = math.sin(math.pi * idx / max(1, sweep_frames - 1))
                val = np.clip((beam + halo) * edge_fade * 255.0, 0, 255).astype(np.uint8)
                frame = np.stack([val, val, val], axis=-1)
            else:
                frame = np.zeros((h, w, 3), dtype=np.uint8)
            frames.append(frame)
        _write_frames_mp4(frames, fps, target)
    return target


def _find_cjk_font():
    candidates = [
        # Windows
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
        # Linux / Docker
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        # macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def render_watermark_png(text, font_size, opacity_percent, out_path):
    """Render an anti-aliased transparent PNG watermark using Pillow (cross-platform CJK safe)."""
    font_path = _find_cjk_font()
    font = None
    if font_path:
        try:
            font = ImageFont.truetype(font_path, font_size)
        except OSError:
            font = None
    if font is None:
        font = ImageFont.load_default()
    dummy = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = max(8, bbox[2] - bbox[0])
    th = max(8, bbox[3] - bbox[1])
    pad = max(10, font_size // 3)
    img = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    alpha = max(12, min(255, int(round(255 * (opacity_percent / 100.0)))))
    shadow_alpha = max(8, int(round(alpha * 0.55)))
    x0 = pad - bbox[0]
    y0 = pad - bbox[1]
    draw.text((x0 + 2, y0 + 2), text, font=font, fill=(0, 0, 0, shadow_alpha))
    draw.text((x0, y0), text, font=font, fill=(255, 255, 255, alpha))
    img.save(out_path, format="PNG")
    return out_path


def extract_thumbnail(video_path, thumb_path):
    """Extract a crisp JPEG cover thumbnail from a video file."""
    exe = tool("ffmpeg")
    if not exe or not Path(video_path).is_file():
        return False
    thumb_path = Path(thumb_path)
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = thumb_path.with_suffix(".tmp.jpg")
    try:
        for seek in ("0.5", "0.0"):
            cmd = [
                exe, "-y", "-v", "error", "-ss", seek, "-i", str(video_path),
                "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "5", str(tmp),
            ]
            res = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if res.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
                os.replace(tmp, thumb_path)
                return True
    except (OSError, subprocess.SubprocessError):
        pass
    finally:
        tmp.unlink(missing_ok=True)
    return False


class DedupEngine:
    def __init__(self, extra_pip_dir=None):
        self.extra_pip_dir = extra_pip_dir

    def run(self, source_path, destination, options, check, progress):
        check()
        exe = tool("ffmpeg")
        if not exe:
            raise MediaError("FFmpeg is not installed. Run tools/setup.ps1.")
        opts = normalize_dedup_options(options)
        meta = _probe_detailed(source_path)
        width, height = meta["width"], meta["height"]
        # Ensure even dimensions for yuv420p x264
        out_w = width - (width % 2)
        out_h = height - (height % 2)
        duration = meta["duration"]
        fps = meta["fps"]
        has_audio = meta["audio"]

        applied = []
        inputs = ["-i", str(source_path)]
        next_input_idx = 1
        filters = []
        wm_temp = None

        try:
            # Resolve auxiliary inputs
            pip_idx = None
            if opts["pip"]["enabled"]:
                pip_files = ensure_pip_assets(self.extra_pip_dir)
                if pip_files:
                    preset = opts["pip"]["preset"]
                    chosen = next((p for p in pip_files if p.stem == preset), None) if preset != "auto" else None
                    chosen = chosen or random.choice(pip_files)
                    pip_idx = next_input_idx
                    next_input_idx += 1
                    inputs.extend(["-stream_loop", "-1", "-i", str(chosen)])
                    applied.append(f"画中画({opts['pip']['opacity']}%)")

            sweep_idx = None
            if opts["sweep"]["enabled"]:
                sweep_file = ensure_sweep_asset(opts["sweep"]["interval"])
                sweep_idx = next_input_idx
                next_input_idx += 1
                inputs.extend(["-stream_loop", "-1", "-i", str(sweep_file)])
                applied.append("扫光")

            wm_idx = None
            wm_text = opts["watermark"]["text"]
            if opts["watermark"]["enabled"] and wm_text:
                fd, wm_path = tempfile.mkstemp(prefix="quzimu_wm_", suffix=".png")
                os.close(fd)
                wm_temp = Path(wm_path)
                scale_ref = min(out_w, out_h)
                font_px = max(14, int(round(opts["watermark"]["size"] * (scale_ref / 720.0))))
                render_watermark_png(wm_text, font_px, opts["watermark"]["opacity"], wm_temp)
                wm_idx = next_input_idx
                next_input_idx += 1
                inputs.extend(["-loop", "1", "-i", str(wm_temp)])
                applied.append("移动水印")

            # Stage 1: base video geometry + mirror + sharpen
            base_chain = [f"scale={out_w}:{out_h}", "setsar=1", "format=yuv420p"]
            if opts["mirror"]["enabled"]:
                base_chain.append("hflip")
                applied.append("镜像")
            if opts["sharpen"]["enabled"]:
                s = opts["sharpen"]["strength"]
                luma = round(0.25 + (s / 50.0) * 1.15, 3)
                contrast = round(1.0 + s * 0.0015, 4)
                sat = round(1.0 + s * 0.002, 4)
                base_chain.append(f"unsharp=5:5:{luma}:5:5:0.0")
                base_chain.append(f"eq=contrast={contrast}:saturation={sat}")
                applied.append(f"清晰({s})")
            filters.append(f"[0:v]{','.join(base_chain)}[v_base]")
            v_cur = "v_base"
            a_cur = "0:a" if has_audio else None
            eff_duration = duration

            # Stage 2: Frame drop with millisecond-accurate audio sync
            if opts["frame_drop"]["enabled"]:
                total_frames = max(1, int(round(fps * duration)))
                interval = opts["frame_drop"]["interval"]
                eff_interval = interval if total_frames >= interval else (max(15, total_frames // 2) if total_frames >= 24 else 0)
                if eff_interval > 1:
                    dropped = total_frames // eff_interval
                    kept = max(1, total_frames - dropped)
                    if dropped > 0 and kept < total_frames:
                        filters.append(
                            f"[{v_cur}]select='mod(n+1,{eff_interval})',setpts=N/({fps:.6f}*TB),fps={fps:.6f}[v_fd]"
                        )
                        v_cur = "v_fd"
                        if has_audio:
                            tempo = max(0.5, min(2.0, total_frames / kept))
                            filters.append(f"[{a_cur}]atempo={tempo:.6f}[a_fd]")
                            a_cur = "a_fd"
                        eff_duration = duration * (kept / total_frames)
                        applied.append("抽帧")

            # Stage 3: Segmented dissolve transitions (xfade + acrossfade)
            if opts["transitions"]["enabled"] and eff_duration >= 1.4:
                seg_interval = opts["transitions"]["interval"]
                fade_dur = min(opts["transitions"]["duration"], eff_duration * 0.15)
                if eff_duration < seg_interval * 1.35:
                    n_segs = 2
                else:
                    n_segs = min(12, max(2, int(math.ceil(eff_duration / seg_interval))))
                seg_len = eff_duration / n_segs
                if seg_len > fade_dur * 2.5 and n_segs >= 2:
                    v_splits = "".join(f"[vs{i}]" for i in range(n_segs))
                    filters.append(f"[{v_cur}]split={n_segs}{v_splits}")
                    if has_audio:
                        a_splits = "".join(f"[as{i}]" for i in range(n_segs))
                        filters.append(f"[{a_cur}]asplit={n_segs}{a_splits}")
                    for i in range(n_segs):
                        start_t = i * seg_len
                        end_t = eff_duration if i == n_segs - 1 else (i + 1) * seg_len
                        filters.append(
                            f"[vs{i}]trim=start={start_t:.4f}:end={end_t:.4f},setpts=PTS-STARTPTS,fps={fps:.6f}[vt{i}]"
                        )
                        if has_audio:
                            filters.append(
                                f"[as{i}]atrim=start={start_t:.4f}:end={end_t:.4f},asetpts=PTS-STARTPTS[at{i}]"
                            )
                    prev_v = "vt0"
                    prev_a = "at0" if has_audio else None
                    running_dur = seg_len
                    for i in range(1, n_segs):
                        offset = max(0.05, running_dur - fade_dur)
                        next_v = f"vx{i}"
                        filters.append(
                            f"[{prev_v}][vt{i}]xfade=transition=fade:duration={fade_dur:.4f}:offset={offset:.4f}[{next_v}]"
                        )
                        prev_v = next_v
                        if has_audio:
                            next_a = f"ax{i}"
                            filters.append(
                                f"[{prev_a}][at{i}]acrossfade=d={fade_dur:.4f}:c1=tri:c2=tri[{next_a}]"
                            )
                            prev_a = next_a
                        seg_actual = (eff_duration - i * seg_len) if i == n_segs - 1 else seg_len
                        running_dur = offset + seg_actual
                    v_cur = prev_v
                    if has_audio:
                        a_cur = prev_a
                    eff_duration = max(0.5, running_dur)
                    applied.append("叠化转场")

            # Stage 4: Ultra-low opacity scenic Picture-in-Picture overlay
            if pip_idx is not None:
                alpha = opts["pip"]["opacity"] / 100.0
                filters.append(
                    f"[{pip_idx}:v]fps={fps:.6f},scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                    f"crop={out_w}:{out_h},setsar=1,format=rgba,colorchannelmixer=aa={alpha:.4f}[pip_ov]"
                )
                filters.append(
                    f"[{v_cur}][pip_ov]overlay=0:0:shortest=1:format=auto,format=yuv420p[v_pip]"
                )
                v_cur = "v_pip"

            # Stage 5: Screen-blended diagonal light sweep
            if sweep_idx is not None:
                sw_alpha = opts["sweep"]["intensity"] / 100.0
                filters.append(f"[{v_cur}]fps={fps:.6f},settb=1/90000,setpts=PTS-STARTPTS,format=yuv420p[v_sw_in]")
                filters.append(
                    f"[{sweep_idx}:v]fps={fps:.6f},scale={out_w}:{out_h},setsar=1,settb=1/90000,"
                    f"setpts=PTS-STARTPTS,format=yuv420p[sw_ov]"
                )
                filters.append(
                    f"[v_sw_in][sw_ov]blend=all_mode=screen:all_opacity={sw_alpha:.3f}:shortest=1[v_sw]"
                )
                v_cur = "v_sw"

            # Stage 6: Smooth moving watermark overlay
            if wm_idx is not None:
                dur_safe = max(0.5, eff_duration)
                direction = opts["watermark"]["direction"]
                if direction == "tr_bl":
                    pos_expr = (
                        f"x='W*0.96-w-(W*0.92-w)*min(1,t/{dur_safe:.3f})':"
                        f"y='H*0.05+(H*0.88-h)*min(1,t/{dur_safe:.3f})'"
                    )
                elif direction == "drift":
                    pos_expr = (
                        "x='W*0.08+(W*0.84-w)*(0.5+0.46*sin(t*0.65))':"
                        "y='H*0.08+(H*0.84-h)*(0.5+0.44*cos(t*0.47))'"
                    )
                else:
                    pos_expr = (
                        f"x='W*0.04+(W*0.92-w)*min(1,t/{dur_safe:.3f})':"
                        f"y='H*0.05+(H*0.88-h)*min(1,t/{dur_safe:.3f})'"
                    )
                filters.append(
                    f"[{v_cur}][{wm_idx}:v]overlay={pos_expr}:shortest=1:format=auto,format=yuv420p[v_wm]"
                )
                v_cur = "v_wm"

            filter_graph = ";".join(filters)
            base_command = [
                exe, "-y", "-v", "error", "-nostdin",
                *inputs,
                "-filter_complex", filter_graph,
                "-map", f"[{v_cur}]",
            ]
            if has_audio and a_cur:
                base_command.extend(["-map", f"[{a_cur}]", "-c:a", "aac", "-b:a", "128k"])
            tail_command = [
                "-movflags", "+faststart",
                "-map_metadata", "-1",
                "-progress", "pipe:1", "-nostats",
                str(destination),
            ]

            progress(0.04)
            deadline = time.monotonic() + 900
            err_log = destination.with_name(destination.name + ".dedup.log")
            enc_attempts = [h264_encode_args(out_w, out_h, crf=20, preset="fast", allow_nvenc=True)]
            if "h264_nvenc" in enc_attempts[0]:
                enc_attempts.append(h264_encode_args(out_w, out_h, crf=20, preset="fast", allow_nvenc=False))
            try:
                for attempt_idx, vcodec_args in enumerate(enc_attempts):
                    command = [*base_command, *vcodec_args, *tail_command]
                    with err_log.open("wb") as err_out, media_process(
                        command,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=err_out,
                    ) as proc:
                        assert proc.stdout is not None
                        while True:
                            check()
                            if time.monotonic() > deadline:
                                raise MediaError("视频去重处理超时，请重试。")
                            line = proc.stdout.readline()
                            if not line:
                                if proc.poll() is not None:
                                    break
                                time.sleep(0.05)
                                continue
                            text = line.decode("utf-8", errors="ignore").strip()
                            if text.startswith("out_time_us=") or text.startswith("out_time_ms="):
                                raw_val = text.split("=", 1)[1].strip()
                                if raw_val.lstrip("-").isdigit():
                                    sec = int(raw_val) / 1_000_000.0
                                    if eff_duration > 0 and sec >= 0:
                                        progress(min(0.95, 0.05 + 0.90 * (sec / eff_duration)))
                            elif text == "progress=end":
                                progress(0.96)
                        if proc.returncode == 0:
                            break
                        if attempt_idx + 1 < len(enc_attempts):
                            destination.unlink(missing_ok=True)
                            continue
                        detail = ""
                        try:
                            detail = err_log.read_text("utf-8", errors="ignore").strip()[-240:]
                        except OSError:
                            pass
                        raise MediaError(f"FFmpeg 去重处理失败：{detail or '请检查视频格式。'}")
            finally:
                err_log.unlink(missing_ok=True)

            check()
            result = validate_media(destination, check)
            result["engine"] = "FFmpeg 二创去重"
            result["applied"] = applied
            return result
        except Cancelled:
            raise
        finally:
            if wm_temp:
                wm_temp.unlink(missing_ok=True)
