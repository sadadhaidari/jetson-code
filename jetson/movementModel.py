"""Calum's movement classifier. The desktop displays the score for comparison."""

import torch
from torch import nn


class MovementTransformer(nn.Module):
    def __init__(self):
        super().__init__()
        self.input_projection = nn.Linear(38, 64)
        self.pos_embedding = nn.Parameter(torch.zeros(1, 60, 64))
        layer = nn.TransformerEncoderLayer(64, 4, 128, batch_first=True)
        self.transformer = nn.TransformerEncoder(layer, 2)
        self.classifier = nn.Linear(64, 2)

    def forward(self, rows):
        features = self.input_projection(rows)
        sequence = features + self.pos_embedding
        encodedFrames = self.transformer(sequence)
        lastFrame = encodedFrames[:, -1]
        return self.classifier(lastFrame)


def loadPredictor(weights):
    model = MovementTransformer()
    savedWeights = torch.load(weights, map_location="cpu", weights_only=True)
    model.load_state_dict(savedWeights)
    model.eval()

    def predict(batch):
        """Return the movement probability for one float32 array shaped (1, 60, 38)."""
        with torch.inference_mode():
            frames = torch.from_numpy(batch)
            scores = model(frames)
            probabilities = torch.softmax(scores, dim=1)
            # The second class means movement.
            return probabilities[0, 1].item()

    return predict
