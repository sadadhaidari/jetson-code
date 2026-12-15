"""Five landmarks shared by the camera, posture checks and movement model."""

import math

maxPairGapMs = 5
assumedEyeSpacingMm = 63

# Read the YOLO rows for the nose, both eyes and both shoulders.
landmarkIndices = {
    "nose": 0,
    "left_eye": 1,
    "right_eye": 2,
    "left_shoulder": 5,
    "right_shoulder": 6,
}


def cameraLabel(name):
    first, _, second = name.partition("_")
    return first + second.title()


modelPoints = tuple(cameraLabel(name) for name in landmarkIndices)
# Calum's code expects those five points in these rows of a 33-row array.
teamIndices = [0, 2, 5, 11, 12]


def imageLandmarks(keypoints, frameShape):
    """Keep points inside the image with at least 50% confidence."""
    height, width = frameShape
    for name, index in landmarkIndices.items():
        x, y, confidence = map(float, keypoints[index])
        if 0.5 <= confidence <= 1 and 0 <= x < width and 0 <= y < height:
            yield name, x, y, confidence


def selectUser(result):
    """Ignore partial detections at the sides when one user is clearly in view."""
    if result.keypoints is None or len(result.keypoints) < 2:
        return result

    width = result.orig_shape[1]
    boxes = result.boxes.xyxy.cpu().numpy()
    poses = result.keypoints.data.cpu().numpy()
    user = None
    for index, rows in enumerate(poses):
        left, _, right, _ = boxes[index]
        points = list(imageLandmarks(rows, result.orig_shape))
        if len(points) < len(landmarkIndices):
            # A partial person must stay entirely outside the middle third.
            if right <= width / 3 or left >= 2 * width / 3:
                continue
            return result

        # Keep the normal pause if two people have all five points.
        center = (left + right) / 2
        if user is not None or not width / 4 <= center <= 3 * width / 4:
            return result
        user = index

    return result if user is None else result[user]


def isFiniteNumber(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False  # A large JSON integer may not fit in a float.


def isVector(value, length=3):
    if not isinstance(value, (list, tuple)) or len(value) != length:
        return False
    return all(isFiniteNumber(item) for item in value)


def validDepth(quality):
    """Require depth for over half the pixels and a median difference of 30 mm or less."""
    if not isinstance(quality, dict):
        return False
    fraction = quality.get("valid_fraction")
    spread = quality.get("mad_mm")
    if not isFiniteNumber(fraction) or not isFiniteNumber(spread):
        return False
    enoughPixels = 0.5 < fraction <= 1
    consistentDepth = 0 <= spread <= 30
    return enoughPixels and consistentDepth


def cameraPoints(result, posture, depthReady):
    """Keep the image position even if the camera cannot measure depth."""
    if result.keypoints is None or len(result.keypoints) != 1:
        return {}
    height, width = result.orig_shape
    points = {}
    rows = result.keypoints.data[0].cpu().numpy()
    for name, x, y, confidence in imageLandmarks(rows, result.orig_shape):
        xyz = posture.points.get(name) if depthReady else None
        quality = posture.quality.get(name) if xyz is not None else None
        valid = validDepth(quality)
        # The preview uses x and y. Only a valid depth adds a 3D position.
        points[cameraLabel(name)] = {
            "x": x / width,
            "y": y / height,
            "confidence": confidence,
            "depthMm": xyz[2] if valid else None,
            "xyzMm": xyz if valid else None,
            "valid": valid,
        }
    # A pair of shoulders alone can be a chair or a lamp in a dark room.
    if not any(name in points for name in ("nose", "leftEye", "rightEye")):
        return {}
    return points


def cameraXyz(x, y, depth, intrinsics):
    """Measure right, down and forward from the camera in millimeters."""
    fx, fy, cx, cy = intrinsics
    return [(x - cx) * depth / fx, (y - cy) * depth / fy, depth]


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
    if not isFiniteNumber(width) or width <= 0:
        raise ValueError("Required landmarks unavailable")
    for name in landmarkIndices:
        if not isVector(points.get(name)):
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
    eyeWidth = dot(eyes, right)
    if eyeWidth <= 0:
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
        "head_yaw_deg": angleDegrees(-dot(eyes, forward), eyeWidth),
    }
