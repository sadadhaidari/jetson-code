"""Build the camera and movement readings used by EAMA's tracking view."""

from math import hypot
from time import monotonic

from headGeometry import landmarkIndices
from movement import cameraLabel, loadMovement, modelPoints


def cameraPoints(result, posture, depthReady):
    if result.keypoints is None or len(result.keypoints) != 1:
        return {}
    height, width = result.orig_shape
    points = {}
    rows = result.keypoints.data[0].cpu().numpy()
    for name, index in landmarkIndices.items():
        x, y, confidence = map(float, rows[index])
        if not (0.5 <= confidence <= 1 and 0 <= x < width and 0 <= y < height):
            continue
        xyz = posture.points.get(name) if depthReady else None
        quality = posture.quality.get(name) if xyz else None
        valid = bool(quality and quality["valid_fraction"] > 0.5 and quality["mad_mm"] <= 30)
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
            self.movement.window.reset()
            self.movement.score = None

    def report(self, result, posture, frame, timestamp, inferenceMs, gapMs=None, ageMs=None):
        now = monotonic()
        if self.webcam:
            ageMs = inferenceMs
        fresh = ageMs is not None and 0 <= ageMs <= 500 and 0 <= inferenceMs <= 500
        paired = fresh and gapMs is not None and 0 <= gapMs <= 5
        points = cameraPoints(result, posture, paired) if fresh else {}
        good = all(key in points and (self.webcam or points[key]["valid"]) for key in modelPoints)
        if self.start is None:
            self.start = now
        else:
            self.frames += 1
            self.tracked += int(good)
            elapsed = now - self.start
            if elapsed >= 1:
                self.rates = {"fps": round(self.frames / elapsed, 1), "trackedFps": round(self.tracked / elapsed, 1)}
                self.start = now
                self.frames = self.tracked = 0

        score = None
        count = 0
        if self.movement:
            try:
                score = self.movement.update(frame, timestamp, points)
                count = len(self.movement.window.rows)
            except Exception as error:
                print("Movement estimate stopped:", error)
                self.movement = None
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
            "distance": eyeDistance(points, result.orig_shape, self.intrinsics, paired) if points else None,
            "window": count,
            "modelLoaded": self.movement is not None,
            "advice": score,
        }
