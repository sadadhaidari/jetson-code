"""Carley's depth lookup for a landmark in the aligned OAK-D image."""

import numpy as np


def depthAt(depthMm, x, y, k=5):
    """x and y are image fractions. Return millimeters or None for missing depth."""
    patch = depthPatch(depthMm, x, y, k)
    valid = patch[patch > 0]
    return float(np.median(valid)) if valid.size else None


def depthPatch(depthMm, x, y, k=5):
    height, width = depthMm.shape
    column = int(np.clip(x * width, 0, width - 1))
    row = int(np.clip(y * height, 0, height - 1))
    return depthMm[max(0, row - k):row + k + 1, max(0, column - k):column + k + 1]
