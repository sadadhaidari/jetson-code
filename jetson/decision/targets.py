"""Calculate the screen position, apply travel limits and score each axis."""

from math import cos, hypot, radians, sin

from landmarks import isFiniteNumber, isVector, landmarkIndices, subtract
from .coordinates import getDeskLandmarks
from .ergonomics import hasValidViewingSettings, viewingAngle
from .posture import assessPosture


def calculateScreenPosition(observation, calibration, device):
    result = {"blockers": [], "steps": []}
    blockers = result["blockers"]
    if not calibration.get("id"):
        blockers.append("calibration_missing")
        return result
    model = observation.get("model_id")
    if not model or model != calibration.get("model_id"):
        blockers.append("model_calibration_mismatch")
    if calibration.get("reference_method") != "eye_midpoint":
        blockers.append("reference_method_missing")

    points, rejected = getDeskLandmarks(observation, calibration)
    result.update(landmarks_xyz_mm=points, rejected_landmarks=rejected)
    posture = assessPosture(points, calibration)
    result.update(
        posture_measurements=posture["measurements"],
        posture_changes=posture["changes"],
        posture=posture["posture"],
        torso_lean=posture["torso_lean"],
        posture_unavailable=posture["unavailable"],
    )
    if not checkPositionInputs(points, posture, calibration, device, blockers):
        return result

    # Posture readings can still be useful when the screen position is missing.
    result.update(
        head_xyz_mm=posture["head_xyz_mm"],
        shoulders_xyz_mm=posture["shoulders_xyz_mm"],
        head_to_shoulders_mm=posture["head_to_shoulders_mm"],
    )
    if not blockers:
        calculateTarget(result, calibration, device["screen_xyz_mm"])
    return result


def checkPositionInputs(points, posture, calibration, device, blockers):
    configuration = calibration.get("device_configuration_id")
    if configuration and configuration != device.get("configuration_id"):
        blockers.append("device_calibration_mismatch")
    if posture["posture"] == "unknown":
        blockers.append("posture_reference_or_geometry_missing")
    missing = [name for name in landmarkIndices if name not in points]
    for name in missing:
        blockers.append("missing_" + name)

    neutral = calibration.get("neutral_head_to_shoulders_mm")
    if not isVector(calibration.get("head_offset_mm")) or not isVector(neutral):
        blockers.append("head_reference_calibration_missing")
    validPose = not missing and isVector(neutral)
    for key in ("lean_tolerance_mm", "side_lean_tolerance_mm"):
        if not isFiniteNumber(calibration.get(key)) or calibration[key] <= 0:
            blockers.append(key + "_missing")
            validPose = False
    if not hasValidViewingSettings(calibration.get("distance_mm"), calibration.get("angle_deg")):
        blockers.append("viewing_settings_invalid")
    if not isVector(device.get("screen_xyz_mm")) or device.get("position_valid") is not True:
        blockers.append("current_screen_position_missing")
    return validPose


def calculateTarget(result, calibration, screen):
    head = result["head_xyz_mm"]
    viewing = [a + b for a, b in zip(head, calibration["head_offset_mm"])]
    viewingOffset = calibration.get("viewing_offset_mm")
    if viewingOffset is None:
        # Split the viewing distance into vertical drop and depth.
        distance = calibration["distance_mm"]
        angle = radians(calibration["angle_deg"])
        viewingOffset = [0, distance * sin(angle), distance * cos(angle)]
    if not isVector(viewingOffset):
        result["blockers"].append("saved_viewing_offset_invalid")
        return

    # Keep the screen at the same distance and angle as during setup.
    desired = subtract(viewing, viewingOffset)
    error = subtract(desired, screen)
    current = subtract(viewing, screen)
    result.update(
        viewing_xyz_mm=viewing,
        desired_xyz_mm=desired,
        error_xyz_mm=error,
        current_distance_mm=hypot(*current),
        current_angle_deg=viewingAngle(current),
    )
    result["steps"] = positionSteps(result, viewingOffset, "viewing_offset_mm" in calibration)


def positionSteps(result, viewingOffset, savedOffset):
    offsetFormula = "[0, distance*sin(angle), distance*cos(angle)]"
    if savedOffset:
        offsetFormula = "saved viewing point - saved screen center"
    return [
        step("Head reference", "(left eye + right eye) / 2", result["head_xyz_mm"]),
        step("Head relative to shoulders", "head - shoulder midpoint", result["head_to_shoulders_mm"]),
        step("Viewing reference", "head + calibrated offset", result["viewing_xyz_mm"]),
        step("Viewing offset", offsetFormula, viewingOffset),
        step("Desired screen center", "viewing reference - viewing offset", result["desired_xyz_mm"]),
        step("Position error", "desired screen center - current screen center", result["error_xyz_mm"]),
    ]


def step(name, formula, value):
    return {"name": name, "formula": formula, "result": value, "units": "mm"}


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
        position = desired[index]
        if position < lower:
            position = lower
        elif position > upper:
            position = upper
        target.append(position)
    return target, None


def checkTravel(calculation, device):
    """Keep the target in range. Hold if the screen already sits outside its limits."""
    desired = calculation["desired_xyz_mm"]
    bounded, reason = boundScreenTarget(desired, device)
    if reason:
        return reason
    calculation["bounded_xyz_mm"] = bounded
    limitedAxes = []
    for axis, target, requested in zip("xyz", bounded, desired):
        if target != requested:
            limitedAxes.append(axis)
    calculation["limited_axes"] = limitedAxes
    calculation["residual_at_bounds_mm"] = subtract(desired, bounded)
    for axis, value in zip("xyz", device["screen_xyz_mm"]):
        low, high = device["travel_mm"][axis]
        if not low <= value <= high:
            return "current_position_outside_limits:" + axis
    return None


def scoreAxes(positionError, calibration):
    """Ignore the part of the error that could come from camera noise."""
    scores = {}
    for index, axis in enumerate("xyz"):
        band = calibration.get("bands_mm", {}).get(axis)
        allowance = calibration.get("uncertainty_mm", {}).get(axis)
        validBand = isFiniteNumber(band) and band > 0
        validAllowance = isFiniteNumber(allowance) and allowance >= 0
        if not validBand or not validAllowance:
            return {}, "band_or_uncertainty_missing:" + axis

        # For example, 35 mm of error minus 5 mm of possible noise leaves 30 mm.
        # With a 20 mm limit, the score is 30 / 20 = 1.5.
        distance = abs(positionError[index])
        remaining = max(0, distance - allowance)
        scores[axis] = remaining / band
    return scores, None


def depthIsBlocked(posture, flags):
    if posture in ("forward_offset", "backward_offset"):
        return True
    return flags.get("head_forward_mm") == "outside_reference"


def getAllowedAxes(scores, posture, flags, calibration):
    """A side lean blocks all moves. Leaning forward or back blocks depth changes."""
    if "unavailable" in flags.values():
        return [], "configured_posture_measurement_unavailable"
    if flags.get("head_side_mm") == "outside_reference":
        return [], "head_side_offset"
    for name, state in flags.items():
        if name != "head_forward_mm" and state == "outside_reference":
            return [], "configured_posture_reference_change"
    if posture == "side_offset":
        return [], "head_side_offset"

    enabled = calibration.get("enabled_axes", [])
    if posture == "unknown":
        return [], None
    permitted = []
    # If scores tie, prefer height, then depth, then sideways movement.
    for axis in ("y", "z", "x"):
        if axis == "z" and depthIsBlocked(posture, flags):
            continue
        # A score of 1 is still within the allowed distance.
        if axis in enabled and scores[axis] > 1:
            permitted.append(axis)
    return permitted, None


def isCandidateValid(target, direction, permitted, device):
    """Drop the target if the screen passed it or can no longer reach it."""
    axis, positive = direction
    bounded, reason = boundScreenTarget(target, device)
    if axis not in permitted or reason:
        return False
    if bounded != list(target):
        return False
    index = "xyz".index(axis)
    current = device["screen_xyz_mm"]
    for otherAxis in range(3):
        if otherAxis != index and target[otherAxis] != current[otherAxis]:
            return False
    if positive:
        return target[index] > current[index]
    return target[index] < current[index]
