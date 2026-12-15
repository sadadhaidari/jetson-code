"""Decide whether to wait, hold or propose a screen position."""

from copy import deepcopy
from uuid import uuid4

from postureAssessment import PostureAssessment
from .packets import buildOutputPacket, getFreshnessError, motorCommand, readObservation
from .posture import updatePostureFlags
from .reminders import updateReminders
from .targets import (
    calculateScreenPosition,
    checkTravel,
    depthIsBlocked,
    getAllowedAxes,
    isCandidateValid,
    scoreAxes,
)


secondsBeforeMove = 3
secondsBetweenMoves = 5


class DecisionLogic:
    """Track one user and propose one screen movement at a time."""

    def __init__(self, calibration=None, device=None):
        self.calibration = deepcopy(calibration or {})
        self.device = deepcopy(device or {})
        self.mode = "hold"
        self.sessionId = str(uuid4())
        self.sequence = 0
        self.lastCommand = None
        self.lastLine = None
        self.previous = None
        # The five-second wait starts when the screen finishes moving.
        self.lastMoveEndedAt = None
        self.reminders = {}
        self.postureFlags = {}
        # When checking a move, require every frame in the scan to pass.
        self.headPosture = PostureAssessment(maxOutlierFraction=0)
        self.checkHeadPosture = False
        self.resetCandidate()

    def processFrame(self, packet, now, source_session_id=None, confirmed_person_id=None):
        """Read one frame and explain why the monitor should hold, wait or move."""
        frame = self.readFrame(packet, now, source_session_id, confirmed_person_id)
        self.sequence += 1
        # Hold if the frame is old, tracking is lost or the user is unconfirmed.
        reason = self.reasonToSkipFrame(frame, now)
        if reason:
            empty = {"blockers": [], "steps": []}
            return self.finishFrame(frame, now, empty, "hold", reason, [])

        position = calculateScreenPosition(frame, self.calibration, self.device)
        self.checkPostureChanges(position)

        frameTime = frame["time_s"]
        reminders = updateReminders(position, frameTime, self.calibration, self.reminders)
        graceSeconds = 0
        if frame["source_kind"] == "software":
            graceSeconds = self.calibration.get("qualification_grace_s", 0)

        state, reason = self.chooseMove(position, frameTime, graceSeconds)
        return self.finishFrame(frame, now, position, state, reason, reminders)

    def checkPostureChanges(self, position):
        changes = position.get("posture_changes")
        if changes:
            limits = self.calibration.get("posture_limits", {})
            self.postureFlags = updatePostureFlags(changes, limits, self.postureFlags)
        else:
            self.postureFlags.clear()
        position["posture_flags"] = dict(self.postureFlags)

    def chooseMove(self, position, now, graceSeconds):
        """Check the frame, travel limits, posture and timing in that order."""
        if position["blockers"]:
            return "hold", position["blockers"][0]
        if self.device.get("fault"):
            self.mode = "fault"
            return "hold", "controller_fault"
        if self.mode != "automatic":
            return "hold", self.mode

        reason = checkTravel(position, self.device)
        if reason:
            return "hold", reason

        allowed, reason = self.findAllowedAxes(position)
        if reason:
            return "hold", reason
        if self.pauseNearThreshold(position, now, graceSeconds):
            return "qualifying", "near_threshold"
        if not allowed:
            return "hold", "within_band_or_axis_not_permitted"
        self.resumeTimer(now, graceSeconds)

        # At a travel limit, another direction may still help.
        available = self.axesWithRoomToMove(allowed, position["bounded_xyz_mm"])
        if not available:
            return "hold", "travel_limit_reached"

        axis = self.selectAxis(position, available, graceSeconds)
        waiting = self.checkMoveTimer(axis, position, now)
        if waiting:
            return waiting

        # Change one axis and keep the other two at their current positions.
        if self.candidate is None:
            index = "xyz".index(axis)
            self.candidate = list(self.device["screen_xyz_mm"])
            self.candidate[index] = position["bounded_xyz_mm"][index]
        return "candidate_ready", "qualified_" + axis + "_correction"

    def findAllowedAxes(self, position):
        scores, reason = scoreAxes(position["error_xyz_mm"], self.calibration)
        if reason:
            return [], reason
        position["axis_scores"] = scores
        return getAllowedAxes(scores, position["posture"], self.postureFlags, self.calibration)

    def axesWithRoomToMove(self, allowed, target):
        current = self.device["screen_xyz_mm"]
        available = []
        for axis in allowed:
            index = "xyz".index(axis)
            if target[index] != current[index]:
                available.append(axis)
        return available

    def selectAxis(self, calculation, available, graceSeconds):
        if self.candidate is not None:
            if isCandidateValid(self.candidate, self.direction, available, self.device):
                return self.direction[0]
            self.resetCandidate()

        # Keep timing the same direction while the webcam still supports it.
        if graceSeconds and self.direction:
            axis, wasPositive = self.direction
            error = calculation["error_xyz_mm"]["xyz".index(axis)]
            sameDirection = (error > 0) == wasPositive
            if axis in available and sameDirection:
                return axis

        scores = calculation["axis_scores"]
        # Choose the largest error relative to its own limit.
        best = available[0]
        for axis in available:
            if scores[axis] > scores[best]:
                best = axis
        return best

    def resumeTimer(self, timestamp, graceSeconds):
        if self.timerPausedAt is None:
            return
        pause = timestamp - self.timerPausedAt
        if pause > graceSeconds:
            self.resetCandidate()
        else:
            # Time spent paused does not count toward the three seconds.
            self.timerStartedAt += pause
            self.timerPausedAt = None

    def headBlocker(self, observation, assessment):
        view = self.headPosture.lastView or {}
        if view.get("source_frame") != observation["source_frame"]:
            return "frame_mismatch"
        if view.get("source_session_id") != observation["source_session_id"]:
            return "frame_mismatch"
        if assessment["mode"] != "depth":
            return "model_estimate"
        if assessment["state"] != "aligned":
            return assessment["state"]
        return None

    def controllerBlockers(self):
        blockers = []
        if self.device.get("controller_ready") is not True:
            blockers.append("controller_not_ready")
        if self.device.get("route_valid") is not True:
            blockers.append("route_not_verified")
        return blockers

    def finishFrame(self, observation, now, calculation, state, reason, events):
        blockers = self.controllerBlockers() if state == "candidate_ready" else []

        if self.checkHeadPosture:
            assessment = self.headPosture.snapshot(now)
            calculation["head_posture"] = assessment
            blocker = self.headBlocker(observation, assessment)
            if blocker and state != "hold":
                state = "hold"
                reason = "head_posture_" + blocker

        if not calculation.get("posture_changes"):
            self.postureFlags.clear()
            self.reminders.clear()
        if state == "hold":
            self.resetCandidate()

        target = None
        axis = None
        if state == "candidate_ready":
            target = list(self.candidate)
            axis = self.direction[0]
        record = buildOutputPacket(
            sequence=f"{self.sessionId}:{self.sequence}",
            observation=observation,
            calculation=calculation,
            state=state,
            reason=reason,
            mode=self.mode,
            target=target,
            axis=axis,
            blockers=blockers,
            events=events,
        )
        # One line per change. Repeated frames keep the current command.
        command = motorCommand(record)
        record["teensyLine"] = None
        if command != self.lastCommand:
            self.lastCommand = command
            self.lastLine = f"EAMA1,{self.sequence},{command}\n"
            record["teensyLine"] = self.lastLine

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
        # Check for a fault even if the camera sent a bad frame.
        if self.device.get("fault"):
            self.mode = "fault"
            self.resetCandidate()
        try:
            observation = readObservation(packet, now, source_session_id)
        except (ValueError, TypeError):
            self.resetCandidate()
            self.reminders.clear()
            self.postureFlags.clear()
            raise

        if confirmed_person_id:
            observation["person_id"] = confirmed_person_id
            observation["identity_confirmed"] = True
            replay = observation["source_kind"] == "replay"
            observation["identity_method"] = (
                "recorded_manual_confirmation" if replay else "manual_session_confirmation"
            )
        return observation

    def assessView(self, view, now, mode="depth", up_camera=None):
        """A head measurement alone cannot approve a move."""
        self.checkHeadPosture = True
        return self.headPosture.assessFrame(view, now, mode, up_camera)

    def resetCandidate(self):
        self.timerStartedAt = None
        self.timerPausedAt = None
        self.direction = None
        self.candidate = None

    def state(self):
        """Save the current timers and target for replay."""
        return deepcopy(
            {
                "mode": self.mode,
                "previous": self.previous,
                "completed_at": self.lastMoveEndedAt,
                "reminders": self.reminders,
                "qualification_started": self.timerStartedAt,
                "qualification_paused_at": self.timerPausedAt,
                "direction": self.direction,
                "candidate": self.candidate,
                "posture_flags": self.postureFlags,
            }
        )

    def restore(self, state, replay_session):
        """Resume a replay with its own session ID."""
        state = deepcopy(state)
        self.mode = state["mode"]
        self.previous = state["previous"]
        self.lastMoveEndedAt = state["completed_at"]
        self.reminders = state["reminders"]
        self.postureFlags = state.get("posture_flags", {})
        self.timerStartedAt = state["qualification_started"]
        self.timerPausedAt = state.get("qualification_paused_at")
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
            if command in ("start", "resume", "reset"):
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

    def reasonToSkipFrame(self, frame, now):
        maxAge = self.calibration.get("max_input_age_s")
        reason = getFreshnessError(frame, now, maxAge)
        if reason:
            return reason

        source = frame["source_session_id"]
        kind = frame["source_kind"]
        number = frame["source_frame"]
        timestamp = frame["time_s"]
        if self.previous:
            lastSource, lastKind, lastNumber, lastTime = self.previous
            sameCamera = source == lastSource and kind == lastKind
            # Counting the same frame twice could make a brief lean look steady.
            if sameCamera and (number <= lastNumber or timestamp <= lastTime):
                return "duplicate_or_out_of_order"
            if not sameCamera or timestamp - lastTime > maxAge:
                self.resetCandidate()
                self.reminders.clear()
                self.postureFlags.clear()
        self.previous = (source, kind, number, timestamp)

        if not frame["tracking"]:
            return "person_not_tracked"
        # Never use one person's saved pose for someone else.
        expectedPerson = self.calibration.get("person_id")
        if not frame["identity_confirmed"] or not expectedPerson or frame["person_id"] != expectedPerson:
            return "person_identity_uncertain"
        return None

    def pauseNearThreshold(self, position, now, graceSeconds):
        """Pause the timer for a small dip in a webcam estimate."""
        if not graceSeconds or not self.direction or self.candidate is not None:
            return False
        axis, wasPositive = self.direction
        if axis not in self.calibration["enabled_axes"]:
            return False
        if axis == "z" and depthIsBlocked(position["posture"], self.postureFlags):
            return False

        error = position["error_xyz_mm"]["xyz".index(axis)]
        sameDirection = (error > 0) == wasPositive
        score = position["axis_scores"][axis]
        # Pause only for a small dip in the same direction, with a score from 0.75 to 1.
        if not sameDirection or not 0.75 <= score <= 1:
            return False

        if self.timerPausedAt is None:
            self.timerPausedAt = now
        if now - self.timerPausedAt > graceSeconds:
            return False
        position["qualification_elapsed_s"] = self.timerPausedAt - self.timerStartedAt
        return True

    def checkMoveTimer(self, axis, position, now):
        """Start the wait over when the user changes direction."""
        error = position["error_xyz_mm"]["xyz".index(axis)]
        direction = (axis, error > 0)
        if direction != self.direction:
            self.resetCandidate()
            self.direction = direction
        if self.timerStartedAt is None:
            self.timerStartedAt = now

        elapsed = now - self.timerStartedAt
        position["qualification_elapsed_s"] = elapsed
        # Wait for three seconds in one direction so a quick shift causes no move.
        if elapsed < secondsBeforeMove:
            return "qualifying", "three_second_qualification"

        # Only a score above 2 can skip the five-second wait between moves.
        if self.cooldownRemaining(now) > 0 and position["axis_scores"][axis] <= 2:
            return "cooldown", "five_second_cooldown"
        return None

    def cooldownRemaining(self, now):
        if self.lastMoveEndedAt is None:
            return 0
        elapsed = now - self.lastMoveEndedAt
        return max(0, secondsBetweenMoves - elapsed)
