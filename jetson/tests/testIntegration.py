import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from depth import DepthPosture
from hubSession import TrackingSession, trackFrame
from webcam import WebcamPosture
from movement import Movement, MovementWindow, threadingInput
from poseFixtures import yoloResult
from tracking import Tracking


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        # YOLO rows 3 and 4 are ears. Only the five named points enter the model.
        rows = [
            [320, 210, .95], [352, 180, .95], [288, 180, .95],
            [375, 210, .90], [265, 210, .90],
            [460, 320, .95], [180, 320, .95],
        ]
        self.result = yoloResult(rows, shape=(480, 640))
        self.depth = np.full((480, 640), 650, dtype=np.uint16)
        self.camera = DepthPosture([[600, 0, 320], [0, 600, 240], [0, 0, 1]])
        self.predict = MagicMock(return_value=.75)
        window = MovementWindow(np.zeros(18), np.ones(18))
        with patch("tracking.loadMovement", return_value=Movement(window, self.predict)):
            self.tracking = Tracking("test", webcam=False)

    def frame(self, number, gapMs=2):
        now = number / 30
        self.camera.checkPose(self.result, self.depth, number, 10, now)
        return self.tracking.report(
            self.result, self.camera, number, now, inferenceMs=8, gapMs=gapMs, ageMs=10
        )

    def testPersonAtEdge(self):
        # Change the order so the first detection is not always the user.
        user = self.result.keypoints.data[0].cpu().numpy()
        partial = [[0, 0, 0]] * 7
        partial[0] = [24, 180, .95]
        center = [100, 0, 540, 480]
        left = [0, 0, 90, 480]
        right = [550, 0, 640, 480]
        session = TrackingSession(WebcamPosture())
        tracking = Tracking("test", webcam=True)

        def preview(rows, boxes):
            result = MagicMock(orig_shape=(480, 640))
            result.keypoints.__len__.return_value = len(rows)
            result.keypoints.data.cpu().numpy.return_value = rows
            result.boxes.xyxy.cpu().numpy.return_value = boxes
            result.__getitem__.side_effect = lambda i: yoloResult(rows[i], result.orig_shape)
            runPose = MagicMock()
            runPose.findPose.return_value = result
            with patch.dict("sys.modules", {"runPose": runPose}):
                return trackFrame(None, None, 1, None, tracking, session, None)

        for rows, boxes in [([partial, user], [left, center]), ([user, partial], [center, right])]:
            anchors, report = preview(rows, boxes)
            self.assertEqual(anchors["people"], 1)
            self.assertEqual(anchors["nose"], [.5, .4375])
            self.assertEqual(len(report["points"]), 5)

        # A second full pose or a partial pose near the user is ambiguous.
        for other, box in [(user, right), (partial, [0, 0, 380, 480])]:
            anchors, report = preview([user, other], [center, box])
            self.assertEqual(anchors["people"], 2)
            self.assertEqual(report["points"], {})

    def testDepthToMovement(self):
        self.depth[205:216, 315:326] = 620
        for number in range(1, 60):
            self.assertIsNone(self.frame(number)["advice"])
        report = self.frame(60)
        self.assertEqual(list(report["points"]), [
            "nose", "leftEye", "rightEye", "leftShoulder", "rightShoulder"
        ])
        self.assertEqual(report["points"]["nose"]["xyzMm"], [0, -31, 620])
        batch = self.predict.call_args.args[0]
        self.assertEqual(batch.shape, (1, 60, 38))
        self.assertEqual(batch.dtype, np.float32)
        lastFrame = batch[0, -1]
        points = lastFrame[:20].reshape(5, 4)
        np.testing.assert_allclose(points[0], [.5, .4375, 620, .95])
        np.testing.assert_array_equal(points[:, 2], [620, 650, 650, 650, 650])
        self.assertEqual(report["advice"], {"probability": .75, "frame": 60, "time": 2})

        # A 6 ms gap exceeds the 5 ms limit, so the model must start over.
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
        with patch("depth.depthAt", return_value=640) as lookup:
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
