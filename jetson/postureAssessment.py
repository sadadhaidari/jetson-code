"""save a stable head reference and time changes from that reference."""

from copy import deepcopy
from statistics import median
from landmarks import landmarkIndices
from headGeometry import (
    isFiniteNumber,
    isVector,
    subtractVectors,
    dotProduct,
    vectorLength,
    unitVector,
    crossProduct,
    measureHeadFeatures,
)

# these are prototype reference-change bands, not medical posture cutoffs.
# ratios use saved shoulder width; angles use degrees.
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

    def __init__(self, referenceSeconds=8, minFrames=30, dwellSeconds=5):
        self.referenceSeconds = referenceSeconds
        self.minFrames = minFrames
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
        headAvailable = all(
            measurements[k]["status"] == "available"
            for k in self.postureChecks
        )
        if not headAvailable or state == "unavailable":
            headState = "unavailable"
        elif state in ("calibrating", "uncalibrated"):
            headState = state
        else:
            headState = "aligned"
            for name, startedAt in self.timers.items():
                if name.startswith("head") or name == "shoulder_tilt_deg":
                    if self.lastAt - startedAt >= self.dwellSeconds:
                        headState = "adjust"
                        break
                    headState = "checking"

        return {
            "state": state,
            "reason": reason,
            "scope": "head_shoulders",
            "head_state": headState,
            "torso_state": "unavailable",
            "mode": self.mode,
            "progress": progress,
            "measurements": measurements,
            "policy_version": "reference-v1",
            "validated": False,
        }

    def buildMeasurements(self, values):
        result = {}
        reference = self.reference["values"] if self.reference else {}
        for name, band in postureBands.items():
            value, base = values.get(name), reference.get(name)
            change = value - base if value is not None and base is not None else None
            if change is not None and name.endswith("_deg") and not -180 <= change < 180:
                change = (change + 180) % 360 - 180
            result[name] = {
                "value": value,
                "reference": base,
                "change": change,
                "enter": band,
                "exit": band * 0.6,
                "units": "ratio" if name.endswith("ratio") else "degrees",
                "status": "available"
                if value is not None and (not self.reference or base is not None)
                else "unavailable",
            }
        return result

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
            self.capture = []
        self.result = self.buildResult("unavailable", reason)
        return deepcopy(self.result)

    def snapshot(self, now):
        if self.lastAt is None or now - self.lastAt > 0.5:
            return self.markUnavailable("stale_frame")
        return deepcopy(self.result)

    def assessFrame(self, view, now, mode="depth", upCamera=None):
        if mode not in ("depth", "model_estimate") or not isFiniteNumber(now):
            return self.markUnavailable("landmark_geometry_changed")
        identity = (view.get("source_session_id"), view.get("source_kind"), mode)
        frame = view.get("source_frame")
        if (
            not isinstance(frame, int)
            or isinstance(frame, bool)
            or frame < 0
            or not identity[0]
        ):
            return self.markUnavailable("landmark_geometry_changed")
        if identity != self.stream or (
            self.lastFrame is not None and frame < self.lastFrame
        ):
            self.reference, self.capture, self.up = None, None, None
            self.timers.clear()
            self.alertStarts.clear()
            self.lastFrame = self.lastAt = None
        self.stream, self.mode = identity, mode
        if self.lastFrame == frame:
            return self.snapshot(now)
        if self.lastAt is not None and (
            now < self.lastAt or now - self.lastAt > 0.5
        ):
            self.timers.clear()
            self.alertStarts.clear()
            if self.capture is not None:
                self.capture = []
            if now < self.lastAt:
                self.reference = None
        self.lastFrame, self.lastAt = frame, now
        if view.get("status") != "tracking" or not isinstance(view.get("points"), dict):
            return self.markUnavailable("tracking_lost")
        age = view.get("capture_age_ms")
        if not isFiniteNumber(age) or age < 0 or age > 500:
            return self.markUnavailable("stale_frame")
        points = {}
        for name, xyz in view["points"].items():
            if isVector(xyz) and name in self.landmarks:
                points[name] = xyz
        if mode == "depth":
            if view.get("geometry_source") != "depthai_v2_cam_a_calibration_mesh":
                return self.markUnavailable("landmark_geometry_changed")
            quality = view.get("point_quality", {})
            depthPoints = {}
            for name, xyz in points.items():
                sample = quality.get(name)
                if not isinstance(sample, dict):
                    continue
                spread = sample.get("mad_mm")
                validFraction = sample.get("valid_fraction")
                if not isFiniteNumber(spread) or not 0 <= spread <= 30:
                    continue
                if isFiniteNumber(validFraction) and 0.5 < validFraction <= 1:
                    depthPoints[name] = xyz
            points = depthPoints
        if any(name not in points for name in self.landmarks):
            return self.markUnavailable("tracking_lost")
        if upCamera is not None:
            if (
                not isVector(upCamera)
                or vectorLength(upCamera) < 0.99
                or vectorLength(upCamera) > 1.01
            ):
                return self.markUnavailable("camera_orientation_required")
            if self.up is not None and dotProduct(self.up, upCamera) < 0.999:
                self.reference = None
                self.capture = None
            self.up = list(upCamera)
        up = self.up or [0, -1, 0]
        try:
            line = subtractVectors(points["right_shoulder"], points["left_shoulder"])
            width = vectorLength(line)
            sign = self.reference["sign"] if self.reference else self.forwardSign(points, line, up)
            values = self.measure(
                points, up, self.reference["width"] if self.reference else width, sign
            )
        except (KeyError, TypeError, ValueError, OverflowError):
            return self.markUnavailable("landmark_geometry_changed")
        self.lastView = view
        if self.capture is not None:
            if not self.captureReference(points, values, width, up, sign, now):
                return deepcopy(self.result)
        if not self.reference:
            self.result = self.buildResult(
                "uncalibrated", "need_reference", self.buildMeasurements(values)
            )
            return deepcopy(self.result)
        values = self.measure(
            points, up, self.reference["width"], self.reference["sign"]
        )
        return self.compareReference(values, now)

    def forwardSign(self, points, line, up):
        right = unitVector(subtractVectors(line, [dotProduct(line, up) * x for x in up]))
        # Camera depth increases away from the lens, even when the nose and eyes have equal depth.
        return -1 if crossProduct(right, up)[2] > 0 else 1

    def captureReference(self, points, values, width, up, sign, now):
        """save a median reference only after enough quiet, unique frames."""
        if not all(name in values for name in self.postureChecks):
            self.markUnavailable("landmark_geometry_changed")
            return False
        self.capture.append((now, points, width, sign))
        progress = min(1, (now - self.capture[0][0]) / self.referenceSeconds)
        if progress < 1 or len(self.capture) < self.minFrames:
            self.result = self.buildResult(
                "calibrating",
                "collecting_reference",
                self.buildMeasurements(values),
                progress,
            )
            return False
        savedWidth = median(row[2] for row in self.capture)
        savedSign = self.capture[0][3]
        try:
            rows = [
                self.measure(row[1], up, savedWidth, savedSign)
                for row in self.capture
            ]
        except ValueError:
            rows = []
        self.capture = None
        if not rows:
            self.result = self.buildResult("uncalibrated", "reference_unstable")
            return False
        center = {name: median(row[name] for row in rows) for name in rows[0]}
        for name in center:
            changes = [abs(row[name] - center[name]) for row in rows]
            # A single noisy landmark should not reject eight seconds of steady frames.
            outside = sum(change > postureBands[name] for change in changes)
            if median(changes) > postureBands[name] / 4 or outside > len(changes) * 0.02:
                self.result = self.buildResult("uncalibrated", "reference_unstable")
                return False
        self.reference = {
            "width": savedWidth,
            "torso_frame": False,
            "sign": savedSign,
            "values": center,
        }
        return True

    def compareReference(self, values, now):
        """Time each measured change until it returns to the recovery limit."""
        measurements = self.buildMeasurements(values)
        for name in self.postureChecks:
            metric = measurements[name]
            change = metric["change"]
            if not isFiniteNumber(change):
                return self.markUnavailable("landmark_geometry_changed")
            metric["score"] = abs(change) / metric["enter"]
            # The score has a lower recovery limit. Only time above the full limit counts for alerts.
            if abs(change) > metric["enter"] + 1e-12:
                self.alertStarts.setdefault(name, now)
            else:
                self.alertStarts.pop(name, None)
            limit = metric["exit"] if name in self.timers else metric["enter"]
            if abs(change) > limit + 1e-12:
                started = self.timers.setdefault(name, now)
                metric["grade"] = "Bad" if now - started >= self.dwellSeconds else "Checking"
            else:
                self.timers.pop(name, None)
                metric["grade"] = "Good"
        sustained = [k for k, t in self.timers.items() if now - t >= self.dwellSeconds]
        if sustained:
            state = "adjust"
            reason = sustained[0]
        elif self.timers:
            state = "checking"
            reason = next(iter(self.timers))
        else:
            state = "aligned"
            reason = "within_reference"
        self.result = self.buildResult(state, reason, measurements)
        return deepcopy(self.result)
