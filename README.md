# EAMA

The Jetson runs YOLO once per frame. The desktop shows posture, reminders and a simulated monitor.

## Where to Start

| Part | File | What to change |
| --- | --- | --- |
| Carley’s Depth Lookup | [depth.py](jetson/depth.py) | Return the depth in millimeters at one landmark. |
| Calum’s Movement Model | [movementModel.py](jetson/movementModel.py) | Return a movement probability for 60 frames. |
| Shared Landmarks | [landmarks.py](jetson/landmarks.py) | Match the [five points](jetson/README.md#shared-landmarks) across both detectors. |
| Posture | [postureAssessment.py](jetson/postureAssessment.py) | Compare the current pose with the saved reference. |
| Screen Movement | [logic.py](decision/logic.py) | Decide when to hold or propose a screen position. |
| Desktop | [Desktop guide](desktop/) | Show the camera, scores and reminders. |

## Check Your Changes

Run `python jetson/testIntegration.py` from this folder with NumPy installed. The checks use sample frames and a test score. No camera or model files are needed.

See the [input formats](jetson/README.md#depth-and-movement) and [Jetson setup](jetson/README.md#setup). Run `python -B -m unittest discover -s tests` to check the decision logic.
