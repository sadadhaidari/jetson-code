# EAMA

The [Jetson](jetson/) runs YOLO and the decision rules in Python. The [Windows app](desktop/) shows posture, reminders and simulated screen movement.

[Download EAMA for Windows](https://github.com/sadadhaidari/jetson-yolo-pose/releases/latest/download/EAMA-Setup.exe). Sign in to GitHub first.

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
