# EAMA Desktop

Follow the [desk setup guide](https://www.osha.gov/etools/computer-workstations/checklists/evaluation). You can open the camera at any step. Keep your face and shoulders in view for the last three checks. A green border means the current check passed. Then start the eight-second scan. The cross marks your starting eye position. Use **Monitor → Recalibrate** to repeat the guide.

The front and angled views show the same simulated 27-inch monitor. The dashed outline marks calibration. Violet outlines show previous positions and fade over 12 seconds. X shows sideways travel, Y shows height and Z shows depth. The decision loop currently moves the screen in Y and Z. Drag to rotate. Press Home to restore both views.

A move needs three seconds in one direction. If a webcam reading falls just below the cutoff, the timer can pause for up to 0.45 seconds. Losing the person or reversing direction resets the timer. A side lean blocks movement. A forward or backward lean blocks depth.

The image estimate assumes 63 mm between eyes. To scale the distance readout, face the camera and enter your measured distance in **More Options → Tracking Data**. The difference is the image estimate minus the OAK-D reading.

Pause keeps the reference. Stopping the camera or hiding the window ends the session. If tracking drops, return to the frame.

**Posture** shows which checks passed. Stereo checks need valid OAK-D readings. **Statistics** shows time aligned, events and sideways shift. Tracked time excludes pauses, setup and missing readings. The app keeps up to 12 past sessions per profile until you quit.

The strip at the top shows the simulated lightbar. White is the default. Peach indicates a reminder. Blue indicates a proposed move. The app sends no motor or light commands.

## Windows

Install Node.js 24, pnpm and [Tauri's Windows prerequisites](https://v2.tauri.app/start/prerequisites/). Run these commands from this folder.

```powershell
pnpm install --frozen-lockfile
pnpm build
cargo run --manifest-path src-tauri/Cargo.toml --locked --features custom-protocol
```

For live video, set up the [Jetson](../jetson/README.md) and check that `ssh jetson-remote` connects with a key. For **More Options → Jetson Desktop**, save the HTTPS desktop hostname alone in `~/.ssh/eama-desktop-host`.

Run `node --test tests/*.test.mjs` and `python -B tests/testDecisionFlow.py`.
