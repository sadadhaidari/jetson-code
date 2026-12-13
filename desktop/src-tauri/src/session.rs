use serde::Serialize;
use std::time::{Instant, SystemTime, UNIX_EPOCH};

#[derive(Clone, Serialize)]
pub struct Interval {
    kind: &'static str,
    start: u64,
    end: u64,
}

#[derive(Clone, Serialize)]
pub struct Timeline {
    started: u64,
    pub elapsed: u64,
    pub intervals: Vec<Interval>,
    samples: Vec<(u64, Option<f64>)>,
    #[serde(skip)]
    origin: Instant,
}

impl Timeline {
    pub fn new() -> Self {
        Self {
            started: SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_millis() as u64,
            elapsed: 0,
            intervals: Vec::new(),
            samples: Vec::new(),
            origin: Instant::now(),
        }
    }

    fn extend(&mut self, kind: &'static str, end: u64) {
        if let Some(last) = self.intervals.last_mut().filter(|row| row.kind == kind) {
            last.end = end;
        } else {
            self.intervals.push(Interval {
                kind,
                start: self.elapsed,
                end,
            });
        }
        self.elapsed = end;
    }

    pub fn record(&mut self, posture: Option<&str>, readings: Option<&serde_json::Value>) {
        let second = self.origin.elapsed().as_secs();
        if second <= self.elapsed {
            return;
        }
        let cause = readings.and_then(|r| r["cause"].as_str());
        let kind = match posture {
            Some("paused") => "paused",
            Some("calibrating") => "setup",
            Some("aligned") if readings.is_some() => "aligned",
            Some("checking") if readings.is_some() => "checking",
            Some("adjust") if readings.is_some() => match cause {
                Some("side") => "side",
                Some("forward") => "forward",
                Some("turn") => "turn",
                Some("pitch") => "pitch",
                Some("shoulders") => "shoulders",
                _ => "roll",
            },
            _ => "missing",
        };
        let value = readings.and_then(|r| r["sidePercent"].as_f64());
        self.append(second, kind, value);
    }

    fn append(&mut self, second: u64, kind: &'static str, value: Option<f64>) {
        if second > self.elapsed + 1 {
            self.extend("missing", second - 1);
            self.samples.push((second - 1, None));
        }
        self.extend(kind, second);
        self.samples.push((second, value));
        // Keep gaps and thin older readings on long sessions.
        if self.samples.len() > 3600 {
            let recent = self.samples.split_off(1800);
            self.samples = self
                .samples
                .chunks_exact(2)
                .map(|pair| {
                    if pair[0].1.is_none() {
                        pair[0]
                    } else {
                        pair[1]
                    }
                })
                .collect();
            self.samples.extend(recent);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn thinning_keeps_a_one_second_gap() {
        let mut log = Timeline::new();
        for second in 1..=3601 {
            if second == 101 {
                log.append(second, "missing", None);
            } else {
                log.append(second, "aligned", Some(10.0));
            }
        }
        assert!(log.samples.len() <= 3600);
        assert!(log.samples.contains(&(101, None)));
    }

    #[test]
    fn live_session_starts_empty_and_preserves_gaps() {
        let mut camera = Timeline::new();
        assert!(camera.samples.is_empty());
        camera.append(1, "side", Some(10.0));
        camera.append(2, "side", Some(12.0));
        camera.append(5, "paused", None);
        camera.append(6, "aligned", Some(0.0));
        let spans: Vec<_> = camera
            .intervals
            .iter()
            .map(|row| (row.kind, row.end - row.start))
            .collect();
        assert_eq!(
            spans,
            [("side", 2), ("missing", 2), ("paused", 1), ("aligned", 1)]
        );
        assert_eq!(camera.samples[2], (4, None));
    }
}
