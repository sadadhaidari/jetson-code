"""Measure a front view from a USB webcam in image coordinates."""

from contextlib import contextmanager
from math import atan2, degrees, hypot, radians, tan
from pathlib import Path
from time import monotonic

from depth import DepthPosture
from landmarks import imageLandmarks
from postureAssessment import PostureAssessment


@contextmanager
def openWebcam():
    import cv2

    devices = sorted(Path("/dev/v4l/by-id").glob("usb-*-video-index0"))
    if not devices:
        raise RuntimeError("Connect a camera to the Jetson.")
    device = devices[0]
    for cameraPath in devices:
        if "EMEET" in cameraPath.name:
            device = cameraPath
            break
    camera = cv2.VideoCapture(str(device), cv2.CAP_V4L2)
    try:
        if not camera.isOpened():
            raise RuntimeError("Could not open the camera. Close other camera apps.")
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
        camera.set(cv2.CAP_PROP_FPS, 30)
        # Two buffers let the camera take the next picture while YOLO checks this one.
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 2)
        # The C965 lists a diagonal angle, so use the image diagonal too.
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
            raise RuntimeError("Camera disconnected. Check the cable and reopen the preview.")
        yield frame


class ImageAssessment(PostureAssessment):
    postureChecks = ("head_side_ratio", "head_roll_deg", "shoulder_tilt_deg")

    def forwardSign(self, points, line, up):
        return None

    @staticmethod
    def measure(points, up, width, sign):
        left, right = points["left_shoulder"], points["right_shoulder"]
        leftEye, rightEye = points["left_eye"], points["right_eye"]
        shoulderWidth = left[0] - right[0]
        shoulderRise = left[1] - right[1]
        span = hypot(shoulderWidth, shoulderRise)
        if width <= 0 or not 0.65 <= span / width <= 1.35:
            raise ValueError("Shoulder width changed")

        eyeWidth = leftEye[0] - rightEye[0]
        eyeRise = leftEye[1] - rightEye[1]
        if eyeWidth <= 0 or shoulderWidth <= 0:
            raise ValueError("Face the camera")

        # Compare the eye and shoulder centers so sliding the chair sideways cancels out.
        shoulderCenter = (left[0] + right[0]) / 2
        eyeCenter = (leftEye[0] + rightEye[0]) / 2
        return {
            "head_side_ratio": (shoulderCenter - eyeCenter) / width,
            "head_roll_deg": degrees(atan2(eyeRise, eyeWidth)),
            "shoulder_tilt_deg": degrees(atan2(shoulderRise, shoulderWidth)),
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
        for name, x, y, _ in imageLandmarks(keypoints, result.orig_shape):
            points[name] = [x, y, 0]  # The webcam measures only x and y.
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
