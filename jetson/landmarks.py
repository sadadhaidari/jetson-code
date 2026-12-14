"""Five landmarks shared by the camera, posture checks and movement model."""

from decision.inputs import isFiniteNumber

maxPairGapMs = 5

# Calum's input order. YOLO uses different indices for the same five points.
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
# The same five points in the 33-row array used by the threading branch.
teamIndices = [0, 2, 5, 11, 12]


def imageLandmarks(keypoints, frameShape):
    """Yield the visible points in image pixels before the preview is mirrored."""
    height, width = frameShape
    for name, index in landmarkIndices.items():
        x, y, confidence = map(float, keypoints[index])
        if 0.5 <= confidence <= 1 and 0 <= x < width and 0 <= y < height:
            yield name, x, y, confidence


def validDepth(quality):
    """Require over half the patch and at most 30 mm of depth spread."""
    if not isinstance(quality, dict):
        return False
    fraction = quality.get("valid_fraction")
    spread = quality.get("mad_mm")
    return (isFiniteNumber(fraction) and 0.5 < fraction <= 1
            and isFiniteNumber(spread) and 0 <= spread <= 30)


# x and y are fractions of the image. xyzMm is [right, down, forward] from the camera.
# valid means the point has usable measured depth. A webcam point can still have x and y.
def cameraPoints(result, posture, depthReady):
    """Build one frame for movement, decisions and the desktop. Missing depth stays None."""
    if result.keypoints is None or len(result.keypoints) != 1:
        return {}
    height, width = result.orig_shape
    points = {}
    rows = result.keypoints.data[0].cpu().numpy()
    for name, x, y, confidence in imageLandmarks(rows, result.orig_shape):
        xyz = posture.points.get(name) if depthReady else None
        quality = posture.quality.get(name) if xyz is not None else None
        valid = validDepth(quality)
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
