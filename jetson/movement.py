"""Prepare the 60-frame input used on the team's threading branch."""

from collections import deque
from pathlib import Path

import numpy as np

from landmarks import modelPoints, teamIndices


def movementRows(points):
    """One row per point in the order expected by the movement model."""
    if not all(points.get(name, {}).get("valid") for name in modelPoints):
        return None
    rows = np.array([[points[name][key] for key in ("x", "y", "depthMm", "confidence")]
                     for name in modelPoints], dtype=np.float32)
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
        if self.lastFrame is not None and (frame != self.lastFrame + 1
                or not 0 < timestamp - self.times[-1] <= 0.1):
            self.reset()
        values = movementRows(points)
        if values is None or not np.isfinite(timestamp):
            self.reset()
            return None
        face = values[:3, :3]
        short = face - self.history[-1] if self.history else np.zeros_like(face)
        medium = face - self.history[0] if len(self.history) == 15 else np.zeros_like(face)
        self.history.append(face)
        changes = np.concatenate([short.ravel(), medium.ravel()])
        self.rows.append(np.concatenate([values.ravel(), (changes - self.mean) / self.std]))
        self.times.append(timestamp)
        self.lastFrame = frame
        self.count += 1
        if len(self.rows) < 60 or self.count % 5:
            return None
        if not 1.85 <= timestamp - self.times[0] <= 2.1:
            return None
        return np.stack(self.rows)[None, :, :]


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
        if len(self.window.rows) < 60 or self.window.count % 5 == 0:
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
