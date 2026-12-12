# EAMA

[Desktop](desktop/) shows posture, calibration and session history. Start here to run the demo.

[Jetson](jetson/) runs YOLO on the webcam or OAK-D.

[Decision logic](decision/) checks tracking and posture before proposing a screen position. The app never sends motor commands.

Run `python -B -m unittest discover -s tests` to check the decision logic.
