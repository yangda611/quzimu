import subprocess
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from quzimu.media import MediaError, normalize_link, playback_format, probe, tool, validate_media
from quzimu.repair import ROOT, composite, detect_caption, windows


class MediaTests(unittest.TestCase):
    def test_tiktok_links_are_narrowly_scoped(self):
        self.assertEqual(
            normalize_link("https://www.tiktok.com/@someone/video/123456789?utm_source=x"),
            "https://www.tiktok.com/@someone/video/123456789",
        )
        self.assertEqual(normalize_link("https://vm.tiktok.com/ZTest/?x=1"), "https://vm.tiktok.com/ZTest/")
        for url in (
            "http://www.tiktok.com/@a/video/123456",
            "https://www.tiktok.com.evil.test/@a/video/123456",
            "https://www.tiktok.com@127.0.0.1/@a/video/123456",
            "https://www.tiktok.com:12345/@a/video/123456",
            "https://www.tiktok.com/@a",
            "https://www.tiktok.com/@a/photo/123456",
        ):
            with self.subTest(url=url), self.assertRaises(MediaError):
                normalize_link(url)

    def test_only_eligible_playback_stream_is_chosen(self):
        best = {"format_id": "play", "format_note": "", "ext": "mp4", "acodec": "aac", "vcodec": "h264", "height": 720, "url": "https://example.test/a"}
        bigger = dict(best, format_id="download", format_note="watermarked", height=1080)
        self.assertEqual(playback_format([best, bigger])["format_id"], "play")
        with self.assertRaises(MediaError):
            playback_format([bigger])

    def test_overlap_covers_each_frame_once_and_stops_at_cut(self):
        sequence = [(index, 0 if index < 10 else 1) for index in range(18)]
        bounded = list(windows(sequence, core=5, overlap=2))
        self.assertEqual([i for chunk, indexes in bounded for i, _ in chunk[indexes]], list(range(18)))
        self.assertTrue(all(len(chunk) <= 9 for chunk, _ in bounded))
        self.assertTrue(all(len({scene for _, scene in chunk}) == 1 for chunk, _ in bounded))
        self.assertEqual([n for n, _ in bounded[1][0]], list(range(3, 10)))

    def test_unmasked_pixels_do_not_change_before_encode(self):
        original = np.full((5, 6, 3), 30, np.uint8)
        patch = np.full_like(original, 200)
        mask = np.zeros((5, 6), np.uint8)
        mask[2, 3] = 1
        result = composite(original, patch, mask)
        self.assertEqual(result[2, 3].tolist(), [200] * 3)
        np.testing.assert_array_equal(result[mask == 0], original[mask == 0])

    def test_detector_finds_text_not_blank_or_an_entire_stripe(self):
        frame = np.full((110, 300, 3), 82, np.uint8)
        self.assertFalse(detect_caption(frame).any())
        cv2.putText(frame, "CAPTION FIVE", (45, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (8, 8, 8), 5)
        cv2.putText(frame, "CAPTION FIVE", (45, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (250, 250, 250), 2)
        mask = detect_caption(frame)
        self.assertGreater(np.count_nonzero(mask), 300)
        self.assertLess(np.count_nonzero(mask), frame.shape[0] * frame.shape[1] // 4)
        self.assertFalse(mask[:32].any())

    def test_caption_mask_covers_dark_outline_and_antialiasing(self):
        clean = np.full((158, 268, 3), 82, np.uint8)
        frame = clean.copy()
        for width, value in ((5, 11), (2, 247)):
            cv2.putText(frame, "SAMPLE CAPTION", (21, 90), cv2.FONT_HERSHEY_SIMPLEX, .78,
                        (value,) * 3, width, cv2.LINE_AA)
        changed = np.any(frame != clean, axis=2)
        detected = detect_caption(frame).astype(bool)
        self.assertGreater(np.count_nonzero(detected & changed) / np.count_nonzero(changed), .97)
        self.assertGreater(np.count_nonzero(detected & changed) / np.count_nonzero(detected), .78)

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_seed_follows_wide_wrapped_subtitles_but_leaves_logo_and_blank_frames(self):
        from quzimu.repair import SubtitleDetector

        detector = SubtitleDetector()
        blank = np.full((480, 320, 3), 82, np.uint8)

        def caption(frame, text, baseline, scale=.65):
            w, _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)[0]
            for thickness, value in ((4, 10), (2, 248)):
                cv2.putText(frame, text, ((320 - w) // 2, baseline), cv2.FONT_HERSHEY_SIMPLEX,
                            scale, (value,) * 3, thickness, cv2.LINE_AA)

        logo = blank.copy()
        caption(logo, "KEEP THIS TITLE", 240)
        full = logo.copy()
        caption(full, "THIS IS A MUCH LONGER LINE", 330)
        caption(full, "WRAPPED SECOND LINE", 357)
        seed = {"x": .39, "y": .645, "w": .22, "h": .052}
        selected = detector.mask(full, [seed]) != 0
        truth = np.any(full != logo, axis=2)
        for y in (slice(305, 335), slice(335, 365)):
            self.assertGreater(np.count_nonzero(selected[y] & truth[y]) / np.count_nonzero(truth[y]), .85)
        self.assertFalse(selected[:250].any())
        self.assertFalse(detector.mask(logo, [seed]).any())
        self.assertFalse(detector.mask(blank, [seed]).any())

        both = detector.mask(full, [seed, {"x": .30, "y": .45, "w": .40, "h": .06}])
        self.assertTrue((both[305:365] & 1).any())
        self.assertTrue((both[215:244] & 2).any())
        self.assertFalse((both[215:244] & 1).any())

        nearby_title = blank.copy()
        caption(nearby_title, "OTHER TEXT", 303)
        self.assertFalse(detector.mask(nearby_title, [seed]).any())
        long_with_title = nearby_title.copy()
        caption(long_with_title, "THIS IS A MUCH LONGER LINE", 330)
        guarded = detector.mask(long_with_title, [seed])
        self.assertFalse(guarded[:307].any())
        self.assertTrue(guarded[310:335].any())

        offset = blank.copy()
        for thickness, value in ((4, 10), (2, 248)):
            cv2.putText(offset, "KEEP", (52, 311), cv2.FONT_HERSHEY_SIMPLEX,
                        .65, (value,) * 3, thickness, cv2.LINE_AA)
        distractor = np.any(offset != blank, axis=2)
        caption(offset, "THIS IS A LONGER LINE", 330)
        self.assertFalse((detector.mask(offset, [seed]) & distractor).any())

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_seed_follows_three_centered_lines(self):
        from quzimu.repair import SubtitleDetector

        frame = np.full((1280, 720, 3), 82, np.uint8)
        clean = frame.copy()
        for text, y in (("TOP LINE", 910), ("MIDDLE LINE", 955), ("BOTTOM LINE", 1000)):
            w = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.15, 2)[0][0]
            for thickness, value in ((4, 10), (2, 248)):
                cv2.putText(frame, text, ((720 - w) // 2, y), cv2.FONT_HERSHEY_SIMPLEX,
                            1.15, (value,) * 3, thickness, cv2.LINE_AA)
        region = {"x": 260/720, "y": 970/1280, "w": 200/720, "h": 36/1280}
        mask = SubtitleDetector().mask(frame, [region]) != 0
        truth = np.any(frame != clean, axis=2)
        for y in (910, 955, 1000):
            row = slice(y - 32, y + 6)
            self.assertGreater(np.count_nonzero(mask[row] & truth[row]) / np.count_nonzero(truth[row]), .90)

    def test_dense_detected_letters_are_not_discarded_as_an_entire_band(self):
        frame = np.full((35, 180, 3), 82, np.uint8)
        for y in (11, 29):
            cv2.putText(frame, "ABCDABCD", (1, y), cv2.FONT_HERSHEY_SIMPLEX, .80,
                        (248,) * 3, 3, cv2.LINE_AA)
        mask = detect_caption(frame, located=True)
        self.assertGreater(np.count_nonzero(mask), 300)
        self.assertFalse(detect_caption(np.full_like(frame, 248), located=True).any())

    def test_located_detector_handles_colored_and_dark_subtitles(self):
        for bg, outline, fill in (
            ((90, 90, 90), (10, 10, 10), (40, 225, 250)),   # yellow with dark outline
            ((90, 90, 90), (10, 10, 10), (250, 90, 40)),    # blue with dark outline
            ((230, 230, 230), None, (25, 25, 25)),          # dark text on light background
        ):
            clean = np.full((90, 260, 3), bg, np.uint8)
            frame = clean.copy()
            if outline is not None:
                cv2.putText(frame, "TEST SUB", (20, 58), cv2.FONT_HERSHEY_SIMPLEX, .95, outline, 5, cv2.LINE_AA)
            cv2.putText(frame, "TEST SUB", (20, 58), cv2.FONT_HERSHEY_SIMPLEX, .95, fill, 2, cv2.LINE_AA)
            changed = np.any(frame != clean, axis=2)
            detected = detect_caption(frame, located=True, line_height=24).astype(bool)
            self.assertGreater(np.count_nonzero(detected & changed) / np.count_nonzero(changed), .95)

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_giant_graphic_is_not_masked_as_subtitle(self):
        from quzimu.repair import SubtitleDetector

        frame = np.full((576, 768, 3), 210, np.uint8)
        cv2.putText(frame, "BIG", (120, 500), cv2.FONT_HERSHEY_SIMPLEX, 6.5, (20, 20, 20), 22, cv2.LINE_AA)
        region = {"x": .15, "y": .62, "w": .70, "h": .11}
        mask = SubtitleDetector().mask(frame, [region])
        self.assertLess(np.count_nonzero(mask), frame.shape[0] * frame.shape[1] * .05)

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_located_detector_covers_translucent_subtitle_pill(self):
        from quzimu.repair import SubtitleDetector

        frame = np.full((720, 1280, 3), 170, np.uint8)
        text = "SAMPLE SUBTITLE LINE"
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)
        tx, ty = (1280 - tw) // 2, 594
        px1, py1, px2, py2 = tx - 22, ty - th - 18, tx + tw + 22, ty + 20
        # Draw a semi-transparent dark subtitle pill behind white text.
        overlay = frame.copy()
        cv2.rectangle(overlay, (px1, py1), (px2, py2), (0, 0, 0), -1)
        frame = cv2.addWeighted(overlay, 0.50, frame, 0.50, 0)
        cv2.putText(frame, text, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (250, 250, 250), 2, cv2.LINE_AA)
        region = {"x": .25, "y": .73, "w": .50, "h": .14}
        mask = SubtitleDetector().mask(frame, [region]) != 0
        # The mask must cover the entire translucent pill so inpainting does not recreate a dark bar.
        self.assertGreater(np.count_nonzero(mask[py1:py2, px1:px2]) / ((py2 - py1) * (px2 - px1)), .98)

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_auto_mode_tracks_shifting_subtitles_and_ignores_transient_noise(self):
        from quzimu.repair import SubtitleDetector

        detector = SubtitleDetector()
        frames = []
        for idx in range(12):
            frame = np.full((720, 1280, 3), 88, np.uint8)
            # Persistent centered subtitle that shifts vertically halfway through the clip.
            baseline = 600 if idx < 6 else 490
            text = "CONTINUOUS SUBTITLE"
            (tw, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)
            for thickness, value in ((5, 10), (2, 248)):
                cv2.putText(frame, text, ((1280 - tw) // 2, baseline), cv2.FONT_HERSHEY_SIMPLEX,
                            1.0, (value,) * 3, thickness, cv2.LINE_AA)
            # Moving off-center background sign that shifts every frame (must NOT be masked).
            cv2.putText(frame, "SIGN", (80 + idx * 14, 340), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (240, 240, 240), 2, cv2.LINE_AA)
            frames.append(frame)
        masks = detector.auto_masks(frames, lambda: None)
        self.assertEqual(len(masks), 12)
        self.assertTrue((masks[2][565:615] & 2).any())
        self.assertTrue((masks[9][455:505] & 2).any())
        self.assertFalse(any(m[300:360, 50:300].any() for m in masks))

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_auto_mode_covers_two_line_upper_third_caption_in_single_channel(self):
        from quzimu.repair import SubtitleDetector

        detector = SubtitleDetector()
        frames = []
        for _ in range(8):
            frame = np.full((720, 1280, 3), (45, 50, 150), np.uint8)
            for text, baseline in (("reminder that China will look", 136), ("like this in 2 months", 174)):
                (tw, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.95, 2)
                cv2.putText(frame, text, ((1280 - tw) // 2, baseline), cv2.FONT_HERSHEY_SIMPLEX,
                            0.95, (250, 250, 250), 2, cv2.LINE_AA)
            frames.append(frame)
        masks = detector.auto_masks(frames, lambda: None)
        self.assertEqual(len(masks), 8)
        # Both lines (cy~0.175 and cy~0.23) must be masked in the same upper channel (bit 1).
        self.assertTrue((masks[3][112:142, 420:860] & 1).any())
        self.assertTrue((masks[3][150:182, 480:800] & 1).any())
        self.assertFalse((masks[3][112:182] & 2).any())

    def test_color_encode_args_preserves_bt709_and_skips_unknown(self):
        from quzimu.repair import _color_encode_args

        self.assertEqual(_color_encode_args({}), [])
        args = _color_encode_args({
            "color_space": "bt709",
            "color_primaries": "bt709",
            "color_transfer": "bt709",
            "color_range": "tv",
        })
        self.assertIn(
            "scale=in_range=full:out_range=tv:out_color_matrix=bt709,setparams=colorspace=bt709:range=tv:color_primaries=bt709:color_trc=bt709",
            args,
        )
        self.assertIn("-colorspace", args)
        self.assertIn("bt709", args)

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_region_masks_matches_onset_offset_boundaries_with_stride_sampling(self):
        from quzimu.repair import SubtitleDetector

        detector = SubtitleDetector()
        frames = []
        for idx in range(10):
            frame = np.full((720, 1280, 3), 85, np.uint8)
            if 2 <= idx <= 7:
                text = "FIRST LINE" if idx <= 4 else "SECOND CHANGED SUBTITLE"
                (tw, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)
                for thickness, value in ((5, 10), (2, 248)):
                    cv2.putText(frame, text, ((1280 - tw) // 2, 600), cv2.FONT_HERSHEY_SIMPLEX,
                                1.0, (value,) * 3, thickness, cv2.LINE_AA)
            frames.append(frame)
        region = [{"x": .15, "y": .75, "w": .70, "h": .15}]
        masks = detector.region_masks(frames, region, lambda: None)
        self.assertEqual(len(masks), 10)
        for idx in (0, 1, 8, 9):
            self.assertFalse(masks[idx].any(), f"Frame {idx} should be unmasked")
        for idx in range(2, 8):
            self.assertTrue(masks[idx].any(), f"Frame {idx} should be masked")
        # Frame 5 has wider text than frame 4; verify exact boundary change was detected.
        self.assertGreater(np.count_nonzero(masks[5]), np.count_nonzero(masks[4]) * 1.3)

    def test_h264_encode_args_respects_min_dimensions_and_env_disable(self):
        import os
        from unittest.mock import patch
        from quzimu.media import h264_encode_args

        self.assertIn("libx264", h264_encode_args(128, 128))
        with patch.dict(os.environ, {"QUZIMU_NVENC": "0"}):
            self.assertIn("libx264", h264_encode_args(1280, 720))

    def test_ocr_input_size_adapts_any_aspect_ratio_within_budget(self):
        from quzimu.repair import _ocr_input_size

        max_area = 768 * 448
        cases = (
            (1920, 1080, 768),
            (1280, 720, 768),
            (720, 1280, 768),
            (1080, 1920, 768),
            (1080, 1080, 768),
            (1080, 1350, 768),
            (2560, 1080, 768),
            (3840, 2160, 768),
            (2160, 3840, 768),
            (1080, 1200, 960),
            (1920, 200, 960),
            (160, 90, 768),
            (32, 32, 768),
            (32, 1920, 768),
            (1920, 32, 960),
        )
        for width, height, max_w in cases:
            with self.subTest(width=width, height=height, max_w=max_w):
                dw, dh = _ocr_input_size(width, height, max_w=max_w, max_h=768, max_area=max_area)
                self.assertEqual(dw % 32, 0)
                self.assertEqual(dh % 32, 0)
                self.assertGreaterEqual(dw, 64)
                self.assertGreaterEqual(dh, 64)
                self.assertLessEqual(dw, max_w)
                self.assertLessEqual(dh, 768)
                self.assertLessEqual(dw * dh, max_area)
        # Verify 9:16 portrait is scaled proportionally rather than squashed to ~1:1.
        self.assertEqual(_ocr_input_size(720, 1280, max_w=768), (448, 768))
        self.assertEqual(_ocr_input_size(1080, 1920, max_w=768), (448, 768))
        self.assertEqual(_ocr_input_size(1280, 720, max_w=768), (768, 448))
        self.assertEqual(_ocr_input_size(1080, 1080, max_w=768), (576, 576))

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_auto_mode_handles_portrait_and_square_videos(self):
        from quzimu.repair import SubtitleDetector

        detector = SubtitleDetector()
        for width, height, baseline in ((720, 1280, 960), (1080, 1080, 860)):
            detector.reset_auto_state()
            frames = []
            for _ in range(6):
                frame = np.full((height, width, 3), 82, np.uint8)
                text = "PORTRAIT CAPTION"
                (tw, _), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.0, 2)
                for thickness, value in ((5, 10), (2, 248)):
                    cv2.putText(frame, text, ((width - tw) // 2, baseline), cv2.FONT_HERSHEY_SIMPLEX,
                                1.0, (value,) * 3, thickness, cv2.LINE_AA)
                frames.append(frame)
            masks = detector.auto_masks(frames, lambda: None)
            self.assertEqual(len(masks), 6)
            self.assertTrue((masks[2][baseline - 40:baseline + 15] & 2).any())

    @unittest.skipUnless((ROOT / ".runtime/ocr/ch_PP-OCRv4_det_mobile.onnx").is_file(), "OCR model is not installed")
    def test_server_ocr_falls_back_to_mobile_on_runtime_error(self):
        from quzimu.repair import SubtitleDetector

        class FailingSession:
            def run(self, *_args, **_kwargs):
                raise RuntimeError("simulated CUDA arena OOM")

        detector = SubtitleDetector.__new__(SubtitleDetector)
        detector.ort_sess = FailingSession()
        detector.ort_input = "x"
        detector.net = None
        detector.is_server = True
        detector._auto_bands = []
        frame = np.full((480, 320, 3), 82, np.uint8)
        cv2.putText(frame, "FALLBACK", (55, 320), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (10, 10, 10), 5, cv2.LINE_AA)
        cv2.putText(frame, "FALLBACK", (55, 320), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (248, 248, 248), 2, cv2.LINE_AA)
        lines = detector._lines(frame, 0, 480, max_w=768)
        self.assertTrue(lines)

    @unittest.skipUnless(tool("ffmpeg") and tool("ffprobe"), "FFmpeg tools are not installed")
    def test_faststart_mp4_with_truncated_samples_is_not_published(self):
        with tempfile.TemporaryDirectory() as temp:
            complete = Path(temp) / "complete.mp4"
            truncated = Path(temp) / "truncated.mp4"
            subprocess.run([tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=128x128:r=15",
                            "-t", "2", "-c:v", "libx264", "-movflags", "+faststart", str(complete)],
                           check=True)
            data = complete.read_bytes()
            truncated.write_bytes(data[:len(data) // 2])
            self.assertEqual(probe(truncated)["duration"], 2.0)
            self.assertEqual(validate_media(complete)["duration"], 2.0)
            with self.assertRaises(MediaError):
                validate_media(truncated)


if __name__ == "__main__":
    unittest.main()
