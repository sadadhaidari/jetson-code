# EAMA Desktop

[Download for Windows](https://github.com/sadadhaidari/jetson-code/releases/latest/download/EAMA-Setup.exe) or [download for Mac](https://github.com/sadadhaidari/jetson-code/releases/latest/download/EAMA.dmg). Live tracking requires [Jetson setup](../jetson/) and SSH access.

## Mac Setup

1. Open `EAMA.dmg` on macOS 14 or later. Drag EAMA to Applications and open it there.
2. This build uses an ad hoc signature. Apple has not notarized it. If macOS blocks the first launch, review [Apple’s instructions](https://support.apple.com/en-us/102445).
3. Connect the OAK-D Lite to the Jetson and join the same Tailscale network on your Mac.
4. Choose a profile in **Connect to Jetson**. Enter the Jetson name or Tailscale IP and SSH username. Select **Sign In with Terminal**. Allow Terminal access if prompted. Verify the host fingerprint before accepting it and enter your password in Terminal. EAMA reuses the SSH session without saving your password.

If your existing `jetson-remote` SSH key works, EAMA skips sign-in. To change the connection, open **Device Status → Connect to Jetson**.

## Screen Center

Move EAMA to the display with the camera. At step 4 of guided setup, choose **Set Screen Center**. Enter the visible screen diagonal and the height of the RGB lens above the top edge of the image. Drag the marker under the lens and save. Finish the eight-second scan.

The cross marks the display center. The placement checks assume a level camera facing straight out from the screen. With a webcam, EAMA estimates the distance from eye spacing. Repeat setup if you move the camera or change monitors.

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
