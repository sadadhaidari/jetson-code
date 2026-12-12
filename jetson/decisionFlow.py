"""Show the result of one decision for each preview frame."""

from time import monotonic

from decision.logic import DecisionLogic
from headGeometry import landmarkIndices


def decisionTrace(engine, packet, now):
    record = engine.processFrame(packet, now)
    choice = record["decision"]
    calc = record["calculations"]
    axis = record["motors"]["axis"]
    if not axis and engine.direction:
        axis = engine.direction[0]
    return {
        "frame": record["source_frame"],
        "state": choice["state"],
        "reason": choice["reason"],
        "posture": calc.get("posture"),
        "error": choice["error_xyz_mm"],
        "scores": calc.get("axis_scores"),
        "axis": axis,
        "seconds": calc.get("qualification_elapsed_s"),
        "target": record["motors"]["target_xyz_mm"],
    }


class CameraFlow:
    def __init__(self):
        # Live input has no confirmed identity or desk calibration yet.
        self.engine = DecisionLogic({"max_input_age_s": 0.5})
        self.engine.command("start")

    def update(self, data):
        now = monotonic()
        points = data["points"]
        landmarks = {}
        for name in landmarkIndices:
            first, _, second = name.partition("_")
            point = points.get(first + second.title())
            if point and point["valid"]:
                landmarks[name] = {"xyz_mm": point["xyzMm"], "valid": True,
                                   "visibility": point["confidence"]}
        captured = now - data["ageMs"] / 1000
        packet = {
            "source_kind": "live", "source_session_id": "jetson",
            "frame": data["frame"], "time_s": captured, "clock": "local_monotonic",
            "capture_timestamp_s": captured, "capture_clock": "local_monotonic",
            "model_id": "yolo11n-pose", "coordinate_frame": "camera", "units": "mm",
            "status": "tracking" if len(points) == len(landmarkIndices) else "lost",
            "landmarks": landmarks, "rgb_depth_delta_ms": data["pairGapMs"],
        }
        return decisionTrace(self.engine, packet, now)
