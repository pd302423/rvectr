"""Validate calibration identity and capture-mode compatibility explicitly."""
import json
import math
from pathlib import Path

from .board import parse_squares
from .calibration import validate_camera


def load_capture_config(path):
    config=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(config, dict):
        raise ValueError("The capture configuration must be a JSON object")
    cameras = config.get("cameras", [])
    if not isinstance(cameras, list) or not all(isinstance(camera, dict) for camera in cameras):
        raise ValueError("cameras must be an array of camera objects")
    if len(cameras)<2:
        raise ValueError('A multiview capture configuration needs at least two cameras')
    names=[camera.get('id') for camera in cameras]
    if any(not isinstance(name,str) or not name or not name.replace('_','').replace('-','').isalnum() for name in names):
        raise ValueError('Camera IDs must be nonempty alphanumeric names with optional _ or -')
    if len(set(names))!=len(names) or any(not camera.get('video') for camera in cameras):
        raise ValueError('Camera IDs must be unique and each camera must name a video')
    return config


def load_camera_calibration(path, camera_id, image_size):
    record=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if record.get('camera_id')!=camera_id:
        raise ValueError('Calibration camera ID does not match the capture configuration')
    if record.get('status')!='passed' or record.get('recording_mode_verified') is not True:
        raise ValueError('Calibration must pass quality checks and explicitly match the recording mode')
    if record.get("units") != "m":
        raise ValueError(f"{camera_id}: expected extrinsics in metres (units='m'), got {record.get('units')!r}; recalibrate")
    validate_camera(record,image_size=image_size)
    return record


def _board_geometry(record):
    """Canonical (inner corners, square mm) of the board used for extrinsics."""
    board = record.get("board")
    try:
        if not isinstance(board, dict):
            raise ValueError("missing board record")
        size = float(board["square_mm"])
        if not 5 <= size <= 500:
            raise ValueError(f"invalid square_mm={size}")
        corners = parse_squares(board["squares"]) if "squares" in board else None
        if "inner_corners" in board:
            inner = board["inner_corners"]
            if (not isinstance(inner, list) or len(inner) != 2 or
                    any(type(n) is not int or n < 2 for n in inner) or inner[0] == inner[1]):
                raise ValueError(f"invalid inner_corners={inner}")
            pattern = tuple(sorted(inner, reverse=True))
            if corners and corners != pattern:
                raise ValueError(f"conflicting squares and inner_corners in {board}")
            corners = pattern
        if not corners:
            raise ValueError("missing board dimensions")
        return corners, size
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{record['camera_id']}: {error}; rerun calibrate-extrinsics with the measured "
                         "square size and board dimensions") from error


def check_shared_board(records):
    first = records[0]
    pattern, size = _board_geometry(first)
    for record in records[1:]:
        other_pattern, other_size = _board_geometry(record)
        if other_pattern != pattern or not math.isclose(other_size, size, rel_tol=1e-9):
            raise ValueError(f"Conflicting board geometry: {first['camera_id']} used {pattern} inner corners, "
                             f"{size:g} mm squares; {record['camera_id']} used {other_pattern} inner corners, "
                             f"{other_size:g} mm squares. Recheck the measured board and recalibrate.")
