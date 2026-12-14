"""Measure head position relative to the shoulders."""

import math
from landmarks import landmarkIndices
from decision.inputs import isFiniteNumber, isVector


def subtract(a, b):
    return [x - y for x, y in zip(a, b)]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def vectorLength(a):
    return math.sqrt(dot(a, a))


def unitVector(a):
    length = vectorLength(a)
    if not math.isfinite(length) or length < 1e-6:
        raise ValueError("Degenerate landmark geometry")
    return [x / length for x in a]


def crossProduct(a, b):
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def midpoint(a, b):
    return [(x + y) / 2 for x, y in zip(a, b)]


def angleDegrees(a, b):
    return math.degrees(math.atan2(a, b))


def measureHeadFeatures(points, up, width, forwardSign):
    """Use the saved shoulder width for distances and degrees for angles."""
    if (
        not all(isVector(points.get(k)) for k in landmarkIndices)
        or not isFiniteNumber(width)
        or width <= 0
    ):
        raise ValueError("Required landmarks unavailable")
    up = unitVector(up)
    shoulderCenter = midpoint(points["left_shoulder"], points["right_shoulder"])
    shoulderLine = subtract(points["right_shoulder"], points["left_shoulder"])
    widthRatio = vectorLength(shoulderLine) / width
    if not 0.65 <= widthRatio <= 1.35:
        raise ValueError("Landmark geometry changed")
    # Keep the right axis level when one shoulder is higher.
    shoulderRise = dot(shoulderLine, up)
    shoulderFlat = subtract(shoulderLine, [shoulderRise * x for x in up])
    right = unitVector(shoulderFlat)
    forward = [forwardSign * x for x in unitVector(crossProduct(right, up))]
    headCenter = midpoint(points["left_eye"], points["right_eye"])
    offset = subtract(headCenter, shoulderCenter)
    eyes = subtract(points["right_eye"], points["left_eye"])
    face = subtract(points["nose"], headCenter)
    if vectorLength(eyes) < 1e-6 or vectorLength(face) < 1e-6:
        raise ValueError("Degenerate head landmarks")
    eyeRise = dot(eyes, up)
    eyesFlat = subtract(eyes, [eyeRise * x for x in up])
    if dot(eyes, right) <= 0:
        raise ValueError("Eye order does not match the shoulders")
    faceRight = dot(face, right)
    faceForward = dot(face, forward)
    faceFlatLength = math.hypot(faceRight, faceForward)
    return {
        "shoulder_tilt_deg": angleDegrees(shoulderRise, vectorLength(shoulderFlat)),
        "head_forward_ratio": dot(offset, forward) / width,
        "head_side_ratio": dot(offset, right) / width,
        "head_roll_deg": angleDegrees(eyeRise, vectorLength(eyesFlat)),
        "head_pitch_deg": angleDegrees(dot(face, up), faceFlatLength),
        "head_yaw_deg": angleDegrees(-dot(eyes, forward), dot(eyes, right)),
    }
