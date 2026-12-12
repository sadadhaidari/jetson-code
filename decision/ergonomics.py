"""check measurable screen placement against selected workstation guidance."""

from math import atan2, degrees, hypot
from .inputs import isFiniteNumber, isVector

SOURCE = "https://www.osha.gov/etools/computer-workstations/components/monitors"
# selected osha general monitor guidance, not universal medical pass/fail limits.
DISTANCE_RANGE_MM = (500, 1000)
VIEWING_ANGLE_RANGE_DEG = (15, 20)


def hasValidViewingSettings(distance_mm, angle_deg):
    """return true when finite distance/angle values fit the selected guidance."""
    return (
        isFiniteNumber(distance_mm)
        and DISTANCE_RANGE_MM[0] <= distance_mm <= DISTANCE_RANGE_MM[1]
        and isFiniteNumber(angle_deg)
        and VIEWING_ANGLE_RANGE_DEG[0] <= angle_deg <= VIEWING_ANGLE_RANGE_DEG[1]
    )


def checkScreenPlacement(viewing_xyz_mm, device, alignment_tolerance_mm):
    """input: viewing xyz, screen center/top xyz and lateral allowance, all in mm.
    do: compare distance, downward angle, alignment and top height with criteria.
    return: per-check value/status/criterion and an overall placement status."""
    checks = {}
    screen = device.get("screen_xyz_mm")
    valid = (
        isVector(viewing_xyz_mm)
        and isVector(screen)
        and device.get("position_valid") is True
    )
    if valid:
        offset = [a - b for a, b in zip(viewing_xyz_mm, screen)]
        distance = hypot(*offset)
        angle = degrees(atan2(offset[1], hypot(offset[0], offset[2])))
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
        aligned = isFiniteNumber(alignment_tolerance_mm) and alignment_tolerance_mm > 0
        checks["lateral_offset_mm"] = {
            "value": offset[0],
            "status": ("pass" if abs(offset[0]) <= alignment_tolerance_mm else "fail")
            if aligned
            else "unknown",
            "criterion": "Configured tolerance; not an OSHA numeric limit",
            "tolerance_mm": alignment_tolerance_mm if aligned else None,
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
    # supply the highest point of the visible screen edge, including panel tilt.
    top = device.get("screen_top_xyz_mm")
    top_delta = top[1] - viewing_xyz_mm[1] if valid and isVector(top) else None
    checks["screen_top_above_reference_mm"] = {
        "value": top_delta,
        "status": ("pass" if top_delta <= 0 else "fail")
        if top_delta is not None
        else "unknown",
        "criterion": "Top of screen at or below viewing level",
        "source": SOURCE,
    }
    statuses = [check["status"] for check in checks.values()]
    status = (
        "adjust_placement"
        if "fail" in statuses
        else "incomplete"
        if "unknown" in statuses
        else "within_guidance"
    )
    return {
        "status": status,
        "checks": checks,
        "scope": "Screen placement only; support, readability and glare require user confirmation.",
    }
