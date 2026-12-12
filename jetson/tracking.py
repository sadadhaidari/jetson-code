"""Build the camera and movement readings used by EAMA's tracking view."""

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
    return points


class Tracking:
    def __init__(self, backend, webcam):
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
            "window": count,
            "modelLoaded": self.movement is not None,
            "advice": score,
        }
