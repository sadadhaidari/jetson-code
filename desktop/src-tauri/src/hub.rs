use std::{
    io::{BufRead, BufReader, Read, Write},
    process::{Child, Stdio},
    sync::{Arc, Mutex},
    thread,
    time::{Duration, Instant},
};

use serde::{Deserialize, Serialize};

use crate::session::Timeline;
use crate::status::{destination, ssh_command};

const START_HUB: &str = r#"cd "$HOME/projects/jetson-yolo-pose" && export PYTHONPATH="jetson${PYTHONPATH:+:$PYTHONPATH}" && exec .venv/bin/python -B -u -m hubSession --auto"#;

#[derive(Clone, Copy, Deserialize, Serialize, PartialEq)]
#[serde(rename_all = "lowercase")]
enum PreviewState {
    Off,
    Starting,
    Live,
    Paused,
    Waiting,
    Failed,
}

#[derive(Clone, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Snapshot {
    state: PreviewState,
    posture: Option<String>,
    message: Option<String>,
    notice: Option<String>,
    readings: Option<serde_json::Value>,
    #[serde(default)]
    has_reference: bool,
    #[serde(default)]
    depth_scored: bool,
    anchors: Option<serde_json::Value>,
    tracking: Option<serde_json::Value>,
    decision: Option<serde_json::Value>,
    #[serde(default)]
    capturing: bool,
    #[serde(default)]
    ready: bool,
    #[serde(default)]
    progress: u8,
    jpeg: Option<String>,
    #[serde(default)]
    frame_id: u64,
}

impl Snapshot {
    fn is_stale(&self, elapsed: Duration) -> bool {
        let age_ms = self
            .tracking
            .as_ref()
            .and_then(|data| data["ageMs"].as_f64())
            .unwrap_or(0.0);
        match self.state {
            PreviewState::Live => age_ms + elapsed.as_secs_f64() * 1000.0 > 500.0,
            PreviewState::Paused => elapsed > Duration::from_millis(1500),
            _ => false,
        }
    }

    fn new(state: PreviewState, message: Option<&str>) -> Self {
        Self {
            state,
            posture: None,
            message: message.map(str::to_owned),
            notice: None,
            readings: None,
            has_reference: false,
            depth_scored: false,
            anchors: None,
            tracking: None,
            decision: None,
            capturing: false,
            ready: false,
            progress: 0,
            jpeg: None,
            frame_id: 0,
        }
    }
}

#[derive(Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Action {
    Reference,
    Pause,
    Resume,
    Cancel,
    PacketsOn,
    PacketsOff,
}

struct Latest {
    snapshot: Snapshot,
    timeline: Timeline,
    received_at: Instant,
}

struct Session {
    child: Child,
    latest: Arc<Mutex<Latest>>,
    last_ping: Instant,
}

impl Drop for Session {
    fn drop(&mut self) {
        self.child.stdin.take();
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

#[derive(Default)]
pub struct Hub(Mutex<Option<Session>>);

impl Hub {
    pub fn has_session(&self) -> bool {
        self.0.lock().map_or(true, |session| session.is_some())
    }

    pub fn start(&self) -> Result<(), String> {
        let mut current = self.0.lock().map_err(|_| "Camera session unavailable.")?;
        current.take();

        let mut child = ssh_command()
            .args(["-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2"])
            .arg(destination())
            .arg(START_HUB)
            .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|error| format!("Could not start the preview. {error}"))?;
        let output = child
            .stdout
            .take()
            .expect("camera stdout was configured as a pipe");
        let latest = Arc::new(Mutex::new(Latest {
            timeline: Timeline::new(),
            snapshot: Snapshot::new(PreviewState::Starting, None),
            received_at: Instant::now(),
        }));
        let reader = Arc::clone(&latest);
        thread::spawn(move || read_stream(BufReader::new(output), &reader));
        *current = Some(Session {
            child,
            latest,
            last_ping: Instant::now(),
        });
        Ok(())
    }

    pub fn timeline(&self) -> Option<Timeline> {
        let current = self.0.lock().ok()?;
        let latest = current.as_ref()?.latest.lock().ok()?;
        Some(latest.timeline.clone())
    }

    pub fn stop(&self) {
        if let Ok(mut current) = self.0.lock() {
            let session = current.take();
            drop(current);
            drop(session);
        }
    }

    pub fn snapshot(&self, last_frame: u64) -> Snapshot {
        let latest = self.0.lock().ok().and_then(|mut current| {
            let session = current.as_mut()?;
            if session.last_ping.elapsed() > Duration::from_secs(1) {
                if let Some(input) = session.child.stdin.as_mut() {
                    let _ = input.write_all(b"ping\n");
                }
                session.last_ping = Instant::now();
            }
            Some(Arc::clone(&session.latest))
        });
        let Some(latest) = latest else {
            return Snapshot::new(PreviewState::Off, None);
        };
        let Ok(latest) = latest.lock() else {
            return Snapshot::new(PreviewState::Failed, Some("Camera status is unavailable."));
        };
        if latest.snapshot.state == PreviewState::Starting
            && latest.received_at.elapsed() > Duration::from_secs(45)
        {
            let expired_at = latest.received_at;
            drop(latest);
            self.stop_startup(expired_at);
            return Snapshot::new(
                PreviewState::Failed,
                Some("Camera unavailable. Check the camera cable."),
            );
        }
        if latest.snapshot.is_stale(latest.received_at.elapsed()) {
            let mut waiting = Snapshot::new(
                PreviewState::Waiting,
                Some("Waiting for a fresh camera frame."),
            );
            waiting.has_reference = latest.snapshot.has_reference;
            if latest.snapshot.state == PreviewState::Paused {
                waiting.posture = Some("paused".into());
            }
            return waiting;
        }

        let mut snapshot = latest.snapshot.clone();
        if snapshot.frame_id == last_frame {
            snapshot.jpeg = None;
        }
        snapshot
    }

    fn stop_startup(&self, expired_at: Instant) {
        if let Ok(mut current) = self.0.lock() {
            let expired = current.as_ref().is_some_and(|session| {
                session.latest.lock().is_ok_and(|latest| {
                    latest.snapshot.state == PreviewState::Starting
                        && latest.received_at == expired_at
                })
            });
            if expired {
                let session = current.take();
                drop(current);
                drop(session);
            }
        }
    }

    pub fn send(&self, action: Action, mount: Option<[f64; 3]>) -> Result<(), String> {
        let mut current = self.0.lock().map_err(|_| "Camera session unavailable.")?;
        let session = current.as_mut().ok_or("Open the preview first.")?;
        let input = session
            .child
            .stdin
            .as_mut()
            .ok_or("The preview is closed.")?;
        if let (Action::Reference, Some([x, y, half_height])) = (&action, mount) {
            if x.abs() > 1300. || !(10.0..=1800.0).contains(&y) || !(10.0..=1300.0).contains(&half_height) {
                return Err("Check the screen dimensions.".into());
            }
            writeln!(input, "mount {x} {y} {half_height}")
                .map_err(|_| "Could not send screen measurements.")?;
        }
        let command: &[u8] = match action {
            Action::Reference => b"reference\n",
            Action::Pause => b"pause\n",
            Action::Resume => b"resume\n",
            Action::Cancel => b"cancel\n",
            Action::PacketsOn => b"packetsOn\n",
            Action::PacketsOff => b"packetsOff\n",
        };
        input
            .write_all(command)
            .map_err(|_| "The Jetson camera stopped responding.".into())
    }
}

fn read_stream(mut output: impl BufRead, latest: &Mutex<Latest>) {
    let mut frame_id = 0;
    let mut line = Vec::new();
    loop {
        line.clear();
        let result = output
            .by_ref()
            .take(384 * 1024)
            .read_until(b'\n', &mut line);
        if !matches!(result, Ok(size) if size > 0) || line.last() != Some(&b'\n') {
            break;
        }
        if let Ok(mut snapshot) = serde_json::from_slice::<Snapshot>(&line) {
            let has_frame = snapshot.jpeg.is_some();
            if has_frame {
                frame_id += 1;
                snapshot.frame_id = frame_id;
            }
            if let Ok(mut latest) = latest.lock() {
                if has_frame || snapshot.state == PreviewState::Failed {
                    latest.received_at = Instant::now();
                    if has_frame {
                        latest
                            .timeline
                            .record(snapshot.posture.as_deref(), snapshot.readings.as_ref());
                    }
                } else {
                    snapshot.jpeg = latest.snapshot.jpeg.take();
                    snapshot.frame_id = latest.snapshot.frame_id;
                    if snapshot.state == PreviewState::Live {
                        snapshot.anchors = latest.snapshot.anchors.take();
                        snapshot.tracking = latest.snapshot.tracking.take();
                    }
                }
                latest.snapshot = snapshot;
            }
        }
    }
    if let Ok(mut latest) = latest.lock() {
        if latest.snapshot.state != PreviewState::Failed {
            latest.snapshot = Snapshot::new(
                PreviewState::Failed,
                Some(if frame_id == 0 {
                    "No camera frames arrived. Check Device Status and the Jetson sign-in."
                } else {
                    "The camera stopped sending frames. Check the cable and restart the preview."
                }),
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn expires_readings_including_time_on_jetson() {
        let mut frame = Snapshot::new(PreviewState::Live, None);
        frame.tracking = Some(serde_json::json!({"ageMs": 125}));
        assert!(!frame.is_stale(Duration::from_millis(370)));
        assert!(frame.is_stale(Duration::from_millis(380)));
        frame.tracking = None;
        assert!(frame.is_stale(Duration::from_millis(501)));
    }
}
