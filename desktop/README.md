# EAMA Desktop

Use **Demo** for a sample session. **Webcam** uses the Jetson for 2D tracking. **OAK-D** adds depth.

Open **Calibration** and choose **Guided setup**. Keep both eyes, your nose and both shoulders in view for eight seconds.

**Decisions** shows the active path and why the monitor holds, waits or moves. Select a step to inspect it. Hover over a rule or focus it with Tab for details.

In Demo, change **User Position** to move the person or select **Auto**. The front and side drawings show the screen center in millimeters. The support is schematic. The lightbar stays soft white during normal use. Mist blue marks a move and peach marks a posture reminder. The app sends no motor or light commands.

## Windows

Install Python 3, Node.js 24, pnpm and [Tauri's Windows prerequisites](https://v2.tauri.app/start/prerequisites/). Run these commands from this folder.

```powershell
pnpm install --frozen-lockfile
pnpm build
cargo run --manifest-path src-tauri/Cargo.toml --locked --features custom-protocol
```

For live video, set up the [Jetson](../jetson/README.md) and check that `ssh jetson-remote` connects with a key. For **Tools → Jetson Desktop**, save the HTTPS desktop hostname alone in `~/.ssh/eama-desktop-host`.

Run `node --test tests/*.test.mjs` and `python -B tests/testDecisionFlow.py` after the debug build.
