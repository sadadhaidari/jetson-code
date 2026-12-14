"""Decide whether to wait, hold or propose a screen position."""

from copy import deepcopy
from uuid import uuid4

from .geometry import calculateScreenPosition
from .inputs import readObservation, getFreshnessError
from .targets import (
    boundScreenTarget,
    getTargetBlocker,
    scoreAxes,
    getAllowedAxes,
    chooseAxis,
    isCandidateValid,
)
from .reminders import updateReminders
from .packets import buildOutputPacket
from .posture import updatePostureFlags
from postureAssessment import PostureAssessment


class DecisionLogic:
    """Track one user and propose one screen movement at a time."""

    def __init__(self, calibration=None, device=None):
        self.calibration = deepcopy(calibration or {})
        self.device = deepcopy(device or {})
        self.mode = "hold"
        self.session_id = str(uuid4())
        self.sequence = 0
        self.previous = None
        # Start the cooldown only after the screen reaches its target.
        self.completed_at = None
        self.reminders = {}
        self.posture_flags = {}
        # A control reference requires every scan frame to pass.
        self.head_posture = PostureAssessment(maxOutlierFraction=0)
        self.head_posture_active = False
        self.resetCandidate()

    def processFrame(self, packet, now, source_session_id=None, confirmed_person_id=None):
        """Check one camera frame and return the screen target or the reason to wait."""
        observation = self.readFrame(packet, now, source_session_id, confirmed_person_id)
        self.sequence += 1
        reason = self.observationBlocker(observation, now)
        if reason:
            return self.finishFrame(observation, now, {"blockers": [], "steps": []}, "hold", reason, [])

        calculation = calculateScreenPosition(observation, self.calibration, self.device)
        changes = calculation.get("posture_changes")
        if changes:
            limits = self.calibration.get("posture_limits", {})
            self.posture_flags = updatePostureFlags(changes, limits, self.posture_flags)
        else:
            self.posture_flags.clear()
        calculation["posture_flags"] = dict(self.posture_flags)

        timestamp = observation["time_s"]
        events = updateReminders(calculation, timestamp, self.calibration, self.reminders)
        grace = 0
        if observation["source_kind"] == "software":
            grace = self.calibration.get("qualification_grace_s", 0)
        state, reason = self.chooseMove(calculation, timestamp, grace)
        return self.finishFrame(observation, now, calculation, state, reason, events)

    def chooseMove(self, calculation, timestamp, grace):
        if calculation["blockers"]:
            return "hold", calculation["blockers"][0]
        if self.device.get("fault"):
            self.mode = "fault"
            return "hold", "controller_fault"
        if self.mode != "automatic":
            return "hold", self.mode

        reason = self.checkTravel(calculation)
        if reason:
            return "hold", reason
        scores, reason = scoreAxes(calculation["error_xyz_mm"], self.calibration)
        if reason:
            return "hold", reason
        calculation["axis_scores"] = scores
        permitted, reason = self.postureAxes(calculation, scores)
        if reason and reason != "within_band_or_axis_not_permitted":
            return "hold", reason
        if self.pauseNearThreshold(calculation, timestamp, grace):
            return "qualifying", "near_threshold"
        if reason:
            return "hold", reason
        self.resumeTimer(timestamp, grace)

        # An axis at its limit cannot correct any more error.
        current = self.device["screen_xyz_mm"]
        bounded = calculation["bounded_xyz_mm"]
        available = []
        for axis in permitted:
            index = "xyz".index(axis)
            if bounded[index] != current[index]:
                available.append(axis)
        if not available:
            return "hold", "travel_limit_reached"

        axis = self.selectAxis(calculation, available, grace)
        waiting = self.qualificationStatus(axis, calculation, timestamp)
        if waiting:
            return waiting
        if self.candidate is None:
            index = "xyz".index(axis)
            self.candidate = list(current)
            self.candidate[index] = bounded[index]
        return "candidate_ready", "qualified_" + axis + "_correction"

    def checkTravel(self, calculation):
        desired = calculation["desired_xyz_mm"]
        bounded, reason = boundScreenTarget(desired, self.device)
        if reason:
            return reason
        calculation["bounded_xyz_mm"] = bounded
        calculation["limited_axes"] = [
            axis for i, axis in enumerate("xyz") if bounded[i] != desired[i]
        ]
        calculation["residual_at_bounds_mm"] = [a - b for a, b in zip(desired, bounded)]
        reason = getTargetBlocker(self.device["screen_xyz_mm"], self.device)
        if reason:
            return reason.replace("target_unreachable:", "current_position_outside_limits:")
        return None

    def selectAxis(self, calculation, available, grace):
        if self.candidate is not None:
            if isCandidateValid(self.candidate, self.direction, available, self.device):
                return self.direction[0]
            self.resetCandidate()

        # A noisy depth estimate should not restart a valid webcam height check.
        if grace and self.direction and self.direction[0] in available:
            axis, positive = self.direction
            error = calculation["error_xyz_mm"]["xyz".index(axis)]
            if (error > 0) == positive:
                return axis
        return chooseAxis(calculation["axis_scores"], available)

    def resumeTimer(self, timestamp, grace):
        if self.qualification_paused_at is None:
            return
        pause = timestamp - self.qualification_paused_at
        if pause > grace:
            self.resetCandidate()
        else:
            self.qualification_started += pause
            self.qualification_paused_at = None

    def headBlocker(self, observation, assessment):
        view = self.head_posture.lastView or {}
        if view.get("source_frame") != observation["source_frame"]:
            return "frame_mismatch"
        if view.get("source_session_id") != observation["source_session_id"]:
            return "frame_mismatch"
        if assessment["mode"] != "depth":
            return "model_estimate"
        if assessment["state"] != "aligned":
            return assessment["state"]
        return None

    def finishFrame(self, observation, now, calculation, state, reason, events):
        blockers = []
        if state == "candidate_ready":
            if self.device.get("controller_ready") is not True:
                blockers.append("controller_not_ready")
            if self.device.get("route_valid") is not True:
                blockers.append("route_not_verified")

        if self.head_posture_active:
            assessment = self.head_posture.snapshot(now)
            calculation["head_posture"] = assessment
            blocker = self.headBlocker(observation, assessment)
            if blocker and state != "hold":
                state = "hold"
                reason = "head_posture_" + blocker

        if not calculation.get("posture_changes"):
            self.posture_flags.clear()
            self.reminders.clear()
        if state == "hold":
            self.resetCandidate()

        target = None
        axis = None
        if state == "candidate_ready":
            target = list(self.candidate)
            axis = self.direction[0]
        record = buildOutputPacket(
            f"{self.session_id}:{self.sequence}", observation, calculation,
            state, reason, self.mode, target, axis, blockers, events,
        )
        record["settings"] = {
            "calibration": deepcopy(self.calibration),
            "device": deepcopy(self.device),
        }
        record["receipt"]["reason"] = reason
        if not calculation.get("landmarks_xyz_mm"):
            record["receipt"]["validation_status"] = "rejected"
        return record

    def readFrame(
        self, packet, now, source_session_id=None, confirmed_person_id=None
    ):
        # A fault stops the arm even when the camera packet is invalid.
        if self.device.get("fault"):
            self.mode = "fault"
            self.resetCandidate()
        try:
            observation = readObservation(packet, now, source_session_id)
            if confirmed_person_id:
                # Keep the original camera packet intact.
                observation["person_id"] = confirmed_person_id
                observation["identity_confirmed"] = True
                if observation["source_kind"] == "replay":
                    observation["identity_method"] = "recorded_manual_confirmation"
                else:
                    observation["identity_method"] = "manual_session_confirmation"
        except (ValueError, TypeError):
            self.resetCandidate()
            self.reminders.clear()
            self.posture_flags.clear()
            raise
        return observation

    def assessView(self, view, now, mode="depth", up_camera=None):
        """A head measurement alone cannot approve a move."""
        self.head_posture_active = True
        return self.head_posture.assessFrame(view, now, mode, up_camera)

    def resetCandidate(self):
        self.qualification_started = None
        self.qualification_paused_at = None
        self.direction = None
        self.candidate = None

    def state(self):
        """Save the current timers and target for replay."""
        return deepcopy(
            {
                "mode": self.mode,
                "previous": self.previous,
                "completed_at": self.completed_at,
                "reminders": self.reminders,
                "qualification_started": self.qualification_started,
                "qualification_paused_at": self.qualification_paused_at,
                "direction": self.direction,
                "candidate": self.candidate,
                "posture_flags": self.posture_flags,
            }
        )

    def restore(self, state, replay_session):
        """Resume a replay with its own session ID."""
        state = deepcopy(state)
        self.mode = state["mode"]
        self.previous = state["previous"]
        self.completed_at = state["completed_at"]
        self.reminders = state["reminders"]
        self.posture_flags = state.get("posture_flags", {})
        self.qualification_started = state["qualification_started"]
        self.qualification_paused_at = state.get("qualification_paused_at")
        self.direction = state["direction"]
        self.candidate = state["candidate"]
        if self.previous:
            source, _, frame, timestamp = self.previous
            self.previous = (replay_session + ":" + source, "replay", frame, timestamp)
        if self.direction:
            self.direction = tuple(self.direction)

    def command(self, command):
        modes = {
            "start": "automatic",
            "resume": "automatic",
            "pause": "paused",
            "stop": "stopped",
            "manual": "manual",
            "reset": "hold",
        }
        if command not in modes:
            raise ValueError("Unknown operating command")
        if self.device.get("fault"):
            self.mode = "fault"
        if self.device.get("fault") and command in ("start", "resume", "reset"):
            raise ValueError("Clear the controller fault first")
        if self.mode == "fault" and command in ("start", "resume"):
            raise ValueError("Reset after clearing the controller fault")
        if self.mode == "fault" and command != "reset":
            self.resetCandidate()
            return  # A pause or stop cannot clear a fault.
        if self.mode in ("paused", "stopped") and command == "start":
            raise ValueError("Use Resume after Pause or Stop")
        if self.mode == "hold" and command == "resume":
            raise ValueError("Use Start after initialization or Reset")
        self.mode = modes[command]
        self.resetCandidate()

    def observationBlocker(self, observation, now):
        """Reject stale frames, repeated frames and unconfirmed users."""
        timestamp = observation["time_s"]
        ageLimit = self.calibration.get("max_input_age_s")
        reason = getFreshnessError(observation, now, ageLimit)
        if reason:
            return reason
        previous = self.previous
        current = (
            observation["source_session_id"],
            observation["source_kind"],
            observation["source_frame"],
            timestamp,
        )
        if previous:
            source, kind, lastFrame, lastTime = previous
            sameSource = source == current[0] and kind == current[1]
            if sameSource and (observation["source_frame"] <= lastFrame or timestamp <= lastTime):
                return "duplicate_or_out_of_order"
            if not sameSource or timestamp - lastTime > ageLimit:
                self.resetCandidate()
                self.reminders.clear()
                self.posture_flags.clear()
        self.previous = current
        if not observation["tracking"]:
            return "person_not_tracked"
        if (
            not observation["identity_confirmed"]
            or not self.calibration.get("person_id")
            or observation["person_id"] != self.calibration["person_id"]
        ):
            return "person_identity_uncertain"
        return None

    def postureAxes(self, calculation, scores):
        """A side lean blocks movement. A forward lean blocks depth."""
        permitted = getAllowedAxes(scores, calculation["posture"], self.calibration)
        flags = self.posture_flags
        if "unavailable" in flags.values():
            return [], "configured_posture_measurement_unavailable"
        if flags.get("head_side_mm") == "outside_reference":
            return [], "head_side_offset"
        if flags.get("head_forward_mm") == "outside_reference":
            permitted = [axis for axis in permitted if axis != "z"]
        if any(
            value == "outside_reference"
            for name, value in flags.items()
            if name not in ("head_side_mm", "head_forward_mm")
        ):
            return [], "configured_posture_reference_change"
        if calculation["posture"] == "side_offset":
            return [], "head_side_offset"
        if not permitted:
            return [], "within_band_or_axis_not_permitted"
        return permitted, None

    def pauseNearThreshold(self, calculation, timestamp, grace):
        """Brief noise can pause a pending check. Never extend an approved move."""
        if not grace or not self.direction or self.candidate is not None:
            return False
        axis, positive = self.direction
        if axis not in self.calibration["enabled_axes"]:
            return False
        if axis == "z" and (calculation["posture"] in ("forward_offset", "backward_offset")
                            or self.posture_flags.get("head_forward_mm") == "outside_reference"):
            return False
        error = calculation["error_xyz_mm"]["xyz".index(axis)]
        score = calculation["axis_scores"][axis]
        if (error > 0) != positive or not .75 <= score <= 1:
            return False
        if self.qualification_paused_at is None:
            self.qualification_paused_at = timestamp
        if timestamp - self.qualification_paused_at > grace:
            return False
        calculation["qualification_elapsed_s"] = self.qualification_paused_at - self.qualification_started
        return True

    def qualificationStatus(self, axis, calculation, timestamp):
        """Require three seconds in one direction before checking the cooldown."""
        index = "xyz".index(axis)
        direction = (axis, calculation["error_xyz_mm"][index] > 0)
        if self.direction != direction:
            self.resetCandidate()
            self.direction = direction
        if self.qualification_started is None:
            self.qualification_started = timestamp
        elapsed = timestamp - self.qualification_started
        calculation["qualification_elapsed_s"] = elapsed
        if elapsed < 3:
            return "qualifying", "three_second_qualification"
        if (
            self.completed_at is not None
            and timestamp - self.completed_at < 5
            and calculation["axis_scores"][axis] <= 2
        ):
            return "cooldown", "five_second_cooldown"
        return None
