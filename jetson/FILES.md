# From Camera to Screen

Start with [hubSession.py](hubSession.py). It sends one camera frame through YOLO, then uses the same five points for posture, movement and the desktop preview.

## Camera and Posture

| File | What it does |
| --- | --- |
| [hubSession.py](hubSession.py) | Starts the camera, handles pause and calibration, and sends the preview to Windows. |
| [webcam.py](webcam.py) | Reads USB video and checks head position and tilt in the image. |
| [oakCamera.py](oakCamera.py) | Pairs OAK-D color and depth frames within 5 ms. |
| [runPose.py](runPose.py) | Loads YOLO and finds body points. It can also run a standalone preview. |
| [landmarks.py](landmarks.py) | Tracks the nose, eyes and shoulders. If one user is centered, it ignores incomplete poses in the outer thirds of the frame. Two full poses pause tracking. |
| [depth.py](depth.py) | Reads depth near each point, checks its quality and calculates 3D positions in millimeters. |
| [postureAssessment.py](postureAssessment.py) | Saves the eight-second reference and times how long each reading stays outside it. |
| [tracking.py](tracking.py) | Compares the distance estimated from eye spacing with stereo depth when both are available. |
| [movement.py](movement.py) | Groups 60 frames for the model. Missing depth or a dropped frame restarts the count. |
| [movementModel.py](movementModel.py) | Runs Calum’s model. The desktop displays its score. The score cannot move the screen. |

## Screen Decisions

| File | What it does |
| --- | --- |
| [decisionFlow.py](decisionFlow.py) | Turns tracking data into a decision and sends the reason and calculations to the desktop. |
| [decision/logic.py](decision/logic.py) | Decides whether to hold, wait or propose a move. A new direction must persist for three seconds. |
| [decision/packets.py](decision/packets.py) | Checks incoming frames and formats each result. Motor commands stay disabled. |
| [decision/coordinates.py](decision/coordinates.py) | Converts camera positions to desk coordinates using the camera’s position and rotation. |
| [decision/posture.py](decision/posture.py) | Compares the head and shoulders with the saved desk pose in millimeters and degrees. |
| [decision/ergonomics.py](decision/ergonomics.py) | Checks screen distance, viewing angle, horizontal alignment and top edge height. |
| [decision/targets.py](decision/targets.py) | Calculates the desired screen center, limits travel and scores the allowed directions. |
| [decision/reminders.py](decision/reminders.py) | Times posture and alignment reminders and selects the light bar color. |
| [monitorSimulation.py](monitorSimulation.py) | Places the user at a virtual desk and animates the proposed move. |
| [decision/example.py](decision/example.py) | Supplies the virtual desk settings and runs a sample without a camera. |
| [decision/calibration.py](decision/calibration.py) | Checks and saves desk profiles. The live camera keeps its session reference separately. |
| [decision/__init__.py](decision/__init__.py) | Marks the folder as a Python package. It contains no rules. |

## Tests

| File | What it checks |
| --- | --- |
| [tests/poseFixtures.py](tests/poseFixtures.py) | Supplies repeatable poses for the tests. |
| [tests/testTracking.py](tests/testTracking.py) | Camera timing, depth quality and recovery after tracking loss. |
| [tests/testIntegration.py](tests/testIntegration.py) | The points and depth values that reach Calum’s model. |
| [tests/testPosture.py](tests/testPosture.py) | Calibration, head measurements and posture warnings. |
| [tests/testLogic.py](tests/testLogic.py) | Coordinate conversion, travel limits, profiles and light bar colors. |
| [tests/testDecisionFlow.py](tests/testDecisionFlow.py) | Simulated moves, interruptions and the wait between moves. |
