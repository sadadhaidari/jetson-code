"""Find the screen center that preserves the saved viewing position."""

from math import atan2, cos, degrees, hypot, radians, sin

from headGeometry import subtract
from landmarks import landmarkIndices
from .coordinates import getDeskLandmarks
from .ergonomics import hasValidViewingSettings
from .inputs import isFiniteNumber, isVector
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

    desired = subtract(viewing, viewingOffset)
    error = subtract(desired, screen)
    current = subtract(viewing, screen)
    result.update(
        viewing_xyz_mm=viewing,
        desired_xyz_mm=desired,
        error_xyz_mm=error,
        current_distance_mm=hypot(*current),
        current_angle_deg=degrees(atan2(current[1], hypot(current[0], current[2]))),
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
