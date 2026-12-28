# Two-Camera + SMPL Session Summary (2026-12-23)

This note records aggregate, non-personal results and pipeline updates from the 2026-12-23 two-camera squat capture session. Raw recordings, calibration images, SMPL model weights/meshes, unblurred videos, and exhibition banners are intentionally kept **outside Git**. Face-blurred (anonymized, audio-stripped) side-by-side comparison videos are linked below.

> **Honesty & Scale Caveats**
> - **Provisional scale (`*`):** The printed checkerboard square size has not yet been verified with a ruler; a `70.0 mm` placeholder was used. Multiply every metric length (`cm*`, `mm*`) by `(actual_square_mm / 70.0)`. Scale-free quantities (rep counts, pixel residuals, percentages, rotation angles) are unaffected.
> - **Not clinical or ground-truth accuracy:** No independent vertical-ruler marker readings exist for this session. Reprojection errors, bone CV%, and SMPL fit residuals reflect internal geometric consistency only (`residual_is_accuracy: false`, `model_output_is_measurement: false`).
> - **Audio sync caveat:** Real takes use a **clap (audio sync)** cross-checked with motion correlation, **not** torch flashes. `exposure_alignment_verified` remains `false` because audio latency, sound travel, drift, and rolling shutter are not exposure-certified.

## Pipeline & Convention Changes in This Branch

1. **Native clap/audio sync (`backend/rvectr/pipeline.py`):**
   - Added `"clap"` / `"audio"` support in `_sync()` using `media.decode_audio` and `sync.estimate_audio_offset`.
   - Records `status: "audio_clap"`, `drift_checked: false`, and skips the flash-only `require_end` guard when `sync.method` is `"clap"` / `"audio"`.
2. **Optional SMPL gender selection (`backend/rvectr/fitting.py`):**
   - Added optional `gender="neutral"` keyword argument to `_load_model()` and `fit_smpl()` supporting `"neutral"`, `"male"`, and `"female"` (backwards-compatible default: `"neutral"`).
   - Reports `"gender_model": str(gender).lower()` in `fit_report.json`.
3. **Documentation (`AGENTS.md`, `docs/TWO_CAMERA_PIPELINE.md`):**
   - Documented clap audio sync (`"sync": {"method": "clap"}`) and official `SMPL_MALE.pkl` (`gender="male"`) conventions with smooth shading and flat-grounded visualization feet.

## Aggregate Session Metrics (2026-12-23 vs. 2026-12-22)

### Calibration & Camera Stillness

| Metric | 2026-12-22 | 2026-12-23 |
|---|---:|---:|
| Cam 1 intrinsics scale ratio | 1.13 | 1.14 |
| Cam 2 intrinsics scale ratio | 1.09 | 1.88 |
| Cam 1 tilt spread (°) | 9.27 | 31.37 |
| Cam 2 tilt spread (°) | 11.59 | 93.39 |
| Background shift (Cam 1, Take 1 / Take 2) | — | 3.46 px / 3.46 px (0.12° / 0.13°) |
| Background shift (Cam 2, Take 1 / Take 2) | — | 1.73 px / 1.20 px (0.08° / 0.08°) |

### Squat Depth & Audio Sync

| Take | Valid Reps | Mean Pelvis Drop (`cm*`) | SD (`cm*`) | Cam 2 Median FPS | Cam 2 Gaps > 25 ms | Audio Offset (s) | Audio Peak Score | Window Range (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Take 1 — Free Squats | 9 | 30.50 | 1.05 | 59.96 | 49 (max 116.8 ms) | 0.902 | 0.497 | 0.027 |
| Take 2 — Stool Target | 6 | 13.04 | 0.43 | 59.96 | 18 (max 83.4 ms) | 1.591 | 0.388 | 0.114 |

*(One unpaired single-camera pushup clip had no second camera view and was excluded from triangulation.)*

### Official `SMPL_MALE` Refit Summary

| Take | Total Frames | Fitted | Estimated | Unavailable | Mean Residual (`mm*`) | p95 Residual (`mm*`) | Constant Floor Offset (`cm*`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Take 1 — Free Squats | 605 | 552 | 6 | 47 | 26.2 | 73.4 | -0.35 |
| Take 2 — Stool Target | 399 | 366 | 0 | 33 | 25.9 | 68.1 | +0.12 |

- Both fits ran with `gender_model: "male"`, shared shape parameters, `timestamps_preserved: true`, and `units: "metres"`.
- Spine, head, neck, collars, hands, and toes are unobserved in COCO17 and regularized to neutral anatomical posture; ankle pitch/roll is leveled parallel to the floor for visualization only without shifting observed joints.

## Anonymized Side-by-Side Videos (Face-Blurred, Audio-Stripped)

- [Take 1 — Free Squats (9 reps, 2.55 MB)](./media/side_by_side_take1_free_ANONYMIZED_PROVISIONAL.mp4) — 4-panel sync (`Cam 1 Oblique | Cam 2 Front | SMPL Male Front | SMPL Male Side`) with pelvis-drop trace (`provisional 70 mm sq scale`).
- [Take 2 — Stool Target (6 reps, 1.60 MB)](./media/side_by_side_take2_stool_ANONYMIZED_PROVISIONAL.mp4) — same 4-panel layout (`provisional 70 mm sq scale`).

*(Participant faces in both real-camera panels are irreversibly blurred with mosaic + Gaussian blur using RTMPose head keypoints aligned via clap audio sync; audio and container metadata are stripped.)*
