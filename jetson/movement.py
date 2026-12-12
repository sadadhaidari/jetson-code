"""Prepare the 60-frame input used on the team's threading branch."""

from collections import deque
from pathlib import Path

import numpy as np

from headGeometry import landmarkIndices


# YOLO order differs from Calum's original landmark indices (0, 2, 5, 11, 12).
def cameraLabel(name):
    first, _, second = name.partition("_")
    return first + second.title()


modelPoints = tuple(cameraLabel(name) for name in landmarkIndices)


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
        if not np.isfinite(timestamp) or not all(points.get(key, {}).get("valid") for key in modelPoints):
            self.reset()
            return None

        values = np.array([[points[key][field] for field in ("x", "y", "depthMm", "confidence")]
                           for key in modelPoints], dtype=np.float32)
        if not np.isfinite(values).all() or (values[:, 2] <= 0).any():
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

    def __init__(self, folder):
        import torch
        from torch import nn

        class Transformer(nn.Module):
            def __init__(self):
                super().__init__()
                self.input_projection = nn.Linear(38, 64)
                self.pos_embedding = nn.Parameter(torch.zeros(1, 60, 64))
                layer = nn.TransformerEncoderLayer(64, 4, 128, batch_first=True)
                self.transformer = nn.TransformerEncoder(layer, 2)
                self.classifier = nn.Linear(64, 2)

            def forward(self, rows):
                sequence = self.input_projection(rows) + self.pos_embedding
                return self.classifier(self.transformer(sequence)[:, -1])

        with np.load(folder / "displacement_normalization.npz") as data:
            self.window = MovementWindow(data["mean"], data["std"])
        self.model = Transformer()
        weights = torch.load(folder / "movement_transformer.pth", map_location="cpu", weights_only=True)
        self.model.load_state_dict(weights)
        self.model.eval()
        self.score = None

    def update(self, frame, timestamp, points):
        import torch
        batch = self.window.add(frame, timestamp, points)
        if len(self.window.rows) < 60 or self.window.count % 5 == 0:
            self.score = None
        if batch is not None:
            with torch.inference_mode():
                logits = self.model(torch.from_numpy(batch))
                value = torch.softmax(logits, dim=1)[0, 1].item()
                if np.isfinite(value):
                    self.score = {"probability": value, "frame": frame, "time": timestamp}
        return self.score


def loadMovement():
    directory = Path(__file__).resolve().parent
    for folder in [directory / "model", directory.parent / "senior-design-inter-disciplinary-posture" / "real_time_window_input"]:
        if (folder / "movement_transformer.pth").is_file() and (folder / "displacement_normalization.npz").is_file():
            return Movement(folder)
    return None
