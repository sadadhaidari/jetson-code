"""Check the screen position against the selected viewing limits."""

from math import atan2, degrees, hypot

from landmarks import isFiniteNumber, isVector, subtract

SOURCE = "https://www.osha.gov/etools/computer-workstations/components/monitors"
# These are the monitor placement ranges used in the simulation.
DISTANCE_RANGE_MM = (500, 1000)
VIEWING_ANGLE_RANGE_DEG = (15, 20)


def viewingAngle(offset):
    """Return the downward angle from the eyes to the screen center in degrees."""
    x, height, depth = offset
    return degrees(atan2(height, hypot(x, depth)))


def hasValidViewingSettings(distanceMm, angleDegrees):
    """Check that both the viewing distance and angle are in range."""
    return (
        isFiniteNumber(distanceMm)
        and DISTANCE_RANGE_MM[0] <= distanceMm <= DISTANCE_RANGE_MM[1]
        and isFiniteNumber(angleDegrees)
        and VIEWING_ANGLE_RANGE_DEG[0] <= angleDegrees <= VIEWING_ANGLE_RANGE_DEG[1]
    )


def checkRange(value, limits, units):
    minimum, maximum = limits
    return {
        "value": value,
        "status": "pass" if minimum <= value <= maximum else "fail",
        "criterion": f"{minimum} to {maximum} {units}",
        "source": SOURCE,
    }


def checkScreenPlacement(eyePosition, device, alignmentToleranceMm):
    """Check the screen center and the highest point of its top edge."""
    screen = device.get("screen_xyz_mm")
    canMeasure = isVector(eyePosition) and isVector(screen) and device.get("position_valid") is True
    if canMeasure:
        offset = subtract(eyePosition, screen)
        checks = checkScreenCenter(offset, alignmentToleranceMm)
    else:
        checks = {}
        for name in ("distance_mm", "downward_angle_deg", "screen_in_front", "lateral_offset_mm"):
            checks[name] = {
                "value": None,
                "status": "unknown",
                "reason": "Valid viewing point and screen pose required",
            }

    # Tilting the screen can raise its top edge above the eyes.
    top = device.get("screen_top_xyz_mm")
    height = None
    heightStatus = "unknown"
    if canMeasure and isVector(top):
        height = top[1] - eyePosition[1]
        heightStatus = "pass" if height <= 0 else "fail"
    checks["screen_top_above_reference_mm"] = {
        "value": height,
        "status": heightStatus,
        "criterion": "Top of screen at or below viewing level",
        "source": SOURCE,
    }

    statuses = [check["status"] for check in checks.values()]
    # Report a known problem even if another measurement is missing.
    status = "within_guidance"
    if "fail" in statuses:
        status = "adjust_placement"
    elif "unknown" in statuses:
        status = "incomplete"
    return {
        "status": status,
        "checks": checks,
        "scope": "Screen placement only; support, readability and glare require user confirmation.",
    }


def checkScreenCenter(offset, tolerance):
    side, _, depth = offset
    sideStatus = "unknown"
    if isFiniteNumber(tolerance) and tolerance > 0:
        sideStatus = "pass" if abs(side) <= tolerance else "fail"
    else:
        tolerance = None
    return {
        "distance_mm": checkRange(hypot(*offset), DISTANCE_RANGE_MM, "mm"),
        "downward_angle_deg": checkRange(viewingAngle(offset), VIEWING_ANGLE_RANGE_DEG, "degrees"),
        "screen_in_front": {
            "value": depth,
            "status": "pass" if depth > 0 else "fail",
            "criterion": "Screen in front of viewing reference in desk frame",
        },
        "lateral_offset_mm": {
            "value": side,
            "status": sideStatus,
            "criterion": "Configured tolerance; not an OSHA numeric limit",
            "tolerance_mm": tolerance,
        },
    }
