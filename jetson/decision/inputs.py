"""Check camera data before using it."""

from copy import deepcopy
import math


def isFiniteNumber(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False  # json integers can exceed the range used by geometry.


def isVector(value, length=3):
    if not isinstance(value, (list, tuple)) or len(value) != length:
        return False
    for item in value:
        if not isFiniteNumber(item):
            return False
    return True


def getFreshnessError(observation, now, max_age_s):
    """Check both arrival time and capture time for a live frame."""
    if not isFiniteNumber(max_age_s) or max_age_s <= 0:
        return "input_freshness_limit_missing"
    simulated = observation["source_kind"] in ("replay", "software")
    if not simulated and observation["clock"] != "local_monotonic":
        return "source_clock_mapping_missing"
    if not 0 <= now - observation["time_s"] <= max_age_s:
        return "stale_input"
    if not simulated:
        if observation["capture_clock"] != "local_monotonic":
            return "capture_clock_mapping_missing"
        captured = observation["capture_time_s"]
        if not isFiniteNumber(captured) or not 0 <= now - captured <= max_age_s:
            return "stale_capture"
    return None


def readObservation(packet, received_at, session_id=None):
    """Keep the original packet and convert timestamps to seconds."""
    if not isinstance(packet, dict) or not isFiniteNumber(received_at):
        raise ValueError("Expected an object and a finite local arrival time")
    frame = packet.get("frame")
    if type(frame) is not int or frame < 0:
        raise ValueError("frame must be a nonnegative integer")
    timestamp = packet.get("time_s")
    if timestamp is None and isFiniteNumber(packet.get("timestamp_ms")):
        timestamp = packet["timestamp_ms"] / 1000
    if not isFiniteNumber(timestamp):
        raise ValueError("Source time_s or timestamp_ms is required")
    session = packet.get("source_session_id", session_id)
    if not isinstance(session, str) or not session:
        raise ValueError("A source session ID is required")
    landmarks = packet.get("landmarks", packet.get("landmark_depth", {}))
    if not isinstance(landmarks, dict):
        raise ValueError("landmarks must be an object keyed by landmark name")
    if packet.get("source_kind", "live") not in ("live", "replay", "software"):
        raise ValueError("source_kind must be live, replay or software")

    return {
        "source_session_id": session,
        "source_frame": frame,
        "time_s": timestamp,
        "received_at": received_at,
        "capture_time_s": packet.get("capture_timestamp_s"),
        "clock": packet.get("clock"),
        "capture_clock": packet.get("capture_clock"),
        "rgb_depth_delta_ms": packet.get("rgb_depth_delta_ms"),
        "source_kind": packet.get("source_kind", "live"),
        "model_id": packet.get("model_id"),
        "tracking": packet.get("status") == "tracking",
        "person_id": packet.get("person_id"),
        "identity_confirmed": packet.get("identity_confirmed") is True,
        "coordinate_frame": packet.get("coordinate_frame", "pixels"),
        "units": packet.get("units"),
        "image_size": deepcopy(packet.get("image_size")),
        "rotation": packet.get("rotation", 0),
        "camera_pose": deepcopy(packet.get("camera_pose")),
        "landmarks": deepcopy(landmarks),
        "model_advice": packet.get("movement_probability"),
        "raw": deepcopy(packet),
    }
