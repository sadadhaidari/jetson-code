"""Run with python jetson/testIntegration.py. Only NumPy is required."""

import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from depthPosture import DepthPosture
from movement import Movement, MovementWindow, threadingInput
from tracking import Tracking


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        # YOLO rows 3 and 4 are ears. Only the five named points enter the model.
        self.result = MagicMock(orig_shape=(480, 640))
        self.result.keypoints.__len__.return_value = 1
        self.result.keypoints.data[0].cpu().numpy.return_value = [
            [320, 210, .95], [352, 180, .95], [288, 180, .95],
            [375, 210, .90], [265, 210, .90],
            [460, 320, .95], [180, 320, .95],
        ]
        self.depth = np.full((480, 640), 650, dtype=np.uint16)
        self.camera = DepthPosture([[600, 0, 320], [0, 600, 240], [0, 0, 1]])
        self.predict = MagicMock(return_value=.75)
        window = MovementWindow(np.zeros(18), np.ones(18))
        with patch("tracking.loadMovement", return_value=Movement(window, self.predict)):
            self.tracking = Tracking("test", webcam=False)

    def frame(self, number, gapMs=2):
        now = number / 30
        self.camera.checkPose(self.result, self.depth, number, 10, now)
        return self.tracking.report(self.result, self.camera, number, now, 8, gapMs, 10)

    def testDepthToMovement(self):
        self.depth[205:216, 315:326] = 620
        for number in range(1, 60):
            self.assertIsNone(self.frame(number)["advice"])
        report = self.frame(60)
        self.assertEqual(list(report["points"]), [
            "nose", "leftEye", "rightEye", "leftShoulder", "rightShoulder"
        ])
        self.assertEqual(report["points"]["nose"]["xyzMm"], [0, -31, 620])
        batch, = self.predict.call_args.args
        self.assertEqual(batch.shape, (1, 60, 38))
        self.assertEqual(batch.dtype, np.float32)
        np.testing.assert_allclose(batch[0, -1, :4], [.5, .4375, 620, .95])
        np.testing.assert_array_equal(batch[0, -1, 2:20:4], [620, 650, 650, 650, 650])
        self.assertEqual(report["advice"], {"probability": .75, "frame": 60, "time": 2})

        late = self.frame(61, gapMs=6)
        self.assertEqual(late["window"], 0)
        self.assertIsNone(late["advice"])
        self.assertIsNone(late["points"]["nose"]["depthMm"])

    def testThreadingInput(self):
        report = self.frame(30)
        landmarks, timestampMs = threadingInput(report)
        self.assertEqual(timestampMs, 1000)
        self.assertEqual(landmarks.shape, (33, 4))
        self.assertEqual(landmarks.dtype, np.float32)
        np.testing.assert_array_equal(np.flatnonzero(landmarks[:, 3]), [0, 2, 5, 11, 12])
        np.testing.assert_allclose(landmarks[[0, 2, 5, 11, 12], 0],
                                   np.array([320, 352, 288, 460, 180]) / 640)
        self.assertIsNone(threadingInput(self.frame(31, gapMs=6)))
        self.depth[175:186, 347:358] = 0
        self.assertIsNone(threadingInput(self.frame(32)))

    def testMissingDepthKeepsImagePosition(self):
        self.depth.fill(0)
        report = self.frame(1)
        self.assertEqual(report["points"]["nose"]["x"], .5)
        self.assertIsNone(report["points"]["nose"]["xyzMm"])
        self.assertEqual(report["window"], 0)

    def testReplacementDepthLookup(self):
        with patch("depthPosture.depthAt", return_value=640) as lookup:
            report = self.frame(1)
        lookup.assert_any_call(self.depth, .5, .4375)
        self.assertEqual(report["points"]["nose"]["depthMm"], 640)

    def testInvalidProbabilityStaysOutOfTheReport(self):
        self.predict.return_value = 1.1
        for number in range(1, 61):
            report = self.frame(number)
        self.predict.assert_called_once()
        self.assertIsNone(report["advice"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
