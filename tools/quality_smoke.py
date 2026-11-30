import argparse
import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from quzimu.media import probe, tool
from quzimu.repair import RepairEngine


def synthetic():
    w, h, fps = 320, 480, 12
    x, y = np.meshgrid(np.arange(w), np.arange(h))
    overlay = np.zeros((h, w), np.uint8)
    cv2.putText(overlay, "SAMPLE CAPTION", (47, 388), cv2.FONT_HERSHEY_SIMPLEX, .78, 255, 5, cv2.LINE_AA)
    clean, burned = [], []
    for t in range(24):
        drift = t if t < 12 else t - 12
        base = 79 + 19 * np.sin((x + 4 * drift) / 19) + 14 * np.cos((y - drift) / 16)
        color = (1.25, .9, .8) if t < 12 else (.52, 1.86, 2.09)
        image = np.stack([np.clip(base * scale, 0, 255) for scale in color], axis=-1).astype(np.uint8)
        cv2.circle(image, (48 + 12 * drift, 400), 30, (120, 78, 110), -1, cv2.LINE_AA)
        stamped = image.copy()
        cv2.putText(stamped, "SAMPLE CAPTION", (47, 388), cv2.FONT_HERSHEY_SIMPLEX, .78, (11,) * 3, 5, cv2.LINE_AA)
        cv2.putText(stamped, "SAMPLE CAPTION", (47, 388), cv2.FONT_HERSHEY_SIMPLEX, .78, (247,) * 3, 2, cv2.LINE_AA)
        clean.append(image)
        burned.append(stamped)
    return fps, clean, burned, cv2.dilate(overlay, np.ones((7, 7), np.uint8)) > 0


def encode(path, frames, fps):
    height, width = frames[0].shape[:2]
    subprocess.run(
        [tool("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
         "-s", f"{width}x{height}", "-r", str(fps), "-i", "pipe:0",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-c:a", "aac",
         "-shortest", "-movflags", "+faststart", str(path)],
        input=b"".join(frame.tobytes() for frame in frames), check=True,
    )


def read(path):
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    out = []
    try:
        while True:
            okay, frame = cap.read()
            if not okay:
                return np.array(out, dtype=np.float32)
            out.append(frame)
    finally:
        cap.release()


def measure(reference, comparison, mask):
    if reference.shape != comparison.shape or len(reference) < 2:
        raise ValueError("Reference and comparison must decode to the same frames.")
    error = comparison - reference
    delta_error = np.diff(error, axis=0)
    return {
        "in_region_mae": round(float(np.abs(error[:, mask]).mean()), 2),
        "outside_region_mae": round(float(np.abs(error[:, ~mask]).mean()), 2),
        "in_region_delta_error": round(float(np.abs(delta_error[:, mask]).mean()), 2),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, default=Path(".runtime/quality"))
    parser.add_argument("--fixture-only", action="store_true")
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    folder = args.directory.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    clean_file, source_file, output_file = [folder / f"{stem}.mp4" for stem in ("clean", "hard-subtitles", "cuda-repaired")]
    fps, clean, burned, mask = synthetic()
    encode(clean_file, clean, fps)
    encode(source_file, burned, fps)
    if args.fixture_only:
        print(source_file)
        return
    start = time.perf_counter()
    if args.candidate:
        output_file = args.candidate.resolve()
        info = probe(output_file)
    else:
        import torch

        torch.cuda.reset_peak_memory_stats()
        info = RepairEngine().run(source_file, output_file, {}, lambda: None, lambda _: None)
        info["seconds"] = round(time.perf_counter() - start, 2)
        info["cuda_peak_allocated_mib"] = round(torch.cuda.max_memory_allocated() / 1024**2, 1)
    reference = read(clean_file)
    report = {
        "frames": len(reference), "media": info,
        "burned": measure(reference, read(source_file), mask),
        "repaired": measure(reference, read(output_file), mask),
    }
    print(json.dumps(report, indent=2))
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
