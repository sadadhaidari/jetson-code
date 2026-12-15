"""Calum's movement classifier. The desktop displays the score for comparison."""

import torch
from torch import nn


# Calum's live_pose_estimator.py at 5a726cb. Keep the checkpoint names intact.
class MovementTransformer(nn.Module):

    def __init__(
        self,
        input_dim=38,
        d_model=64,
        nhead=4,
        num_layers=2,
        window_size=60
    ):
        super().__init__()

        # 1. Project input features into model dimension
        self.input_projection = nn.Linear(
            input_dim,
            d_model
        )

        # 2. Learn positional information for each frame
        self.pos_embedding = nn.Parameter(
            torch.randn(1, window_size, d_model) * 0.02
        )

        # 3. Define one Transformer encoder layer
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=nhead,
            dim_feedforward=128,
            dropout=0.1,
            batch_first=True
        )

        # 4. Stack encoder layers
        self.transformer = nn.TransformerEncoder(
            encoder_layer,
            num_layers=num_layers
        )

        # 5. Binary classification head
        self.classifier = nn.Linear(d_model, 2)

    def forward(self, x):

        # x: (B, 60, 38)

        x = self.input_projection(x)

        x = x + self.pos_embedding

        x = self.transformer(x)

        # Select representation of most recent frame
        x = x[:, -1, :]

        logits = self.classifier(x)
        # (B, 2)

        return logits


def loadPredictor(weights):
    model = MovementTransformer()
    savedWeights = torch.load(weights, map_location="cpu", weights_only=True)
    model.load_state_dict(savedWeights)
    model.eval()

    def predict(batch):
        """Read class 1 from the last frame in the window."""
        with torch.inference_mode():
            frames = torch.from_numpy(batch)
            scores = model(frames)
            probabilities = torch.softmax(scores, dim=1)
            return probabilities[0, 1].item()

    return predict
