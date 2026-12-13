# EAMA Desktop

Choose **Calibrate** in **Analysis**. Follow the guide and hold still for eight seconds. The cross marks your starting eye position.

Drag the 27-inch monitor to rotate the view. The arrow keys also rotate it. Choose **3D** or press Home to reset the view. **Front** and **Side** show the same screen position. **Measurements** shows how far your eyes and the screen have moved.

A move needs three seconds in one direction. If a webcam reading falls just below the cutoff, the timer can pause for up to 0.45 seconds. Losing the person or reversing direction resets the timer. A side lean blocks movement. A forward or backward lean blocks depth.

The image estimate assumes 63 mm between eyes. To scale the distance readout, face the camera and enter your measured distance in **More Options → Tracking Data**. The difference is the image estimate minus the OAK-D reading.

Pause keeps the reference. Stopping the camera or hiding the window ends the session. If tracking drops, return to the frame.

**Scores** shows which checks passed. The webcam estimates distance from eye spacing. Stereo posture checks need valid OAK-D readings. **History** lists posture changes. Open **Current Session** for charts. The strip at the top shows the simulated lightbar. White is the default. Peach indicates a reminder. Blue indicates a proposed move. The app sends no motor or light commands.

## Windows

Install Node.js 24, pnpm and [Tauri's Windows prerequisites](https://v2.tauri.app/start/prerequisites/). Run these commands from this folder.

```powershell
pnpm install --frozen-lockfile
pnpm build
cargo run --manifest-path src-tauri/Cargo.toml --locked --features custom-protocol
```

For live video, set up the [Jetson](../jetson/README.md) and check that `ssh jetson-remote` connects with a key. For **More Options → Jetson Desktop**, save the HTTPS desktop hostname alone in `~/.ssh/eama-desktop-host`.

Run `node --test tests/*.test.mjs` and `python -B tests/testDecisionFlow.py`.
