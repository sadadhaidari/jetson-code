# EAMA Desktop

EAMA opens one camera on the Jetson. The same view shows depth when the readings are valid.

Choose **Calibration** and **Guided Setup**. Hold still for eight seconds. Pause keeps the reference. Stopping the camera or hiding the window ends the session. If tracking drops, return to the frame.

**Decisions** shows the current checks. **History** lists posture changes. Open **Current Session** for charts. The app sends no motor or light commands.

## Windows

Install Node.js 24, pnpm and [Tauri's Windows prerequisites](https://v2.tauri.app/start/prerequisites/). Run these commands from this folder.

```powershell
pnpm install --frozen-lockfile
pnpm build
cargo run --manifest-path src-tauri/Cargo.toml --locked --features custom-protocol
```

For live video, set up the [Jetson](../jetson/README.md) and check that `ssh jetson-remote` connects with a key. For **Tools → Jetson Desktop**, save the HTTPS desktop hostname alone in `~/.ssh/eama-desktop-host`.

Run `node --test tests/*.test.mjs` and `python -B tests/testDecisionFlow.py`.
