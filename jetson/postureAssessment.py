"""Compare each frame with the posture saved during calibration."""

from copy import deepcopy
from statistics import median

from landmarks import (
    landmarkIndices,
    validDepth,
    isFiniteNumber,
    isVector,
    subtract,
    dot,
    vectorLength,
    unitVector,
    crossProduct,
    measureHeadFeatures,
)

# Ratios use the shoulder width saved during calibration.
postureBands = {
    "head_forward_ratio": 0.10,
    "head_side_ratio": 0.08,
    "head_roll_deg": 10,
    "head_pitch_deg": 12,
    "head_yaw_deg": 20,
    "shoulder_tilt_deg": 8,
    "torso_forward_deg": 10,
    "torso_side_deg": 8,
}


class PostureAssessment:
    postureChecks = tuple(name for name in postureBands if not name.startswith("torso_"))
    landmarks = tuple(landmarkIndices)
    measure = staticmethod(measureHeadFeatures)

    def __init__(self, referenceSeconds=8, minFrames=30, dwellSeconds=5, maxOutlierFraction=0.02):
        self.referenceSeconds = referenceSeconds
        self.minFrames = minFrames
        self.maxOutlierFraction = maxOutlierFraction
        self.dwellSeconds = dwellSeconds
        self.reference = None
        self.capture = None
        self.stream = None
        self.lastFrame = None
        self.lastAt = None
        self.lastView = None
        self.mode = "model_estimate"
        self.up = None
        self.timers = {}
        self.alertStarts = {}
        self.result = self.buildResult("unavailable", "tracking_lost")

    def buildResult(self, state, reason, measurements=None, progress=0):
        measurements = measurements or self.buildMeasurements({})
        available = all(measurements[name]["status"] == "available" for name in self.postureChecks)
        return {
            "state": state,
            "reason": reason,
            "scope": "head_shoulders",
            "head_state": state if available else "unavailable",
            "torso_state": "unavailable",
            "mode": self.mode,
            "progress": progress,
            "measurements": measurements,
            "policy_version": "reference-v1",
            "validated": False,
        }

    def buildMeasurements(self, values):
        measurements = {}
        saved = self.reference["values"] if self.reference else {}
        for name, limit in postureBands.items():
            value = values.get(name)
            baseline = saved.get(name)
            change = None
            if value is not None and baseline is not None:
                change = value - baseline
                if name.endswith("_deg") and abs(change) > 180:
                    change = (change + 180) % 360 - 180

            missingReference = self.reference and baseline is None
            available = value is not None and not missingReference
            measurements[name] = {
                "value": value,
                "reference": baseline,
                "change": change,
                "enter": limit,
                "exit": limit * 0.6,
                "units": "ratio" if name.endswith("ratio") else "degrees",
                "status": "available" if available else "unavailable",
            }
        return measurements

    def startReference(self, confirmations):
        if (
            not isinstance(confirmations, dict)
            or set(confirmations) != {"supported", "camera_upright"}
            or any(v is not True for v in confirmations.values())
        ):
            raise ValueError("Confirm support and an upright level camera")
        if not self.lastView or self.result["state"] == "unavailable":
            raise ValueError("Fresh landmarks required")
        self.capture = []
        self.reference = None
        self.timers.clear()
        self.alertStarts.clear()
        self.up = self.up or [0, -1, 0]
        self.result = self.buildResult("calibrating", "collecting_reference")
        return {"status": "collecting"}

    def markUnavailable(self, reason):
        self.timers.clear()
        self.alertStarts.clear()
        if self.capture is not None:
            self.capture.clear()
        self.result = self.buildResult("unavailable", reason)
        return deepcopy(self.result)

    def snapshot(self, now):
        if self.lastAt is None or now - self.lastAt > 0.5:
            return self.markUnavailable("stale_frame")
        return deepcopy(self.result)

    def assessFrame(self, view, now, mode="depth", upCamera=None):
        if mode not in ("depth", "model_estimate") or not isFiniteNumber(now):
            return self.markUnavailable("landmark_geometry_changed")
        session = view.get("source_session_id")
        frame = view.get("source_frame")
        if not session or type(frame) is not int or frame < 0:
            return self.markUnavailable("landmark_geometry_changed")

        stream = (session, view.get("source_kind"), mode)
        restarted = self.lastFrame is not None and frame < self.lastFrame
        if stream != self.stream or restarted:
            self.reference = None
            self.capture = None
            self.up = None
            self.lastFrame = None
            self.lastAt = None
            self.timers.clear()
            self.alertStarts.clear()

        self.stream = stream
        self.mode = mode
        if frame == self.lastFrame:
            return self.snapshot(now)
        if self.lastAt is not None and not 0 <= now - self.lastAt <= 0.5:
            # A gap interrupts the scan. Keep a finished reference unless the clock restarted.
            self.timers.clear()
            self.alertStarts.clear()
            if self.capture is not None:
                self.capture.clear()
            if now < self.lastAt:
                self.reference = None
        self.lastFrame = frame
        self.lastAt = now

        if view.get("status") != "tracking" or not isinstance(view.get("points"), dict):
            return self.markUnavailable("tracking_lost")
        age = view.get("capture_age_ms")
        if not isFiniteNumber(age) or age < 0 or age > 500:
            return self.markUnavailable("stale_frame")
        if mode == "depth" and view.get("geometry_source") != "depthai_v2_cam_a_calibration_mesh":
            return self.markUnavailable("landmark_geometry_changed")
        points = self.readPoints(view, mode)
        if points is None:
            return self.markUnavailable("tracking_lost")
        return self.assessPoints(view, points, now, upCamera)

    def readPoints(self, view, mode):
        points = {}
        for name in self.landmarks:
            xyz = view["points"].get(name)
            if not isVector(xyz):
                return None
            if mode == "depth":
                quality = view.get("point_quality")
                if not isinstance(quality, dict) or not validDepth(quality.get(name)):
                    return None
            points[name] = xyz
        return points

    def assessPoints(self, view, points, now, upCamera):
        if upCamera is not None:
            if (
                not isVector(upCamera)
                or vectorLength(upCamera) < 0.99
                or vectorLength(upCamera) > 1.01
            ):
                return self.markUnavailable("camera_orientation_required")
            if self.up is not None and dot(self.up, upCamera) < 0.999:
                self.reference = None
                self.capture = None
            self.up = list(upCamera)
        up = self.up or [0, -1, 0]
        try:
            shoulders = subtract(points["right_shoulder"], points["left_shoulder"])
            width = vectorLength(shoulders)
            if self.reference:
                sign = self.reference["sign"]
                width = self.reference["width"]
            else:
                sign = self.forwardSign(points, shoulders, up)
            values = self.measure(points, up, width, sign)
        except (KeyError, TypeError, ValueError, OverflowError):
            return self.markUnavailable("landmark_geometry_changed")
        self.lastView = view
        if self.capture is not None:
            if not self.captureReference(points, values, width, up, sign, now):
                return deepcopy(self.result)
            # A completed scan replaces the width used for the last frame.
            values = self.measure(points, up, self.reference["width"], self.reference["sign"])
        if not self.reference:
            self.result = self.buildResult(
                "uncalibrated", "need_reference", self.buildMeasurements(values)
            )
            return deepcopy(self.result)
        return self.compareReference(values, now)

    def forwardSign(self, points, line, up):
        right = unitVector(subtract(line, [dot(line, up) * x for x in up]))
        # Camera depth increases away from the lens, even when the nose and eyes have equal depth.
        return -1 if crossProduct(right, up)[2] > 0 else 1

    def captureReference(self, points, values, width, up, sign, now):
        """Save the median of a stable scan."""
        if not all(name in values for name in self.postureChecks):
            self.markUnavailable("landmark_geometry_changed")
            return False
        self.capture.append({"time": now, "points": points, "width": width, "sign": sign})
        elapsed = now - self.capture[0]["time"]
        progress = min(1, elapsed / self.referenceSeconds)
        if progress < 1 or len(self.capture) < self.minFrames:
            self.result = self.buildResult(
                "calibrating", "collecting_reference", self.buildMeasurements(values), progress
            )
            return False

        frames = self.capture
        self.capture = None
        savedWidth = median(frame["width"] for frame in frames)
        savedSign = frames[0]["sign"]
        try:
            reference = self.stableReadings(frames, up, savedWidth, savedSign)
        except ValueError:
            reference = None
        if reference is None:
            self.result = self.buildResult("uncalibrated", "reference_unstable")
            return False
        self.reference = {
            "width": savedWidth,
            "torso_frame": False,
            "sign": savedSign,
            "values": reference,
        }
        return True

    def stableReadings(self, frames, up, width, sign):
        """Keep a steady scan even if a few landmarks jump."""
        readings = []
        for frame in frames:
            readings.append(self.measure(frame["points"], up, width, sign))

        reference = {}
        for name in readings[0]:
            limit = postureBands[name]
            center = median(row[name] for row in readings)
            changes = [abs(row[name] - center) for row in readings]
            if median(changes) > limit / 4:
                return None
            outliers = sum(change > limit for change in changes)
            if outliers > len(changes) * self.maxOutlierFraction:
                return None
            reference[name] = center
        return reference

    def compareReference(self, values, now):
        """Grade each measurement and show the first sustained problem."""
        measurements = self.buildMeasurements(values)
        for name in self.postureChecks:
            reading = measurements[name]
            if not isFiniteNumber(reading["change"]):
                return self.markUnavailable("landmark_geometry_changed")
            self.gradeReading(name, reading, now)

        state = "aligned"
        reason = "within_reference"
        for name, started in self.timers.items():
            if now - started >= self.dwellSeconds:
                state = "adjust"
                reason = name
                break
            if state == "aligned":
                state = "checking"
                reason = name
        self.result = self.buildResult(state, reason, measurements)
        return deepcopy(self.result)

    def gradeReading(self, name, reading, now):
        change = abs(reading["change"])
        limit = reading["enter"]
        reading["score"] = change / limit

        # The reminder needs continuous time over the full limit.
        if change > limit + 1e-12:
            self.alertStarts.setdefault(name, now)
        else:
            self.alertStarts.pop(name, None)

        # Use a lower reset limit so the grade stays steady near the boundary.
        if name in self.timers:
            limit = reading["exit"]
        if change <= limit + 1e-12:
            self.timers.pop(name, None)
            reading["grade"] = "Good"
            return

        started = self.timers.setdefault(name, now)
        elapsed = now - started
        reading["grade"] = "Bad" if elapsed >= self.dwellSeconds else "Checking"
