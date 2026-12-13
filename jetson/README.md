# Jetson YOLO Pose

## Depth and Movement

### Carley’s Depth Lookup

Edit [depthAt](depth.py). It takes the same inputs as [depth_at on Carley_branch](https://github.com/GW-CS-SD-26-27/senior-design-inter-disciplinary-posture/blob/f5aef5771ecbc11c8ba98d0cb7d99b2aece2b9c4/mediapipe_depth.py).

```python
z = depthAt(depthMm, x, y, k=5)
```

`depthMm` is the aligned depth image. The top left is (0, 0) and the center is (0.5, 0.5). A radius of 5 pixels gives an 11 by 11 patch. Return millimeters or `None` when depth is missing.

[oakCamera.py](oakCamera.py) uses the team’s `rgb` and `depth_aligned` streams at 640 × 480 and 30 fps. It groups frames within half a frame period. EAMA only uses depth when the timestamps are within 5 ms. [depthPosture.py](depthPosture.py) checks the patch and calculates the 3D position.

### Calum’s Movement Model

For new weights, put `movement_transformer.pth` and `displacement_normalization.npz` together in `jetson/model/`. For a new model, edit [loadPredictor](movementModel.py). It loads the weights once and returns `predict(batch)`.

[MovementWindow.add](movement.py) prepares a NumPy `float32` batch shaped `(1, 60, 38)`. Each row contains five sets of `x, y, depthMm, confidence` and 18 normalized changes in nose and eye position over 1 and 15 frames. The model runs every fifth frame after the first 60. Return a probability from 0 to 1 or `None`. The desktop displays the score. It cannot move the arm.

<details>
<summary>Use Calum’s existing worker with YOLO</summary>

For the [threading branch](https://github.com/GW-CS-SD-26-27/senior-design-inter-disciplinary-posture/blob/5a726cb86316efca4b5578c0719d54adb5ef8c3a/real_time_window_input/live_pose_estimator.py), pass the result of [Tracking.report](tracking.py) to [threadingInput](movement.py). It returns the worker’s 33-row array and timestamp in milliseconds, or `None` if any point lacks paired depth. Only the five rows below contain measurements. Use the existing queue in the same Python process.

```python
from movement import threadingInput

def sendFrame(report, q):
    item = threadingInput(report)
    if item is not None:
        q.put_nowait(item)
```

Keep the existing handler for a full queue. Clear both history buffers if a frame is lost.

</details>

### Shared Landmarks

[landmarks.py](landmarks.py) keeps the same point order for both detectors.

| Point | YOLO row | Team row |
| --- | ---: | ---: |
| `nose` | 0 | 0 |
| `leftEye` | 1 | 2 |
| `rightEye` | 2 | 5 |
| `leftShoulder` | 5 | 11 |
| `rightShoulder` | 6 | 12 |

Left and right refer to the person. The fourth value in each row is YOLO confidence in place of MediaPipe visibility. All five depths are in millimeters.

Here is the nose from the [integration test](testIntegration.py).

```python
{"x": 0.5, "y": 0.4375, "confidence": 0.95, "depthMm": 620,
 "xyzMm": [0, -31, 620], "valid": True}
```

`xyzMm` measures right, down and forward from the camera. A visible point without usable depth keeps its image coordinates. Both depth fields become `None` and `valid` becomes `False`. Missing points, missed frames and missing depth clear the local movement window.

Run `python jetson/testIntegration.py` from the repository root. It uses a fixed score of 0.75 to check the data path without model weights.

## Setup

Clone the repo to `~/projects/jetson-yolo-pose` on the Jetson. Run from the repo root with JetPack 6.2.1 and Python 3.10.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --index-url https://pypi.jetson-ai-lab.io/jp6/cu126 torch==2.8.0 torchvision==0.23.0
.venv/bin/python -m pip install numpy==1.26.4 opencv-python==4.11.0.86 ultralytics==8.4.233 depthai==2.30.0.0
```

Plug in the OAK-D and run from the Jetson desktop.

```sh
.venv/bin/python jetson/runPose.py --oak --depth
```

Level the camera, sit with your back supported, and press **R**. Hold still for about 8 seconds to set your reference. Press **Q** to quit.

Use `--oak` for the color preview or `--video clip.mp4` to play a saved clip. The live depth test is pending.

EAMA Desktop uses `hubSession.py`. The webcam tries `yolo11s-pose.engine` then `yolo11s-pose.pt` at 384 × 640. Both cameras support `yolo11n-pose.engine` and the PyTorch fallback. See [TensorRT setup](https://docs.ultralytics.com/integrations/tensorrt/).

The image estimate uses the eye spacing in pixels and the camera focal length. The C965 uses its [96° diagonal field of view](https://emeet.com/en-ca/products/webcam-c960-2k). The OAK-D uses its color camera calibration. The stereo reading averages the depth at both eyes from the paired frame. Only measured depth enters the movement checks.

Run `.venv/bin/python -B jetson/testTracking.py` to check tracking. The checkpoint test runs when the model files are present.
