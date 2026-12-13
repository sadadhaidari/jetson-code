"""Show the result of one decision for each preview frame."""

from time import monotonic

from decision.ergonomics import checkScreenPlacement
from decision.packets import lightbar
from decision.logic import DecisionLogic
from headGeometry import landmarkIndices


def decisionTrace(engine, packet, now, posture=None):
    record = engine.processFrame(packet, now)
    choice = record["decision"]
    calc = record["calculations"]
    axis = record["motors"]["axis"]
    if not axis and engine.direction:
        axis = engine.direction[0]
    settings = engine.calibration
    device = engine.device
    bands = settings.get("bands_mm", {})
    placement = checkScreenPlacement(calc.get("viewing_xyz_mm"), device, bands.get("x"))
    reminders = [name for name, (_, sent) in engine.reminders.items() if sent]
    alignment = engine.reminders.get("alignment_reminder")
    return {
        "alignmentSeconds": packet["time_s"] - alignment[0] if alignment else None,
        "rgb": lightbar(choice["state"], choice["reason"], reminders, posture),
        "viewing": calc.get("viewing_xyz_mm"),
        "landmarks": calc.get("landmarks_xyz_mm"),
        "screen": device.get("screen_xyz_mm"),
        "desired": choice["desired_xyz_mm"],
        "bounded": calc.get("bounded_xyz_mm"),
        "limits": device.get("travel_mm"),
        "enabled": settings.get("enabled_axes", []),
        "bands": bands,
        "uncertainty": settings.get("uncertainty_mm", {}),
        "offset": calc.get("posture_changes"),
        "sideLimit": settings.get("side_lean_tolerance_mm"),
        "leanLimit": settings.get("lean_tolerance_mm"),
        "ageLimit": settings.get("max_input_age_s"),
        "reminderDelay": settings.get("reminder_seconds"),
        "events": record["rgb"]["events"],
        "blockers": record["motors"]["blockers"],
        "placement": placement["checks"],
        "cooldown": max(0, 5 - (now - engine.completed_at)) if engine.completed_at is not None else 0,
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

    def update(self, data, posture=None):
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
        return decisionTrace(self.engine, packet, now, posture)
