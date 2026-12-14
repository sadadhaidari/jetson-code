# EAMA Desktop

Install Node.js 24, pnpm and the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/). Set up the [Jetson](../jetson/) and check that `ssh jetson-remote` connects with a key.

Run from this folder on Windows.

```powershell
pnpm install --frozen-lockfile
pnpm build
cargo run --manifest-path src-tauri/Cargo.toml --locked --features custom-protocol
```

Follow the setup guide. When the camera border turns green, continue to the eight-second scan.

- **Posture** shows the camera and scores. Pause keeps the reference. Stop ends the session.
- **Monitor** shows the simulated arm. The dashed outline marks its starting position.
- **Statistics** shows tracked time and posture changes.
- **More Options** opens the decision tree, reminder settings and Jetson tools.

For Jetson Desktop, save the HTTPS hostname alone in `~/.ssh/eama-desktop-host`.

Run `node --test tests/*.test.mjs` for the desktop checks.