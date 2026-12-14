"""Measure head movement in desk coordinates."""

from math import atan2, degrees, hypot

from landmarks import dot, isFiniteNumber, isVector, midpoint, subtract


postureNames = (
    "head_forward_mm",
    "head_side_mm",
    "head_height_mm",
    "head_tilt_deg",
    "head_turn_deg",
    "head_nod_deg",
)


def shoulderDirections(points, forwardSign):
    """Find the horizontal right and forward directions at the desk."""
    if type(forwardSign) not in (int, float) or forwardSign not in (-1, 1):
        return None
    if not all(isVector(points.get(n)) for n in ("left_shoulder", "right_shoulder")):
        return None
    across = subtract(points["right_shoulder"], points["left_shoulder"])
    length = hypot(across[0], across[2])
    # If the shoulders overlap from above, we cannot tell which way the user faces.
    if length < 1e-9:
        return None
    right = [across[0] / length, 0, across[2] / length]
    forward = [-forwardSign * right[2], 0, forwardSign * right[0]]
    return right, forward


def eyeCenter(points):
    """Both eyes and the nose must be visible to locate the head."""
    left = points.get("left_eye")
    right = points.get("right_eye")
    if not isVector(left) or not isVector(right) or not isVector(points.get("nose")):
        return None
    eyes = subtract(right, left)
    if dot(eyes, eyes) < 1e-18:
        return None
    return midpoint(left, right)


def measurePosture(points, forwardSign):
    """Measure the head relative to the shoulders in desk coordinates."""
    values = dict.fromkeys(postureNames)
    head = eyeCenter(points)
    left = points.get("left_shoulder")
    right = points.get("right_shoulder")
    shoulders = None
    if isVector(left) and isVector(right):
        shoulders = midpoint(left, right)

    relative = None
    if head is not None and shoulders is not None:
        relative = subtract(head, shoulders)
        values["head_height_mm"] = relative[1]
        axes = shoulderDirections(points, forwardSign)
        if axes is not None:
            across, forward = axes
            values["head_forward_mm"] = dot(relative, forward)
            values["head_side_mm"] = dot(relative, across)
            measureHeadAngles(points, head, across, forward, values)

    unavailable = {}
    for name, value in values.items():
        if value is None:
            unavailable[name] = "missing_or_degenerate_landmarks_or_heading"

    return {
        "values": values,
        "head_xyz_mm": head,
        "shoulders_xyz_mm": shoulders,
        "head_to_shoulders_mm": relative,
        "unavailable": unavailable,
        "torso_lean": {
            "status": "unavailable",
            "reason": "torso_long_axis_not_observed",
        },
    }


def measureHeadAngles(points, head, across, forward, values):
    # Measure turns from the shoulders so turning the chair alone has no effect.
    eyes = subtract(points["right_eye"], points["left_eye"])
    eyeWidth = dot(eyes, across)
    eyeDepth = dot(eyes, forward)
    if eyeWidth > 0:
        eyeSpan = hypot(eyeWidth, eyeDepth)
        values["head_tilt_deg"] = degrees(atan2(eyes[1], eyeSpan))
        values["head_turn_deg"] = degrees(atan2(-eyeDepth, eyeWidth))

    nose = subtract(points["nose"], head)
    horizontal = hypot(dot(nose, across), dot(nose, forward))
    if hypot(horizontal, nose[1]) >= 1e-9:
        values["head_nod_deg"] = degrees(atan2(nose[1], horizontal))


def compareReference(values, reference):
    """Find how far each reading changed from the saved pose."""
    changes = {}
    for name, value in values.items():
        baseline = reference.get(name)
        change = None
        if isFiniteNumber(value) and isFiniteNumber(baseline):
            change = value - baseline
        # From 179 to -179 degrees, the head moved just 2 degrees.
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
        wasOutside = previous.get(name) == "outside_reference"
        threshold = limit["exit"] if wasOutside else limit["enter"]
        flags[name] = "outside_reference" if abs(change) > threshold else "within_reference"
    return flags


def leanDirection(changes, calibration):
    """Check sideways lean first because it blocks every move."""
    side = changes.get("head_side_mm")
    forward = changes.get("head_forward_mm")
    if side is None or forward is None:
        return "unknown"

    sideLimit = calibration.get("side_lean_tolerance_mm")
    forwardLimit = calibration.get("lean_tolerance_mm")
    if not isFiniteNumber(sideLimit) or sideLimit <= 0:
        return "unknown"
    if not isFiniteNumber(forwardLimit) or forwardLimit <= 0:
        return "unknown"

    if abs(side) > sideLimit:
        return "side_offset"
    if forward > forwardLimit:
        return "forward_offset"
    if forward < -forwardLimit:
        return "backward_offset"
    return "within_reference"


def assessPosture(points, calibration):
    """Compare the head and shoulders with the saved desk pose."""
    measured = measurePosture(points, calibration.get("forward_sign"))
    reference = calibration.get("posture_reference", {})
    changes = compareReference(measured["values"], reference)
    measured["posture"] = "unknown"
    if not measured["unavailable"]:
        measured["posture"] = leanDirection(changes, calibration)

    measured["changes"] = changes
    measured["measurements"] = {}
    for name, value in measured["values"].items():
        measured["measurements"][name] = {
            "value": value,
            "reference": reference.get(name),
            "change": changes[name],
            "units": "degrees" if name.endswith("_deg") else "mm",
            "status": "available" if value is not None else "unavailable",
        }
    return measured
