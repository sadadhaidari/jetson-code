use std::process::Command;

use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindowBuilder};

#[cfg(not(target_os = "macos"))]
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

#[cfg(any(target_os = "macos", test))]
fn ssh_target(host: &str, user: &str) -> Result<String, String> {
    // Only a plain hostname and login name may enter the Terminal command.
    for part in [host, user] {
        if part.is_empty()
            || part.len() > 253
            || part.starts_with('-')
            || !part
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b))
        {
            return Err("Enter a Jetson name or IP address and a username.".into());
        }
    }
    Ok(format!("{user}@{host}"))
}

#[tauri::command]
pub async fn jetson_login(
    window: tauri::WebviewWindow,
    host: String,
    user: String,
    sign_in: bool,
) -> Result<(), String> {
    crate::check_home(&window)?;
    #[cfg(target_os = "macos")]
    {
        use crate::status::{DESTINATION, SOCKET};
        use std::os::unix::fs::DirBuilderExt;
        let target = ssh_target(&host, &user)?;
        if sign_in {
            let home = window.path().home_dir().map_err(|e| e.to_string())?;
            std::fs::DirBuilder::new()
                .recursive(true)
                .mode(0o700)
                .create(home.join(".ssh"))
                .map_err(|_| "Could not prepare the SSH folder.")?;
            // Terminal handles the host key and password. EAMA reuses the session.
            terminal(&format!(
                "-o StrictHostKeyChecking=ask -o ControlMaster=auto -o ControlPersist=5m -o '{SOCKET}' -o ConnectTimeout=10 {target} hostname"
            ))?;
        }
        *DESTINATION.lock().map_err(|_| "Connection unavailable.")? = target;
        Ok(())
    }
    #[cfg(not(target_os = "macos"))]
    {
        let _ = (host, user, sign_in);
        Err("Use the jetson-remote SSH profile.".into())
    }
}

#[cfg(target_os = "macos")]
pub fn open_ssh() -> Result<(), String> {
    use crate::status::{SOCKET, destination};
    terminal(&format!(
        "-o StrictHostKeyChecking=yes -o '{SOCKET}' {}",
        destination()
    ))
}

#[cfg(target_os = "macos")]
fn terminal(arguments: &str) -> Result<(), String> {
    let command =
        format!("tell application \"Terminal\" to do script \"/usr/bin/ssh {arguments}\"");
    let result = Command::new("/usr/bin/osascript")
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
#[cfg(test)]
#[test]
fn terminal_accepts_only_a_host_and_user() {
    assert_eq!(
        ssh_target("eama-jetson", "eama").unwrap(),
        "eama@eama-jetson"
    );
    assert!(ssh_target("192.168.1.2", "user_2").is_ok());
    for value in ["", "-v", "two words", "a;b", "a'b", "a@b", "a\nb"] {
        assert!(ssh_target(value, "eama").is_err());
        assert!(ssh_target("eama-jetson", value).is_err());
    }
}
