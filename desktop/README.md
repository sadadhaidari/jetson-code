# EAMA Desktop

[Download for Windows](https://github.com/sadadhaidari/jetson-code/releases/latest/download/EAMA-Setup.exe) or [download for Mac](https://github.com/sadadhaidari/jetson-code/releases/latest/download/EAMA.dmg). Live tracking requires [Jetson setup](../jetson/) and SSH access.

## Mac Setup

1. Open `EAMA.dmg` on macOS 14 or later. Drag EAMA to Applications and open it there.
2. This build uses an ad hoc signature. Apple has not notarized it. If macOS blocks the first launch, review [Apple’s instructions](https://support.apple.com/en-us/102445).
3. Connect the Mac to the Jetson’s network. Set up the `jetson-remote` SSH alias and key on the Mac. Verify the Jetson’s host key in Terminal with `ssh jetson-remote`. Then check that `ssh -o BatchMode=yes jetson-remote hostname` prints the device name.
4. Connect the OAK-D Lite to the Jetson before starting tracking. The camera runs on the Jetson. The SSH Terminal shortcut may ask for permission to open Terminal.

## Updates

Each push to the public repo’s `main` branch builds both apps. EAMA checks at startup and once an hour. Open EAMA in the Windows system tray or Mac menu bar to install an update and restart. This leaves the Jetson files unchanged.

## Build from Source

Install Node.js 24, pnpm and the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/). Set up the [Jetson](../jetson/) and check that `ssh jetson-remote` connects with a key.

Run from this folder on Windows or macOS.

```sh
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
