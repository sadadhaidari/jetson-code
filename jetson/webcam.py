"""Measure a front view from a USB webcam in image coordinates."""

from contextlib import contextmanager
from math import atan2, degrees, hypot, radians, tan
from pathlib import Path
from time import monotonic

from depthPosture import DepthPosture
from headGeometry import landmarkIndices
from postureAssessment import PostureAssessment


@contextmanager
def openWebcam():
    import cv2

    devices = sorted(Path("/dev/v4l/by-id").glob("usb-*-video-index0"))
    if not devices:
        raise RuntimeError("Connect a USB webcam to the Jetson.")
    device = next((path for path in devices if "EMEET" in path.name), devices[0])
    camera = cv2.VideoCapture(str(device), cv2.CAP_V4L2)
    try:
        if not camera.isOpened():
            raise RuntimeError("Could not open the webcam. Close other camera apps.")
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
        camera.set(cv2.CAP_PROP_FPS, 30)
        # One buffer stalled this EMEET at 20 fps. Two allow capture during inference.
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 2)
        # The C965 specification gives the diagonal field of view, not the horizontal one.
        intrinsics = None
        if "C965" in device.name.upper():
            width = camera.get(cv2.CAP_PROP_FRAME_WIDTH)
            height = camera.get(cv2.CAP_PROP_FRAME_HEIGHT)
            focal = hypot(width, height) / (2 * tan(radians(96 / 2)))
            intrinsics = ((focal, 0, width / 2), (0, focal, height / 2), (0, 0, 1))
        yield camera, intrinsics
    finally:
        camera.release()


def webcamFrames(camera):
    previous = monotonic()
    while True:
        # After a stall, skip both buffered frames before resuming tracking.
        if monotonic() - previous > 0.5:
            camera.grab()
            camera.grab()
        ok, frame = camera.read()
        previous = monotonic()
        if not ok:
            raise RuntimeError("Webcam disconnected. Check USB and reopen the preview.")
        yield frame


class ImageAssessment(PostureAssessment):
    postureChecks = ("head_side_ratio", "head_roll_deg", "shoulder_tilt_deg")

    def forwardSign(self, points, line, up):
        return None

    @staticmethod
    def measure(points, up, width, sign):
        left, right = points["left_shoulder"], points["right_shoulder"]
        leftEye, rightEye = points["left_eye"], points["right_eye"]
        span = hypot(left[0] - right[0], left[1] - right[1])
        if width <= 0 or not 0.65 <= span / width <= 1.35:
            raise ValueError("Shoulder width changed")
        if leftEye[0] <= rightEye[0] or left[0] <= right[0]:
            raise ValueError("Face the camera")
        return {
            "head_side_ratio": (left[0] + right[0] - leftEye[0] - rightEye[0]) / (2 * width),
            "head_roll_deg": degrees(atan2(leftEye[1] - rightEye[1], leftEye[0] - rightEye[0])),
            "shoulder_tilt_deg": degrees(atan2(left[1] - right[1], left[0] - right[0])),
        }


class WebcamPosture(DepthPosture):
    def __init__(self):
        self.assessment = ImageAssessment()
        self.readyAt = None

    def checkImage(self, result, frame, now, ageMs=0):
        if result.keypoints is None or len(result.keypoints) != 1:
            self.assessment.markUnavailable("tracking_lost")
            self.readyAt = None
            return
        keypoints = result.keypoints.data[0].cpu().numpy()
        points = {}
        height, width = result.orig_shape
        for name, index in landmarkIndices.items():
            x, y, confidence = map(float, keypoints[index])
            if 0.5 <= confidence <= 1 and 0 <= x < width and 0 <= y < height:
                points[name] = [x, y, 0]
        view = {
            "source_session_id": "usb",
            "source_kind": "webcam",
            "source_frame": frame,
            "status": "tracking",
            "capture_age_ms": ageMs,
            "points": points,
        }
        state = self.assessment.assessFrame(view, now, mode="model_estimate")
        self.readyAt = None if state["state"] == "unavailable" else now
