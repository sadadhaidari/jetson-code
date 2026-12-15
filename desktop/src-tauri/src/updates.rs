use std::io::Write;
use std::os::windows::process::CommandExt;
use std::process::{Command, Stdio};
use std::sync::mpsc::{self, RecvTimeoutError};
use std::time::Duration;

use reqwest::{Client, header};
use semver::Version;
use serde::Deserialize;
use tauri::menu::{Menu, MenuItem};
use tauri::{AppHandle, Manager, Wry};
use tauri_plugin_updater::UpdaterExt;

const API: &str = "https://api.github.com/repos/sadadhaidari/jetson-yolo-pose/releases";
const CHECK_INTERVAL: Duration = Duration::from_secs(3600);
const ACCESS: &str = "Sign In to GitHub with Git for Windows";
const RETRY: &str = "Could Not Check for Updates";
const INVALID: &str = "Could Not Verify the Update";

#[derive(Deserialize)]
struct Release {
    tag_name: String,
    assets: Vec<Asset>,
}

#[derive(Deserialize)]
struct Asset {
    name: String,
    id: u64,
}

impl Release {
    fn version(&self) -> Result<Version, &'static str> {
        let tag = self.tag_name.strip_prefix('v').ok_or(INVALID)?;
        Version::parse(tag).map_err(|_| INVALID)
    }

    // Build the URL from a numeric ID. Never send credentials to a URL in a release.
    fn asset(&self, name: &str) -> Result<String, &'static str> {
        let file = self
            .assets
            .iter()
            .find(|file| file.name == name)
            .ok_or(INVALID)?;
        Ok(format!("{API}/assets/{}", file.id))
    }
}

// Use the same private repo access as Git. A background check must never open a login window.
fn github() -> Result<Client, &'static str> {
    let mut git = Command::new("git")
        .args(["credential", "fill"])
        .current_dir(std::env::var_os("SystemRoot").ok_or(ACCESS)?)
        .env("GIT_TERMINAL_PROMPT", "0")
        .env("GCM_INTERACTIVE", "never")
        .creation_flags(0x08000000)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|_| ACCESS)?;
    git.stdin
        .take()
        .ok_or(ACCESS)?
        .write_all(b"url=https://github.com/sadadhaidari/jetson-yolo-pose.git\n\n")
        .map_err(|_| ACCESS)?;
    let output = git.wait_with_output().map_err(|_| ACCESS)?;
    if !output.status.success() {
        return Err(ACCESS);
    }
    let credentials = String::from_utf8(output.stdout).map_err(|_| ACCESS)?;
    let token = credentials
        .lines()
        .find_map(|line| line.strip_prefix("password="))
        .ok_or(ACCESS)?;
    let mut auth = header::HeaderValue::from_str(&format!("Bearer {token}")).map_err(|_| ACCESS)?;
    auth.set_sensitive(true);
    let mut headers = header::HeaderMap::new();
    headers.insert(header::AUTHORIZATION, auth);
    Client::builder()
        .user_agent("EAMA-Windows")
        .default_headers(headers)
        .timeout(Duration::from_secs(90))
        .build()
        .map_err(|_| RETRY)
}

async fn latest(client: &Client, installed: &Version) -> Result<Option<Release>, &'static str> {
    let response = client
        .get(format!("{API}/latest"))
        .send()
        .await
        .map_err(|_| RETRY)?;
    if matches!(response.status().as_u16(), 401 | 403 | 404) {
        return Err(ACCESS);
    }
    let release: Release = response
        .error_for_status()
        .map_err(|_| RETRY)?
        .json()
        .await
        .map_err(|_| INVALID)?;
    newer(release, installed)
}

fn newer(release: Release, installed: &Version) -> Result<Option<Release>, &'static str> {
    if release.version()? <= *installed {
        return Ok(None);
    }
    release.asset("EAMA-Setup.exe")?;
    release.asset("EAMA-Setup.exe.sig")?;
    Ok(Some(release))
}

async fn download(client: &Client, url: &str) -> Result<Vec<u8>, &'static str> {
    let response = client
        .get(url)
        .header(header::ACCEPT, "application/octet-stream")
        .send()
        .await
        .map_err(|_| RETRY)?
        .error_for_status()
        .map_err(|_| RETRY)?;
    Ok(response.bytes().await.map_err(|_| RETRY)?.to_vec())
}

async fn package<R: tauri::Runtime>(
    app: &AppHandle<R>,
    client: &Client,
    release: Release,
) -> Result<(tauri_plugin_updater::Update, Vec<u8>), &'static str> {
    let url = release.asset("EAMA-Setup.exe")?;
    let signature = download(client, &release.asset("EAMA-Setup.exe.sig")?).await?;
    let signature = String::from_utf8(signature).map_err(|_| INVALID)?;
    let handle = app.clone();
    let updater = app
        .updater_builder()
        .endpoints(vec![url.parse().map_err(|_| INVALID)?])
        .map_err(|_| INVALID)?
        .on_before_exit(move || {
            handle.state::<crate::hub::Hub>().stop();
            handle.cleanup_before_exit();
        })
        .build()
        .map_err(|_| INVALID)?;
    let update = updater
        .restore_update(serde_json::json!({
            "version": release.version()?.to_string(),
            "url": url,
            "signature": signature.trim(),
        }))
        .map_err(|_| INVALID)?
        .ok_or(INVALID)?;

    let bytes = download(client, &url).await?;
    Ok((update, bytes))
}

pub fn setup(
    app: &tauri::App,
    menu: &Menu<Wry>,
) -> tauri::Result<impl Fn(bool) + Send + Sync + 'static> {
    app.handle()
        .plugin(tauri_plugin_updater::Builder::new().build())?;
    let status = MenuItem::with_id(app, "install", "Checking for Updates…", false, None::<&str>)?;
    let check = MenuItem::with_id(app, "update", "Check for Updates", true, None::<&str>)?;
    menu.append(&status)?;
    menu.append(&check)?;
    let handle = app.handle().clone();
    let (send, receive) = mpsc::sync_channel(1);

    // One worker handles both scheduled and manual checks. Only the install item can restart EAMA.
    std::thread::spawn(move || {
        let installed = &handle.package_info().version;
        let mut pending = None;
        let mut requested_install = false;
        loop {
            let _ = check.set_enabled(false);
            let _ = status.set_enabled(false);
            let request = if requested_install {
                pending.take()
            } else {
                None
            };
            let _ = status.set_text(if request.is_some() {
                "Downloading Update…"
            } else {
                "Checking for Updates…"
            });
            let result = tauri::async_runtime::block_on(async {
                let client = github()?;
                if let Some(release) = request {
                    let (update, bytes) = package(&handle, &client, release).await?;
                    // Tauri checks the signature and version before starting the installer.
                    update.install(bytes).map_err(|_| INVALID)?;
                    Ok(None)
                } else {
                    latest(&client, installed).await
                }
            });
            match result {
                Ok(Some(release)) => {
                    let _ = status.set_text(format!("Install {} and Restart", release.tag_name));
                    pending = Some(release);
                    let _ = status.set_enabled(true);
                }
                Ok(None) => {
                    pending = None;
                    let _ = status.set_text(format!("EAMA {installed} Is Up to Date"));
                }
                Err(message) => {
                    pending = None;
                    let _ = status.set_text(message);
                }
            }
            if let Some(home) = handle.get_webview_window("home") {
                let _ = home.set_title(if pending.is_some() {
                    "EAMA — Update Available in the System Tray"
                } else {
                    "EAMA"
                });
            }
            let _ = check.set_enabled(true);
            requested_install = match receive.recv_timeout(CHECK_INTERVAL) {
                Ok(install) => install,
                Err(RecvTimeoutError::Timeout) => false,
                Err(RecvTimeoutError::Disconnected) => break,
            };
        }
    });
    Ok(move |install| {
        let _ = send.try_send(install);
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn release(tag: &str) -> Release {
        Release {
            tag_name: tag.into(),
            assets: vec![
                Asset {
                    name: "EAMA-Setup.exe".into(),
                    id: 10,
                },
                Asset {
                    name: "EAMA-Setup.exe.sig".into(),
                    id: 11,
                },
            ],
        }
    }

    #[test]
    fn only_offer_complete_newer_releases() {
        let current = Version::new(0, 1, 9);
        assert!(newer(release("v0.1.9"), &current).unwrap().is_none());
        assert!(newer(release("v0.1.8"), &current).unwrap().is_none());
        assert!(newer(release("v0.1.10"), &current).unwrap().is_some());
        assert!(newer(release("invalid"), &current).is_err());
        let mut incomplete = release("v0.1.10");
        incomplete.assets.pop();
        assert!(newer(incomplete, &current).is_err());
    }

    #[test]
    #[ignore = "Requires GitHub access and a published installer"]
    fn verify_published_installer() {
        let app = tauri::test::mock_builder()
            .plugin(tauri_plugin_updater::Builder::new().build())
            .build(tauri::generate_context!())
            .unwrap();
        let client = github().unwrap();
        tauri::async_runtime::block_on(async {
            let release = latest(&client, &app.package_info().version)
                .await
                .unwrap()
                .unwrap();
            let (update, mut bytes) = package(app.handle(), &client, release).await.unwrap();
            update.verify(&bytes).unwrap();
            bytes[0] ^= 1;
            assert!(update.verify(&bytes).is_err());
        });
    }
}
