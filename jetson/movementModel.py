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
        sequence = self.input_projection(rows) + self.pos_embedding
        return self.classifier(self.transformer(sequence)[:, -1])


def loadPredictor(weights):
    model = MovementTransformer()
    model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    model.eval()

    def predict(batch):
        """Return the movement probability for one float32 array shaped (1, 60, 38)."""
        with torch.inference_mode():
            logits = model(torch.from_numpy(batch))
            return torch.softmax(logits, dim=1)[0, 1].item()

    return predict
