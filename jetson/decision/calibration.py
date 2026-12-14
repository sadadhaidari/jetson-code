"""Check the desk setup and save a calibration for each person."""

import json
from copy import deepcopy
from math import hypot, isclose
from pathlib import Path
from uuid import uuid4

from landmarks import dot, isFiniteNumber, isVector, subtract
from .ergonomics import checkScreenPlacement, hasValidViewingSettings, viewingAngle
from .posture import eyeCenter, measurePosture, postureNames, shoulderDirections


def validateCalibration(calibration):
    """Reject incomplete or inconsistent calibration values before saving."""
    if not isinstance(calibration, dict):
        raise ValueError("calibration must be an object")
    for key in ("bands_mm", "uncertainty_mm"):
        if not isinstance(calibration.get(key), dict):
            raise ValueError(key + " must be an object")
    for key in ("id", "model_id", "person_id"):
        value = calibration.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError("Calibration needs id, model_id and person_id")

    checkPersonSettings(calibration)
    checkAxisLimits(calibration)
    checkViewingSettings(calibration)
    checkPostureSettings(calibration)


def checkPersonSettings(calibration):
    if calibration.get("reference_method") != "eye_midpoint":
        raise ValueError("Set a new eye_midpoint reference with both eyes in view.")
    for key in ("head_offset_mm", "neutral_head_to_shoulders_mm"):
        if not isVector(calibration.get(key)):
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


def checkAxisLimits(calibration):
    for axis in "xyz":
        band = calibration["bands_mm"].get(axis)
        uncertainty = calibration["uncertainty_mm"].get(axis)
        validBand = isFiniteNumber(band) and band > 0
        validUncertainty = isFiniteNumber(uncertainty) and uncertainty >= 0
        if not validBand or not validUncertainty:
            raise ValueError("Each axis needs a positive band and nonnegative uncertainty")

    axes = calibration.get("enabled_axes")
    if not isinstance(axes, list) or not axes:
        raise ValueError("Enable at least one axis.")
    for axis in axes:
        if axis not in ("x", "y", "z"):
            raise ValueError("Each axis must be x, y or z.")


def checkViewingSettings(calibration):
    distance = calibration.get("distance_mm")
    angle = calibration.get("angle_deg")
    if not hasValidViewingSettings(distance, angle):
        raise ValueError("Viewing distance or angle is outside the selected range.")
    if "viewing_offset_mm" not in calibration:
        return

    offset = calibration["viewing_offset_mm"]
    if not isVector(offset) or offset[2] <= 0:
        raise ValueError("Saved viewing offset must be finite and in front of the user")
    if not isclose(hypot(*offset), distance) or not isclose(viewingAngle(offset), angle):
        raise ValueError("Distance and angle must match the saved XYZ viewing offset")


def checkPostureSettings(calibration):
    limits = calibration.get("posture_limits", {})
    if not isinstance(limits, dict):
        raise ValueError("posture_limits must be an object")
    for name, limit in limits.items():
        if name not in postureNames or not isinstance(limit, dict):
            raise ValueError("Invalid posture limit for " + str(name))
        start = limit.get("enter")
        clear = limit.get("exit")
        if not isFiniteNumber(start) or not isFiniteNumber(clear):
            raise ValueError("Each posture limit needs a start and a reset value.")
        # Separate limits keep the warning from flickering near the cutoff.
        if not 0 <= clear < start:
            raise ValueError("Each posture limit needs 0 <= exit < enter")

    if "posture_reference" not in calibration:
        return
    reference = calibration["posture_reference"]
    if not isinstance(reference, dict):
        raise ValueError("Expected a saved posture.")
    for name in postureNames:
        if not isFiniteNumber(reference.get(name)):
            raise ValueError("Missing or invalid reference for " + name)
    sign = calibration.get("forward_sign")
    if not isFiniteNumber(sign) or sign not in (-1, 1):
        raise ValueError("Forward direction must be 1 or -1.")


def previewCalibration(points, settings, device):
    """Check the screen position before the user saves a reference."""
    if not isinstance(settings.get("bands_mm", {}), dict):
        raise ValueError("bands_mm must be an object")
    headOffset = settings.get("head_offset_mm")
    axes = shoulderDirections(points, 1)
    head = eyeCenter(points)
    sign = None
    # The nose tells us which side of the shoulder line is forward.
    if head is not None and axes is not None and isVector(points.get("nose")):
        _, forward = axes
        direction = dot(subtract(points["nose"], head), forward)
        if abs(direction) >= 1e-9:
            sign = 1 if direction > 0 else -1
    measured = measurePosture(points, sign)
    viewing = None
    if head is not None and isVector(headOffset):
        viewing = [position + shift for position, shift in zip(head, headOffset)]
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
    """Save the viewing offset and posture for this person."""
    if not isinstance(confirmations, dict):
        raise ValueError("Confirmations must be an object")
    preview = previewCalibration(points, settings, device)
    if preview["placement"]["status"] != "within_guidance":
        raise ValueError("Adjust placement or supply missing geometry before Save")
    if preview["posture"]["unavailable"]:
        raise ValueError("All five landmarks must be valid when saving a reference")
    # The camera cannot tell whether the user has support or can read the screen.
    for item in ("supported_posture", "text_readable", "no_glare", "viewing_reference_measured"):
        if confirmations.get(item) is not True:
            raise ValueError(
                "Confirm support, readability, glare and this person's measured viewing-reference offset"
            )
    configuration = device.get("configuration_id")
    if not isinstance(configuration, str) or not configuration:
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


class ProfileStore:
    """Store each user's checked calibration in profiles.json."""

    def __init__(self, folder):
        self.path = Path(folder) / "profiles.json"

    def read(self):
        if not self.path.exists():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid profile store")
        return data

    def list(self):
        return [
            {"person_id": key, "name": value["name"]}
            for key, value in self.read().items()
        ]

    def load(self, person_id):
        saved = self.read()[person_id]["calibration"]
        validateCalibration(saved)
        if saved["person_id"] != person_id:
            raise ValueError("Profile key does not match its calibration person_id")
        return deepcopy(saved)

    def save(self, name, calibration):
        """Validate the calibration before replacing the saved profile."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Profile name is required")
        validateCalibration(calibration)
        data = self.read()
        data[calibration["person_id"]] = {
            "name": name.strip(),
            "calibration": deepcopy(calibration),
        }
        text = json.dumps(data, indent=2, allow_nan=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(self.path)
