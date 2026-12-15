use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, State, WebviewWindow};

#[derive(Default)]
pub struct Bar(Mutex<(String, bool)>);

pub fn create(app: &tauri::App) -> tauri::Result<()> {
    let bar =
        tauri::WebviewWindowBuilder::new(app, "bar", tauri::WebviewUrl::App("bar.html".into()))
            .title("EAMA Posture Bar")
            .inner_size(440., 52.)
            .resizable(false)
            .decorations(false)
            .transparent(true)
            .shadow(false)
            .always_on_top(true)
            .skip_taskbar(true)
            .focused(false)
            .visible(false);
    #[cfg(target_os = "macos")]
    let bar = bar
        .visible_on_all_workspaces(true)
        .focusable(false)
        .background_throttling(tauri::utils::config::BackgroundThrottlingPolicy::Disabled);
    bar.build()?;
    Ok(())
}

pub fn reset(app: &AppHandle) {
    if let Ok(mut state) = app.state::<Bar>().0.lock() {
        *state = Default::default();
    }
    if let Some(bar) = app.get_webview_window("bar") {
        let _ = hide(&bar);
    }
}

#[cfg(windows)]
fn hide(bar: &WebviewWindow) -> tauri::Result<()> {
    use windows_sys::Win32::UI::WindowsAndMessaging::*;
    // Pair the native no-focus show call with the same Windows visibility state.
    unsafe {
        let handle = bar.hwnd()?.0;
        if IsWindowVisible(handle) != 0 {
            ShowWindow(handle, SW_HIDE);
        }
    }
    Ok(())
}

#[cfg(not(windows))]
fn hide(bar: &WebviewWindow) -> tauri::Result<()> {
    if bar.is_visible()? {
        bar.hide()?;
    }
    Ok(())
}

#[cfg(windows)]
fn place(bar: &WebviewWindow) -> tauri::Result<()> {
    use windows_sys::Win32::Graphics::Gdi::*;
    use windows_sys::Win32::UI::WindowsAndMessaging::*;
    let mut info = MONITORINFO {
        cbSize: std::mem::size_of::<MONITORINFO>() as u32,
        ..Default::default()
    };
    // Only read the work area. Never move focus away from the active application.
    let ok = unsafe {
        let monitor = MonitorFromWindow(GetForegroundWindow(), MONITOR_DEFAULTTOPRIMARY);
        GetMonitorInfoW(monitor, &mut info)
    };
    if ok == 0 {
        return Ok(());
    }
    let area = info.rcWork;
    let size = bar.outer_size()?;
    let x = area.left + (area.right - area.left - size.width as i32) / 2;
    let position = tauri::PhysicalPosition::new(x, area.top);
    if bar.outer_position()? != position || unsafe { IsWindowVisible(bar.hwnd()?.0) == 0 } {
        unsafe {
            SetWindowPos(
                bar.hwnd()?.0,
                HWND_TOPMOST,
                x,
                area.top,
                0,
                0,
                SWP_NOACTIVATE | SWP_NOSIZE | SWP_SHOWWINDOW,
            );
        }
    }
    Ok(())
}

#[cfg(not(windows))]
fn place(bar: &WebviewWindow) -> tauri::Result<()> {
    let cursor = bar.cursor_position()?;
    if let Some(monitor) = bar.monitor_from_point(cursor.x, cursor.y)? {
        let area = monitor.work_area();
        let left =
            area.position.x + area.size.width.saturating_sub(bar.outer_size()?.width) as i32 / 2;
        let position = tauri::PhysicalPosition::new(left, area.position.y);
        if bar.outer_position()? != position {
            bar.set_position(position)?;
        }
    }
    if !bar.is_visible()? {
        bar.show()?;
    }
    Ok(())
}

#[tauri::command]
pub async fn play_chime(_app: AppHandle) -> bool {
    #[cfg(windows)]
    {
        use windows_sys::Win32::Media::Audio::*;
        // The sound buffer is static so Windows can finish playing it asynchronously.
        let data = include_bytes!("../chime.wav");
        unsafe {
            PlaySoundW(
                data.as_ptr().cast(),
                std::ptr::null_mut(),
                SND_MEMORY | SND_ASYNC | SND_NODEFAULT,
            ) != 0
        }
    }
    #[cfg(target_os = "macos")]
    {
        let Ok(folder) = _app.path().resource_dir() else {
            return false;
        };
        tauri::async_runtime::spawn_blocking(move || {
            std::process::Command::new("/usr/bin/afplay")
                .arg(folder.join("chime.wav"))
                .status()
                .is_ok_and(|status| status.success())
        })
        .await
        .unwrap_or(false)
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    {
        false
    }
}

#[tauri::command]
pub fn show_notification(
    window: WebviewWindow,
    state: State<'_, Bar>,
    message: String,
    alert: bool,
) -> bool {
    if window.label() != "home"
        || !(window.is_visible().unwrap_or(false) || window.is_minimized().unwrap_or(false))
    {
        return false;
    }
    if let Ok(mut current) = state.0.lock() {
        *current = (message, alert);
        return true;
    }
    false
}

#[tauri::command]
pub fn minimize_to_bar(window: WebviewWindow) -> tauri::Result<()> {
    if window.label() == "home" {
        window.minimize()?;
    }
    Ok(())
}

#[tauri::command]
pub fn bar_status(window: WebviewWindow, state: State<'_, Bar>) -> tauri::Result<(String, bool)> {
    let Some(home) = window.get_webview_window("home") else {
        return Ok(Default::default());
    };
    let (message, alert) = state.0.lock().map(|s| s.clone()).unwrap_or_default();
    let minimized = home.is_minimized()?;
    if window.label() == "bar" && (minimized || (alert && home.is_visible()?)) {
        place(&window)?;
        if minimized {
            let _ = home.emit("bar-poll", ());
        }
        return Ok((message, alert));
    }
    if window.label() == "bar" {
        hide(&window)?;
    }
    Ok(Default::default())
}

#[tauri::command]
pub fn dismiss_notification(app: AppHandle) {
    if let Some(home) = app.get_webview_window("home") {
        let _ = home.emit("dismiss-notification", ());
    }
}

#[tauri::command]
pub fn restore_home(app: AppHandle) {
    if let Some(home) = app.get_webview_window("home") {
        if home.is_minimized().unwrap_or(false) {
            let _ = home.unminimize();
            let _ = home.emit("home-visibility", true);
        } else {
            let _ = home.set_focus();
        }
    }
}
