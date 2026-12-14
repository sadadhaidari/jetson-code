"""Build the camera and movement readings used by EAMA's tracking view."""

from math import hypot
from time import monotonic

from landmarks import cameraPoints, maxPairGapMs, modelPoints
from movement import loadMovement


def eyeDistance(points, shape, intrinsics, paired):
    """Compare the same two eyes in RGB and aligned stereo, along the camera axis."""
    left, right = points.get("leftEye"), points.get("rightEye")
    if not left or not right:
        return None

    height, width = shape
    dx = (left["x"] - right["x"]) * width
    dy = (left["y"] - right["y"]) * height
    eyePixels = hypot(dx, dy)
    if dx <= 0 or eyePixels < 8:
        return None

    stereo = None
    if paired and left["valid"] and right["valid"]:
        stereo = (left["depthMm"] + right["depthMm"]) / 2

    # A turned head foreshortens the eye span. Don't interpret that as moving away.
    nose = points.get("nose")
    centered = nose and abs(nose["x"] - (left["x"] + right["x"]) / 2) * width < dx * 0.30
    reliable = centered and min(left["confidence"], right["confidence"], nose["confidence"]) >= 0.7
    image = None
    if reliable and intrinsics is not None:
        fx, fy = float(intrinsics[0][0]), float(intrinsics[1][1])
        if fx > 0 and fy > 0:
            # 63 mm is a starting estimate. Never fit it to stereo measurements.
            image = 63 / hypot(dx / fx, dy / fy)
    return {
        "eyePixels": eyePixels if reliable else None,
        "imageMm": image,
        "stereoMm": stereo,
        "differenceMm": image - stereo if image is not None and stereo is not None else None,
    }


class Tracking:
    def __init__(self, backend, webcam, intrinsics=None):
        self.intrinsics = intrinsics
        self.backend = backend
        self.webcam = webcam
        self.movement = None
        if not webcam:
            try:
                self.movement = loadMovement()
            except Exception as error:
                # The optional checkpoint must never prevent the camera from starting.
                print("Movement model unavailable:", error)
        self.reset()

    def reset(self):
        self.start = None
        self.frames = self.tracked = 0
        self.rates = {}
        if self.movement:
            self.movement.reset()

    def report(self, result, posture, frame, timestamp, inferenceMs, gapMs=None, ageMs=None):
        now = monotonic()
        if self.webcam:
            ageMs = inferenceMs
        fresh = ageMs is not None and 0 <= ageMs <= 500 and 0 <= inferenceMs <= 500
        depthOnTime = gapMs is not None and 0 <= gapMs <= maxPairGapMs
        paired = not self.webcam and fresh and depthOnTime
        points = cameraPoints(result, posture, paired) if fresh else {}

        self.updateFrameRate(points, now)
        score = self.scoreMovement(frame, timestamp, points)
        count = len(self.movement.window.rows) if self.movement else 0
        distance = None
        if points:
            distance = eyeDistance(points, result.orig_shape, self.intrinsics, paired)

        return {
            **self.rates,
            "frame": frame,
            "time": timestamp,
            "backend": self.backend,
            "inferenceMs": round(inferenceMs, 1),
            "pairGapMs": gapMs,
            "ageMs": ageMs,
            "paired": paired,
            "points": points,
            "distance": distance,
            "window": count,
            "modelLoaded": self.movement is not None,
            "advice": score,
        }

    def updateFrameRate(self, points, now):
        if self.start is None:
            self.start = now
            return

        self.frames += 1
        if self.hasAllFivePoints(points):
            self.tracked += 1
        elapsed = now - self.start
        if elapsed >= 1:
            self.rates = {
                "fps": round(self.frames / elapsed, 1),
                "trackedFps": round(self.tracked / elapsed, 1),
            }
            self.start = now
            self.frames = 0
            self.tracked = 0

    def hasAllFivePoints(self, points):
        for name in modelPoints:
            if name not in points:
                return False
            if not self.webcam and not points[name]["valid"]:
                return False
        return True

    def scoreMovement(self, frame, timestamp, points):
        if self.movement is None:
            return None
        try:
            return self.movement.update(frame, timestamp, points)
        except Exception as error:
            # Keep the camera running if the optional model fails.
            print("Movement estimate stopped:", error)
            self.movement = None
            return None
