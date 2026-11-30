# Adaptive Subtitle Regions Implementation Plan

**Goal:** Let a small box identify a subtitle track without clipping longer lines or requiring time ranges; allow multiple independent boxes per job.

**Architecture:** A local PP-OCR text detector locates lines around the selected bands on every frame. Geometric association and a fine character mask feed the existing STTN CUDA worker; only regions with current-frame evidence are reconstructed, with separate crops for separated targets.

**Constraints:** No external inference, time input, or queue-concurrency changes. Preserve legacy queued jobs and ignore unanchored labels. Bound region count to six.

- [x] Verify failing detection tests for wide and wrapped captions, unrelated text, and no-caption frames.
- [x] Implement a pinned local detector, anchored association, and per-frame mask selection. Preserve the legacy `roi` mode.
- [x] Verify failing API test for `regions`; validate, persist, and forward the array without breaking `roi`.
- [x] Verify browser regression for adding and switching picks, then update the region editor and submission.
- [x] Run the suite, a CUDA sample with subtitle growth/disappearance, and a browser run in a separate server; verify the updated service.
