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
    """Return true when finite distance/angle values fit the selected guidance."""
    return (
        isFiniteNumber(distanceMm)
        and DISTANCE_RANGE_MM[0] <= distanceMm <= DISTANCE_RANGE_MM[1]
        and isFiniteNumber(angleDegrees)
        and VIEWING_ANGLE_RANGE_DEG[0] <= angleDegrees <= VIEWING_ANGLE_RANGE_DEG[1]
    )


def checkScreenPlacement(eyePosition, device, alignmentToleranceMm):
    """Check screen distance, angle, alignment and height."""
    checks = {}
    screen = device.get("screen_xyz_mm")
    valid = (
        isVector(eyePosition)
        and isVector(screen)
        and device.get("position_valid") is True
    )
    if valid:
        offset = subtract(eyePosition, screen)
        distance = hypot(*offset)
        angle = viewingAngle(offset)
        checks["distance_mm"] = {
            "value": distance,
            "status": "pass"
            if DISTANCE_RANGE_MM[0] <= distance <= DISTANCE_RANGE_MM[1]
            else "fail",
            "criterion": f"{DISTANCE_RANGE_MM[0]} to {DISTANCE_RANGE_MM[1]} mm",
            "source": SOURCE,
        }
        checks["downward_angle_deg"] = {
            "value": angle,
            "status": "pass"
            if VIEWING_ANGLE_RANGE_DEG[0] <= angle <= VIEWING_ANGLE_RANGE_DEG[1]
            else "fail",
            "criterion": f"{VIEWING_ANGLE_RANGE_DEG[0]} to {VIEWING_ANGLE_RANGE_DEG[1]} degrees",
            "source": SOURCE,
        }
        checks["screen_in_front"] = {
            "value": offset[2],
            "status": "pass" if offset[2] > 0 else "fail",
            "criterion": "Screen in front of viewing reference in desk frame",
        }
        aligned = isFiniteNumber(alignmentToleranceMm) and alignmentToleranceMm > 0
        checks["lateral_offset_mm"] = {
            "value": offset[0],
            "status": ("pass" if abs(offset[0]) <= alignmentToleranceMm else "fail")
            if aligned
            else "unknown",
            "criterion": "Configured tolerance; not an OSHA numeric limit",
            "tolerance_mm": alignmentToleranceMm if aligned else None,
        }
    else:
        for name in (
            "distance_mm",
            "downward_angle_deg",
            "screen_in_front",
            "lateral_offset_mm",
        ):
            checks[name] = {
                "value": None,
                "status": "unknown",
                "reason": "Valid viewing point and screen pose required",
            }
    # Use the highest point of the screen after tilt.
    top = device.get("screen_top_xyz_mm")
    topDelta = top[1] - eyePosition[1] if valid and isVector(top) else None
    checks["screen_top_above_reference_mm"] = {
        "value": topDelta,
        "status": ("pass" if topDelta <= 0 else "fail")
        if topDelta is not None
        else "unknown",
        "criterion": "Top of screen at or below viewing level",
        "source": SOURCE,
    }
    statuses = [check["status"] for check in checks.values()]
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
