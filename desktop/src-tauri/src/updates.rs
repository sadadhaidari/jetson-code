use std::sync::mpsc::{self, RecvTimeoutError};
use std::time::Duration;
use tauri::menu::{Menu, MenuItem};
use tauri::{Manager, Wry};
use tauri_plugin_updater::{Update, UpdaterExt};

const CHECK_INTERVAL: Duration = Duration::from_secs(3600);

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
        let mut pending: Option<Update> = None;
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
                if let Some(update) = request {
                    // Tauri checks the signature and version before stopping the camera.
                    update
                        .download_and_install(|_, _| {}, || {})
                        .await
                        .map_err(|_| "Update Failed. Check Again.")?;
                    #[cfg(target_os = "macos")]
                    {
                        handle.state::<crate::hub::Hub>().stop();
                        handle.restart();
                    }
                    #[cfg(not(target_os = "macos"))]
                    return Ok(None);
                }
                let app = handle.clone();
                let updater = handle
                    .updater_builder()
                    .timeout(Duration::from_secs(90))
                    .on_before_exit(move || {
                        app.state::<crate::hub::Hub>().stop();
                        app.cleanup_before_exit();
                    })
                    .build()
                    .map_err(|_| "Could Not Start the Updater")?;
                updater
                    .check()
                    .await
                    .map_err(|_| "Could Not Check for Updates")
            });
            match result {
                Ok(Some(release)) => {
                    let _ = status.set_text(format!("Install v{} and Restart", release.version));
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
                    if cfg!(target_os = "macos") {
                        "EAMA — Update Available in the Menu Bar"
                    } else {
                        "EAMA — Update Available in the System Tray"
                    }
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

    #[test]
    fn only_offer_newer_releases() {
        let app = tauri::test::mock_builder()
            .plugin(tauri_plugin_updater::Builder::new().build())
            .build(tauri::generate_context!())
            .unwrap();
        let updater = app.updater().unwrap();
        let release = |version: &str| {
            serde_json::json!({
                "version": version,
                "url": "https://example.com/EAMA-Setup.exe",
                "signature": "test",
            })
        };
        let current = app.package_info().version.to_string();
        assert!(updater.restore_update(release(&current)).unwrap().is_none());
        assert!(updater.restore_update(release("0.0.1")).unwrap().is_none());
        assert!(updater.restore_update(release("1.0.0")).unwrap().is_some());
        assert!(updater.restore_update(release("invalid")).is_err());
        let packages = serde_json::json!({
            "version": "1.0.0",
            "platforms": {
                "windows-x86_64": {"url": "https://example.com/EAMA-Setup.exe", "signature": "win"},
                "darwin-aarch64": {"url": "https://example.com/EAMA.app.tar.gz", "signature": "mac"},
                "darwin-x86_64": {"url": "https://example.com/EAMA.app.tar.gz", "signature": "mac"}
            }
        });
        let update = updater.restore_update(packages).unwrap().unwrap();
        let file = if cfg!(windows) {
            "EAMA-Setup.exe"
        } else {
            "EAMA.app.tar.gz"
        };
        assert!(update.download_url.path().ends_with(file));

        let mut missing = release("1.0.0");
        missing.as_object_mut().unwrap().remove("signature");
        assert!(updater.restore_update(missing).is_err());
    }

    #[test]
    #[ignore = "Downloads the published update for this platform"]
    fn verify_published_installer() {
        let app = tauri::test::mock_builder()
            .plugin(tauri_plugin_updater::Builder::new().build())
            .build(tauri::generate_context!())
            .unwrap();
        tauri::async_runtime::block_on(async {
            let update = app.updater().unwrap().check().await.unwrap().unwrap();
            let mut bytes = update.download(|_, _| {}, || {}).await.unwrap();
            update.verify(&bytes).unwrap();
            bytes[0] ^= 1;
            assert!(update.verify(&bytes).is_err());
        });
    }
}
