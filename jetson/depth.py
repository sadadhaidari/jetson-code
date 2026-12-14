"""Read OAK-D depth at each landmark and check posture in 3D."""

from time import monotonic

import numpy as np

from landmarks import cameraXyz, imageLandmarks
from postureAssessment import PostureAssessment


def depthAt(depthMm, x, y, k=5):
    """Use x and y from 0 to 1. Return depth in millimeters or None."""
    patch = depthPatch(depthMm, x, y, k)
    # A zero means the camera could not measure that pixel.
    valid = patch[patch > 0]
    if valid.size == 0:
        return None
    # The middle reading reduces the effect of a stray background pixel.
    return float(np.median(valid))


def depthPatch(depthMm, x, y, k=5):
    height, width = depthMm.shape
    column = int(np.clip(x * width, 0, width - 1))
    row = int(np.clip(y * height, 0, height - 1))
    top = max(0, row - k)
    left = max(0, column - k)
    return depthMm[top:row + k + 1, left:column + k + 1]


def depthLandmarks(keypoints, depthMm, frameShape, intrinsics):
    points = {}
    quality = {}
    if depthMm is None or depthMm.shape != frameShape or depthMm.dtype != np.uint16:
        return points, quality

    frameHeight, frameWidth = frameShape
    for name, x, y, _ in imageLandmarks(keypoints, frameShape):
        imageX = x / frameWidth
        imageY = y / frameHeight
        patch = depthPatch(depthMm, imageX, imageY)
        valid = patch[patch > 0].astype(float)
        # Skip the point unless more than half of its nearby pixels have depth.
        if valid.size <= patch.size / 2:
            continue
        depth = depthAt(depthMm, imageX, imageY)
        if depth is None or not np.isfinite(depth) or depth <= 0:
            continue
        depth = float(depth)
        points[name] = cameraXyz(x, y, depth, intrinsics)
        # A large spread can mean the patch covers both the user and the background.
        differences = np.abs(valid - depth)
        quality[name] = {
            "mad_mm": float(np.median(differences)),
            "valid_fraction": valid.size / patch.size,
        }
    return points, quality


class DepthPosture:
    def __init__(self, cameraMatrix):
        matrix = np.asarray(cameraMatrix, dtype=float)
        if (
            matrix.shape != (3, 3)
            or not np.isfinite(matrix).all()
            or min(matrix[0, 0], matrix[1, 1]) <= 0
        ):
            raise RuntimeError("The OAK-D color camera calibration is unavailable.")
        focalX = float(matrix[0, 0])
        focalY = float(matrix[1, 1])
        centerX = float(matrix[0, 2])
        centerY = float(matrix[1, 2])
        self.intrinsics = (focalX, focalY, centerX, centerY)
        self.assessment = PostureAssessment()
        self.readyAt = None
        self.points = {}
        self.quality = {}

    def checkPose(self, result, depthMm, frameNumber, ageMs, now):
        self.points = {}
        self.quality = {}
        if result.keypoints is None or len(result.keypoints) != 1:
            self.assessment.markUnavailable("tracking_lost")
            self.readyAt = None
            return "Keep one person in view"

        keypoints = result.keypoints.data[0].cpu().numpy()
        self.points, self.quality = depthLandmarks(
            keypoints, depthMm, result.orig_shape, self.intrinsics
        )
        view = {
            "source_session_id": "oak",
            "source_kind": "oak",
            "source_frame": frameNumber,
            "status": "tracking",
            "capture_age_ms": ageMs,
            "geometry_source": "depthai_v2_cam_a_calibration_mesh",
            "points": self.points,
            "point_quality": self.quality,
        }
        posture = self.assessment.assessFrame(view, now)

        state = posture["state"]
        self.readyAt = None if state == "unavailable" else now
        if state == "calibrating":
            percent = int(posture["progress"] * 100)
            return f"Hold still: {percent}%"
        if posture["reason"] == "reference_unstable":
            return "Press R and hold still"
        return {
            "unavailable": "Need a clear view and depth",
            "uncalibrated": "Press R to save your reference",
            "aligned": "Aligned",
            "checking": "Checking head position",
            "adjust": "Adjust head position",
        }[state]

    def startReference(self):
        if self.readyAt is None or monotonic() - self.readyAt > 0.5:
            return False
        try:
            self.assessment.startReference({"supported": True, "camera_upright": True})
        except ValueError:
            return False
        return True

    def pause(self):
        self.readyAt = None
        self.assessment.capture = None
        self.assessment.markUnavailable("paused")

    def handleKey(self, key):
        if key == ord("r"):
            self.startReference()
