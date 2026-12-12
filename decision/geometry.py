"""calculate the desired screen position from calibrated desk coordinates."""

from math import atan2, cos, degrees, hypot, radians, sin

from .inputs import isFiniteNumber, isVector
from .posture import assessPosture
from .ergonomics import hasValidViewingSettings

# keep the original imports available for existing callers.
from .coordinates import getDeskLandmarks


def calculateScreenPosition(observation, calibration, device):
    """input: normalized observation, saved personal calibration and device state.
    do: convert landmarks, compare posture and restore the saved viewing offset.
    return: calculations with landmarks, posture, viewing/desired/error xyz,
    current distance/angle, named steps and blockers explaining missing results."""
    result = {"blockers": [], "steps": []}
    if not calibration.get("id"):
        result["blockers"].append("calibration_missing")
        return result
    if observation.get("model_id") != calibration.get(
        "model_id"
    ) or not observation.get("model_id"):
        result["blockers"].append("model_calibration_mismatch")
    if calibration.get("reference_method") != "eye_midpoint":
        result["blockers"].append("reference_method_missing")
    points, rejected = getDeskLandmarks(observation, calibration)
    result.update(landmarks_xyz_mm=points, rejected_landmarks=rejected)
    features = assessPosture(points, calibration)
    result.update(
        posture_measurements=features["measurements"],
        posture_changes=features["changes"],
        posture=features["posture"],
        torso_lean=features["torso_lean"],
        posture_unavailable=features["unavailable"],
    )
    if calibration.get("device_configuration_id") and calibration[
        "device_configuration_id"
    ] != device.get("configuration_id"):
        result["blockers"].append("device_calibration_mismatch")
    if features["posture"] == "unknown":
        result["blockers"].append("posture_reference_or_geometry_missing")
    required = ("nose", "left_eye", "right_eye", "left_shoulder", "right_shoulder")
    result["blockers"] += ["missing_" + name for name in required if name not in points]
    offset = calibration.get("head_offset_mm")
    neutral = calibration.get("neutral_head_to_shoulders_mm")
    if not isVector(offset) or not isVector(neutral):
        result["blockers"].append("head_reference_calibration_missing")
    for key in ("lean_tolerance_mm", "side_lean_tolerance_mm"):
        if not isFiniteNumber(calibration.get(key)) or calibration[key] <= 0:
            result["blockers"].append(key + "_missing")
    distance, angle = calibration.get("distance_mm"), calibration.get("angle_deg")
    if not hasValidViewingSettings(distance, angle):
        result["blockers"].append("viewing_settings_invalid")
    screen = device.get("screen_xyz_mm")
    if not isVector(screen) or device.get("position_valid") is not True:
        result["blockers"].append("current_screen_position_missing")
    feature_inputs_valid = all(name in points for name in required) and isVector(
        neutral
    )
    feature_inputs_valid = feature_inputs_valid and all(
        isFiniteNumber(calibration.get(key)) and calibration[key] > 0
        for key in ("lean_tolerance_mm", "side_lean_tolerance_mm")
    )
    if not feature_inputs_valid:
        return result

    head = features["head_xyz_mm"]
    shoulders = features["shoulders_xyz_mm"]
    relative = features["head_to_shoulders_mm"]
    posture = features["posture"]

    # visible head/shoulder changes remain useful without screen geometry.
    result.update(
        head_xyz_mm=head,
        shoulders_xyz_mm=shoulders,
        head_to_shoulders_mm=relative,
        posture=posture,
    )
    if result["blockers"]:
        return result

    # apply the offset measured from the midpoint between the eyes.
    viewing = [a + b for a, b in zip(head, offset)]
    # the selected distance is a straight line, not just its z component.
    # sin(angle) gives the vertical drop; cos(angle) gives depth separation.
    viewing_offset = calibration.get("viewing_offset_mm")
    if viewing_offset is None:
        viewing_offset = [
            0,
            distance * sin(radians(angle)),
            distance * cos(radians(angle)),
        ]
    if not isVector(viewing_offset):
        result["blockers"].append("saved_viewing_offset_invalid")
        return result
    # place the screen below and in front of the viewing reference.
    # a zero x offset puts its center directly in front of that reference.
    desired = [a - b for a, b in zip(viewing, viewing_offset)]
    # positive error requests right/up/toward-user correction on x/y/z.
    error = [a - b for a, b in zip(desired, screen)]
    # these measured offsets describe the current placement, not the target.
    current_offset = [a - b for a, b in zip(viewing, screen)]
    result.update(
        head_xyz_mm=head,
        shoulders_xyz_mm=shoulders,
        head_to_shoulders_mm=relative,
        posture=posture,
        viewing_xyz_mm=viewing,
        desired_xyz_mm=desired,
        error_xyz_mm=error,
        current_distance_mm=hypot(*current_offset),
        current_angle_deg=degrees(
            atan2(current_offset[1], hypot(current_offset[0], current_offset[2]))
        ),
    )
    result["steps"] = [
        {
            "name": "Head reference",
            "formula": "(left eye + right eye) / 2",
            "result": head,
            "units": "mm",
        },
        {
            "name": "Head relative to shoulders",
            "formula": "head - shoulder midpoint",
            "result": relative,
            "units": "mm",
        },
        {
            "name": "Viewing reference",
            "formula": "head + calibrated offset",
            "result": viewing,
            "units": "mm",
        },
        {
            "name": "Viewing offset",
            "formula": "saved viewing point - saved screen center"
            if "viewing_offset_mm" in calibration
            else "[0, distance*sin(angle), distance*cos(angle)]",
            "result": viewing_offset,
            "units": "mm",
        },
        {
            "name": "Desired screen center",
            "formula": "viewing reference - viewing offset",
            "result": desired,
            "units": "mm",
        },
        {
            "name": "Position error",
            "formula": "desired screen center - current screen center",
            "result": error,
            "units": "mm",
        },
    ]
    return result
