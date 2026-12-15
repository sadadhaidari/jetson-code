# Jetson

Start at [hubSession.py](hubSession.py). It runs YOLO once per frame. [Follow a frame through the Python files](FILES.md).

| Task | Python file | Output |
| --- | --- | --- |
| Read depth | [depth.py](depth.py) | Median depth in mm near each point, or `None` |
| Score movement | [movementModel.py](movementModel.py) | Probability from 0 to 1 for display only |
| Check posture | [postureAssessment.py](postureAssessment.py) | Change from the saved pose |
| Choose a screen position | [decision/logic.py](decision/logic.py) | Hold, wait or propose a move |

[Carley’s lookup](https://github.com/GW-CS-SD-26-27/senior-design-inter-disciplinary-posture/blob/f5aef5771ecbc11c8ba98d0cb7d99b2aece2b9c4/mediapipe_depth.py) reads the median depth near each point. The Jetson uses DepthAI 2 to align depth to the color camera. It accepts pairs up to 5 ms apart.

[Calum’s worker](https://github.com/GW-CS-SD-26-27/senior-design-inter-disciplinary-posture/blob/5a726cb86316efca4b5578c0719d54adb5ef8c3a/real_time_window_input/live_pose_estimator.py) scores the first 60 frames, then updates every 5 frames. Copy [movement_transformer.pth and displacement_normalization.npz](https://github.com/GW-CS-SD-26-27/senior-design-inter-disciplinary-posture/tree/5a726cb86316efca4b5578c0719d54adb5ef8c3a/real_time_window_input) into `model/`. [See how the demo uses depth](FILES.md#movement-score).

## Try the decision rules

From this folder, run `python -m decision.example`. The example proposes depth, then height, then holds. It sends no motor commands.

## Set up the Jetson

On JetPack 6.2.1 with Python 3.10, copy the contents of this folder to `~/projects/jetson-yolo-pose`. Run these commands there.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --index-url https://pypi.jetson-ai-lab.io/jp6/cu126 torch==2.8.0 torchvision==0.23.0
.venv/bin/python -m pip install numpy==1.26.4 opencv-python==4.11.0.86 ultralytics==8.4.233 depthai==2.30.0.0
.venv/bin/python -m unittest discover -s tests
```

If the OAK-D is upside down, run `mkdir -p ~/.config/eama && touch ~/.config/eama/oak-upside-down` on the Jetson. Stop and start the preview, then recalibrate. Remove that file to restore the original orientation.

The desktop starts `hubSession.py --auto`. To check the OAK-D separately, run `.venv/bin/python runPose.py --oak --depth`. Press **R** to calibrate for eight seconds and **Q** to quit. Live depth accuracy still needs testing.
