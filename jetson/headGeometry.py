"""measure head offsets and angles from eyes, nose and shoulders."""

import math

# Calum's input order. YOLO uses different indices for the same five points.
landmarkIndices = {
    "nose": 0,
    "left_eye": 1,
    "right_eye": 2,
    "left_shoulder": 5,
    "right_shoulder": 6,
}


def isFiniteNumber(value):
    """return true for a finite int/float; false for booleans, nan or other values."""
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False  # json integers can exceed the range used by geometry.


def isVector(value, length=3):
    """return true for a list/tuple of the requested number of finite values."""
    if not isinstance(value, (list, tuple)) or len(value) != length:
        return False
    for item in value:
        if not isFiniteNumber(item):
            return False
    return True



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


def measureHeadFeatures(points, up, width, forwardSign):
    """offsets use saved shoulder width; angles are landmark proxies, not spinal angles."""
    if (
        not all(isVector(points.get(k)) for k in landmarkIndices)
        or not isFiniteNumber(width)
        or width <= 0
    ):
        raise ValueError("Required landmarks unavailable")
    up = unitVector(up)
    shoulderCenter = getMidpoint(points["left_shoulder"], points["right_shoulder"])
    shoulderLine = subtractVectors(points["right_shoulder"], points["left_shoulder"])
    widthRatio = vectorLength(shoulderLine) / width
    if not 0.65 <= widthRatio <= 1.35:
        raise ValueError("Landmark geometry changed")
    # remove the vertical part so a tilted shoulder line still gives a level right axis.
    shoulderRise = dotProduct(shoulderLine, up)
    shoulderFlat = subtractVectors(shoulderLine, [shoulderRise * x for x in up])
    right = unitVector(shoulderFlat)
    forward = [forwardSign * x for x in unitVector(crossProduct(right, up))]
    headCenter = getMidpoint(points["left_eye"], points["right_eye"])
    offset = subtractVectors(headCenter, shoulderCenter)
    eyes = subtractVectors(points["right_eye"], points["left_eye"])
    face = subtractVectors(points["nose"], headCenter)
    if vectorLength(eyes) < 1e-6 or vectorLength(face) < 1e-6:
        raise ValueError("Degenerate head landmarks")
    eyeRise = dotProduct(eyes, up)
    eyesFlat = subtractVectors(eyes, [eyeRise * x for x in up])
    if dotProduct(eyes, right) <= 0:
        raise ValueError("Eye order does not match the shoulders")
    faceRight = dotProduct(face, right)
    faceForward = dotProduct(face, forward)
    faceFlatLength = math.hypot(faceRight, faceForward)
    return {
        "shoulder_tilt_deg": angleDegrees(shoulderRise, vectorLength(shoulderFlat)),
        "head_forward_ratio": dotProduct(offset, forward) / width,
        "head_side_ratio": dotProduct(offset, right) / width,
        "head_roll_deg": angleDegrees(eyeRise, vectorLength(eyesFlat)),
        "head_pitch_deg": angleDegrees(dotProduct(face, up), faceFlatLength),
        "head_yaw_deg": angleDegrees(-dotProduct(eyes, forward), dotProduct(eyes, right)),
    }
