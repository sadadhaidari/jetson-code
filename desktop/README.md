# EAMA Desktop

EAMA opens a small camera window. Choose **Analysis** to see the decision tree beside the same feed. **Camera** returns to the small window.

In **Analysis**, the monitor drawing follows your eye position. **Recenter** sets its starting point. The side view uses the change in apparent eye spacing. It stops when the camera loses a clear view.

The image estimate assumes 63 mm between eyes. To set the scale for this session, face the camera and enter your measured distance in **More Options → Tracking Data**. The difference is the image estimate minus the OAK-D reading.

Choose **Guided Setup** or open **More Options → Calibration**. Hold still for eight seconds. Pause keeps the reference. Stopping the camera or hiding the window ends the session. If tracking drops, return to the frame.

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
