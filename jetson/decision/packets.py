"""Read one camera frame and build its desktop, light bar and motor outputs."""

from copy import deepcopy

from landmarks import isFiniteNumber, isVector, subtract
from .reminders import lightbar


def getFreshnessError(observation, now, maxAgeSeconds):
    """Check both arrival time and capture time for a live frame."""
    if not isFiniteNumber(maxAgeSeconds) or maxAgeSeconds <= 0:
        return "input_freshness_limit_missing"
    simulated = observation["source_kind"] in ("replay", "software")
    if not simulated and observation["clock"] != "local_monotonic":
        return "source_clock_mapping_missing"
    if not 0 <= now - observation["time_s"] <= maxAgeSeconds:
        return "stale_input"
    # Check when the camera took the picture too. A new message can hold an old frame.
    if simulated:
        return None

    if observation["capture_clock"] != "local_monotonic":
        return "capture_clock_mapping_missing"
    captured = observation["capture_time_s"]
    if not isFiniteNumber(captured) or not 0 <= now - captured <= maxAgeSeconds:
        return "stale_capture"
    return None


def readObservation(packet, receivedAt, sessionId=None):
    """Keep the original packet and convert timestamps to seconds."""
    if not isinstance(packet, dict) or not isFiniteNumber(receivedAt):
        raise ValueError("Expected an object and a finite local arrival time")
    frame = packet.get("frame")
    if type(frame) is not int or frame < 0:
        raise ValueError("frame must be a nonnegative integer")
    timestamp = packet.get("time_s")
    if timestamp is None and isFiniteNumber(packet.get("timestamp_ms")):
        timestamp = packet["timestamp_ms"] / 1000
    if not isFiniteNumber(timestamp):
        raise ValueError("Source time_s or timestamp_ms is required")
    session = packet.get("source_session_id", sessionId)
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
        "received_at": receivedAt,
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


def buildOutputPacket(
    sequence,
    observation,
    calculation,
    state,
    reason,
    mode,
    target=None,
    axis=None,
    blockers=(),
    events=(),
):
    """Include the decision, proposed target and remaining distance in millimeters."""
    screen = calculation.get("desired_xyz_mm")
    error = calculation.get("error_xyz_mm")
    residual = None
    if target is not None:
        # Show how far the screen would still be from the ideal position.
        residual = subtract(screen, target)
    validation = "rejected" if calculation.get("blockers") else "accepted"
    return {
        "schema_version": 1,
        "packet_id": sequence,
        "source_session_id": observation["source_session_id"],
        "source_frame": observation["source_frame"],
        "coordinate_frame": "desk",
        "units": "mm",
        "receipt": {
            "received_at": observation["received_at"],
            "validation_status": validation,
        },
        "input": observation,
        "calculations": calculation,
        "decision": {
            "state": state,
            "reason": reason,
            "mode": mode,
            "desired_xyz_mm": screen,
            "error_xyz_mm": error,
        },
        "motors": {
            "command": "move_to" if target is not None else None,
            "axis": axis,
            "target_xyz_mm": target,
            # The preview can show a move without sending it to the motors.
            "dispatch_allowed": False,
            "blockers": list(blockers) + ["controller_transport_not_connected"],
        },
        "rgb": lightbar(state, reason, events),
        "pc": {
            "state": state,
            "reason": reason,
            "head_posture": calculation.get("head_posture"),
            "simultaneous_preview": calculation.get("simultaneous_preview"),
            "posture_measurements": calculation.get("posture_measurements", {}),
            "posture_flags": calculation.get("posture_flags", {}),
            "torso_lean": calculation.get("torso_lean"),
            "bounded_xyz_mm": calculation.get("bounded_xyz_mm"),
            "limited_axes": calculation.get("limited_axes", []),
            "residual_at_bounds_mm": calculation.get("residual_at_bounds_mm"),
            "residual_at_target_mm": residual,
            "events": list(events),
        },
    }


def motorCommand(packet):
    """Compare commands at the same precision the Teensy reads."""
    motors = packet["motors"]
    target = motors["target_xyz_mm"]
    if (motors["command"] != "move_to" or not isVector(target)
            or packet["coordinate_frame"] != "desk" or packet["units"] != "mm"
            or packet["decision"]["state"] != "candidate_ready"):
        return "HOLD"

    # Simulated and blocked targets are for inspection only.
    live = packet["input"]["source_kind"] == "live"
    allowed = live and motors["dispatch_allowed"] is True and not motors["blockers"]
    action = "MOVE" if allowed else "PREVIEW"
    x, y, z = target
    return f"{action},{x:.1f},{y:.1f},{z:.1f}"


def readSubsystemOutput(packet, subsystem):
    """Copy one output and identify which frame it came from."""
    receipt = makeReceipt(packet, subsystem)
    return deepcopy(packet[subsystem]), receipt


def makeReceipt(packet, subsystem):
    if subsystem not in ("motors", "rgb", "pc"):
        raise ValueError("Unknown subsystem")
    return {
        "packet_id": packet["packet_id"],
        "source_session_id": packet["source_session_id"],
        "source_frame": packet["source_frame"],
        "subsystem": subsystem,
        "status": "received",
    }


def receiptMatches(packet, receipt, subsystem):
    """Check that the reply matches the message, session, frame and output."""
    if not isinstance(receipt, dict):
        return False
    expected = makeReceipt(packet, subsystem)
    for key, value in expected.items():
        actual = receipt.get(key)
        if type(actual) is not type(value) or actual != value:
            return False
    return True
