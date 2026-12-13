# EAMA Desktop

EAMA opens a small camera window. Choose **Analysis** to see the decision tree beside the same feed. **Camera** returns to the small window.

After calibration, **Analysis → Monitor** shows the Jetson’s decision on a virtual desk. The screen moves one axis at a time after three seconds in the same direction. A side lean blocks both axes. A forward or backward lean blocks depth. The webcam estimates motion from eye and shoulder spacing. The simulation uses stereo when the scan has enough valid depth readings.

The camera cross marks your eye position during the scan. Each sketch marks the starting screen position. **Gap** is the change in eye position minus the distance the screen has moved. Positive values mean up or toward you.

The image estimate assumes 63 mm between eyes. To scale the distance readout, face the camera and enter your measured distance in **More Options → Tracking Data**. The difference is the image estimate minus the OAK-D reading.

Choose **Calibration → Guided Setup**. Hold still for eight seconds. Pause keeps the reference. Stopping the camera or hiding the window ends the session. If tracking drops, return to the frame.

**Scores** shows which checks passed. Depth checks need valid OAK-D readings. **History** lists posture changes. Open **Current Session** for charts. The strip at the top shows the simulated lightbar. White is the default. Peach indicates a reminder. Blue indicates a proposed move. The app sends no motor or light commands.

## Windows

Install Node.js 24, pnpm and [Tauri's Windows prerequisites](https://v2.tauri.app/start/prerequisites/). Run these commands from this folder.

```powershell
pnpm install --frozen-lockfile
pnpm build
cargo run --manifest-path src-tauri/Cargo.toml --locked --features custom-protocol
```

For live video, set up the [Jetson](../jetson/README.md) and check that `ssh jetson-remote` connects with a key. For **More Options → Jetson Desktop**, save the HTTPS desktop hostname alone in `~/.ssh/eama-desktop-host`.

Run `node --test tests/*.test.mjs` and `python -B tests/testDecisionFlow.py`.
