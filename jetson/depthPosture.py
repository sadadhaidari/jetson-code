from time import monotonic

import numpy as np

from depth import depthAt, depthPatch
from landmarks import imageLandmarks
from postureAssessment import PostureAssessment


def depthLandmarks(keypoints, depthMm, frameShape, intrinsics):
    points = {}
    quality = {}
    if depthMm is None or depthMm.shape != frameShape or depthMm.dtype != np.uint16:
        return points, quality

    frameHeight, frameWidth = frameShape
    fx, fy, cx, cy = intrinsics
    for name, x, y, _ in imageLandmarks(keypoints, frameShape):
        u, v = x / frameWidth, y / frameHeight
        patch = depthPatch(depthMm, u, v)
        valid = patch[patch > 0].astype(float)
        if valid.size <= patch.size / 2:
            continue
        z = depthAt(depthMm, u, v)
        if z is None or not np.isfinite(z) or z <= 0:
            continue
        z = float(z)
        points[name] = [(x - cx) * z / fx, (y - cy) * z / fy, z]
        quality[name] = {
            "mad_mm": float(np.median(np.abs(valid - z))),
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
        self.intrinsics = tuple(map(float, (matrix[0, 0], matrix[1, 1], matrix[0, 2], matrix[1, 2])))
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
        points, quality = depthLandmarks(keypoints, depthMm, result.orig_shape, self.intrinsics)
        self.points, self.quality = points, quality
        view = {
            "source_session_id": "oak",
            "source_kind": "oak",
            "source_frame": frameNumber,
            "status": "tracking",
            "capture_age_ms": ageMs,
            "geometry_source": "depthai_v2_cam_a_calibration_mesh",
            "points": points,
            "point_quality": quality,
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
