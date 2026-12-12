use std::process::Command;

use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindowBuilder};

use crate::status::SSH_PROFILE;

fn desktop_host(app: &AppHandle) -> Result<String, String> {
    let home = app
        .path()
        .home_dir()
        .map_err(|_| "Could not find your home folder.")?;
    let file = home.join(".ssh/eama-desktop-host");
    let host = std::fs::read_to_string(file)
        .map_err(|_| "Save the Jetson desktop hostname in ~/.ssh/eama-desktop-host.")?;
    let host = host.trim().to_ascii_lowercase();
    if host.is_empty()
        || !host
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'.' || b == b'-')
    {
        return Err("Check the Jetson desktop hostname.".into());
    }
    Ok(host)
}

pub fn open_desktop(app: &AppHandle) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("jetson-desktop") {
        window
            .unminimize()
            .and_then(|_| window.set_focus())
            .map_err(|_| String::from("EAMA could not focus the Jetson desktop."))?;
        return Ok(());
    }

    let host = desktop_host(app)?;
    let url = format!("https://{host}/vnc.html?autoconnect=1&resize=scale")
        .parse()
        .map_err(|_| "Check the Jetson desktop address.")?;
    WebviewWindowBuilder::new(app, "jetson-desktop", WebviewUrl::External(url))
        .title("Jetson Desktop")
        .inner_size(1100.0, 720.0)
        .min_inner_size(520.0, 340.0)
        .on_navigation(move |next| {
            next.scheme() == "https"
                && next.host_str() == Some(host.as_str())
                && next.port_or_known_default() == Some(443)
        })
        .on_new_window(|_, _| tauri::webview::NewWindowResponse::Deny)
        .build()
        .map_err(|_| "EAMA could not open the Jetson desktop.".to_string())?;
    Ok(())
}

#[cfg(windows)]
pub fn open_ssh() -> Result<(), String> {
    use std::os::windows::process::CommandExt;
    const CREATE_NEW_CONSOLE: u32 = 0x00000010;
    let mut child = Command::new("cmd.exe")
        .args([
            "/D",
            "/K",
            "ssh",
            "-o",
            "StrictHostKeyChecking=yes",
            SSH_PROFILE,
        ])
        .creation_flags(CREATE_NEW_CONSOLE)
        .spawn()
        .map_err(|_| String::from("EAMA could not open OpenSSH."))?;
    std::thread::spawn(move || {
        let _ = child.wait();
    });
    Ok(())
}

#[cfg(target_os = "macos")]
pub fn open_ssh() -> Result<(), String> {
    let command = format!(
        "tell application \"Terminal\" to do script \"/usr/bin/ssh -o StrictHostKeyChecking=yes {SSH_PROFILE}\""
    );
    let result = Command::new("osascript")
        .args([
            "-e",
            &command,
            "-e",
            "tell application \"Terminal\" to activate",
        ])
        .status()
        .map_err(|_| String::from("EAMA could not open Terminal."))?;
    if result.success() {
        Ok(())
    } else {
        Err("Terminal could not open. Check the macOS automation permission.".into())
    }
}

#[cfg(not(any(windows, target_os = "macos")))]
pub fn open_ssh() -> Result<(), String> {
    Err(format!("Open the terminal and run ssh {SSH_PROFILE}."))
}
