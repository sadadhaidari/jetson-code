use std::sync::mpsc::{self, RecvTimeoutError};
use std::time::Duration;
use tauri::menu::{Menu, MenuItem};
use tauri::{Emitter, Manager, Wry};
use tauri_plugin_updater::{Update, UpdaterExt};

const CHECK_INTERVAL: Duration = Duration::from_secs(3600);

#[derive(Clone, Copy, PartialEq)]
pub enum Request {
    Open,
    Check,
    Install,
}

pub fn request(app: &tauri::AppHandle, action: Request) {
    let _ = send_request(app, action);
}

pub fn send_request(app: &tauri::AppHandle, action: Request) -> Result<(), String> {
    let sender = app
        .try_state::<mpsc::SyncSender<Request>>()
        .ok_or("Open the installed EAMA app to check for updates.")?;
    sender
        .try_send(action)
        .map_err(|_| "The updater is busy. Try again shortly.".into())
}

fn should_install(action: Request, mac: bool, tracking: bool) -> bool {
    action == Request::Install || (action == Request::Open && mac && !tracking)
}

fn mac_bundle(path: &std::path::Path) -> bool {
    let Some(folder) = path.parent() else {
        return false;
    };
    let Some(bundle) = folder.parent().and_then(|p| p.parent()) else {
        return false;
    };
    folder.ends_with("Contents/MacOS") && bundle.extension().is_some_and(|ext| ext == "app")
}

#[derive(Clone, serde::Serialize)]
struct UpdateStatus<'a> {
    message: &'a str,
    busy: bool,
    available: Option<&'a str>,
}

pub fn setup(app: &tauri::App, menu: &Menu<Wry>) -> tauri::Result<()> {
    // A source build has no app bundle to replace.
    if cfg!(target_os = "macos") && !std::env::current_exe().is_ok_and(|path| mac_bundle(&path)) {
        return Ok(());
    }
    app.handle()
        .plugin(tauri_plugin_updater::Builder::new().build())?;
    let status = MenuItem::with_id(app, "install", "Checking for Updates…", false, None::<&str>)?;
    let check = MenuItem::with_id(app, "update", "Check for Updates", true, None::<&str>)?;
    menu.append(&status)?;
    menu.append(&check)?;
    let handle = app.handle().clone();
    let (send, receive) = mpsc::sync_channel(1);

    app.manage(send);

    std::thread::spawn(move || {
        let installed = &handle.package_info().version;
        let report = |message: &str, busy: bool, available: Option<&str>| {
            let state = UpdateStatus {
                message,
                busy,
                available,
            };
            let _ = handle.emit_to("home", "update-status", state);
            let _ = status.set_text(message);
        };
        let mut pending: Option<Update> = None;
        let mut action = Request::Open;
        loop {
            let _ = check.set_enabled(false);
            let _ = status.set_enabled(false);
            let result: Result<Option<Update>, &str> = tauri::async_runtime::block_on(async {
                let release = if action == Request::Install {
                    pending.take().ok_or("Check for Updates Again")?
                } else {
                    report("Checking for Updates…", true, None);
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
                    let Some(release) = updater
                        .check()
                        .await
                        .map_err(|_| "Could Not Check for Updates")?
                    else {
                        return Ok(None);
                    };
                    release
                };

                let hub = handle.state::<crate::hub::Hub>();
                let can_install =
                    || should_install(action, cfg!(target_os = "macos"), hub.has_session());
                if !can_install() {
                    return Ok(Some(release));
                }
                report(&format!("Downloading v{}…", release.version), true, None);
                let bytes = release
                    .download(|_, _| {}, || {})
                    .await
                    .map_err(|_| "Update Download Failed. Check Again.")?;
                // Tracking may have started while the signed update was downloading.
                if !can_install() {
                    return Ok(Some(release));
                }
                report("Installing Update…", true, None);
                release
                    .install(bytes)
                    .map_err(|_| "Update Failed. Check Again.")?;
                #[cfg(target_os = "macos")]
                {
                    hub.stop();
                    handle.restart();
                }
                #[cfg(not(target_os = "macos"))]
                Ok(None)
            });
            match result {
                Ok(Some(release)) => {
                    report(
                        &format!("Install v{} and Restart", release.version),
                        false,
                        Some(&release.version),
                    );
                    pending = Some(release);
                    let _ = status.set_enabled(true);
                }
                Ok(None) => {
                    pending = None;
                    report(&format!("EAMA {installed} is up to date."), false, None);
                }
                Err(message) => {
                    pending = None;
                    report(message, false, None);
                }
            }
            if let Some(home) = handle.get_webview_window("home") {
                let _ = home.set_title(if pending.is_some() {
                    "EAMA — Update Available"
                } else {
                    "EAMA"
                });
            }
            let _ = check.set_enabled(true);
            action = match receive.recv_timeout(CHECK_INTERVAL) {
                Ok(next) => next,
                Err(RecvTimeoutError::Timeout) => Request::Check,
                Err(RecvTimeoutError::Disconnected) => break,
            };
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn automatic_install_is_only_for_an_idle_mac_on_open() {
        assert!(should_install(Request::Open, true, false));
        assert!(!should_install(Request::Open, true, true));
        assert!(!should_install(Request::Open, false, false));
        for mac in [false, true] {
            assert!(!should_install(Request::Check, mac, false));
            assert!(!should_install(Request::Check, mac, true));
            assert!(should_install(Request::Install, mac, true));
        }
    }

    #[test]
    fn only_replace_a_mac_app_bundle() {
        use std::path::Path;
        assert!(mac_bundle(Path::new(
            "/Applications/EAMA.app/Contents/MacOS/eama"
        )));
        assert!(!mac_bundle(Path::new("/project/target/release/eama")));
        assert!(!mac_bundle(Path::new("/project/Contents/MacOS/eama")));
    }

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
