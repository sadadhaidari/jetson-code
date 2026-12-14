"""Prepare 60 consecutive frames for Calum's movement model."""

from collections import deque
from pathlib import Path

import numpy as np

from landmarks import modelPoints, teamIndices


def movementRows(points):
    """One row per point in the order expected by the movement model."""
    rows = []
    for name in modelPoints:
        point = points.get(name)
        if not point or not point.get("valid"):
            return None
        rows.append([point["x"], point["y"], point["depthMm"], point["confidence"]])
    rows = np.asarray(rows, dtype=np.float32)
    if not np.isfinite(rows).all() or (rows[:, 2] <= 0).any():
        return None
    return rows


def threadingInput(report):
    """Send Calum's code 33 rows of points and the frame time in milliseconds."""
    if not report["paired"]:
        return None
    rows = movementRows(report["points"])
    if rows is None:
        return None
    # Fill only the five rows we track. Leave the other 28 rows at zero.
    landmarks = np.zeros((33, 4), dtype=np.float32)
    landmarks[teamIndices] = rows
    return landmarks, int(report["time"] * 1000)


class MovementWindow:
    def __init__(self, mean, std):
        self.mean = np.asarray(mean, dtype=np.float32)
        self.std = np.asarray(std, dtype=np.float32)
        correctSize = self.mean.shape == (18,) and self.std.shape == (18,)
        finiteValues = np.isfinite(self.mean).all() and np.isfinite(self.std).all()
        positiveScales = (self.std > 0).all()
        if not correctSize or not finiteValues or not positiveScales:
            raise ValueError("Expected 18 finite displacement means and positive scales.")
        self.reset()

    def reset(self):
        self.history = deque(maxlen=15)
        self.rows = deque(maxlen=60)
        self.times = deque(maxlen=60)
        self.lastFrame = None
        self.count = 0

    def add(self, frame, timestamp, points):
        """Build two seconds of consecutive frames for Calum's model."""
        if self.lastFrame is not None:
            # A missing frame can make a small movement look like a jump.
            gapSeconds = timestamp - self.times[-1]
            if frame != self.lastFrame + 1 or not 0 < gapSeconds <= 0.1:
                self.reset()

        values = movementRows(points)
        if values is None or not np.isfinite(timestamp):
            self.reset()
            return None

        row = self.frameFeatures(values)
        self.rows.append(row)
        self.times.append(timestamp)
        self.lastFrame = frame
        self.count += 1

        if not self.timeToScore():
            return None
        # Even 60 frames can cover too much time if the camera slows down.
        duration = timestamp - self.times[0]
        if not 1.85 <= duration <= 2.1:
            return None
        # Each frame has 20 point values and 18 changes in position.
        return np.stack(self.rows).reshape(1, 60, 38)

    def frameFeatures(self, values):
        # Compare the nose and eyes with the last frame and with 15 frames ago.
        face = values[:3, :3]
        shortChange = np.zeros_like(face)
        longChange = np.zeros_like(face)
        if self.history:
            shortChange = face - self.history[-1]
        if len(self.history) == 15:
            longChange = face - self.history[0]
        self.history.append(face)

        changes = np.concatenate([shortChange.ravel(), longChange.ravel()])
        normalized = (changes - self.mean) / self.std
        return np.concatenate([values.ravel(), normalized])

    def timeToScore(self):
        """Score every fifth frame once all 60 rows are ready."""
        return len(self.rows) == 60 and self.count % 5 == 0


class Movement:
    """Show the score on the desktop. It cannot trigger a move."""

    def __init__(self, window, predict):
        self.window = window
        self.predict = predict
        self.score = None

    def reset(self):
        self.window.reset()
        self.score = None

    def update(self, frame, timestamp, points):
        batch = self.window.add(frame, timestamp, points)
        if len(self.window.rows) < 60:
            self.score = None
        if not self.window.timeToScore():
            return self.score

        self.score = None
        if batch is None:
            return None
        probability = self.predict(batch)
        if probability is None or not 0 <= probability <= 1:
            return None
        self.score = {"probability": float(probability), "frame": frame, "time": timestamp}
        return self.score


def loadMovement():
    directory = Path(__file__).resolve().parent
    team = directory.parent / "senior-design-inter-disciplinary-posture" / "real_time_window_input"
    for folder in (directory / "model", team):
        weights = folder / "movement_transformer.pth"
        scales = folder / "displacement_normalization.npz"
        if weights.is_file() and scales.is_file():
            from movementModel import loadPredictor

            with np.load(scales) as data:
                window = MovementWindow(data["mean"], data["std"])
            return Movement(window, loadPredictor(weights))
    return None
