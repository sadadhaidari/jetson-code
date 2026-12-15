"""Show the result of one decision for each preview frame."""

from time import monotonic

from decision.ergonomics import checkScreenPlacement
from decision.reminders import lightbar
from decision.logic import DecisionLogic
from landmarks import cameraLabel, landmarkIndices


def decisionTrace(engine, packet, now, posture=None):
    record = engine.processFrame(packet, now)
    choice = record["decision"]
    position = record["calculations"]
    axis = record["motors"]["axis"]
    if not axis and engine.direction:
        axis = engine.direction[0]
    settings = engine.calibration
    device = engine.device
    bands = settings.get("bands_mm", {})
    placement = checkScreenPlacement(position.get("viewing_xyz_mm"), device, bands.get("x"))
    reminders = []
    for name, (_, sent) in engine.reminders.items():
        if sent:
            reminders.append(name)

    alignmentSeconds = None
    if "alignment_reminder" in engine.reminders:
        started, _ = engine.reminders["alignment_reminder"]
        alignmentSeconds = packet["time_s"] - started

    return {
        # Show the generated outputs without sending camera input or device settings.
        "lastTeensyLine": engine.lastLine,
        "outputs": {key: record[key] for key in (
            "schema_version", "packet_id", "source_session_id", "source_frame",
            "coordinate_frame", "units", "motors", "rgb", "pc",
        )},
        "alignmentSeconds": alignmentSeconds,
        "rgb": lightbar(choice["state"], choice["reason"], reminders, posture),
        "viewing": position.get("viewing_xyz_mm"),
        "landmarks": position.get("landmarks_xyz_mm"),
        "screen": device.get("screen_xyz_mm"),
        "desired": choice["desired_xyz_mm"],
        "bounded": position.get("bounded_xyz_mm"),
        "limits": device.get("travel_mm"),
        "enabled": settings.get("enabled_axes", []),
        "bands": bands,
        "uncertainty": settings.get("uncertainty_mm", {}),
        "offset": position.get("posture_changes"),
        "sideLimit": settings.get("side_lean_tolerance_mm"),
        "leanLimit": settings.get("lean_tolerance_mm"),
        "ageLimit": settings.get("max_input_age_s"),
        "reminderDelay": settings.get("reminder_seconds"),
        "events": record["rgb"]["events"],
        "blockers": record["motors"]["blockers"],
        "placement": placement["checks"],
        "cooldown": engine.cooldownRemaining(now),
        "frame": record["source_frame"],
        "state": choice["state"],
        "reason": choice["reason"],
        "posture": position.get("posture"),
        "error": choice["error_xyz_mm"],
        "scores": position.get("axis_scores"),
        "axis": axis,
        "seconds": position.get("qualification_elapsed_s"),
        "target": record["motors"]["target_xyz_mm"],
    }


class CameraFlow:
    def __init__(self):
        # Live frames stay on hold until the user and desk setup are known.
        self.engine = DecisionLogic({"max_input_age_s": 0.5})
        self.engine.command("start")

    def update(self, data, posture=None):
        now = monotonic()
        points = data["points"]
        landmarks = {}
        for name in landmarkIndices:
            point = points.get(cameraLabel(name))
            if point and point["valid"]:
                landmarks[name] = {
                    "xyz_mm": point["xyzMm"],
                    "valid": True,
                    "visibility": point["confidence"],
                }
        # Start timing from when the camera took the picture.
        captured = now - data["ageMs"] / 1000
        allPointsVisible = len(points) == len(landmarkIndices)
        packet = {
            "source_kind": "live",
            "source_session_id": "jetson",
            "frame": data["frame"],
            "time_s": captured,
            "clock": "local_monotonic",
            "capture_timestamp_s": captured,
            "capture_clock": "local_monotonic",
            "model_id": "yolo11n-pose",
            "coordinate_frame": "camera",
            "units": "mm",
            "status": "tracking" if allPointsVisible else "lost",
            "landmarks": landmarks,
            "rgb_depth_delta_ms": data["pairGapMs"],
        }

        return decisionTrace(self.engine, packet, now, posture)
