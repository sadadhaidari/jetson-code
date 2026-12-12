"""save a stable head reference and time changes from that reference."""

from copy import deepcopy
from statistics import median
from .inputs import isFiniteNumber, isVector
from .head_geometry import (
    subtractVectors,
    dotProduct,
    vectorLength,
    unitVector,
    crossProduct,
    getMidpoint,
    measureHeadFeatures,
)

# these are prototype reference-change bands, not medical posture cutoffs.
# ratios use saved shoulder width; angles use degrees.
BANDS = {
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
    def __init__(self, reference_seconds=8, min_frames=30, dwell_seconds=5):
        self.reference_seconds = reference_seconds
        self.min_frames = min_frames
        self.dwell_seconds = dwell_seconds
        self.reference = None
        self.capture = None
        self.stream = None
        self.last_frame = None
        self.last_at = None
        self.last_view = None
        self.mode = "model_estimate"
        self.up = None
        self.timers = {}
        self.result = self.buildResult("unavailable", "tracking_lost")

    def buildResult(self, state, reason, measurements=None, progress=0):
        measurements = measurements or self.buildMeasurements({})
        head_available = all(
            measurements[k]["status"] == "available"
            for k in BANDS
            if k.startswith("head")
        )
        if not head_available or state == "unavailable":
            head_state = "unavailable"
        elif state in ("calibrating", "uncalibrated"):
            head_state = state
        else:
            head_state = "aligned"
            for name, started_at in self.timers.items():
                if name.startswith("head") or name == "shoulder_tilt_deg":
                    if self.last_at - started_at >= self.dwell_seconds:
                        head_state = "adjust"
                        break
                    head_state = "checking"

        return {
            "state": state,
            "reason": reason,
            "scope": "head_shoulders",
            "head_state": head_state,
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
        for name, band in BANDS.items():
            value, base = values.get(name), reference.get(name)
            change = value - base if value is not None and base is not None else None
            if change is not None and name.endswith("_deg"):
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
        if not self.last_view or self.result["reason"] in (
            "tracking_lost",
            "stale_frame",
        ):
            raise ValueError("Fresh landmarks required")
        self.capture = []
        self.reference = None
        self.timers.clear()
        self.up = self.up or [0, -1, 0]
        self.result = self.buildResult("calibrating", "collecting_reference")
        return {"status": "collecting"}

    def markUnavailable(self, reason):
        self.timers.clear()
        if self.capture is not None:
            self.capture = []
        self.result = self.buildResult("unavailable", reason)
        return deepcopy(self.result)

    def snapshot(self, now):
        if self.last_at is None or now - self.last_at > 0.5:
            return self.markUnavailable("stale_frame")
        return deepcopy(self.result)

    def assessFrame(self, view, now, mode="depth", up_camera=None):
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
            self.last_frame is not None and frame < self.last_frame
        ):
            self.reference, self.capture, self.up = None, None, None
            self.timers.clear()
            self.last_frame = self.last_at = None
        self.stream, self.mode = identity, mode
        if self.last_frame == frame:
            return self.snapshot(now)
        if self.last_at is not None and (
            now < self.last_at or now - self.last_at > 0.5
        ):
            self.timers.clear()
            if self.capture is not None:
                self.capture = []
            if now < self.last_at:
                self.reference = None
        self.last_frame, self.last_at = frame, now
        if view.get("status") != "tracking" or not isinstance(view.get("points"), dict):
            return self.markUnavailable("tracking_lost")
        age = view.get("capture_age_ms")
        if not isFiniteNumber(age) or age < 0 or age > 500:
            return self.markUnavailable("stale_frame")
        points = {}
        head_names = (
            "nose",
            "left_eye",
            "right_eye",
            "left_shoulder",
            "right_shoulder",
        )
        for name, xyz in view["points"].items():
            if isVector(xyz) and name in head_names:
                points[name] = xyz
        if mode == "depth":
            if view.get("geometry_source") != "depthai_v2_cam_a_calibration_mesh":
                return self.markUnavailable("landmark_geometry_changed")
            quality = view.get("point_quality", {})
            depth_points = {}
            for name, xyz in points.items():
                sample = quality.get(name)
                if not isinstance(sample, dict):
                    continue
                spread = sample.get("mad_mm")
                valid_fraction = sample.get("valid_fraction")
                if not isFiniteNumber(spread) or not 0 <= spread <= 30:
                    continue
                if isFiniteNumber(valid_fraction) and 0.5 < valid_fraction <= 1:
                    depth_points[name] = xyz
            points = depth_points
        if any(name not in points for name in head_names):
            return self.markUnavailable("tracking_lost")
        if up_camera is not None:
            if (
                not isVector(up_camera)
                or vectorLength(up_camera) < 0.99
                or vectorLength(up_camera) > 1.01
            ):
                return self.markUnavailable("camera_orientation_required")
            if self.up is not None and dotProduct(self.up, up_camera) < 0.999:
                self.reference = None
                self.capture = None
            self.up = list(up_camera)
        up = self.up or [0, -1, 0]
        try:
            line = subtractVectors(points["right_shoulder"], points["left_shoulder"])
            width = vectorLength(line)
            right = unitVector(
                subtractVectors(line, [dotProduct(line, up) * x for x in up])
            )
            face = subtractVectors(
                points["nose"], getMidpoint(points["left_eye"], points["right_eye"])
            )
            sign = (
                self.reference["sign"]
                if self.reference
                else (1 if dotProduct(face, crossProduct(right, up)) >= 0 else -1)
            )
            values = measureHeadFeatures(
                points, up, self.reference["width"] if self.reference else width, sign
            )
        except (KeyError, TypeError, ValueError, OverflowError):
            return self.markUnavailable("landmark_geometry_changed")
        self.last_view = view
        if self.capture is not None:
            if not self.captureReference(points, values, width, up, sign, now):
                return deepcopy(self.result)
        if not self.reference:
            self.result = self.buildResult(
                "uncalibrated", "need_reference", self.buildMeasurements(values)
            )
            return deepcopy(self.result)
        values = measureHeadFeatures(
            points, up, self.reference["width"], self.reference["sign"]
        )
        return self.compareReference(values, now)

    def captureReference(self, points, values, width, up, sign, now):
        """save a median reference only after enough quiet, unique frames."""
        if not all(name in values for name in BANDS if name.startswith("head")):
            self.markUnavailable("landmark_geometry_changed")
            return False
        self.capture.append((now, points, width, sign))
        progress = min(1, (now - self.capture[0][0]) / self.reference_seconds)
        if progress < 1 or len(self.capture) < self.min_frames:
            self.result = self.buildResult(
                "calibrating",
                "collecting_reference",
                self.buildMeasurements(values),
                progress,
            )
            return False
        saved_width = median(row[2] for row in self.capture)
        saved_sign = self.capture[0][3]
        try:
            rows = [
                measureHeadFeatures(row[1], up, saved_width, saved_sign)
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
            # noise must not increase the allowed posture change.
            if median(changes) > BANDS[name] / 4 or max(changes) > BANDS[name]:
                self.result = self.buildResult("uncalibrated", "reference_unstable")
                return False
        self.reference = {
            "width": saved_width,
            "torso_frame": False,
            "sign": saved_sign,
            "values": center,
        }
        return True

    def compareReference(self, values, now):
        """keep one timer per head check; clear it when that check returns inside its band."""
        measurements = self.buildMeasurements(values)
        for name, band in BANDS.items():
            change = measurements[name]["change"]
            available = change is not None
            limit = band * 0.6 if name in self.timers else band
            if name.startswith("head_") and available and abs(change) > limit:
                self.timers.setdefault(name, now)
            else:
                self.timers.pop(name, None)
        head_available = all(
            measurements[k]["status"] == "available"
            for k in BANDS
            if k.startswith("head")
        )
        sustained = [k for k, t in self.timers.items() if now - t >= self.dwell_seconds]
        if sustained:
            state = "adjust"
            reason = sustained[0]
        elif self.timers:
            state = "checking"
            reason = next(iter(self.timers))
        elif head_available:
            state = "aligned"
            reason = "within_reference"
        else:
            state = "unavailable"
            reason = "landmark_geometry_changed"
        self.result = self.buildResult(state, reason, measurements)
        return deepcopy(self.result)
