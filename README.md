# EAMA

**[Windows](https://github.com/sadadhaidari/jetson-code/releases/latest/download/EAMA-Setup.exe)** — Run `EAMA-Setup.exe`.

**[Mac](https://github.com/sadadhaidari/jetson-code/releases/latest/download/EAMA.dmg)** — Open `EAMA.dmg` and drag EAMA to Applications. Requires macOS 14 or later on Apple silicon or Intel. [First launch](desktop/#mac-setup)

On Mac, EAMA installs updates when you open it and restarts automatically. On Windows, install updates from the system tray.

The [Jetson](jetson/) runs YOLO and the decision rules in Python. The [desktop app](desktop/) shows posture, reminders and simulated screen movement.

| Who | Where to start |
| --- | --- |
| Carley | [Read depth in millimeters](jetson/depth.py) |
| Calum | [Prepare 60 frames](jetson/movement.py) and [score movement](jetson/movementModel.py) |
| Sadad | [Check posture](jetson/postureAssessment.py) and [choose a screen position](jetson/decision/logic.py) |

Run the tests with Python and NumPy. No camera is required.

```sh
cd jetson
python -m unittest discover -s tests
```

## Screenshots

The app uses sample camera and session data in these screenshots. Monitor movement is simulated.

![The simulated monitor rises, moves closer and lowers](screenshots/monitorMovement.gif)

| Guided Calibration | Posture Scores |
| --- | --- |
| [![Guided Calibration](screenshots/guidedCalibration.png)](screenshots/guidedCalibration.png) | [![Posture Scores](screenshots/postureScores.png)](screenshots/postureScores.png) |

| Session Summary | Monitor Decision Tree |
| --- | --- |
| [![Session Summary](screenshots/sessionSummary.png)](screenshots/sessionSummary.png) | [![Monitor Decision Tree](screenshots/monitorDecisionTree.png)](screenshots/monitorDecisionTree.png) |

### When EAMA Is Minimized

![The desktop bar shows a shoulder reminder and returns to tracking](screenshots/minimized.gif)

### More Screens

<details>
<summary>Desk Setup and Calibration</summary>

| Mac Sign-In | Screen Center |
| --- | --- |
| [![Mac Sign-In](screenshots/macSignIn.png)](screenshots/macSignIn.png) | [![Screen Center](screenshots/screenCenter.png)](screenshots/screenCenter.png) |

| Support Your Back | Keep Your Wrists Straight |
| --- | --- |
| [![Support Your Back](screenshots/supportYourBack.png)](screenshots/supportYourBack.png) | [![Keep Your Wrists Straight](screenshots/keepYourWristsStraight.png)](screenshots/keepYourWristsStraight.png) |

| Line Up Your Screen | Check for Glare |
| --- | --- |
| [![Line Up Your Screen](screenshots/lineUpYourScreen.png)](screenshots/lineUpYourScreen.png) | [![Check for Glare](screenshots/checkForGlare.png)](screenshots/checkForGlare.png) |

| Camera During Setup | Center Yourself |
| --- | --- |
| [![Camera During Setup](screenshots/cameraDuringSetup.png)](screenshots/cameraDuringSetup.png) | [![Center Yourself](screenshots/centerYourself.png)](screenshots/centerYourself.png) |

| Uneven Shoulders | Level Shoulders |
| --- | --- |
| [![Uneven Shoulders](screenshots/unevenShoulders.png)](screenshots/unevenShoulders.png) | [![Level Shoulders](screenshots/levelShoulders.png)](screenshots/levelShoulders.png) |

| Head Tilt | Head Centered |
| --- | --- |
| [![Head Tilt](screenshots/headTilt.png)](screenshots/headTilt.png) | [![Head Centered](screenshots/headCentered.png)](screenshots/headCentered.png) |

| Two People in Frame | Ready to Scan |
| --- | --- |
| [![Two People in Frame](screenshots/twoPeopleInFrame.png)](screenshots/twoPeopleInFrame.png) | [![Ready to Scan](screenshots/readyToScan.png)](screenshots/readyToScan.png) |

| Eight-Second Scan | Starting Position Saved |
| --- | --- |
| [![Eight-Second Scan](screenshots/eightSecondScan.png)](screenshots/eightSecondScan.png) | [![Starting Position Saved](screenshots/startingPositionSaved.png)](screenshots/startingPositionSaved.png) |

</details>

<details>
<summary>Camera and Posture</summary>

| Compact Camera | Shoulder Alert |
| --- | --- |
| [![Compact Camera](screenshots/compactCamera.png)](screenshots/compactCamera.png) | [![Shoulder Alert](screenshots/shoulderAlert.png)](screenshots/shoulderAlert.png) |

| Expanded Camera | Saved Reference |
| --- | --- |
| [![Expanded Camera](screenshots/expandedCamera.png)](screenshots/expandedCamera.png) | [![Saved Reference](screenshots/savedReference.png)](screenshots/savedReference.png) |

| Paused Camera | Camera Stopped |
| --- | --- |
| [![Paused Camera](screenshots/pausedCamera.png)](screenshots/pausedCamera.png) | [![Camera Stopped](screenshots/cameraStopped.png)](screenshots/cameraStopped.png) |

</details>

<details>
<summary>Monitor Views and Motor Angles</summary>

| Monitor at Rest | Monitor Movement |
| --- | --- |
| [![Monitor at Rest](screenshots/monitorAtRest.png)](screenshots/monitorAtRest.png) | [![Monitor Movement](screenshots/monitorMovement.png)](screenshots/monitorMovement.png) |

| Front View | Angled View |
| --- | --- |
| [![Front View](screenshots/frontView.png)](screenshots/frontView.png) | [![Angled View](screenshots/angledView.png)](screenshots/angledView.png) |

| Side View | Joints and Measurements |
| --- | --- |
| [![Side View](screenshots/sideView.png)](screenshots/sideView.png) | [![Joints and Measurements](screenshots/jointsAndMeasurements.png)](screenshots/jointsAndMeasurements.png) |

| Side Lean Alert | Dark Mode |
| --- | --- |
| [![Side Lean Alert](screenshots/sideLeanAlert.png)](screenshots/sideLeanAlert.png) | [![Dark Mode](screenshots/darkMode.png)](screenshots/darkMode.png) |

</details>

<details>
<summary>Session History</summary>

| Events and Interval Log | Session Comparison |
| --- | --- |
| [![Events and Interval Log](screenshots/eventsAndIntervalLog.png)](screenshots/eventsAndIntervalLog.png) | [![Session Comparison](screenshots/sessionComparison.png)](screenshots/sessionComparison.png) |

</details>

<details>
<summary>Decision Tree and Movement Rules</summary>

| Screen Placement | Movement Rules |
| --- | --- |
| [![Screen Placement](screenshots/screenPlacement.png)](screenshots/screenPlacement.png) | [![Movement Rules](screenshots/movementRules.png)](screenshots/movementRules.png) |

| All Branches | Input and Calibration Rules |
| --- | --- |
| [![All Branches](screenshots/allBranches.png)](screenshots/allBranches.png) | [![Input and Calibration Rules](screenshots/inputAndCalibrationRules.png)](screenshots/inputAndCalibrationRules.png) |

| Posture Decision Tree | Decision Log |
| --- | --- |
| [![Posture Decision Tree](screenshots/postureDecisionTree.png)](screenshots/postureDecisionTree.png) | [![Decision Log](screenshots/decisionLog.png)](screenshots/decisionLog.png) |

**Narrow Window**

<img src="screenshots/narrowWindow.png" alt="Decision tree in a narrow window" width="340">

</details>

<details>
<summary>Desktop Reminders</summary>

![Preview of all eight reminder messages](screenshots/reminders.gif)

| Tracking While Minimized | Alert While Minimized |
| --- | --- |
| [![Tracking While Minimized](screenshots/trackingWhileMinimized.png)](screenshots/trackingWhileMinimized.png) | [![Alert While Minimized](screenshots/alertWhileMinimized.png)](screenshots/alertWhileMinimized.png) |

| Shoulder Reminder | Break Reminder |
| --- | --- |
| [![Shoulder Reminder](screenshots/shoulderReminder.png)](screenshots/shoulderReminder.png) | [![Break Reminder](screenshots/breakReminder.png)](screenshots/breakReminder.png) |

| Reminder Priority | Quiet Period |
| --- | --- |
| [![Reminder Priority](screenshots/reminderPriority.png)](screenshots/reminderPriority.png) | [![Quiet Period](screenshots/quietPeriod.png)](screenshots/quietPeriod.png) |

</details>

<details>
<summary>Settings and Tracking Data</summary>

| More Options | Device Status |
| --- | --- |
| [![More Options](screenshots/moreOptions.png)](screenshots/moreOptions.png) | [![Device Status](screenshots/deviceStatus.png)](screenshots/deviceStatus.png) |

| Profile and Settings | Individual Reminders |
| --- | --- |
| [![Profile and Settings](screenshots/profileAndSettings.png)](screenshots/profileAndSettings.png) | [![Individual Reminders](screenshots/individualReminders.png)](screenshots/individualReminders.png) |

| Webcam Estimate | Webcam and Stereo Depth |
| --- | --- |
| [![Webcam Estimate](screenshots/webcamEstimate.png)](screenshots/webcamEstimate.png) | [![Webcam and Stereo Depth](screenshots/webcamAndStereoDepth.png)](screenshots/webcamAndStereoDepth.png) |

</details>
