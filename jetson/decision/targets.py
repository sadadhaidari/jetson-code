"""Choose one direction within the screen travel limits."""

from .inputs import isFiniteNumber, isVector


def boundScreenTarget(desired, device):
    """Keep each target coordinate between its travel limits in mm."""
    if not isVector(desired):
        return None, "desired_position_invalid"
    travel = device.get("travel_mm")
    if not isinstance(travel, dict):
        return None, "travel_limits_missing"
    target = []
    for index, axis in enumerate("xyz"):
        limits = travel.get(axis)
        if not isVector(limits, 2) or limits[0] > limits[1]:
            return None, "travel_limits_missing:" + axis
        lower, upper = limits
        target.append(min(upper, max(lower, desired[index])))
    return target, None


def getTargetBlocker(desired, device):
    """Report the first axis outside its travel limits."""
    bounded, reason = boundScreenTarget(desired, device)
    if reason:
        return reason
    for index, axis in enumerate("xyz"):
        if bounded[index] != desired[index]:
            return "target_unreachable:" + axis
    return None


def scoreAxes(error_xyz_mm, calibration):
    """Subtract uncertainty before comparing each error with its limit."""
    scores = {}
    for index, axis in enumerate("xyz"):
        band = calibration.get("bands_mm", {}).get(axis)
        allowance = calibration.get("uncertainty_mm", {}).get(axis)
        if (
            not isFiniteNumber(band)
            or band <= 0
            or not isFiniteNumber(allowance)
            or allowance < 0
        ):
            return {}, "band_or_uncertainty_missing:" + axis
        remaining = max(0, abs(error_xyz_mm[index]) - allowance)
        scores[axis] = remaining / band
    return scores, None


def getAllowedAxes(scores, posture, calibration):
    """Check height first so it wins ties."""
    enabled = calibration.get("enabled_axes", [])
    permitted = []
    for axis in ("y", "z", "x"):
        if axis in enabled and scores[axis] > 1:
            permitted.append(axis)
    if posture in ("forward_offset", "backward_offset"):
        permitted = [axis for axis in permitted if axis != "z"]
    if posture in ("side_offset", "unknown"):
        return []
    return permitted


def chooseAxis(scores, permitted):
    return max(permitted, key=scores.get)


def isCandidateValid(target, direction, permitted, device):
    """Keep the target only while it is reachable and still ahead."""
    axis, positive = direction
    if axis not in permitted or getTargetBlocker(target, device):
        return False
    index = "xyz".index(axis)
    current = device["screen_xyz_mm"]
    # Keep the other two axes still.
    if any(target[i] != current[i] for i in range(3) if i != index):
        return False
    remaining = target[index] - current[index]
    return remaining != 0 and (remaining > 0) == positive
