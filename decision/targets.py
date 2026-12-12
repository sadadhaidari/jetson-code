"""check screen travel limits and choose a permitted correction axis."""

from .inputs import isFiniteNumber, isVector


def boundScreenTarget(desired, device):
    """keep each target coordinate between its travel limits in mm."""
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
    """desk xyz + supplied travel intervals -> first invalid/outside reason or none."""
    bounded, reason = boundScreenTarget(desired, device)
    if reason:
        return reason
    for index, axis in enumerate("xyz"):
        if bounded[index] != desired[index]:
            return "target_unreachable:" + axis
    return None


def scoreAxes(error_xyz_mm, calibration):
    """input: signed xyz error, per-axis bands and uncertainty allowances, all in mm.
    do: score each axis as max(0, abs(error) - allowance) / band.
    return: (scores, none), or ({}, reason) when a setting is missing/invalid."""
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
        # subtract uncertainty, then compare the remaining error with the band.
        # if allowance is a verified error bound, score > 1 puts the whole interval outside the band.
        scores[axis] = max(0, abs(error_xyz_mm[index]) - allowance) / band
    return scores, None


def getAllowedAxes(scores, posture, calibration):
    """list the axes that are allowed to move, with height first for ties."""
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
    """pick the highest score and keep the first axis on a tie."""
    best = None
    best_score = None
    for axis in permitted:
        score = scores[axis]
        if best is None or score > best_score:
            best = axis
            best_score = score
    if best is None:
        raise ValueError("max() iterable argument is empty")
    return best


def isCandidateValid(target, direction, permitted, device):
    """input: fixed xyz target, (axis, positive_direction), allowed axes, device state.
    do: recheck bounds and whether the target remains ahead in the chosen direction.
    return: true to retain the candidate; false to start qualification again."""
    axis, positive = direction
    if axis not in permitted or getTargetBlocker(target, device):
        return False
    index = "xyz".index(axis)
    current = device["screen_xyz_mm"]
    # a retained full-xyz target must not pull an unselected coordinate back.
    if any(target[i] != current[i] for i in range(3) if i != index):
        return False
    remaining = target[index] - current[index]
    return remaining != 0 and (remaining > 0) == positive
