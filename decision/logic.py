"""check each observation, choose a permitted screen correction, and return output packets."""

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
from .posture_assessment import PostureAssessment


class DecisionLogic:
    """one active user's decision state; no camera, file or motor-driver dependencies."""

    def __init__(self, calibration=None, device=None):
        self.calibration = deepcopy(calibration or {})
        self.device = deepcopy(device or {})
        self.mode = "hold"
        self.session_id = str(uuid4())
        self.sequence = 0
        self.previous = None
        # a future controller adapter must set this from confirmed completion.
        self.completed_at = None
        self.reminders = {}
        self.posture_flags = {}
        self.head_posture = PostureAssessment()
        self.head_posture_active = False
        self.resetCandidate()

    def assessView(self, view, now, mode="depth", up_camera=None):
        """check fresh head points; this result alone never permits a motor command."""
        self.head_posture_active = True
        return self.head_posture.assessFrame(view, now, mode, up_camera)

    def resetCandidate(self):
        """clear qualification, chosen direction and target; return none."""
        self.qualification_started = None
        self.qualification_paused_at = None
        self.direction = None
        self.candidate = None

    def state(self):
        """return a separate copy of mode/history/timers/target for reproducible replay."""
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
        """recorded state + replay session id -> restore this loop's history in place."""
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
        """change the mode if the command is allowed."""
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
            return  # pause/stop must not erase the required fault reset.
        if self.mode in ("paused", "stopped") and command == "start":
            raise ValueError("Use Resume after Pause or Stop")
        if self.mode == "hold" and command == "resume":
            raise ValueError("Use Start after initialization or Reset")
        self.mode = modes[command]
        self.resetCandidate()

    def reminderEvents(self, calculation, timestamp):
        """calculation + source time in seconds -> due events; update this loop's timers."""
        return updateReminders(calculation, timestamp, self.calibration, self.reminders)

    def observationBlocker(self, observation, now):
        """check freshness, frame order, tracking and identity; return a reason or none."""
        timestamp = observation["time_s"]
        age_limit = self.calibration.get("max_input_age_s")
        reason = getFreshnessError(observation, now, age_limit)
        if reason:
            return reason
        previous = self.previous
        current = (
            observation["source_session_id"],
            observation["source_kind"],
            observation["source_frame"],
            timestamp,
        )
        if previous and current[:2] == previous[:2]:
            if current[2] <= previous[2] or current[3] <= previous[3]:
                self.reminders.clear()
                return "duplicate_or_out_of_order"
            if current[3] - previous[3] > age_limit:
                self.resetCandidate()
                self.reminders.clear()
                self.posture_flags.clear()
        elif previous:
            self.resetCandidate()
            self.reminders.clear()
            self.posture_flags.clear()
        self.previous = current
        if not observation["tracking"]:
            self.reminders.clear()
            return "person_not_tracked"
        if (
            not observation["identity_confirmed"]
            or not self.calibration.get("person_id")
            or observation["person_id"] != self.calibration["person_id"]
        ):
            self.reminders.clear()
            return "person_identity_uncertain"
        return None

    def postureAxes(self, calculation, scores):
        """apply enabled-axis and posture rules; return (allowed axes, reason)."""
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
        """update qualification; return a waiting (state, reason), or none when ready."""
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

    def processFrame(
        self, packet, now, source_session_id=None, confirmed_person_id=None
    ):
        """read one frame and return the decision, reasons, and device outputs."""
        # fault recovery cannot depend on having a valid camera observation.
        if self.device.get("fault"):
            self.mode = "fault"
            self.resetCandidate()
        try:
            observation = readObservation(packet, now, source_session_id)
            if confirmed_person_id:
                # operator confirmation applies locally; preserve sensing's raw packet.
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
        self.sequence += 1
        calculation = {"blockers": [], "steps": []}
        events = []

        def result(state, reason, target=None, axis=None, blockers=()):
            """finish the frame and clear any timers that no longer apply."""
            if self.head_posture_active:
                assessment = self.head_posture.snapshot(now)
                calculation["head_posture"] = assessment
                view = self.head_posture.last_view or {}
                matching = (
                    view.get("source_frame") == observation["source_frame"]
                    and view.get("source_session_id")
                    == observation["source_session_id"]
                )
                blocker = None
                if not matching:
                    blocker = "frame_mismatch"
                elif assessment["mode"] != "depth":
                    blocker = "model_estimate"
                elif assessment["state"] != "aligned":
                    blocker = assessment["state"]
                if blocker and state in ("qualifying", "cooldown", "candidate_ready"):
                    state = "hold"
                    reason = "head_posture_" + blocker
                    target = None
                    axis = None
            if not calculation.get("posture_changes"):
                self.posture_flags.clear()
                self.reminders.clear()
            if state not in ("qualifying", "candidate_ready", "cooldown"):
                self.resetCandidate()
            record = buildOutputPacket(
                f"{self.session_id}:{self.sequence}",
                observation,
                calculation,
                state,
                reason,
                self.mode,
                target,
                axis,
                blockers,
                events,
            )
            record["settings"] = {
                "calibration": deepcopy(self.calibration),
                "device": deepcopy(self.device),
            }
            record["receipt"]["reason"] = reason
            if not calculation.get("landmarks_xyz_mm"):
                record["receipt"]["validation_status"] = "rejected"
            return record

        reason = self.observationBlocker(observation, now)
        if reason:
            return result("hold", reason)

        timestamp = observation["time_s"]
        calculation = calculateScreenPosition(
            observation, self.calibration, self.device
        )
        if calculation.get("posture_changes"):
            self.posture_flags = updatePostureFlags(
                calculation["posture_changes"],
                self.calibration.get("posture_limits", {}),
                self.posture_flags,
            )
        else:
            self.posture_flags.clear()
        calculation["posture_flags"] = dict(self.posture_flags)
        events = self.reminderEvents(calculation, timestamp)
        if calculation["blockers"]:
            return result("hold", calculation["blockers"][0])
        if self.device.get("fault"):
            self.mode = "fault"
            return result("hold", "controller_fault")
        if self.mode != "automatic":
            return result("hold", self.mode)

        desired = calculation["desired_xyz_mm"]
        # selection is a separate policy; state and fixed-target timing stay here.
        bounded, reason = boundScreenTarget(desired, self.device)
        if reason:
            return result("hold", reason)
        calculation.update(
            bounded_xyz_mm=bounded,
            limited_axes=[
                axis for i, axis in enumerate("xyz") if bounded[i] != desired[i]
            ],
            residual_at_bounds_mm=[a - b for a, b in zip(desired, bounded)],
        )
        current_position = self.device["screen_xyz_mm"]
        reason = getTargetBlocker(current_position, self.device)
        if reason:
            return result(
                "hold",
                reason.replace(
                    "target_unreachable:", "current_position_outside_limits:"
                ),
            )
        scores, reason = scoreAxes(calculation["error_xyz_mm"], self.calibration)
        if reason:
            return result("hold", reason)
        calculation["axis_scores"] = scores
        permitted, reason = self.postureAxes(calculation, scores)
        grace = self.calibration.get("qualification_grace_s", 0) if observation["source_kind"] == "software" else 0
        if reason in (None, "within_band_or_axis_not_permitted") and self.pauseNearThreshold(calculation, timestamp, grace):
            return result("qualifying", "near_threshold")
        if reason:
            return result("hold", reason)
        if self.qualification_paused_at is not None:
            pause = timestamp - self.qualification_paused_at
            if pause > grace:
                self.resetCandidate()
            else:
                self.qualification_started += pause
                self.qualification_paused_at = None
        # a saturated axis must not win priority again and command the same limit.
        axes_with_room = []
        for axis in permitted:
            index = "xyz".index(axis)
            if bounded[index] != current_position[index]:
                axes_with_room.append(axis)
        permitted = axes_with_room
        if not permitted:
            return result("hold", "travel_limit_reached")
        if self.candidate is not None and not isCandidateValid(
            self.candidate, self.direction, permitted, self.device
        ):
            self.resetCandidate()
        axis = chooseAxis(scores, permitted)
        if self.direction and self.direction[0] in permitted:
            # A noisy distance estimate must not restart a valid webcam height check.
            current, positive = self.direction
            sameDirection = (calculation["error_xyz_mm"]["xyz".index(current)] > 0) == positive
            if self.candidate is not None or (grace and sameDirection):
                axis = current
        index = "xyz".index(axis)
        waiting = self.qualificationStatus(axis, calculation, timestamp)
        if waiting:
            return result(*waiting)
        # change only the chosen coordinate; keep the other two at their current position.
        if self.candidate is None:
            self.candidate = list(self.device["screen_xyz_mm"])
            self.candidate[index] = bounded[index]
        blockers = []
        if self.device.get("controller_ready") is not True:
            blockers.append("controller_not_ready")
        if self.device.get("route_valid") is not True:
            blockers.append("route_not_verified")
        return result(
            "candidate_ready",
            "qualified_" + axis + "_correction",
            list(self.candidate),
            axis,
            blockers,
        )
