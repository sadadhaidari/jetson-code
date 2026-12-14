"""Measure head movement in desk coordinates."""

from math import atan2, degrees, hypot
from .inputs import isFiniteNumber, isVector
from headGeometry import midpoint, subtract, dot


def shoulderDirections(points, forward_sign):
    """Find the horizontal right and forward directions at the desk."""
    if type(forward_sign) not in (int, float) or forward_sign not in (-1, 1):
        return None
    if not all(isVector(points.get(n)) for n in ("left_shoulder", "right_shoulder")):
        return None
    across = subtract(points["right_shoulder"], points["left_shoulder"])
    length = hypot(across[0], across[2])
    if length < 1e-9:  # numerical zero, not a camera-accuracy threshold.
        return None
    right = [across[0] / length, 0, across[2] / length]
    forward = [-forward_sign * right[2], 0, forward_sign * right[0]]
    return right, forward


def measurePosture(points, forward_sign):
    """Measure the head relative to the shoulders in desk coordinates."""
    names = (
        "head_forward_mm",
        "head_side_mm",
        "head_height_mm",
        "head_tilt_deg",
        "head_turn_deg",
        "head_nod_deg",
    )
    values = dict.fromkeys(names)
    head = shoulders = relative = None
    if all(isVector(points.get(n)) for n in ("left_eye", "right_eye")):
        eyes = subtract(points["right_eye"], points["left_eye"])
        if dot(eyes, eyes) >= 1e-18 and isVector(points.get("nose")):
            head = midpoint(points["left_eye"], points["right_eye"])
    if all(isVector(points.get(n)) for n in ("left_shoulder", "right_shoulder")):
        shoulders = midpoint(points["left_shoulder"], points["right_shoulder"])
    axes = shoulderDirections(points, forward_sign)
    if head is not None and shoulders is not None:
        relative = subtract(head, shoulders)
        values["head_height_mm"] = relative[1]
    if head is not None and axes is not None:
        right, forward = axes
        # dot products extract the offset along shoulder heading, not camera axes.
        values["head_forward_mm"] = dot(relative, forward)
        values["head_side_mm"] = dot(relative, right)
        if dot(eyes, right) > 0:
            eyeSpan = hypot(dot(eyes, right), dot(eyes, forward))
            values["head_tilt_deg"] = degrees(atan2(eyes[1], eyeSpan))
            values["head_turn_deg"] = degrees(atan2(-dot(eyes, forward), dot(eyes, right)))
        nose = subtract(points["nose"], head)
        horizontal = hypot(dot(nose, right), dot(nose, forward))
        if hypot(horizontal, nose[1]) >= 1e-9:
            values["head_nod_deg"] = degrees(atan2(nose[1], horizontal))
    return {
        "values": values,
        "head_xyz_mm": head,
        "shoulders_xyz_mm": shoulders,
        "head_to_shoulders_mm": relative,
        "unavailable": {
            name: "missing_or_degenerate_landmarks_or_heading"
            for name, value in values.items()
            if value is None
        },
        "torso_lean": {
            "status": "unavailable",
            "reason": "torso_long_axis_not_observed",
        },
    }


def compareReference(values, reference):
    """Subtract the saved readings and wrap angle changes at 180 degrees."""
    changes = {}
    for name, value in values.items():
        baseline = reference.get(name)
        change = (
            value - baseline
            if isFiniteNumber(value) and isFiniteNumber(baseline)
            else None
        )
        # 179 to -179 degrees is a 2-degree change, not a 358-degree jump.
        if change is not None and name.endswith("_deg"):
            change = (change + 180) % 360 - 180
        changes[name] = change
    return changes


def updatePostureFlags(changes, limits, previous):
    """Keep a warning active until the reading reaches its lower reset limit."""
    flags = {}
    for name, limit in limits.items():
        change = changes.get(name)
        if not isFiniteNumber(change):
            flags[name] = "unavailable"
            continue
        threshold = (
            limit["exit"]
            if previous.get(name) == "outside_reference"
            else limit["enter"]
        )
        flags[name] = (
            "outside_reference" if abs(change) > threshold else "within_reference"
        )
    return flags


def assessPosture(points, calibration):
    """Compare the head and shoulders with the saved desk pose."""
    measured = measurePosture(points, calibration.get("forward_sign"))
    reference = calibration.get("posture_reference", {})
    changes = compareReference(measured["values"], reference)
    # A backward head shift alone cannot confirm a reclined seat.
    posture = "within_reference"
    if measured["unavailable"] or any(
        changes.get(k) is None for k in ("head_side_mm", "head_forward_mm")
    ) or not all(
        isFiniteNumber(calibration.get(k)) and calibration[k] > 0
        for k in ("side_lean_tolerance_mm", "lean_tolerance_mm")
    ):
        posture = "unknown"
    elif abs(changes["head_side_mm"]) > calibration["side_lean_tolerance_mm"]:
        posture = "side_offset"
    elif changes["head_forward_mm"] > calibration["lean_tolerance_mm"]:
        posture = "forward_offset"
    elif changes["head_forward_mm"] < -calibration["lean_tolerance_mm"]:
        posture = "backward_offset"
    measured["changes"] = changes
    measured["measurements"] = {
        name: {
            "value": value,
            "reference": reference.get(name),
            "change": changes[name],
            "units": "degrees" if name.endswith("_deg") else "mm",
            "status": "available" if value is not None else "unavailable",
        }
        for name, value in measured["values"].items()
    }
    measured["posture"] = posture
    return measured
