import hashlib
import importlib.util
import json
import logging
import os
import subprocess
import sys
import threading
from collections import deque
from contextlib import contextmanager
from itertools import groupby, islice
from pathlib import Path

import cv2
import numpy as np

from .media import ROOT, MediaError, h264_encode_args, media_process, probe, tool, validate_media, wait_for_process


PINNED = {
    "weights/ProPainter.pth": "12c070c4b48f374c91d8a2a17851140b85c159621080989f9e191bbc18bd6591",
    "weights/raft-things.pth": "fcfa4125d6418f4de95d84aec20a3c5f4e205101715a79f193243c186ac9a7e1",
    "weights/recurrent_flow_completion.pth": "22939a1a7900da878dbe1ccd011d646b1bfb30b8290039d8ff0e0c2fefbfd283",
}
LAMA_PATH = ROOT / ".runtime" / "lama" / "big-lama.pt"
LAMA_DIGEST = "7ba7aa7ac37a4d41fdbbeba3a2af7ead18058552997e3a3cd1a3b2210c9e6b4c"
ROI = {"x": .08, "y": .62, "w": .84, "h": .33}
MAX_REGIONS = 6
OCR_SERVER_PATH = ROOT / ".runtime" / "ocr" / "ch_PP-OCRv4_det_server.onnx"
OCR_SERVER_DIGEST = "cfa39a3f298f6d3fc71789834d15da36d11a6c59b489fc16ea4733728012f786"
OCR_PATH = ROOT / ".runtime" / "ocr" / "ch_PP-OCRv4_det_mobile.onnx"
OCR_DIGEST = "d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9"
MINIMAX_DIR = ROOT / ".runtime" / "minimax-remover"
MINIMAX_FILES = (
    "transformer_minimax_remover.py",
    "scheduler/scheduler_config.json",
    "transformer/config.json",
    "transformer/diffusion_pytorch_model.safetensors",
    "vae/config.json",
    "vae/diffusion_pytorch_model.safetensors",
)


def windows(pairs, core=6, overlap=3):
    for _, shot in groupby(pairs, key=lambda pair: pair[1]):
        left = deque(maxlen=overlap)
        pending = list(islice(shot, core + overlap))
        while pending:
            count = min(core, len(pending))
            start = len(left)
            yield list(left) + pending, slice(start, start + count)
            left.extend(pending[:count])
            pending = pending[count:]
            pending.extend(islice(shot, core + overlap - len(pending)))


def _expand_caption_mask(ink, primary_tone, opposite_tone, scale, located, outline_cond):
    if located and np.count_nonzero(ink) > ink.size * .48:
        return np.zeros_like(ink)
    mask = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (4 * scale + 1,) * 2))
    near_radius = (4 * scale + 1) if located else (2 * scale + 1)
    near = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (near_radius,) * 2))
    mask |= ((near != 0) & outline_cond).astype(np.uint8)
    if located:
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5 * scale + 1, 3 * scale + 1)))
        mask = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3 * scale + 1,) * 2))
    elif np.count_nonzero(mask) > mask.size * .36:
        mask[:] = 0
    return mask


def detect_caption(frame, *, located=False, line_height=None):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if line_height is not None:
        scale = max(1, round(line_height / 20))
    else:
        scale = max(1, round(frame.shape[1] / 460))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11 * scale, 7 * scale))
    max_c = frame.max(axis=2)
    bright = np.maximum(gray, (max_c.astype(np.uint16) * 2 + gray) // 3).astype(np.uint8) if located else gray
    local_bright = cv2.morphologyEx(bright, cv2.MORPH_TOPHAT, kernel)
    hot = ((bright >= (155 if located else 184)) & (local_bright >= (18 if located else 28))).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(hot, connectivity=8)
    kept = np.zeros(count, dtype=np.uint8)
    if located:
        # The detector already established a line; small punctuation and connected letters both belong.
        kept[1:] = (stats[1:, cv2.CC_STAT_AREA] >= max(2, scale))
    else:
        glyphs = []
        for idx in range(1, count):
            x, y, w, h, area = stats[idx]
            if (area >= max(4, 3 * scale**2) and h >= 4 * scale and w >= 2 * scale
                    and h <= min(frame.shape[0] * .52, 80 * scale)
                    and w <= min(frame.shape[1] * .3, 100 * scale)):
                glyphs.append((idx, x, y, w, h))
        for idx, x, y, w, h in glyphs:
            matches = sum(
                abs((y + h / 2) - (yy + hh / 2)) <= max(h, hh) * .48
                and abs((x + w / 2) - (xx + ww / 2)) <= max(h, hh) * 7
                for _, xx, yy, ww, hh in glyphs
            )
            if matches >= 3:
                kept[idx] = 1
    dark = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
    if kept.any():
        ink = kept[labels]
        return _expand_caption_mask(
            ink, bright, dark, scale, located,
            (gray < (130 if located else 125)) & (dark > (4 if located else 5)),
        )
    if not located:
        return np.zeros_like(gray)
    # Fallback for dark subtitles on light backgrounds (e.g. black text on white pill/sky).
    cold = ((gray <= 115) & (dark >= 22)).astype(np.uint8)
    c_count, c_labels, c_stats, _ = cv2.connectedComponentsWithStats(cold, connectivity=8)
    c_kept = np.zeros(c_count, dtype=np.uint8)
    c_kept[1:] = (c_stats[1:, cv2.CC_STAT_AREA] >= max(2, scale))
    if not c_kept.any():
        return np.zeros_like(gray)
    return _expand_caption_mask(
        c_kept[c_labels], gray, local_bright, scale, True,
        (bright > 165) & (local_bright > 5),
    )


def composite(original, patch, mask):
    return np.where(mask[..., None] != 0, patch, original)


def _overlap(a, b, axis):
    return min(a[axis + 2], b[axis + 2]) - max(a[axis], b[axis])


def _size(box, axis):
    return box[axis + 2] - box[axis]


def _center(box, axis):
    return (box[axis] + box[axis + 2]) / 2


def _line_boxes(words):
    pending = sorted(words)
    while pending:
        chain = [pending.pop(0)]
        for a in chain:
            for b in pending[:]:
                ah, bh = _size(a, 1), _size(b, 1)
                if ((min(ah, bh) >= max(ah, bh) * .48
                        or (min(ah, bh) >= max(ah, bh) * .20 and (_size(a, 0) >= ah * 2 or _size(b, 0) >= bh * 2)))
                        and abs(_center(a, 1) - _center(b, 1)) <= max(ah, bh) * .50
                        and _overlap(a, b, 0) >= -max(ah, bh) * 1.9):
                    chain.append(b)
                    pending.remove(b)
        yield tuple(f(box[i] for box in chain) for i, f in enumerate((min, min, max, max)))


def _anchored_lines(lines, anchor):
    primary = [
        box for box in lines
        if _overlap(box, anchor, 0) >= min(_size(box, 0), _size(anchor, 0)) * .23
        and _overlap(box, anchor, 1) >= min(_size(box, 1), _size(anchor, 1)) * .20
    ]
    accepted = set(primary)
    frontier = [(box, box, 0) for box in primary]
    for ref, root, depth in frontier:
        if depth >= 2:
            continue
        for box in lines:
            if box in accepted:
                continue
            height, other = _size(box, 1), _size(ref, 1)
            width = min(_size(box, 0), _size(ref, 0))
            if (min(height, other) >= max(height, other) * .52
                    and width >= .53 * max(_size(box, 0), _size(ref, 0))
                    and -2.1 * max(height, other) <= _overlap(box, ref, 1) <= 0
                    and _overlap(box, ref, 0) >= width * .60
                    and abs(_center(box, 0) - _center(ref, 0)) <= max(2.7 * max(height, other), width * .17)
                    and abs(_center(box, 0) - _center(root, 0)) <= max(3 * height, _size(root, 0) * .17)):
                accepted.add(box)
                frontier.append((box, root, depth + 1))
    return accepted


def _detect_pill_box(frame, left, up, right, down):
    """Detect a translucent dark or light rounded pill box behind a located subtitle line."""
    h, w = frame.shape[:2]
    lh, lw = down - up, right - left
    if lh < 10 or lw < 24:
        return None
    min_off = max(8, round(lh * .38))
    max_off = max(14, round(lh * 1.15))
    min_vis = max(10, round(lw * .18))
    max_x_off_bound = max(14, round(max_off * 1.65))
    cy1 = max(0, up - max_off - 2)
    cy2 = min(h, down + max_off + 3)
    cx1 = max(0, left - max_x_off_bound - 2)
    cx2 = min(w, right + max_x_off_bound + 3)
    gray = cv2.cvtColor(frame[cy1:cy2, cx1:cx2], cv2.COLOR_BGR2GRAY).astype(np.float32)

    def scan_h_edges(y_range, sign, is_top):
        hits = []
        max_vis = 0
        lx1, lx2 = left - cx1, right - cx1
        for y in y_range:
            if y < 2 or y >= h - 2:
                continue
            ly = y - cy1
            out_row = gray[ly - 2, lx1:lx2] if is_top else gray[ly + 2, lx1:lx2]
            in_row = gray[ly + 2, lx1:lx2] if is_top else gray[ly - 2, lx1:lx2]
            vis = (out_row >= 22.0) if sign > 0 else (out_row <= 233.0)
            n_vis = int(vis.sum())
            max_vis = max(max_vis, n_vis)
            if n_vis < min_vis:
                continue
            ov, iv = out_row[vis], in_row[vis]
            diff = (ov - iv) if sign > 0 else (iv - ov)
            denom = ov if sign > 0 else (255.0 - ov)
            thresh = np.maximum(5.0, 0.14 * denom)
            frac = float(np.mean(diff >= thresh))
            med = float(np.median(diff))
            if frac >= 0.56 and med >= 8.0:
                ratio = float(np.median(diff / np.maximum(denom, 1.0)))
                hits.append((frac * med, y, frac, med, ratio))
        return hits, max_vis

    for sign in (1, -1):
        top_hits, top_vis = scan_h_edges(range(max(2, up - max_off), max(2, up - min_off) + 1), sign, True)
        bot_hits, bot_vis = scan_h_edges(range(min(h - 3, down + min_off), min(h - 3, down + max_off) + 1), sign, False)
        best_pair = None
        max_asym = max(8, round(lh * .45))
        for ts, yt, tf, tm, tr in top_hits:
            for bs, yb, bf, bm, br in bot_hits:
                if abs((up - yt) - (yb - down)) <= max_asym and abs(tr - br) <= 0.24:
                    score = ts + bs
                    if best_pair is None or score > best_pair[0]:
                        best_pair = (score, yt, yb)
        if best_pair is not None:
            _, y_top, y_bot = best_pair
            pad_t, pad_b = up - y_top, y_bot - down
        elif top_hits and bot_vis < lw * .35:
            best_t = max(top_hits, key=lambda item: item[0])
            if best_t[2] < 0.72 or best_t[3] < 11.0:
                continue
            y_top = best_t[1]
            pad_t = pad_b = up - y_top
            y_bot = min(h - 3, down + pad_b)
        elif bot_hits and top_vis < lw * .35:
            best_b = max(bot_hits, key=lambda item: item[0])
            if best_b[2] < 0.72 or best_b[3] < 11.0:
                continue
            y_bot = best_b[1]
            pad_t = pad_b = y_bot - down
            y_top = max(2, up - pad_t)
        else:
            continue

        ry1, ry2 = min(h - 1, y_top + 4), max(0, y_bot - 4)
        if ry2 - ry1 < 8:
            continue
        v_pad = max(pad_t, pad_b)
        max_x_off = max(14, round(v_pad * 1.65))
        min_v_vis = max(6, round((ry2 - ry1) * .30))
        lry1, lry2 = ry1 - cy1, ry2 - cy1

        def best_v_edge(x_range, is_left):
            best = None
            for x in x_range:
                if x < 2 or x >= w - 2:
                    continue
                lx = x - cx1
                out_col = gray[lry1:lry2, lx - 2] if is_left else gray[lry1:lry2, lx + 2]
                in_col = gray[lry1:lry2, lx + 2] if is_left else gray[lry1:lry2, lx - 2]
                vis = (out_col >= 22.0) if sign > 0 else (out_col <= 233.0)
                if int(vis.sum()) < min_v_vis:
                    continue
                ov, iv = out_col[vis], in_col[vis]
                diff = (ov - iv) if sign > 0 else (iv - ov)
                thresh = np.maximum(5.0, 0.14 * (ov if sign > 0 else (255.0 - ov)))
                frac = float(np.mean(diff >= thresh))
                med = float(np.median(diff))
                if frac >= 0.52 and med >= 7.0:
                    score = frac * med
                    if best is None or score > best[0]:
                        best = (score, x)
            return best[1] if best is not None else None

        xl = best_v_edge(range(max(2, left - max_x_off), left + 2), True)
        xr = best_v_edge(range(max(2, right - 2), min(w - 3, right + max_x_off) + 1), False)
        min_side = max(8, round(v_pad * .70))
        pad_l = (left - xl) if (xl is not None and left - xl >= min_side) else None
        pad_r = (xr - right) if (xr is not None and xr - right >= min_side) else None
        if pad_l is None and pad_r is None:
            pad_l = pad_r = round(v_pad * 1.15)
        elif pad_l is None:
            pad_l = max(pad_r, v_pad)
        elif pad_r is None:
            pad_r = max(pad_l, v_pad)
        margin = 5
        return (
            max(0, left - pad_l - margin),
            max(0, y_top - margin),
            min(w, right + pad_r + margin),
            min(h, y_bot + margin),
        )
    return None


def _is_crisp_text(frame, box, kind):
    x1, y1, x2, y2 = box
    h, w = frame.shape[:2]
    lh, lw = y2 - y1, x2 - x1
    min_lh = max(9, round(h * .012)) if kind == "banner" else max(11, round(h * .017))
    max_lh = round(h * .07) if kind == "banner" else round(h * .135)
    if lh < min_lh or lh > max_lh or lw < max(10, round(lh * .70)):
        return False
    pad = max(3, round(lh * .15))
    patch = frame[max(0, y1 - pad):min(h, y2 + pad), max(0, x1 - pad):min(w, x2 + pad)]
    if patch.size == 0:
        return False
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    lo, hi = np.percentile(gray, [5, 95])
    min_contrast = 42.0 if kind == "banner" else 56.0
    if hi - lo < min_contrast:
        return False
    lap = cv2.Laplacian(gray, cv2.CV_32F)
    min_sharp = 17.0 if kind == "banner" else 22.0
    return float(np.percentile(np.abs(lap), 95)) >= min_sharp


def _auto_layout_kind(box, h, w):
    x1, y1, x2, y2 = box
    lh, lw = y2 - y1, x2 - x1
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    # Centered subtitles across upper, middle, and lower regions (including multi-line upper-third TikTok captions).
    if abs(cx - w / 2.0) <= w * .095:
        if cy >= h * .34 or cy <= h * .20:
            if lw >= lh * 1.15 or (cy >= h * .70 and lw >= lh * .70):
                return "sub"
        elif lw >= lh * 1.85:
            return "sub"
    # Wide pinned top-edge disclaimers / watermarks (excludes small off-center corner signs/LED ads).
    if y1 <= h * .085 and lw >= w * .22 and lh <= h * .055:
        return "banner"
    return None


def _same_region_detections(a, b):
    if len(a) != len(b):
        return False
    for (boxes_a, _, bit_a), (boxes_b, _, bit_b) in zip(a, b):
        if bit_a != bit_b or len(boxes_a) != len(boxes_b):
            return False
        for ba, bb in zip(boxes_a, boxes_b):
            tol = max(4, round((ba[3] - ba[1]) * .22))
            if any(abs(ba[i] - bb[i]) > tol for i in range(4)):
                return False
    return True


def _sample_indices(t_len):
    step = 3 if t_len >= 6 else 2
    pts = list(range(0, t_len, step))
    if pts[-1] != t_len - 1:
        pts.append(t_len - 1)
    return pts


def _same_auto_candidates(a, b):
    if len(a) != len(b):
        return False
    for (ba, ka), (bb, kb) in zip(a, b):
        if ka != kb:
            return False
        tol = max(4, round((ba[3] - ba[1]) * .22))
        if any(abs(ba[i] - bb[i]) > tol for i in range(4)):
            return False
    return True


def subtitle_detector_installed():
    return OCR_SERVER_PATH.is_file() or OCR_PATH.is_file()


def _ocr_input_size(width, height, *, max_w, max_h=768, max_area=768 * 448):
    """Compute an aspect-preserving multiple-of-32 OCR size within width, height, and pixel-area budgets."""
    width, height = max(1, int(width)), max(1, int(height))
    max_w = max(64, (int(max_w) // 32) * 32)
    max_h = max(64, (int(max_h) // 32) * 32)
    max_area = max(64 * 64, int(max_area))
    cap_scale = min(max_w / width, max_h / height, (max_area / (width * height)) ** 0.5)
    scale = min(320 / max(width, height), cap_scale) if max(width, height) < 320 else min(1.0, cap_scale)
    dw = min(max_w, max(64, int((width * scale + 16) // 32) * 32))
    dh = min(max_h, max(64, int((height * scale + 16) // 32) * 32))
    while dw * dh > max_area and (dw > 64 or dh > 64):
        if (dw >= dh and dw > 64) or dh <= 64:
            dw -= 32
        else:
            dh -= 32
    return dw, dh


class SubtitleDetector:
    # PP-OCRv4 Server (GPU via onnxruntime) locates lines; falls back to mobile ONNX if absent.
    mean = np.array([.485, .456, .406], np.float32)
    std = np.array([.229, .224, .225], np.float32)
    server_max_area = 768 * 448

    def __init__(self):
        self.ort_sess = None
        self.ort_input = None
        self.net = None
        self.is_server = False
        self._auto_bands = []
        try:
            if OCR_SERVER_PATH.is_file():
                with OCR_SERVER_PATH.open("rb") as source:
                    if hashlib.file_digest(source, "sha256").hexdigest() != OCR_SERVER_DIGEST:
                        raise ValueError("Server OCR checksum mismatch.")
                try:
                    import torch  # noqa: F401 - share CUDA/cuDNN DLLs with onnxruntime-gpu
                except ImportError:
                    pass
                try:
                    import onnxruntime as ort
                    if hasattr(ort, "preload_dlls"):
                        ort.preload_dlls()
                    self.ort_sess = ort.InferenceSession(
                        str(OCR_SERVER_PATH),
                        providers=[
                            (
                                "CUDAExecutionProvider",
                                {
                                    "arena_extend_strategy": "kSameAsRequested",
                                    "gpu_mem_limit": 768 * 1024 * 1024,
                                },
                            ),
                            "CPUExecutionProvider",
                        ],
                    )
                    self.ort_input = self.ort_sess.get_inputs()[0].name
                    self.is_server = True
                    return
                except Exception:
                    pass
            self._load_mobile_net()
        except (OSError, ValueError, cv2.error) as error:
            raise MediaError("The subtitle detector is unavailable. Run tools/setup.ps1.") from error

    def _load_mobile_net(self):
        if self.net is None:
            weights = OCR_PATH.read_bytes()
            if hashlib.sha256(weights).hexdigest() != OCR_DIGEST:
                raise ValueError("Model checksum mismatch.")
            self.net = cv2.dnn.readNetFromONNX(np.frombuffer(weights, np.uint8))
        return self.net

    def _infer_prob(self, crop, dw, dh):
        image = cv2.resize(crop, (dw, dh))
        normalized = ((image.astype(np.float32) / 255 - self.mean) / self.std).transpose(2, 0, 1)[None]
        if self.ort_sess is not None:
            try:
                return self.ort_sess.run(None, {self.ort_input: normalized.astype(np.float32)})[0][0, 0], .25, True
            except Exception as exc:
                logging.warning("Server OCR GPU inference failed at %dx%d (%s); retrying with reduced size.", dw, dh, exc)
                sdw, sdh = _ocr_input_size(
                    crop.shape[1], crop.shape[0],
                    max_w=dw, max_h=dh, max_area=max(64 * 64, (dw * dh) // 2),
                )
                if (sdw, sdh) != (dw, dh):
                    try:
                        small = cv2.resize(crop, (sdw, sdh))
                        snorm = ((small.astype(np.float32) / 255 - self.mean) / self.std).transpose(2, 0, 1)[None]
                        return self.ort_sess.run(None, {self.ort_input: snorm.astype(np.float32)})[0][0, 0], .25, True
                    except Exception as retry_exc:
                        logging.warning("Server OCR retry failed at %dx%d (%s); falling back to mobile OCR.", sdw, sdh, retry_exc)
                try:
                    net = self._load_mobile_net()
                except (OSError, ValueError, cv2.error) as mob_exc:
                    raise MediaError("Subtitle detection ran out of GPU memory and mobile OCR fallback is unavailable.") from mob_exc
                mdw, mdh = _ocr_input_size(crop.shape[1], crop.shape[0], max_w=576, max_h=576, max_area=576 * 384)
                mimg = cv2.resize(crop, (mdw, mdh))
                mnorm = ((mimg.astype(np.float32) / 255 - self.mean) / self.std).transpose(2, 0, 1)[None]
                net.setInput(mnorm)
                return net.forward()[0, 0], .30, False
        self.net.setInput(normalized)
        return self.net.forward()[0, 0], .30, False

    def _lines(self, frame, top, bottom, max_w=None):
        height, width = bottom - top, frame.shape[1]
        if height <= 0 or width <= 0:
            return []
        if max_w is None:
            max_w = 960 if self.is_server else 576
        max_h = 768 if self.is_server else 576
        max_area = self.server_max_area if self.is_server else 576 * 384
        dw, dh = _ocr_input_size(width, height, max_w=max_w, max_h=max_h, max_area=max_area)
        prob, thresh, used_server = self._infer_prob(frame[top:bottom], dw, dh)
        contours, _ = cv2.findContours((prob > thresh).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        sx, sy = width / prob.shape[1], height / prob.shape[0]
        words = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            if w >= 4 and h >= 3 and w >= h * .20 and cv2.contourArea(contour) >= 6:
                x1 = round(x * sx)
                y1 = top + round(y * sy)
                x2 = round((x + w) * sx)
                y2 = top + round((y + h) * sy)
                if used_server:
                    # DBNet server probability map is tightly shrunk; unclip back to true glyph bounds.
                    unclip = max(2, round((y2 - y1) * .32))
                    x1 = max(0, x1 - unclip)
                    x2 = min(width, x2 + unclip)
                    y1 = max(top, y1 - unclip)
                    y2 = min(bottom, y2 + unclip)
                words.append((x1, y1, x2, y2))
        return list(_line_boxes(words))

    def reset_auto_state(self):
        self._auto_bands = []

    def _paint_line_mask(self, frame, mask, box, bit, protected=()):
        h, w = frame.shape[:2]
        left, up, right, down = box
        lh = down - up
        pill = _detect_pill_box(frame, left, up, right, down)
        # Keep caption refinement vertically tight so bright shirts/faces/jerseys aren't masked,
        # while giving enough horizontal margin for punctuation ("“", "”", "《", "》", "?") and dark outlines.
        pad_x = max(12, round(lh * .55))
        pad_t = max(6, round(lh * .28))
        pad_b = max(7, round(lh * .34))
        x1 = max(0, min(left - pad_x, pill[0] if pill else left))
        x2 = min(w, max(right + pad_x, pill[2] if pill else right))
        y1 = max(0, min(up - pad_t, pill[1] if pill else up))
        y2 = min(h, max(down + pad_b, pill[3] if pill else down))
        area = frame[y1:y2, x1:x2]
        if not area.size:
            return
        local = detect_caption(area, located=True, line_height=lh)
        # Keep only caption components touching the detected text core so disconnected bright background specks are ignored.
        cx1, cx2 = max(0, left - x1), min(x2 - x1, right - x1)
        cy1, cy2 = max(0, up - y1), min(y2 - y1, down - y1)
        if local.any():
            n_cc, labels = cv2.connectedComponents(local, connectivity=8)
            core_labels = set(np.unique(labels[cy1:cy2, cx1:cx2])) - {0}
            if core_labels:
                keep_cc = np.zeros(n_cc, dtype=np.uint8)
                for cid in core_labels:
                    keep_cc[cid] = 1
                local = keep_cc[labels]
            else:
                local[:] = 0
        # Solid compact line box covers full glyph + punctuation + thick dark outline/shadow
        # while leaving crisp background visible between wrapped lines.
        pad_bx = max(5, round(lh * .30))
        pad_bt = max(3, round(lh * .14))
        pad_bb = max(4, round(lh * .18))
        bx1 = max(0, left - pad_bx - x1)
        bx2 = min(x2 - x1, right + pad_bx - x1)
        by1 = max(0, up - pad_bt - y1)
        by2 = min(y2 - y1, down + pad_bb - y1)
        if pill is not None:
            bx1 = min(bx1, pill[0] - x1)
            bx2 = max(bx2, pill[2] - x1)
            by1 = min(by1, pill[1] - y1)
            by2 = max(by2, pill[3] - y1)
        local[by1:by2, bx1:bx2] = 1
        for lx, ty, rx, by in protected:
            p = min(10, max(2, round((by - ty) * (.25 if self.is_server else .70))))
            a, b = max(lx - p, x1), min(rx + p, x2)
            c, d = max(ty - p, y1), min(by + p, y2)
            if a < b and c < d:
                local[c - y1:d - y1, a - x1:b - x1] = 0
        # Protect the accepted line's own core from being carved out by a nearby unrelated box.
        local[cy1:cy2, cx1:cx2] = 1
        target = mask[y1:y2, x1:x2]
        target[(local != 0) & (target == 0)] = bit

    def _region_batches(self, h, w, regions):
        bands = []
        for index, seed in enumerate(regions):
            left, top = round(w * seed["x"]), round(h * seed["y"])
            right = round(w * (seed["x"] + seed["w"]))
            bottom = round(h * (seed["y"] + seed["h"]))
            margin = round(max(.065 * h, min(.11 * h, 1.25 * (bottom - top))))
            bands.append((max(0, top - margin), min(h, bottom + margin),
                          (left, top, right, bottom), 1 << index))
        batches = []
        for top, bottom, anchor, bit in sorted(bands):
            if batches and batches[-1][1] >= top:
                batches[-1][1] = max(batches[-1][1], bottom)
                batches[-1][2].append((anchor, bit))
            else:
                batches.append([top, bottom, [(anchor, bit)]])
        return batches

    def _detect_regions_frame(self, frame, batches):
        h = frame.shape[0]
        found = []
        for top, bottom, anchors in batches:
            lines = self._lines(frame, top, bottom)
            for anchor, bit in anchors:
                anchor_h = anchor[3] - anchor[1]
                max_line_h = max(anchor_h * 1.45, h * .16)
                accepted = sorted(box for box in _anchored_lines(lines, anchor) if _size(box, 1) <= max_line_h)
                if not accepted:
                    continue
                accepted_set = set(accepted)
                protected = [line for line in lines if line not in accepted_set]
                found.append((accepted, protected, bit))
        return found

    def mask(self, frame, regions):
        h, w = frame.shape[:2]
        mask = np.zeros((h, w), np.uint8)
        batches = self._region_batches(h, w, regions)
        for accepted, protected, bit in self._detect_regions_frame(frame, batches):
            for box in accepted:
                self._paint_line_mask(frame, mask, box, bit, protected)
        return mask

    def region_masks(self, frames, regions, check):
        """Detect subtitles inside user-selected regions using stride sampling with exact boundary checks."""
        t_len = len(frames)
        if not t_len:
            return []
        h, w = frames[0].shape[:2]
        batches = self._region_batches(h, w, regions)
        per_frame = [None] * t_len
        pts = _sample_indices(t_len)
        for idx in pts:
            check()
            per_frame[idx] = self._detect_regions_frame(frames[idx], batches)
        for a, b in zip(pts, pts[1:]):
            if b - a <= 1:
                continue
            if _same_region_detections(per_frame[a], per_frame[b]):
                for k in range(a + 1, b):
                    per_frame[k] = per_frame[a]
            else:
                for k in range(a + 1, b):
                    check()
                    per_frame[k] = self._detect_regions_frame(frames[k], batches)
        masks = []
        for frame, dets in zip(frames, per_frame):
            mask = np.zeros((h, w), np.uint8)
            for accepted, protected, bit in dets:
                for box in accepted:
                    self._paint_line_mask(frame, mask, box, bit, protected)
            masks.append(mask)
        return masks

    def auto_masks(self, frames, check):
        """Detect sharp, temporally continuous subtitles and pinned edge banners across the full frame."""
        t_len = len(frames)
        if not t_len:
            return []
        h, w = frames[0].shape[:2]
        full_max_w = 768 if self.is_server else 576

        def detect_frame(frame):
            raw = self._lines(frame, 0, h, max_w=full_max_w)
            cands = []
            for box in raw:
                kind = _auto_layout_kind(box, h, w)
                if kind is None or not _is_crisp_text(frame, box, kind):
                    continue
                if kind == "sub":
                    # Reject center fragments of an off-center scoreboard/table row (e.g. "INDIANA | 22").
                    x1, y1, x2, y2 = box
                    lh = y2 - y1
                    ux1, ux2 = x1, x2
                    for other in raw:
                        if other == box:
                            continue
                        ox1, oy1, ox2, oy2 = other
                        olh = oy2 - oy1
                        y_ov = min(y2, oy2) - max(y1, oy1)
                        x_gap = max(ox1 - x2, x1 - ox2)
                        if y_ov >= min(lh, olh) * .45 and 0 <= x_gap <= max(lh, olh) * 3.0:
                            ux1, ux2 = min(ux1, ox1), max(ux2, ox2)
                    if (ux1 < x1 or ux2 > x2) and abs((ux1 + ux2) / 2.0 - w / 2.0) > w * .13:
                        continue
                cands.append((box, kind))
            # Pull in crisp wrapped sibling lines directly above/below an accepted centered subtitle line.
            sub_boxes = {box for box, kind in cands if kind == "sub"}
            if sub_boxes:
                frontier = list(sub_boxes)
                for ref in frontier:
                    rh = _size(ref, 1)
                    rcx = _center(ref, 0)
                    for other in raw:
                        if other in sub_boxes:
                            continue
                        oh, ow = _size(other, 1), _size(other, 0)
                        if not (min(rh, oh) >= max(rh, oh) * .55 and ow >= oh * .70):
                            continue
                        if not (-1.85 * max(rh, oh) <= _overlap(other, ref, 1) <= min(rh, oh) * .25):
                            continue
                        ocx = _center(other, 0)
                        if abs(ocx - rcx) > max(2.5 * max(rh, oh), w * .10):
                            continue
                        if abs(ocx - w / 2.0) > w * .12:
                            continue
                        if not _is_crisp_text(frame, other, "sub"):
                            continue
                        sub_boxes.add(other)
                        cands.append((other, "sub"))
                        frontier.append(other)
            cands.sort(key=lambda item: (item[0][1], item[0][0]))
            return cands

        per_frame = [None] * t_len
        pts = _sample_indices(t_len)
        for idx in pts:
            check()
            per_frame[idx] = detect_frame(frames[idx])
        # Verify intermediate frames only where sample neighbors differ so onset/offset timing stays frame-exact.
        for a, b in zip(pts, pts[1:]):
            if b - a <= 1:
                continue
            if _same_auto_candidates(per_frame[a], per_frame[b]):
                for k in range(a + 1, b):
                    per_frame[k] = per_frame[a]
            else:
                for k in range(a + 1, b):
                    check()
                    per_frame[k] = detect_frame(frames[k])

        tracks = []
        for t, cands in enumerate(per_frame):
            used = set()
            for box, kind in cands:
                x1, y1, x2, y2 = box
                lh = y2 - y1
                best_tr = None
                best_score = -1.0
                for ti, tr in enumerate(tracks):
                    if ti in used or t - tr["last_t"] > 2 or tr["kind"] != kind:
                        continue
                    px1, py1, px2, py2 = tr["last_box"]
                    plh = py2 - py1
                    max_lh = max(lh, plh)
                    if abs(y1 - py1) > max(5, .25 * max_lh) or abs(y2 - py2) > max(5, .25 * max_lh):
                        continue
                    inter_x = min(x2, px2) - max(x1, px1)
                    min_w = min(x2 - x1, px2 - px1)
                    if inter_x < max(4, min_w * .65):
                        continue
                    cx_diff = abs((x1 + x2) / 2.0 - (px1 + px2) / 2.0)
                    if cx_diff > max(8, .35 * max_lh) and abs((x2 - x1) - (px2 - px1)) < 12:
                        continue
                    score = inter_x / max(1, max(x2, px2) - min(x1, px1))
                    if score > best_score:
                        best_score = score
                        best_tr = ti
                if best_tr is not None:
                    tr = tracks[best_tr]
                    if t - tr["last_t"] == 2:
                        # Fill 1-frame dropout seamlessly inside a continuous subtitle track.
                        tr["boxes"].append((t - 1, tr["last_box"]))
                    tr["boxes"].append((t, box))
                    tr["last_t"] = t
                    tr["last_box"] = box
                    used.add(best_tr)
                else:
                    tracks.append({"boxes": [(t, box)], "kind": kind, "last_t": t, "last_box": box})
                    used.add(len(tracks) - 1)

        def matches_known_band(box):
            y1, y2 = box[1], box[3]
            lh = y2 - y1
            tol = max(10, round(lh * .45))
            return any(abs(y1 - by1) <= tol and abs(y2 - by2) <= tol for by1, by2 in self._auto_bands)

        def record_band(box):
            y1, y2 = box[1], box[3]
            if not matches_known_band(box):
                self._auto_bands.append((y1, y2))

        kept_per_frame = [[] for _ in range(t_len)]
        # Pass 1: confirm continuous tracks and register their vertical subtitle bands.
        confirmed = set()
        for ti, tr in enumerate(tracks):
            min_len = min(t_len, 4 if tr["kind"] == "sub" else 6)
            if len(tr["boxes"]) >= min_len:
                confirmed.add(ti)
                if tr["kind"] == "sub":
                    record_band(tr["boxes"][len(tr["boxes"]) // 2][1])

        # Pass 2: retain short 1-3 frame subtitle segments at scene/chunk boundaries if they match a confirmed band.
        for ti, tr in enumerate(tracks):
            if ti in confirmed:
                for t, box in tr["boxes"]:
                    kept_per_frame[t].append(box)
                continue
            if tr["kind"] == "sub" and tr["boxes"]:
                mid_box = tr["boxes"][len(tr["boxes"]) // 2][1]
                touches_edge = (tr["boxes"][0][0] <= 1) or (tr["boxes"][-1][0] >= t_len - 2)
                if matches_known_band(mid_box) or (touches_edge and len(tr["boxes"]) >= 2):
                    for t, box in tr["boxes"]:
                        kept_per_frame[t].append(box)

        masks = []
        for frame, boxes in zip(frames, kept_per_frame):
            mask = np.zeros((h, w), np.uint8)
            ordered = sorted(boxes, key=lambda b: (b[1], b[0]))
            # Group vertically adjacent lines so a multi-line caption is never split across two inpaint passes.
            groups = []
            for box in ordered:
                if groups and box[1] - groups[-1][-1][3] <= max(24, round((box[3] - box[1]) * 2.5)):
                    groups[-1].append(box)
                else:
                    groups.append([box])
            for grp in groups:
                grp_cy = (grp[0][1] + grp[-1][3]) / 2.0
                # Split upper-screen captions/banners (bit 1) from lower-screen subtitles (bit 2) for tight fast crops.
                bit = 1 if grp_cy < h * .35 else 2
                for box in grp:
                    self._paint_line_mask(frame, mask, box, bit)
            masks.append(mask)
        return masks


def _model_paths():
    return ROOT / ".runtime" / "propainter"


def minimax_installed():
    return (
        all((MINIMAX_DIR / path).is_file() for path in MINIMAX_FILES)
        and importlib.util.find_spec("diffusers") is not None
    )


def _legacy_cuda_models_installed():
    model_dir = _model_paths()
    return (
        all((model_dir / path).is_file() for path in PINNED)
        and (model_dir / "model" / "propainter.py").is_file()
        and LAMA_PATH.is_file()
    )


VRAM_PER_EXTRA_SLOT_MB = 4500


def recommended_gpu_concurrency(total_mb):
    """Return safe concurrent GPU inference slots based on total GPU VRAM (MiB)."""
    if not total_mb or total_mb < 12000:
        return 1
    if total_mb < 19000:
        return 2
    if total_mb < 30000:
        return 3
    if total_mb < 44000:
        return 4
    return min(6, max(4, int(total_mb // 6000)))


def cuda_status():
    if not minimax_installed() and not _legacy_cuda_models_installed():
        return {"ready": False, "reason": "model_files", "recommended_concurrency": 1}
    if not tool("ffmpeg") or not tool("ffprobe"):
        return {"ready": False, "reason": "ffmpeg", "recommended_concurrency": 1}
    try:
        import torch

        if not torch.cuda.is_available():
            return {"ready": False, "reason": "cuda_unavailable", "recommended_concurrency": 1}
        total_mb = free_mb = used_mb = 0
        try:
            free_b, total_b = torch.cuda.mem_get_info(0)
            total_mb = int(round(total_b / 1048576))
            free_mb = int(round(free_b / 1048576))
            used_mb = max(0, total_mb - free_mb)
        except (RuntimeError, AttributeError):
            try:
                props = torch.cuda.get_device_properties(0)
                total_mb = int(round(props.total_memory / 1048576))
            except Exception:
                pass
        return {
            "ready": True,
            "device": torch.cuda.get_device_name(0),
            "engine": "MiniMax-Remover CUDA" if minimax_installed() else "ProPainter + Big-LaMa CUDA",
            "total_mb": total_mb,
            "free_mb": free_mb,
            "used_mb": used_mb,
            "recommended_concurrency": recommended_gpu_concurrency(total_mb),
        }
    except (ImportError, OSError, RuntimeError):
        return {"ready": False, "reason": "cuda_unavailable", "recommended_concurrency": 1}


def _soft_blend(original, patch, core_mask, outer_mask):
    outer = outer_mask != 0
    if not outer.any():
        return original
    dist = cv2.distanceTransform(outer.astype(np.uint8), cv2.DIST_L2, 3)
    alpha = np.where(core_mask != 0, 1.0, np.clip(dist / 3.0, 0.0, 1.0))[..., None]
    blended = original.astype(np.float32) * (1.0 - alpha) + patch.astype(np.float32) * alpha
    return np.where(outer[..., None], np.clip(blended, 0, 255).astype(np.uint8), original)


def _stabilize_masks(masks_bin):
    t_len = len(masks_bin)
    stabilized = [m.copy() for m in masks_bin]
    # Fill 1-frame OCR dropouts without bleeding into clean frames before/after a subtitle.
    for i in range(1, t_len - 1):
        stabilized[i] |= (masks_bin[i - 1] & masks_bin[i + 1])
    # Reduce 1-2px mask jitter across consecutive frames of the same stationary subtitle.
    out = [m.copy() for m in stabilized]
    for i in range(t_len):
        cur = stabilized[i]
        cur_sum = int(cur.sum())
        if not cur_sum:
            continue
        for j in (i - 1, i + 1):
            if 0 <= j < t_len:
                other = stabilized[j]
                other_sum = int(other.sum())
                if not other_sum:
                    continue
                inter = int(np.count_nonzero(cur & other))
                union = cur_sum + other_sum - inter
                if union > 0 and inter / union >= 0.85:
                    out[i] |= other
    return out


class ProPainter:
    min_side = 192
    max_side = 320
    max_lama_side = 1280

    def __init__(self):
        import torch

        if not torch.cuda.is_available():
            raise MediaError("CUDA is unavailable. This repair engine will not fall back to CPU.")
        base = _model_paths()
        for name, digest in PINNED.items():
            path = base / name
            if not path.is_file():
                raise MediaError("ProPainter is not installed. Run tools/setup.ps1.")
            with path.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                    raise MediaError("The local ProPainter model does not match the pinned files.")
        if not LAMA_PATH.is_file():
            raise MediaError("Big-LaMa is not installed. Run tools/setup.ps1.")
        with LAMA_PATH.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != LAMA_DIGEST:
                raise MediaError("The local Big-LaMa model does not match the pinned file.")
        sys.path.insert(0, str(base))
        try:
            from model.modules.flow_comp_raft import RAFT_bi
            from model.modules.flow_loss_utils import flow_warp
            from model.propainter import BidirectionalPropagation, fbConsistencyCheck
            from model.recurrent_flow_completion import RecurrentFlowCompleteNet
        finally:
            sys.path.remove(str(base))
        self.torch = torch
        self.device = torch.device("cuda:0")
        self.flow_warp = flow_warp
        self.fb_check = fbConsistencyCheck
        self.raft = RAFT_bi(str(base / "weights" / "raft-things.pth"), self.device)
        self.flow_comp = (
            RecurrentFlowCompleteNet(str(base / "weights" / "recurrent_flow_completion.pth"))
            .to(self.device)
            .eval()
        )
        for param in self.flow_comp.parameters():
            param.requires_grad = False
        self.img_prop = BidirectionalPropagation(channel=3, learnable=False).to(self.device).eval()
        self.lama = torch.jit.load(str(LAMA_PATH), map_location=self.device).eval()
        torch.set_float32_matmul_precision("high")

    def _inpaint_lama_batch(self, crops_bgr, masks_u8):
        torch = self.torch
        if not crops_bgr:
            return []
        ch, cw = crops_bgr[0].shape[:2]
        scale = min(1.0, self.max_lama_side / max(ch, cw))
        if scale < 1.0:
            rw, rh = max(16, round(cw * scale)), max(16, round(ch * scale))
        else:
            rw, rh = cw, ch
        # Align to 64px buckets so Big-LaMa reuses cached cuDNN/FFT plans across subvideos.
        pad_h = ((rh + 63) // 64) * 64 - rh
        pad_w = ((rw + 63) // 64) * 64 - rw
        padded_area = max(1, (rh + pad_h) * (rw + pad_w))
        batch_size = max(1, min(4, 900_000 // padded_area))
        results = []
        for start in range(0, len(crops_bgr), batch_size):
            b_imgs, b_msks = [], []
            for img, msk in zip(crops_bgr[start:start + batch_size], masks_u8[start:start + batch_size]):
                if scale < 1.0:
                    w_img = cv2.resize(img, (rw, rh), interpolation=cv2.INTER_AREA)
                    w_msk = cv2.resize(msk, (rw, rh), interpolation=cv2.INTER_NEAREST)
                else:
                    w_img, w_msk = img, msk
                p_img = cv2.copyMakeBorder(w_img, 0, pad_h, 0, pad_w, cv2.BORDER_REFLECT_101)
                p_msk = cv2.copyMakeBorder(w_msk, 0, pad_h, 0, pad_w, cv2.BORDER_CONSTANT, value=0)
                b_imgs.append(p_img[:, :, ::-1])
                b_msks.append(p_msk)
            img_t = torch.from_numpy(np.stack(b_imgs)).to(self.device).permute(0, 3, 1, 2).float() / 255.0
            msk_t = torch.from_numpy(np.stack(b_msks)).to(self.device).float().unsqueeze(1)
            with torch.inference_mode():
                preds = self.lama(img_t, msk_t)
                if not torch.isfinite(preds).all().item():
                    raise MediaError("Big-LaMa produced an invalid result.")
                patches = preds.clamp(0, 1).mul(255).byte().permute(0, 2, 3, 1).cpu().numpy()
            del img_t, msk_t, preds
            for patch in patches:
                patch = patch[:rh, :rw, ::-1]
                if scale < 1.0:
                    patch = cv2.resize(patch, (cw, ch), interpolation=cv2.INTER_LINEAR)
                results.append(patch)
        return results

    def _propagate_flow(self, crop_frames, outer_masks, check):
        torch = self.torch
        import torch.nn.functional as F

        t_len = len(crop_frames)
        ch, cw = crop_frames[0].shape[:2]
        upd_frames_np = [None] * t_len
        rem_masks_np = [None] * t_len
        flows_cpu = None
        scale = max(min(1.0, self.max_side / max(ch, cw)), self.min_side / min(ch, cw))
        pw = min(self.max_side, max(self.min_side, ((round(cw * scale) + 7) // 8) * 8))
        ph = min(self.max_side, max(self.min_side, ((round(ch * scale) + 7) // 8) * 8))
        imgs_s = np.stack([cv2.resize(f, (pw, ph), interpolation=cv2.INTER_LINEAR)[:, :, ::-1] for f in crop_frames])
        msks_s = np.stack([cv2.resize(m, (pw, ph), interpolation=cv2.INTER_NEAREST) for m in outer_masks])
        fmsks_s = np.stack([cv2.dilate(m, np.ones((11, 11), np.uint8)) for m in msks_s])
        ft_s = torch.as_tensor(imgs_s, device=self.device).permute(0, 3, 1, 2).float().unsqueeze(0) / 127.5 - 1.0
        fmt_s = torch.as_tensor(fmsks_s, device=self.device).float().unsqueeze(0).unsqueeze(2)
        with torch.inference_mode():
            gf_f_list, gf_b_list = [], []
            for start in range(0, t_len, 12):
                check()
                end = min(t_len, start + 12)
                sub = ft_s[:, start:end] if start == 0 else ft_s[:, start - 1:end]
                if sub.size(1) < 2:
                    continue
                ff_, fb_ = self.raft(sub, iters=10)
                gf_f_list.append(ff_)
                gf_b_list.append(fb_)
            del ft_s
            gf_bi = (torch.cat(gf_f_list, dim=1), torch.cat(gf_b_list, dim=1))
            del gf_f_list, gf_b_list
            with torch.amp.autocast("cuda", dtype=torch.float16):
                pf_bi, _ = self.flow_comp.forward_bidirect_flow(gf_bi, fmt_s)
                pf_bi = self.flow_comp.combine_flow(gf_bi, pf_bi, fmt_s)
            del gf_bi, fmt_s
            pf_f_low = pf_bi[0].float().squeeze(0)
            pf_b_low = pf_bi[1].float().squeeze(0)
            del pf_bi
            if torch.isfinite(pf_f_low).all().item() and torch.isfinite(pf_b_low).all().item():
                flows_cpu = (pf_f_low.half().cpu(), pf_b_low.half().cpu(), (ph, pw))
                pf_f = F.interpolate(pf_f_low, size=(ch, cw), mode="bilinear", align_corners=False)
                pf_b = F.interpolate(pf_b_low, size=(ch, cw), mode="bilinear", align_corners=False)
                pf_f[:, 0] *= (cw / pw)
                pf_f[:, 1] *= (ch / ph)
                pf_b[:, 0] *= (cw / pw)
                pf_b[:, 1] *= (ch / ph)
                pf_f = pf_f.view(1, t_len - 1, 2, ch, cw)
                pf_b = pf_b.view(1, t_len - 1, 2, ch, cw)
                imgs_n = np.stack([f[:, :, ::-1] for f in crop_frames])
                msks_n = np.stack(outer_masks)
                ft_n = torch.as_tensor(imgs_n, device=self.device).permute(0, 3, 1, 2).float().unsqueeze(0) / 127.5 - 1.0
                mt_n = torch.as_tensor(msks_n, device=self.device).float().unsqueeze(0).unsqueeze(2)
                _, _, prop_imgs, upd_masks = self.img_prop(ft_n * (1 - mt_n), pf_f, pf_b, mt_n, "nearest")
                upd_f = ft_n * (1 - mt_n) + prop_imgs.view(1, t_len, 3, ch, cw) * mt_n
                upd_np = upd_f[0].add(1.0).mul(127.5).clamp(0, 255).byte().permute(0, 2, 3, 1).cpu().numpy()[:, :, :, ::-1]
                rem_np = (upd_masks.view(t_len, ch, cw) > 0.5).byte().cpu().numpy()
                del ft_n, mt_n, prop_imgs, upd_masks, upd_f, pf_f, pf_b
                for i in range(t_len):
                    total_m = int(outer_masks[i].sum())
                    rem_m = int(rem_np[i].sum())
                    if total_m > 0 and (total_m - rem_m) / total_m >= 0.35:
                        upd_frames_np[i] = upd_np[i]
                        rem_masks_np[i] = rem_np[i]
            del pf_f_low, pf_b_low
        return upd_frames_np, rem_masks_np, flows_cpu

    def _compose_flow_warp(self, anchor_t, flows, start_idx, end_idx, forward=True):
        """Warp anchor_t across [start_idx..end_idx] via ONE single grid_sample using composed optical flow."""
        torch = self.torch
        # flows: (T-1, 2, H, W); forward uses pf_b (t-1 -> t), backward uses pf_f (t+1 -> t).
        _, _, ch, cw = anchor_t.shape
        ones = torch.ones((1, 1, ch, cw), device=self.device, dtype=torch.float32)
        out = {start_idx: (anchor_t, ones)}
        if start_idx == end_idx:
            return out
        gy, gx = torch.meshgrid(
            torch.arange(ch, device=self.device, dtype=torch.float32),
            torch.arange(cw, device=self.device, dtype=torch.float32),
            indexing="ij",
        )
        cum_flow = torch.zeros((1, 2, ch, cw), device=self.device, dtype=torch.float32)
        valid = ones
        step_range = range(start_idx + 1, end_idx + 1) if forward else range(start_idx - 1, end_idx - 1, -1)
        for t in step_range:
            step_f = flows[t - 1:t] if forward else flows[t:t + 1]
            step_perm = step_f.permute(0, 2, 3, 1)
            # Compose: F_{anchor -> t}(x) = step_f(x) + cum_flow(x + step_f(x))
            # Use border padding so out-of-bounds never injects black (0,0,0), and track exact in-bounds validity.
            warped_prev = self.flow_warp(cum_flow, step_perm, "bilinear", padding_mode="border")
            step_valid = self.flow_warp(valid, step_perm, "nearest", padding_mode="zeros")
            cum_flow = step_f + warped_prev
            sx = gx + cum_flow[0, 0]
            sy = gy + cum_flow[0, 1]
            in_bounds = ((sx >= 1.0) & (sx <= cw - 2.0) & (sy >= 1.0) & (sy <= ch - 2.0)).float().unsqueeze(0).unsqueeze(0)
            valid = step_valid * in_bounds
            warped_img = self.flow_warp(anchor_t, cum_flow.permute(0, 2, 3, 1), "bilinear", padding_mode="border")
            out[t] = (warped_img, valid)
        return out

    def _keyframe_flow_inpaint(self, crop_frames, core_masks, outer_masks, upd_frames_np, rem_masks_np, flows_cpu, need_start, need_end, check):
        """Inpaint sparse keyframes with Big-LaMa and rigidly warp along composed flow to eliminate jello/boiling."""
        torch = self.torch
        import torch.nn.functional as F

        t_len = len(crop_frames)
        ch, cw = crop_frames[0].shape[:2]
        masked_span = [i for i in range(need_start, need_end) if outer_masks[i].any()]
        if not masked_span:
            return [crop_frames[i] for i in range(t_len)]

        # Precompute per-step median flow inside the mask so rapid tilts/pans on smooth skies still place anchors cleanly.
        step_flow = None
        if flows_cpu is not None:
            pf_f_low, _, (ph, pw) = flows_cpu
            pf_f_np = pf_f_low.float().numpy()
            sx_f, sy_f = cw / pw, ch / ph
            step_flow = []
            for t in range(t_len - 1):
                m_lo = cv2.resize(outer_masks[t], (pw, ph), interpolation=cv2.INTER_NEAREST) != 0
                if m_lo.any():
                    dx = float(np.median(pf_f_np[t, 0][m_lo])) * sx_f
                    dy = float(np.median(pf_f_np[t, 1][m_lo])) * sy_f
                else:
                    dx = dy = 0.0
                step_flow.append((dx, dy))

        # Select adaptive anchors: sparse (~14 frames) on steady shots to eliminate jello,
        # tightening automatically on rapid camera motion, boundary-approaching warps, or sudden eruptions (e.g. fireworks).
        k_ring = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))
        anchors = [masked_span[0]]
        last_a = masked_span[0]
        prev_idx = masked_span[0]
        cum_dx = cum_dy = 0.0
        for idx in masked_span[1:-1]:
            gap = idx - last_a
            if step_flow is not None:
                for t in range(prev_idx, idx):
                    cum_dx += step_flow[t][0]
                    cum_dy += step_flow[t][1]
            union_m = (outer_masks[idx] != 0) | (outer_masks[last_a] != 0)
            ring = (cv2.dilate(union_m.astype(np.uint8), k_ring) != 0) & (~union_m)
            if ring.any():
                step_ad = cv2.absdiff(crop_frames[idx], crop_frames[prev_idx])[ring]
                cum_ad = cv2.absdiff(crop_frames[idx], crop_frames[last_a])[ring]
                step_diff = float(np.mean(step_ad))
                cum_diff = float(np.mean(cum_ad))
                cum_p90 = float(np.percentile(cum_ad, 90))
            else:
                step_diff = cum_diff = cum_p90 = 0.0
            flow_trigger = False
            if step_flow is not None and gap >= 3:
                ys_m, xs_m = np.where(outer_masks[idx] != 0)
                margin_y = min(int(ys_m.min()), ch - 1 - int(ys_m.max()))
                margin_x = min(int(xs_m.min()), cw - 1 - int(xs_m.max()))
                cum_mag = (cum_dx * cum_dx + cum_dy * cum_dy) ** 0.5
                flow_trigger = (
                    cum_mag >= 42.0
                    or abs(cum_dy) >= max(24.0, margin_y * 0.65)
                    or abs(cum_dx) >= max(24.0, margin_x * 0.65)
                )
            if (
                step_diff >= 10.0
                or gap >= 14
                or (gap >= 4 and (cum_diff >= 18.0 or cum_p90 >= 42.0))
                or flow_trigger
            ):
                anchors.append(idx)
                last_a = idx
                cum_dx = cum_dy = 0.0
            prev_idx = idx
        if masked_span[-1] != anchors[-1]:
            anchors.append(masked_span[-1])

        def _run_lama_indices(indices):
            jobs = []
            for idx in indices:
                if upd_frames_np[idx] is not None:
                    rem = rem_masks_np[idx]
                    if rem.any():
                        rem_core = cv2.dilate(rem, np.ones((5, 5), np.uint8)) & outer_masks[idx]
                        if not rem_core.any():
                            rem_core = rem
                        jobs.append((idx, upd_frames_np[idx], rem, rem_core, True))
                else:
                    jobs.append((idx, crop_frames[idx], core_masks[idx], core_masks[idx], False))
            repaired = {}
            if jobs:
                check()
                patches = self._inpaint_lama_batch([j[1] for j in jobs], [j[3] for j in jobs])
                for (idx, base, inner_m, blend_m, is_prop), patch in zip(jobs, patches):
                    rep = _soft_blend(base, patch, inner_m, blend_m) if is_prop else patch
                    repaired[idx] = _soft_blend(crop_frames[idx], rep, core_masks[idx], outer_masks[idx])
                if torch.cuda.memory_reserved() > 2_400_000_000:
                    torch.cuda.empty_cache()
            for idx in indices:
                if idx not in repaired:
                    repaired[idx] = _soft_blend(crop_frames[idx], upd_frames_np[idx], core_masks[idx], outer_masks[idx])
            return repaired

        anchor_repaired = _run_lama_indices(anchors)

        repaired_crops = [crop_frames[i] for i in range(t_len)]
        for idx, img in anchor_repaired.items():
            repaired_crops[idx] = img

        if len(masked_span) == len(anchors):
            return repaired_crops

        if flows_cpu is None:
            # Static shot (no optical flow): linearly cross-fade between nearest anchor keyframes inside the mask.
            for k in range(len(anchors) - 1):
                a0, a1 = anchors[k], anchors[k + 1]
                f0 = anchor_repaired[a0].astype(np.float32)
                f1 = anchor_repaired[a1].astype(np.float32)
                for t in range(a0 + 1, a1):
                    if not outer_masks[t].any():
                        continue
                    alpha = (t - a0) / (a1 - a0)
                    blended = np.clip(f0 * (1.0 - alpha) + f1 * alpha, 0, 255).astype(np.uint8)
                    repaired_crops[t] = _soft_blend(crop_frames[t], blended, core_masks[t], outer_masks[t])
            return repaired_crops

        # Moving shot: warp each interval's anchors using ONE-STEP composed optical flow & validity-weighted cross-fade.
        pf_f_low, pf_b_low, (ph, pw) = flows_cpu
        fallback_lama = []
        with torch.inference_mode():
            pf_f = F.interpolate(pf_f_low.to(self.device).float(), size=(ch, cw), mode="bilinear", align_corners=False)
            pf_b = F.interpolate(pf_b_low.to(self.device).float(), size=(ch, cw), mode="bilinear", align_corners=False)
            pf_f[:, 0] *= (cw / pw); pf_f[:, 1] *= (ch / ph)
            pf_b[:, 0] *= (cw / pw); pf_b[:, 1] *= (ch / ph)

            anchor_t = {
                idx: torch.as_tensor(img, device=self.device).permute(2, 0, 1).float().unsqueeze(0)
                for idx, img in anchor_repaired.items()
            }
            for k in range(len(anchors) - 1):
                a0, a1 = anchors[k], anchors[k + 1]
                if a1 - a0 <= 1:
                    continue
                check()
                fwd = self._compose_flow_warp(anchor_t[a0], pf_b, a0, a1 - 1, forward=True)
                bwd = self._compose_flow_warp(anchor_t[a1], pf_f, a1, a0 + 1, forward=False)
                for t in range(a0 + 1, a1):
                    if not outer_masks[t].any():
                        continue
                    alpha = (t - a0) / (a1 - a0)
                    fwd_img, fwd_v = fwd[t]
                    bwd_img, bwd_v = bwd[t]
                    w_fwd = (1.0 - alpha) * fwd_v
                    w_bwd = alpha * bwd_v
                    w_sum = w_fwd + w_bwd
                    valid_any = w_sum > 1e-4
                    core_t = torch.as_tensor(core_masks[t] != 0, device=self.device)
                    if bool(((~valid_any[0, 0]) & core_t).any().item()):
                        fallback_lama.append(t)
                        continue
                    # Use 100% of whichever direction stayed in-bounds; blend smoothly where both are valid.
                    fallback_blend = fwd_img * (1.0 - alpha) + bwd_img * alpha
                    pred_t = torch.where(valid_any, (fwd_img * w_fwd + bwd_img * w_bwd) / w_sum.clamp_min(1e-4), fallback_blend)
                    patch = pred_t[0].clamp(0, 255).byte().permute(1, 2, 0).cpu().numpy()
                    repaired_crops[t] = _soft_blend(crop_frames[t], patch, core_masks[t], outer_masks[t])
                del fwd, bwd
            del pf_f, pf_b, anchor_t
        if fallback_lama:
            for idx, img in _run_lama_indices(fallback_lama).items():
                repaired_crops[idx] = img
        return repaired_crops

    def inpaint_shot(self, frames, masks_bin, keep, check):
        torch = self.torch
        t_len = len(frames)
        masks_bin = _stabilize_masks(masks_bin)
        comb = np.bitwise_or.reduce(masks_bin)
        if not comb.any():
            return list(frames[keep]), 0

        h, w = comb.shape
        ys, xs = np.where(comb != 0)
        y1, y2 = max(0, int(ys.min()) - 120), min(h, int(ys.max()) + 120)
        x1, x2 = max(0, int(xs.min()) - 112), min(w, int(xs.max()) + 112)
        crop_frames = [f[y1:y2, x1:x2] for f in frames]
        k_core = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        k_ring = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        core_masks = [cv2.dilate(m[y1:y2, x1:x2], k_core) if m[y1:y2, x1:x2].any() else m[y1:y2, x1:x2] for m in masks_bin]
        outer_masks = [cv2.dilate(m, k_ring) if m.any() else m for m in core_masks]

        # Run optical flow estimation whenever unmasked frames OR background motion exist in the shot.
        has_unmasked = any(not m.any() for m in core_masks)
        has_motion = False
        if t_len >= 4 and not has_unmasked:
            unmasked_bg = (comb[y1:y2, x1:x2] == 0)
            if unmasked_bg.any():
                d1 = float(np.mean(cv2.absdiff(crop_frames[0], crop_frames[-1])[unmasked_bg]))
                d2 = float(np.mean(cv2.absdiff(crop_frames[0], crop_frames[t_len // 2])[unmasked_bg]))
                has_motion = max(d1, d2) >= 3.0
        flows_cpu = None
        if t_len >= 4 and (has_unmasked or has_motion):
            check()
            upd_frames_np, rem_masks_np, flows_cpu = self._propagate_flow(crop_frames, outer_masks, check)
            if not has_unmasked:
                # Without real unmasked frames in the shot, avoid nearest-neighbor self-warping artifacts.
                upd_frames_np = [None] * t_len
                rem_masks_np = [None] * t_len
            if torch.cuda.memory_reserved() > 1_800_000_000:
                torch.cuda.empty_cache()
        else:
            upd_frames_np = [None] * t_len
            rem_masks_np = [None] * t_len

        keep_indices = list(range(*keep.indices(t_len)))
        need_start = keep_indices[0] if keep_indices else 0
        need_end = (keep_indices[-1] + 1) if keep_indices else 0
        repaired_crops = self._keyframe_flow_inpaint(
            crop_frames, core_masks, outer_masks, upd_frames_np, rem_masks_np, flows_cpu, need_start, need_end, check
        )

        outputs = []
        altered = 0
        for idx in keep_indices:
            check()
            if not outer_masks[idx].any():
                outputs.append(frames[idx])
                continue
            blended = repaired_crops[idx]
            altered += int(np.any(blended != crop_frames[idx]))
            res = frames[idx].copy()
            res[y1:y2, x1:x2] = blended
            outputs.append(res)
        return outputs, altered


class _FastWanAttnProcessor:
    """Drop-in replacement for MiniMax-Remover AttnProcessor2_0 that computes RoPE in FP32 instead of FP64."""

    def __call__(self, attn, hidden_states, rotary_emb=None, attention_mask=None, encoder_hidden_states=None):
        import torch
        import torch.nn.functional as F

        query = attn.to_q(hidden_states)
        key = attn.to_k(hidden_states)
        value = attn.to_v(hidden_states)

        if attn.norm_q is not None:
            query = attn.norm_q(query)
        if attn.norm_k is not None:
            key = attn.norm_k(key)

        query = query.unflatten(2, (attn.heads, -1)).transpose(1, 2)
        key = key.unflatten(2, (attn.heads, -1)).transpose(1, 2)
        value = value.unflatten(2, (attn.heads, -1)).transpose(1, 2)

        if rotary_emb is not None:
            freqs = rotary_emb if rotary_emb.dtype == torch.complex64 else rotary_emb.to(torch.complex64)
            q_rot = torch.view_as_complex(query.float().unflatten(3, (-1, 2)))
            k_rot = torch.view_as_complex(key.float().unflatten(3, (-1, 2)))
            query = torch.view_as_real(q_rot * freqs).flatten(3, 4).type_as(query)
            key = torch.view_as_real(k_rot * freqs).flatten(3, 4).type_as(key)

        hidden_states = F.scaled_dot_product_attention(
            query, key, value, attn_mask=None, dropout_p=0.0, is_causal=False
        )
        hidden_states = hidden_states.transpose(1, 2).flatten(2, 3).type_as(query)
        hidden_states = attn.to_out[0](hidden_states)
        return attn.to_out[1](hidden_states)


class MiniMaxRemover:
    engine_name = "MiniMax-Remover CUDA"
    steps = 6
    max_side = 640
    max_area = 640 * 384
    pad_xy = 96

    def __init__(self):
        import torch

        if not torch.cuda.is_available():
            raise MediaError("CUDA is unavailable. This repair engine will not fall back to CPU.")
        if not minimax_installed():
            raise MediaError("MiniMax-Remover is not installed.")
        sys.path.insert(0, str(MINIMAX_DIR))
        try:
            from diffusers.models import AutoencoderKLWan
            from diffusers.schedulers import UniPCMultistepScheduler
            from transformer_minimax_remover import Transformer3DModel
        finally:
            sys.path.remove(str(MINIMAX_DIR))
        self.torch = torch
        self.device = torch.device("cuda:0")
        self.scheduler_cls = UniPCMultistepScheduler
        self.scheduler_config = UniPCMultistepScheduler.load_config(str(MINIMAX_DIR / "scheduler"))
        try:
            env_steps = int(os.getenv("QUZIMU_MINIMAX_STEPS", str(self.steps)))
            self.steps = max(4, min(20, env_steps))
        except ValueError:
            pass
        self._force_offload = os.getenv("QUZIMU_MINIMAX_OFFLOAD", "0").strip().lower() in ("1", "true", "yes")
        # Start models on CPU; keep both resident on GPU across chunks of a job when free VRAM has headroom.
        self.vae = AutoencoderKLWan.from_pretrained(str(MINIMAX_DIR / "vae"), torch_dtype=torch.float16).eval()
        self.transformer = Transformer3DModel.from_pretrained(
            str(MINIMAX_DIR / "transformer"), torch_dtype=torch.float16
        ).eval()
        self._patch_fp32_rope()
        self._vae_on_gpu = False
        self._dit_on_gpu = False
        self._latents_mean_cpu = torch.tensor(self.vae.config.latents_mean, dtype=torch.float16).view(
            1, self.vae.config.z_dim, 1, 1, 1
        )
        self._latents_inv_std_cpu = (1.0 / torch.tensor(self.vae.config.latents_std, dtype=torch.float16)).view(
            1, self.vae.config.z_dim, 1, 1, 1
        )
        self._latents_stats_gpu = None
        torch.set_float32_matmul_precision("high")

    def _patch_fp32_rope(self):
        """Avoid slow FP64 complex RoPE casts on consumer NVIDIA GPUs."""
        torch = self.torch
        rope = getattr(self.transformer, "rope", None)
        blocks = getattr(self.transformer, "blocks", None)
        if rope is None or not hasattr(rope, "freqs") or blocks is None:
            return
        if rope.freqs.dtype == torch.complex128:
            rope.freqs = rope.freqs.to(torch.complex64)
        proc = _FastWanAttnProcessor()
        for block in blocks:
            attn1 = getattr(block, "attn1", None)
            if attn1 is not None and hasattr(attn1, "processor"):
                attn1.processor = proc

    def _move_vae(self, to_gpu):
        if to_gpu and not self._vae_on_gpu:
            self.vae.to(self.device)
            self._vae_on_gpu = True
        elif not to_gpu and self._vae_on_gpu:
            self.vae.to("cpu")
            self._vae_on_gpu = False

    def _move_dit(self, to_gpu):
        if to_gpu and not self._dit_on_gpu:
            self.transformer.to(self.device)
            self._dit_on_gpu = True
        elif not to_gpu and self._dit_on_gpu:
            self.transformer.to("cpu")
            self._dit_on_gpu = False

    def _latents_stats(self):
        if self._latents_stats_gpu is None:
            self._latents_stats_gpu = (
                self._latents_mean_cpu.to(self.device),
                self._latents_inv_std_cpu.to(self.device),
            )
        return self._latents_stats_gpu

    def offload(self):
        """Release GPU weights cleanly when a repair job finishes or VRAM becomes constrained."""
        self._move_vae(False)
        self._move_dit(False)
        self._latents_stats_gpu = None
        self.torch.cuda.empty_cache()

    def _can_keep_resident(self, rw, rh, t_pad):
        if self._force_offload:
            return False
        torch = self.torch
        try:
            free_b, _ = torch.cuda.mem_get_info(0)
            free_mb = free_b / 1048576.0
        except (RuntimeError, AttributeError):
            return False
        # Account for model weights already on GPU plus PyTorch's reusable cached blocks.
        reusable_mb = max(0.0, (torch.cuda.memory_reserved(0) - torch.cuda.memory_allocated(0)) / 1048576.0)
        loaded_mb = (245.0 if self._vae_on_gpu else 0.0) + (2160.0 if self._dit_on_gpu else 0.0)
        avail_mb = free_mb + reusable_mb + loaded_mb
        est_peak_mb = 2600.0 + (rw * rh) * (t_pad / 33.0) * 0.012
        return avail_mb >= (est_peak_mb + 750.0)

    def _run_diffusion_chunk(self, imgs_np, msks_np, t_len, t_pad, rw, rh, check, keep_resident):
        torch = self.torch
        imgs_t = torch.from_numpy(imgs_np).permute(3, 0, 1, 2).unsqueeze(0).to(self.device, dtype=torch.float16) / 127.5 - 1.0
        msks_t = torch.from_numpy(msks_np).unsqueeze(0).unsqueeze(0).repeat(1, 3, 1, 1, 1).to(self.device, dtype=torch.float16)
        masked_imgs_t = imgs_t * (1.0 - msks_t)

        # Phase 1: 3D VAE encode
        if not keep_resident:
            self._move_dit(False)
        self._move_vae(True)
        latents_mean, latents_std = self._latents_stats()
        with torch.inference_mode():
            masked_latents = (self.vae.encode(masked_imgs_t).latent_dist.mode() - latents_mean) * latents_std
            masks_latents = (self.vae.encode(2.0 * msks_t - 1.0).latent_dist.mode() - latents_mean) * latents_std
        del imgs_t, msks_t, masked_imgs_t
        if not keep_resident:
            self._move_vae(False)
            torch.cuda.empty_cache()

        # Phase 2: 1.3B DiT denoising (no CFG)
        check()
        self._move_dit(True)
        scheduler = self.scheduler_cls.from_config(self.scheduler_config)
        scheduler.set_timesteps(self.steps, device=self.device)
        num_latent_frames = (t_pad - 1) // 4 + 1
        gen = torch.Generator(device=self.device).manual_seed(42)
        latents = torch.randn(
            (1, 16, num_latent_frames, rh // 8, rw // 8),
            generator=gen,
            device=self.device,
            dtype=torch.float16,
        )
        with torch.inference_mode():
            for step_t in scheduler.timesteps:
                check()
                inp = torch.cat([latents, masked_latents, masks_latents], dim=1)
                noise_pred = self.transformer(hidden_states=inp, timestep=step_t.expand(1))[0]
                latents = scheduler.step(noise_pred, step_t, latents, return_dict=False)[0]
                del inp, noise_pred
        del masked_latents, masks_latents, scheduler
        if not keep_resident:
            self._move_dit(False)
            torch.cuda.empty_cache()

        # Phase 3: 3D VAE decode
        check()
        self._move_vae(True)
        with torch.inference_mode():
            dec_latents = latents / latents_std + latents_mean
            video = self.vae.decode(dec_latents, return_dict=False)[0]
            if not torch.isfinite(video).all().item():
                raise MediaError("MiniMax-Remover produced an invalid result.")
        video_np = ((video[0, :, :t_len].clamp(-1, 1) + 1.0) * 127.5).byte().permute(1, 2, 3, 0).cpu().numpy()[:, :, :, ::-1]
        del latents, dec_latents, video
        if not keep_resident:
            self._move_vae(False)
            torch.cuda.empty_cache()
        return video_np

    def inpaint_shot(self, frames, masks_bin, keep, check):
        torch = self.torch
        t_len = len(frames)
        masks_bin = _stabilize_masks(masks_bin)
        comb = np.bitwise_or.reduce(masks_bin)
        if not comb.any():
            return list(frames[keep]), 0

        h, w = comb.shape
        ys, xs = np.where(comb != 0)
        y1 = max(0, int(ys.min()) - self.pad_xy)
        y2 = min(h, int(ys.max()) + 1 + self.pad_xy)
        x1 = max(0, int(xs.min()) - self.pad_xy)
        x2 = min(w, int(xs.max()) + 1 + self.pad_xy)
        max_h16 = (h // 16) * 16
        max_w16 = (w // 16) * 16
        ch = min(max(64, ((y2 - y1 + 15) // 16) * 16), max_h16) if max_h16 >= 64 else (y2 - y1)
        cw = min(max(64, ((x2 - x1 + 15) // 16) * 16), max_w16) if max_w16 >= 64 else (x2 - x1)
        cy, cx = (y1 + y2) // 2, (x1 + x2) // 2
        y1 = max(0, min(h - ch, cy - ch // 2))
        x1 = max(0, min(w - cw, cx - cw // 2))
        y2, x2 = y1 + ch, x1 + cw

        # Run 1:1 native resolution whenever the subtitle crop fits within MiniMax-Remover's budget.
        scale = min(1.0, self.max_side / max(ch, cw), (self.max_area / max(1, ch * cw)) ** 0.5)
        if scale < 1.0 or ch % 16 != 0 or cw % 16 != 0 or min(ch, cw) < 64:
            rh = max(64, ((round(ch * scale) + 7) // 16) * 16)
            rw = max(64, ((round(cw * scale) + 7) // 16) * 16)
            resized = (rw != cw or rh != ch)
        else:
            rw, rh = cw, ch
            resized = False

        # Keep masks crisp around text strokes/compact lines so real surrounding texture anchors 3D DiT generation.
        k_core = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        k_ring = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        core_masks = [cv2.dilate(m[y1:y2, x1:x2], k_core) if m[y1:y2, x1:x2].any() else m[y1:y2, x1:x2] for m in masks_bin]
        outer_masks = [cv2.dilate(m, k_ring) if m.any() else m for m in core_masks]

        # Wan2.1 3D causal VAE requires temporal length 4k + 1.
        pad_t = (4 - (t_len - 1) % 4) % 4
        t_pad = t_len + pad_t
        crops_rgb = []
        msks_work = []
        for f, cm in zip(frames, core_masks):
            crop = f[y1:y2, x1:x2, ::-1]
            if resized:
                crop = cv2.resize(crop, (rw, rh), interpolation=cv2.INTER_AREA)
                cm_w = cv2.resize(cm, (rw, rh), interpolation=cv2.INTER_NEAREST)
            else:
                cm_w = cm
            crops_rgb.append(crop)
            msks_work.append(cm_w)
        if pad_t:
            crops_rgb.extend([crops_rgb[-1]] * pad_t)
            msks_work.extend([msks_work[-1]] * pad_t)

        imgs_np = np.stack(crops_rgb)
        msks_np = (np.stack(msks_work) != 0).astype(np.float32)

        keep_resident = self._can_keep_resident(rw, rh, t_pad)
        try:
            check()
            video_np = self._run_diffusion_chunk(imgs_np, msks_np, t_len, t_pad, rw, rh, check, keep_resident)
        except torch.cuda.OutOfMemoryError:
            if not keep_resident:
                self.offload()
                raise
            logging.warning("MiniMax-Remover resident VRAM exceeded; falling back to phased CPU offload for this chunk.")
            self.offload()
            check()
            video_np = self._run_diffusion_chunk(imgs_np, msks_np, t_len, t_pad, rw, rh, check, keep_resident=False)
        except BaseException:
            self.offload()
            raise

        keep_indices = list(range(*keep.indices(t_len)))
        outputs = []
        altered = 0
        for idx in keep_indices:
            check()
            if not outer_masks[idx].any():
                outputs.append(frames[idx])
                continue
            patch = video_np[idx]
            if resized:
                patch = cv2.resize(patch, (cw, ch), interpolation=cv2.INTER_LANCZOS4)
            crop_orig = frames[idx][y1:y2, x1:x2]
            blended = _soft_blend(crop_orig, patch, core_masks[idx], outer_masks[idx])
            altered += int(np.any(blended != crop_orig))
            res = frames[idx].copy()
            res[y1:y2, x1:x2] = blended
            outputs.append(res)
        return outputs, altered


def _scene_inputs(cap, roi, check, adaptive_mask=None, raw_only=False):
    previous = None
    prev_hist = None
    scene = 0
    while True:
        check()
        okay, frame = cap.read()
        if not okay:
            break
        thumb = cv2.resize(frame, (48, 32), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(thumb, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [16, 8], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        if previous is not None and (
            np.mean(cv2.absdiff(thumb, previous)) > 24
            or cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL) < 0.78
        ):
            scene += 1
        previous = thumb
        prev_hist = hist
        if raw_only:
            yield (frame, None), scene
            continue
        if adaptive_mask is not None:
            yield (frame, adaptive_mask(frame)), scene
            continue
        h, w = frame.shape[:2]
        x1, y1 = int(w * roi["x"]), int(h * roi["y"])
        x2, y2 = round(w * (roi["x"] + roi["w"])), round(h * (roi["y"] + roi["h"]))
        local = detect_caption(frame[y1:y2, x1:x2])
        mask = np.zeros((h, w), np.uint8)
        mask[y1:y2, x1:x2] = local
        yield (frame, mask), scene


def _crop(masks):
    x, y, width, height = cv2.boundingRect(masks)
    h, w = masks.shape
    # Preserve context around a narrow caption without shrinking the full frame.
    crop_w = min(w, max(width + 44, round(width * 1.38), 180))
    crop_h = min(h, max(height + 48, round(height * 2.2), round(crop_w / 1.8)))
    crop_w = min(w, max(crop_w, round(crop_h * 1.8)))
    x0 = max(0, min(w - crop_w, x + (width - crop_w) // 2))
    y0 = max(0, min(h - crop_h, y + (height - crop_h) // 2))
    return np.s_[y0:y0 + crop_h, x0:x0 + crop_w]


def _probe_color(path):
    exe = tool("ffprobe")
    if not exe:
        return {}
    try:
        result = subprocess.run(
            [
                exe, "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
                "-show_entries", "stream=color_space,color_primaries,color_transfer,color_range",
                "-of", "json", str(path),
            ],
            check=True, capture_output=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        streams = json.loads(result.stdout).get("streams") or []
        if not streams:
            return {}
        return {k: v for k, v in streams[0].items() if v and v != "unknown"}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return {}


def _color_encode_args(color):
    cs = color.get("color_space")
    if cs == "bt709":
        matrix = "bt709"
    elif cs in ("smpte170m", "bt470bg"):
        matrix = "bt601"
    else:
        return []
    out_range = "pc" if color.get("color_range") == "pc" else "tv"
    vf = f"scale=in_range=full:out_range={out_range}:out_color_matrix={matrix}"
    setparams = [f"colorspace={cs}", f"range={out_range}"]
    args = ["-colorspace", cs, "-color_range", out_range]
    if color.get("color_primaries") in ("bt709", "smpte170m", "bt470bg", "bt2020"):
        setparams.append(f"color_primaries={color['color_primaries']}")
        args.extend(["-color_primaries", color["color_primaries"]])
    if color.get("color_transfer") in ("bt709", "smpte170m", "bt470bg", "iec61966-2-1", "arib-std-b67", "smpte2084"):
        setparams.append(f"color_trc={color['color_transfer']}")
        args.extend(["-color_trc", color["color_transfer"]])
    return ["-vf", f"{vf},setparams={':'.join(setparams)}", *args]


class _FFmpegFrameReader:
    def __init__(self, stdout, width, height):
        self.stdout = stdout
        self.width = width
        self.height = height
        self.frame_bytes = width * height * 3

    def read(self):
        chunks = []
        remaining = self.frame_bytes
        while remaining > 0:
            data = self.stdout.read(remaining)
            if not data:
                return False, None
            chunks.append(data)
            remaining -= len(data)
        buf = chunks[0] if len(chunks) == 1 else b"".join(chunks)
        frame = np.frombuffer(buf, np.uint8).reshape(self.height, self.width, 3).copy()
        return True, frame


class _RepairSlot:
    """Thread-isolated GPU model + OCR detector slot so concurrent repair jobs never collide."""
    def __init__(self):
        self.model = None
        self.detector = None

    def load_model(self):
        if self.model is None:
            self.model = MiniMaxRemover() if minimax_installed() else ProPainter()
        return self.model

    def load_detector(self):
        if self.detector is None:
            self.detector = SubtitleDetector()
        return self.detector


class RepairEngine:
    def __init__(self, gpu_budget=None):
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._idle_slots = []
        self._active_gpu = 0
        self._gpu_budget = gpu_budget or (lambda: (1, True))

    def set_gpu_budget(self, fn):
        with self._lock:
            self._gpu_budget = fn
            self._cond.notify_all()

    @property
    def active_gpu(self):
        with self._lock:
            return self._active_gpu

    def _can_admit_gpu(self, max_slots, auto_mode):
        if self._active_gpu == 0:
            return True
        if self._active_gpu >= max_slots:
            return False
        if not auto_mode:
            return True
        # In auto mode, admit an additional concurrent GPU slot only when live free VRAM has headroom.
        info = cuda_status()
        free_mb = info.get("free_mb", 0)
        return free_mb >= VRAM_PER_EXTRA_SLOT_MB

    @contextmanager
    def _acquire_gpu_slot(self, check):
        slot = None
        with self._cond:
            while True:
                check()
                max_slots, auto_mode = self._gpu_budget()
                max_slots = max(1, int(max_slots))
                if self._can_admit_gpu(max_slots, auto_mode):
                    self._active_gpu += 1
                    slot = self._idle_slots.pop() if self._idle_slots else _RepairSlot()
                    break
                self._cond.wait(timeout=0.25)
        try:
            yield slot
        finally:
            if slot is not None and slot.model is not None:
                try:
                    if hasattr(slot.model, "offload"):
                        slot.model.offload()
                    else:
                        slot.model.torch.cuda.empty_cache()
                except Exception:
                    pass
            with self._cond:
                self._active_gpu = max(0, self._active_gpu - 1)
                if slot is not None:
                    self._idle_slots.append(slot)
                self._cond.notify_all()

    def run(self, source, destination, options, check, progress):
        # Phase 1 (CPU prep): probe & validate input metadata without occupying a GPU slot.
        src = probe(source)
        color = _probe_color(source)
        ffmpeg = tool("ffmpeg")
        if not ffmpeg:
            raise MediaError("FFmpeg is not installed. Run tools/setup.ps1.")
        cap = cv2.VideoCapture(str(source), cv2.CAP_FFMPEG)
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            if not cap.isOpened() or not 1 <= fps <= 120 or min(width, height) < 32 or width % 2 or height % 2:
                raise MediaError("Use a readable MP4 with even dimensions and a supported frame rate.")
            estimated = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        finally:
            cap.release()
        log = destination.with_name(destination.name + ".encode.log")
        engine_name = "MiniMax-Remover CUDA" if minimax_installed() else "ProPainter + Big-LaMa CUDA"
        try:
            dec_cmd = [
                ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file,pipe",
                "-i", str(source), "-map", "0:V:0", "-fps_mode", "passthrough",
                "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1",
            ]
            enc_cmd = [
                ffmpeg, "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                "-video_size", f"{width}x{height}", "-framerate", str(fps), "-i", "pipe:0",
                "-protocol_whitelist", "file", "-i", str(source), "-map", "0:v:0", "-map", "1:a:0?",
                *_color_encode_args(color),
                *h264_encode_args(width, height, crf=17, preset="fast"),
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(destination),
            ]
            with log.open("wb") as errors, media_process(
                enc_cmd, stdin=subprocess.PIPE, stderr=errors, stdout=subprocess.DEVNULL,
            ) as proc:
                # Phase 2 (GPU inference): hold a GPU slot only during OCR + inpainting; release immediately after last frame!
                with self._acquire_gpu_slot(check) as slot:
                    with media_process(
                        dec_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    ) as dec_proc:
                        try:
                            reader = _FFmpegFrameReader(dec_proc.stdout, width, height)
                            self._encode(slot, reader, proc, estimated, options, check, progress, width, height)
                            proc.stdin.close()
                            if slot.model is not None:
                                engine_name = getattr(slot.model, "engine_name", engine_name)
                        except BrokenPipeError:
                            raise MediaError("FFmpeg stopped writing the repair result.") from None
                # Phase 3 (CPU finalize, GPU slot already released for next queued video!):
                if wait_for_process(proc, 60, check, "FFmpeg timed out while finalizing the MP4."):
                    raise MediaError("FFmpeg could not encode the repair result.")
            info = validate_media(destination, check)
            if (info["width"], info["height"]) != (width, height) or (src["audio"] and not info["audio"]):
                raise MediaError("The result did not preserve video dimensions or audio.")
            if abs(info["duration"] - src["duration"]) > max(.3, 3 / fps):
                raise MediaError("Video timing changed. This version does not support this frame timing.")
            info["engine"] = engine_name
            return info
        finally:
            log.unlink(missing_ok=True)

    def _encode(self, slot, cap, proc, estimated, options, check, progress, width, height):
        written = altered = 0
        auto = bool(options.get("auto"))
        regions = options.get("regions")
        detector = None
        if auto or regions:
            detector = slot.load_detector()
            if auto:
                detector.reset_auto_state()
        channel_count = 2 if auto else (len(regions) if regions else 1)
        use_minimax = minimax_installed()
        win_core, win_overlap = (33, 4) if use_minimax else (36, 6)
        for chunk, core in windows(
            _scene_inputs(cap, options.get("roi", ROI), check, None, raw_only=(auto or bool(regions))),
            core=win_core,
            overlap=win_overlap,
        ):
            frames, masks = zip(*(pair[0] for pair in chunk))
            if auto:
                masks = detector.auto_masks(frames, check)
            elif regions:
                masks = detector.region_masks(frames, regions, check)
            working = list(frames)
            active = np.bitwise_or.reduce(masks[core])
            for index in range(channel_count):
                bit = 1 << index
                if not (active & bit).any():
                    continue
                check()
                model = slot.load_model()
                masks_bin = [((m & bit) != 0).astype(np.uint8) for m in masks]
                repaired_core, delta = model.inpaint_shot(working, masks_bin, core, check)
                altered += delta
                start = core.start or 0
                for offset, frame in enumerate(repaired_core):
                    working[start + offset] = frame
            for frame in working[core]:
                check()
                if frame.shape != (height, width, 3):
                    raise MediaError("Video dimensions changed during decoding.")
                proc.stdin.write(frame.tobytes())
                written += 1
            progress(min(.94, written / estimated))
        if not altered:
            if auto:
                raise MediaError("No reliable subtitle was found automatically. Switch to manual region selection if needed.")
            raise MediaError("No reliable bright caption mask was found. Adjust the region or use a different sample.")
        if written < max(1, estimated - 3):
            logging.info("Decoded %d frames; container estimated %d", written, estimated)
