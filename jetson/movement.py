"""Prepare the 60-frame input used on the team's threading branch."""

from collections import deque
from pathlib import Path

import numpy as np

from landmarks import modelPoints, teamIndices


def movementRows(points):
    """One row per point in the order expected by the movement model."""
    if not all(points.get(name, {}).get("valid") for name in modelPoints):
        return None
    rows = []
    for name in modelPoints:
        point = points[name]
        rows.append([point["x"], point["y"], point["depthMm"], point["confidence"]])
    rows = np.asarray(rows, dtype=np.float32)
    if not np.isfinite(rows).all() or (rows[:, 2] <= 0).any():
        return None
    return rows


def threadingInput(report):
    """Return the (landmarks, timestampMs) pair consumed by the team worker."""
    if not report["paired"]:
        return None
    rows = movementRows(report["points"])
    if rows is None:
        return None
    landmarks = np.zeros((33, 4), dtype=np.float32)
    landmarks[teamIndices] = rows
    return landmarks, int(report["time"] * 1000)


class MovementWindow:
    def __init__(self, mean, std):
        self.mean = np.asarray(mean, dtype=np.float32)
        self.std = np.asarray(std, dtype=np.float32)
        if (self.mean.shape != (18,) or self.std.shape != (18,)
                or not np.isfinite(self.mean).all() or not np.isfinite(self.std).all()
                or (self.std <= 0).any()):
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
            gapSeconds = timestamp - self.times[-1]
            if frame != self.lastFrame + 1 or not 0 < gapSeconds <= 0.1:
                self.reset()

        values = movementRows(points)
        if values is None or not np.isfinite(timestamp):
            self.reset()
            return None

        # The first three points are the nose and both eyes.
        face = values[:3, :3]
        sinceLastFrame = np.zeros_like(face)
        sinceFifteenFramesAgo = np.zeros_like(face)
        if self.history:
            sinceLastFrame = face - self.history[-1]
        if len(self.history) == 15:
            sinceFifteenFramesAgo = face - self.history[0]
        self.history.append(face)

        # Each row has 20 point values and 18 changes in position.
        changes = np.concatenate([sinceLastFrame.ravel(), sinceFifteenFramesAgo.ravel()])
        normalized = (changes - self.mean) / self.std
        self.rows.append(np.concatenate([values.ravel(), normalized]))
        self.times.append(timestamp)
        self.lastFrame = frame
        self.count += 1

        if not self.timeToScore():
            return None
        duration = timestamp - self.times[0]
        if not 1.85 <= duration <= 2.1:
            return None
        return np.stack(self.rows)[None, :, :]

    def timeToScore(self):
        """Score every fifth frame once all 60 rows are ready."""
        return len(self.rows) == 60 and self.count % 5 == 0


class Movement:
    """Run the existing checkpoint for comparison only. Never send a movement command."""

    def __init__(self, window, predict):
        self.window = window
        self.predict = predict
        self.score = None

    def reset(self):
        self.window.reset()
        self.score = None

    def update(self, frame, timestamp, points):
        batch = self.window.add(frame, timestamp, points)
        if len(self.window.rows) < 60 or self.window.timeToScore():
            self.score = None
        if batch is not None:
            value = self.predict(batch)
            if value is not None and 0 <= value <= 1:
                self.score = {"probability": float(value), "frame": frame, "time": timestamp}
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
