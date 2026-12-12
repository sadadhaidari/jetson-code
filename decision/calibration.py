"""check a proposed calibration before it replaces the saved one."""

from .inputs import isFiniteNumber, isVector
from copy import deepcopy
from uuid import uuid4
from math import atan2, degrees, hypot, isclose, sqrt
from .ergonomics import checkScreenPlacement, hasValidViewingSettings
from .posture import measurePosture, shoulderDirections, dot, subtract


def validateCalibration(calibration):
    """input: proposed calibration dictionary with identity, geometry and limits.
    do: check required fields, numeric ranges and consistency of saved offsets.
    return: none if accepted; raise valueerror with the failed rule otherwise."""
    if not isinstance(calibration, dict):
        raise ValueError("calibration must be an object")
    for key in ("bands_mm", "uncertainty_mm"):
        if not isinstance(calibration.get(key), dict):
            raise ValueError(key + " must be an object")
    required = ("id", "model_id", "person_id")
    if any(
        not isinstance(calibration.get(key), str) or not calibration[key]
        for key in required
    ):
        raise ValueError("Calibration needs id, model_id and person_id")
    if calibration.get("reference_method") != "eye_midpoint":
        raise ValueError("Set a new eye_midpoint reference with both eyes in view.")
    if not isVector(calibration.get("head_offset_mm")) or not isVector(
        calibration.get("neutral_head_to_shoulders_mm")
    ):
        raise ValueError("Head offset and neutral head-to-shoulder vector are required")
    for key in (
        "max_input_age_s",
        "lean_tolerance_mm",
        "side_lean_tolerance_mm",
        "reminder_seconds",
    ):
        if not isFiniteNumber(calibration.get(key)) or calibration[key] <= 0:
            raise ValueError(key + " must be a positive configured value")
    visibility = calibration.get("min_visibility")
    if not isFiniteNumber(visibility) or not 0 <= visibility <= 1:
        raise ValueError("min_visibility must be between 0 and 1")
    for axis in "xyz":
        band = calibration.get("bands_mm", {}).get(axis)
        uncertainty = calibration.get("uncertainty_mm", {}).get(axis)
        if (
            not isFiniteNumber(band)
            or band <= 0
            or not isFiniteNumber(uncertainty)
            or uncertainty < 0
        ):
            raise ValueError(
                "Each axis needs a positive band and nonnegative uncertainty"
            )
    distance, angle = calibration.get("distance_mm"), calibration.get("angle_deg")
    if not hasValidViewingSettings(distance, angle):
        raise ValueError(
            "Viewing distance/angle are outside the selected ergonomic ranges"
        )
    axes = calibration.get("enabled_axes")
    if (
        not isinstance(axes, list)
        or not axes
        or any(
            not isinstance(axis, str) or axis not in ("x", "y", "z") for axis in axes
        )
    ):
        raise ValueError("enabled_axes must contain x, y and/or z")
    limits = calibration.get("posture_limits", {})
    if not isinstance(limits, dict):
        raise ValueError("posture_limits must be an object")
    feature_names = measurePosture({}, None)["values"]
    for name, limit in limits.items():
        if (
            name not in feature_names
            or not isinstance(limit, dict)
            or not isFiniteNumber(limit.get("enter"))
            or not isFiniteNumber(limit.get("exit"))
            or not 0 <= limit["exit"] < limit["enter"]
        ):
            raise ValueError("Each posture limit needs 0 <= exit < enter")
    if "viewing_offset_mm" in calibration:
        offset = calibration["viewing_offset_mm"]
        if not isVector(offset) or offset[2] <= 0:
            raise ValueError(
                "Saved viewing offset must be finite and in front of the user"
            )
        if not isclose(sqrt(sum(v * v for v in offset)), distance) or not isclose(
            degrees(atan2(offset[1], hypot(offset[0], offset[2]))), angle
        ):
            raise ValueError(
                "Distance and angle must match the saved XYZ viewing offset"
            )
    if "posture_reference" in calibration:
        reference = calibration["posture_reference"]
        if (
            not isinstance(reference, dict)
            or any(not isFiniteNumber(reference.get(k)) for k in feature_names)
            or type(calibration.get("forward_sign")) not in (int, float)
            or calibration["forward_sign"] not in (-1, 1)
        ):
            raise ValueError(
                "Posture reference requires six finite features and a forward sign"
            )


def previewCalibration(points, settings, device):
    """input: validated desk landmarks, setup settings and current screen geometry.
    do: establish forward direction and check the chosen viewing reference.
    return: placement report, posture values, viewing xyz and forward_sign."""
    if not isinstance(settings.get("bands_mm", {}), dict):
        raise ValueError("bands_mm must be an object")
    head_offset = settings.get("head_offset_mm")
    axes = shoulderDirections(points, 1)
    measured = measurePosture(points, 1)
    head = measured["head_xyz_mm"]
    sign = None
    if head is not None and axes is not None and isVector(points.get("nose")):
        direction = dot(subtract(points["nose"], head), axes[1])
        if abs(direction) >= 1e-9:
            sign = 1 if direction > 0 else -1
    measured = measurePosture(points, sign)
    viewing = (
        [a + b for a, b in zip(head, head_offset)]
        if head is not None and isVector(head_offset)
        else None
    )
    report = checkScreenPlacement(
        viewing, device, settings.get("bands_mm", {}).get("x")
    )
    return {
        "placement": report,
        "posture": measured,
        "viewing_xyz_mm": viewing,
        "forward_sign": sign,
    }


def capturePersonCalibration(points, settings, device, person_id, confirmations):
    """input: fresh desk landmarks, settings, device pose, person id, confirmations.
    do: require placement checks, save six baseline values and actual viewing offset.
    return: a new validated calibration dictionary; raise valueerror if rejected."""
    if not isinstance(confirmations, dict):
        raise ValueError("Confirmations must be an object")
    preview = previewCalibration(points, settings, device)
    if preview["placement"]["status"] != "within_guidance":
        raise ValueError("Adjust placement or supply missing geometry before Save")
    if preview["posture"]["unavailable"]:
        raise ValueError("All five landmarks must be valid when saving a reference")
    if any(
        confirmations.get(k) is not True
        for k in (
            "supported_posture",
            "text_readable",
            "no_glare",
            "viewing_reference_measured",
        )
    ):
        raise ValueError(
            "Confirm support, readability, glare and this person's measured viewing-reference offset"
        )
    if (
        not isinstance(device.get("configuration_id"), str)
        or not device["configuration_id"]
    ):
        raise ValueError("Device configuration ID is required")
    saved = deepcopy(settings)
    saved.update(
        id=str(uuid4()),
        person_id=person_id,
        forward_sign=preview["forward_sign"],
        posture_reference=preview["posture"]["values"],
        neutral_head_to_shoulders_mm=preview["posture"]["head_to_shoulders_mm"],
        viewing_offset_mm=subtract(preview["viewing_xyz_mm"], device["screen_xyz_mm"]),
        distance_mm=preview["placement"]["checks"]["distance_mm"]["value"],
        angle_deg=preview["placement"]["checks"]["downward_angle_deg"]["value"],
        device_configuration_id=device["configuration_id"],
        placement_check=preview["placement"],
        user_confirmations=deepcopy(confirmations),
    )
    validateCalibration(saved)
    return saved
