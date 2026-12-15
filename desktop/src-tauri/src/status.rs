use std::{
    process::{Command, Output, Stdio},
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

use serde::Serialize;

pub const SSH_PROFILE: &str = "jetson-remote";
#[cfg(target_os = "macos")]
pub const SOCKET: &str = "ControlPath=~/.ssh/eama-%C";
#[cfg(target_os = "macos")]
pub static DESTINATION: std::sync::Mutex<String> = std::sync::Mutex::new(String::new());

pub fn destination() -> String {
    #[cfg(target_os = "macos")]
    if let Ok(target) = DESTINATION.lock() {
        if !target.is_empty() {
            return target.clone();
        }
    }
    SSH_PROFILE.to_string()
}

const PROBE: &str = concat!(
    "printf 'jetson=connected\\n'; ",
    "for device in /dev/v4l/by-id/usb-*-video-index0; do ",
    "if test -c \"$device\"; then printf 'webcam=connected\\n'; break; fi; done; ",
    "if devices=$(lsusb 2>/dev/null); then ",
    "if printf '%s\\n' \"$devices\" | grep -qi ' ID 03e7:'; then printf 'camera=connected\\n'; ",
    "else printf 'camera=disconnected\\n'; fi; fi"
);

#[derive(Clone, Copy, Debug, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
enum Camera {
    Connected,
    Disconnected,
    Unknown,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DeviceStatus {
    connected: bool,
    can_sign_in: bool,
    webcam: bool,
    camera: Camera,
    issue: Option<&'static str>,
    checked_at_ms: u64,
}

pub fn read_status() -> DeviceStatus {
    let mut webcam = false;
    let (connected, camera, issue) = match run_probe() {
        Ok(output) if output.status.success() => {
            let response = String::from_utf8_lossy(&output.stdout);
            webcam = response.lines().any(|line| line == "webcam=connected");
            parse_probe(&response)
        }
        Ok(output) => {
            let error = String::from_utf8_lossy(&output.stderr);
            let issue = if error.contains("Could not resolve hostname") {
                "Check the Jetson name or use its Tailscale IP address."
            } else if error.contains("Host key verification failed")
                || error.contains("REMOTE HOST IDENTIFICATION HAS CHANGED")
            {
                "Check the Jetson host key in your SSH settings."
            } else if error.contains("Permission denied") {
                "Check the SSH key for the Jetson."
            } else {
                "Check that the Jetson and Tailscale are online."
            };
            (false, Camera::Unknown, Some(issue))
        }
        Err(issue) => (false, Camera::Unknown, Some(issue)),
    };

    DeviceStatus {
        can_sign_in: cfg!(target_os = "macos"),
        connected,
        webcam,
        camera,
        issue,
        checked_at_ms: SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_millis() as u64,
    }
}

fn parse_probe(response: &str) -> (bool, Camera, Option<&'static str>) {
    if !response.lines().any(|line| line == "jetson=connected") {
        return (
            false,
            Camera::Unknown,
            Some("The Jetson did not return a status."),
        );
    }

    let camera = match response
        .lines()
        .find_map(|line| line.strip_prefix("camera="))
    {
        Some("connected") => Camera::Connected,
        Some("disconnected") => Camera::Disconnected,
        _ => Camera::Unknown,
    };
    (true, camera, None)
}

pub(crate) fn ssh_command() -> Command {
    let mut command = Command::new("ssh");
    #[cfg(target_os = "macos")]
    command.args(["-o", SOCKET]);
    command.args([
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "ConnectionAttempts=1",
        "-o",
        "ConnectTimeout=4",
    ]);

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x08000000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command
}

fn run_probe() -> Result<Output, &'static str> {
    let mut command = ssh_command();
    command
        .arg(destination())
        .arg(PROBE)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    let mut child = command
        .spawn()
        .map_err(|_| "EAMA could not open OpenSSH.")?;
    let deadline = Instant::now() + Duration::from_secs(7);
    while Instant::now() < deadline {
        match child.try_wait() {
            Ok(Some(_)) => {
                return child
                    .wait_with_output()
                    .map_err(|_| "EAMA could not read the response.");
            }
            Ok(None) => thread::sleep(Duration::from_millis(40)),
            Err(_) => break,
        }
    }

    let _ = child.kill();
    let _ = child.wait();
    Err("The Jetson did not respond. Check Tailscale and try again.")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_verified_device_can_report_a_camera() {
        assert_eq!(parse_probe("camera=connected\n").1, Camera::Unknown);
        assert_eq!(parse_probe("jetson=connected\n").1, Camera::Unknown);
        assert_eq!(
            parse_probe("jetson=connected\ncamera=disconnected\n").1,
            Camera::Disconnected
        );
    }
}
