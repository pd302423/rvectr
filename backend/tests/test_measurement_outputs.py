"""Regression checks for calibration, published points and marker-frame selection."""
import json
from pathlib import Path

import numpy as np
import pytest

from rvectr import commands, media, pipeline
from rvectr.geometry import triangulate_points
from rvectr.paths import RuntimePaths
from rvectr.records import write_json
from .test_two_camera_pipeline import project, two_cameras


def test_shared_board_scale_before_reconstruction(tmp_path):
    cameras = two_cameras()
    records = []
    for index, camera in enumerate(cameras):
        records.append(dict(camera, status="passed", camera_id=f"cam{index}", recording_mode_verified=True,
                            up_axis_board=[0, -1, 0], board={"squares": "8x11", "square_mm": 70.0}))
    # These two forms describe exactly the same physical board.
    records[1]["board"] = {"inner_corners": [7, 10], "square_mm": 70.0}
    def load():
        entries = []
        for record in records:
            file = tmp_path / (record["camera_id"] + ".json")
            write_json(file, record)
            entries.append({"id": record["camera_id"], "calibration": str(file)})
        return pipeline._cameras({"cameras": entries}, RuntimePaths.discover(load_local=False), cameras)
    load()
    records[1]["board"]["square_mm"] = 67.9
    records[1]["t"] = records[1]["t"] * 0.97
    heights = []
    for height in (0.95, 0.65):
        hips = np.array([[0.2, -height, 0.5], [0.4, -height, 0.5]])
        pixels = np.array([project(hips, cam["K"], cam["R"], cam["t"]) for cam in cameras])
        result = triangulate_points(pixels, np.ones((2, 2)), records, reprojection_px=10)
        assert result["valid"].all()
        heights.append(-result["xyz"][:, 1].mean())
    assert heights[0] - heights[1] == pytest.approx(0.29422, abs=0.00001)
    with pytest.raises(ValueError, match="cam0.*70.*cam1.*67.9"):
        load()
    records[1]["board"] = {"squares": "11×9", "square_mm": 70}
    with pytest.raises(ValueError, match="cam0.*cam1"):
        load()
    records[1]["units"] = "mm"
    with pytest.raises(ValueError, match="cam1.*mm"):
        load()
    records[1]["units"] = "m"
    del records[1]["board"]
    with pytest.raises(ValueError, match="cam1.*calibrat"):
        load()


def test_only_supported_depths_are_plotted(tmp_path, monkeypatch):
    from matplotlib.axes import Axes
    points = []
    original = Axes.plot
    def capture(self, x, y, *args, **kwargs):
        points.extend(y)
        return original(self, x, y, *args, **kwargs)
    monkeypatch.setattr(Axes, "plot", capture)
    rows = [dict(condition="pair", rep=i, depth_m=depth, label=label,
                 quality_valid=valid, depth_se_m=None)
            for i, (label, depth, valid) in enumerate([
                ("match", .300, True), ("match", .296, False), ("rejected", .310, True)], 1)]
    pipeline._write_views(tmp_path, {"conditions": {"pair": {}}, "rows": rows, "plane_source": "measured",
                                    "annotation_ids": ["accepted", "unobserved", "rejected"]})
    assert points == [30.0]
    assert len((tmp_path / "views_comparison.csv").read_text().splitlines()) == 4


@pytest.mark.parametrize("when, second, accepted", [
    (9.2, [0, .1, .2, .3, .4, .5], False),
    (.35, [0, .1, .2], False),
    (.45, [0, .1, .2, .9, 1., 1.1], False),
    (.35, [0, .08, .2, .31, .43, .55], True),
])
def test_frames_cli_checks_all_cameras(tmp_path, monkeypatch, when, second, accepted):
    stamps = {"first": np.arange(12) / 10, "second": np.array(second)}
    def probe(path):
        return {"pts": stamps[Path(path).name]}
    def frames(path, info):
        for index, stamp in enumerate(info["pts"]):
            yield index, stamp, np.zeros((4, 4, 3), np.uint8)
    monkeypatch.setattr(pipeline, "probe", probe)
    monkeypatch.setattr(media, "frames", frames)
    config = tmp_path / "session.json"
    config.write_text(json.dumps({"cameras": [{"id": key, "video": key} for key in stamps]}))
    out = tmp_path / "frames"
    args = ["--config", str(config), "--out", str(out), "--time", str(when)]
    if accepted:
        # The second clock runs 0.1 s behind the reference. Both the
        # requested camera timestamp and the actual VFR sample are retained.
        sync = tmp_path / "sync.json"
        sync.write_text(json.dumps({"alignments": [
            {"offset_s": 0, "drift_rate": 0, "anchor_s": 0},
            {"offset_s": .1, "drift_rate": 0, "anchor_s": 0}]}))
        args.extend(["--sync", str(sync)])
        assert commands.frames(args) == 0
        assert len(list(out.glob("*.png"))) == 2
        assert any("requested0.250000_actual0.200000" in p.name for p in out.glob("second*.png"))
    else:
        with pytest.raises((ValueError, SystemExit)):
            commands.frames(args)
        assert not list(out.glob("*.png"))


@pytest.mark.parametrize("missing", ["keypoints", "timestamps"])
def test_projected_pilot_gap_is_retained_and_excluded_from_scoring(missing):
    from rvectr import experiment
    from .test_squat_estimator import make_trace
    from .test_two_camera_pipeline import observe

    times, heights, bottoms = make_trace(depths=(.300, .274), noise_m=.004, rng=np.random.default_rng(0))
    xyz = np.zeros((len(times), 17, 3))
    xyz[:, :, 2] = .5
    xyz[:, :, 1] = -heights[:, None]
    xyz[:, 11, 0], xyz[:, 12, 0] = .2, .4
    cameras = two_cameras()
    observations = [observe(times, xyz, camera, 0, np.random.default_rng(0)) for camera in cameras]
    alignments = [{"anchor_s": 0, "offset_s": 0, "drift_rate": 0}] * 2
    annotations = []
    for index, bottom in enumerate(bottoms):
        annotation = dict.fromkeys(experiment.ANNOTATION_COLUMNS)
        annotation.update(annotation_id=str(index), role="test" if index else "reference", label="match",
                          start_s=bottom - 2, bottom_s=bottom, end_s=bottom + 2,
                          marker_depth_m=(.300, .274)[index])
        annotations.append(annotation)

    def score():
        seq = pipeline.reconstruct_sequence(observations, cameras, alignments, min_confidence=.3,
                                            frame_periods=[1/60, 1/60], joints=[11, 12])
        return pipeline.measure_squats(seq["times_s"], seq["xyz"], seq["valid"], [0, -1, 0],
                                       {}, annotations)["reps"]["raw"]

    clean = score()
    assert clean["attempts"][1]["model_outcome"] == "reached_reference"
    gap = (times > bottoms[1] - .10) & (times < bottoms[1] + .15)
    if missing == "keypoints":
        observations[1]["scores"][gap, 11:13] = .1
    else:
        observations = [{key: data[~gap] for key, data in obs.items()} for obs in observations]
    damaged = score()
    row = damaged["attempts"][1]
    assert row["annotation_id"] == "1" and row["matched"]
    assert row["model_outcome"] == "unclear" and row["quality_valid"] is False
    assert damaged["agreement"]["counts"]["scorable_matched"] == 0
    assert damaged["agreement"]["counts"]["false_flag"] == 0


def test_paused_pilot_scores_all_attempts():
    from rvectr import experiment
    from .test_squat_estimator import DEPTHS, make_trace

    times, height, bottoms = make_trace(dwell_s=1.5)
    xyz = np.zeros((len(times), 17, 3))
    xyz[:, :, 1] = height[:, None]
    valid = np.ones(xyz.shape[:2], dtype=bool)
    annotations = []
    for i, (bottom, depth) in enumerate(zip(bottoms, DEPTHS)):
        row = dict.fromkeys(experiment.ANNOTATION_COLUMNS)
        row.update(annotation_id=str(i), role="test" if i else "reference", label="match", marker_depth_m=depth,
                   start_s=bottom-2.75, bottom_s=bottom, end_s=bottom+2.75)
        annotations.append(row)
    result = pipeline.measure_squats(times, xyz, valid, [0, 1, 0], {}, annotations)["reps"]["raw"]
    counts = result["agreement"]["counts"]
    assert result["classification"]["reference_annotation_id"] == "0"
    assert counts["matched"] == counts["scorable_matched"] == 3
    assert counts["extra"] == counts["missed"] == 0
    for rep, bottom, depth in zip(result["reps"], bottoms, DEPTHS):
        assert rep["bottom_s"] == pytest.approx(bottom, abs=1/60)
        assert rep["depth_m"] == pytest.approx(depth, abs=.001)
