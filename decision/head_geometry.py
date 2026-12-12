"""measure head offsets and angles from eyes, nose and shoulders."""

import math
from .inputs import isFiniteNumber, isVector


def subtractVectors(a, b):
    return [x - y for x, y in zip(a, b)]


def dotProduct(a, b):
    return sum(x * y for x, y in zip(a, b))


def vectorLength(a):
    return math.sqrt(dotProduct(a, a))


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


def getMidpoint(a, b):
    return [(x + y) / 2 for x, y in zip(a, b)]


def angleDegrees(a, b):
    return math.degrees(math.atan2(a, b))


def measureHeadFeatures(points, up, width, forward_sign):
    """offsets use saved shoulder width; angles are landmark proxies, not spinal angles."""
    required = ["left_shoulder", "right_shoulder", "left_eye", "right_eye", "nose"]
    if (
        not all(isVector(points.get(k)) for k in required)
        or not isFiniteNumber(width)
        or width <= 0
    ):
        raise ValueError("Required landmarks unavailable")
    up = unitVector(up)
    shoulder_center = getMidpoint(points["left_shoulder"], points["right_shoulder"])
    shoulder_line = subtractVectors(points["right_shoulder"], points["left_shoulder"])
    width_ratio = vectorLength(shoulder_line) / width
    if not 0.65 <= width_ratio <= 1.35:
        raise ValueError("Landmark geometry changed")
    # remove the vertical part so a tilted shoulder line still gives a level right axis.
    shoulder_rise = dotProduct(shoulder_line, up)
    shoulder_flat = subtractVectors(shoulder_line, [shoulder_rise * x for x in up])
    right = unitVector(shoulder_flat)
    forward = [forward_sign * x for x in unitVector(crossProduct(right, up))]
    head_center = getMidpoint(points["left_eye"], points["right_eye"])
    offset = subtractVectors(head_center, shoulder_center)
    eyes = subtractVectors(points["right_eye"], points["left_eye"])
    face = subtractVectors(points["nose"], head_center)
    if vectorLength(eyes) < 1e-6 or vectorLength(face) < 1e-6:
        raise ValueError("Degenerate head landmarks")
    eyeRise = dotProduct(eyes, up)
    eyesFlat = subtractVectors(eyes, [eyeRise * x for x in up])
    if dotProduct(eyes, right) <= 0:
        raise ValueError("Eye order does not match the shoulders")
    face_right = dotProduct(face, right)
    face_forward = dotProduct(face, forward)
    face_flat_length = math.hypot(face_right, face_forward)
    return {
        "shoulder_tilt_deg": angleDegrees(shoulder_rise, vectorLength(shoulder_flat)),
        "head_forward_ratio": dotProduct(offset, forward) / width,
        "head_side_ratio": dotProduct(offset, right) / width,
        "head_roll_deg": angleDegrees(eyeRise, vectorLength(eyesFlat)),
        "head_pitch_deg": angleDegrees(dotProduct(face, up), face_flat_length),
        "head_yaw_deg": angleDegrees(-dotProduct(eyes, forward), dotProduct(eyes, right)),
    }
