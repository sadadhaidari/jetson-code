mod alerts;
mod hub;
mod session;
mod status;
mod tools;
#[cfg(any(windows, target_os = "macos"))]
mod updates;

use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, State, WebviewWindow, WindowEvent};

fn check_home(window: &WebviewWindow) -> Result<(), String> {
    if window.label() != "home" {
        return Err("This command is available from Home.".into());
    }
    Ok(())
}

#[tauri::command]
fn screen_setup(window: WebviewWindow, fullscreen: bool) -> Result<bool, String> {
    check_home(&window)?;
    let previous = window.is_fullscreen().map_err(|e| e.to_string())?;
    if previous != fullscreen {
        window.set_fullscreen(fullscreen).map_err(|e| e.to_string())?;
    }
    Ok(previous)
}

#[tauri::command]
fn size_workspace(window: WebviewWindow, compact: bool) -> tauri::Result<()> {
    if window.label() != "home" || window.is_maximized()? || window.is_fullscreen()? {
        return Ok(());
    }
    let Some(monitor) = window.current_monitor()? else {
        return Ok(());
    };
    let area = monitor.work_area();
    let scale = window.scale_factor()?;
    let old = window.outer_size()?;
    let inner = window.inner_size()?;
    let origin = window.outer_position()?;
    let (width, height) = if compact { (544., 420.) } else { (1180., 756.) };
    let fit = |size: f64, limit: u32, border: u32| {
        ((size * scale).round() as u32).min(limit.saturating_sub(border))
    };
    let width = fit(width, area.size.width, old.width.saturating_sub(inner.width));
    let height = fit(height, area.size.height, old.height.saturating_sub(inner.height));
    window.set_size(tauri::PhysicalSize::new(width, height))?;

    // Keep the same center unless the larger window would extend off screen.
    let new = window.outer_size()?;
    let place = |start: i32, before: u32, after: u32, edge: i32, limit: u32| {
        let centered = start + (before as i32 - after as i32) / 2;
        centered.clamp(edge, edge + limit.saturating_sub(after) as i32)
    };
    window.set_position(tauri::PhysicalPosition::new(
        place(origin.x, old.width, new.width, area.position.x, area.size.width),
        place(origin.y, old.height, new.height, area.position.y, area.size.height),
    ))
}

#[tauri::command]
async fn read_status(window: WebviewWindow) -> Result<status::DeviceStatus, String> {
    check_home(&window)?;
    tauri::async_runtime::spawn_blocking(status::read_status)
        .await
        .map_err(|_| "The status check did not finish.".into())
}

#[tauri::command]
async fn open_desktop(window: WebviewWindow, app: AppHandle) -> Result<(), String> {
    check_home(&window)?;
    tools::open_desktop(&app)
}

#[tauri::command]
async fn open_ssh(window: WebviewWindow) -> Result<(), String> {
    check_home(&window)?;
    tools::open_ssh()
}

#[tauri::command]
fn start_preview(window: WebviewWindow, hub: State<'_, hub::Hub>) -> Result<(), String> {
    check_home(&window)?;
    if !window.is_visible().unwrap_or(false) {
        return Err("Open Home before starting the camera.".into());
    }
    hub.start()
}

#[tauri::command]
fn stop_preview(window: WebviewWindow, hub: State<'_, hub::Hub>) -> Result<(), String> {
    check_home(&window)?;
    hub.stop();
    Ok(())
}

#[tauri::command]
fn session_timeline(
    window: WebviewWindow,
    hub: State<'_, hub::Hub>,
) -> Result<Option<session::Timeline>, String> {
    check_home(&window)?;
    Ok(hub.timeline())
}

#[tauri::command]
fn preview_status(
    window: WebviewWindow,
    hub: State<'_, hub::Hub>,
    last_frame: u64,
) -> Result<hub::Snapshot, String> {
    check_home(&window)?;
    Ok(hub.snapshot(last_frame))
}

#[tauri::command]
fn tracking_action(
    window: WebviewWindow,
    hub: State<'_, hub::Hub>,
    action: hub::Action,
    mount: Option<[f64; 3]>,
) -> Result<(), String> {
    check_home(&window)?;
    hub.send(action, mount)
}

#[tauri::command]
fn app_update(window: WebviewWindow, install: bool) -> Result<(), String> {
    check_home(&window)?;
    #[cfg(any(windows, target_os = "macos"))]
    {
        let action = if install {
            updates::Request::Install
        } else {
            updates::Request::Check
        };
        updates::send_request(window.app_handle(), action)
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    Err("Updates are available on Mac and Windows.".into())
}

fn show_home(app: &AppHandle) {
    if let Some(home) = app.get_webview_window("home") {
        #[cfg(target_os = "macos")]
        if !home.is_visible().unwrap_or(true) || home.is_minimized().unwrap_or(false) {
            updates::request(app, updates::Request::Open);
        }
        let _ = home.show();
        let _ = home.unminimize();
        let _ = home.set_focus();
        let _ = home.emit("home-visibility", true);
    }
}

pub fn run() {
    tauri::Builder::default()
        .manage(hub::Hub::default())
        .manage(alerts::Bar::default())
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            show_home(app)
        }))
        .setup(|app| {
            alerts::create(app)?;
            let open = MenuItem::with_id(app, "open", "Open EAMA", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quit EAMA", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open])?;
            #[cfg(any(windows, target_os = "macos"))]
            updates::setup(app, &menu)?;
            menu.append(&quit)?;
            let icon = app.default_window_icon().ok_or("EAMA icon is missing")?;

            TrayIconBuilder::new()
                .icon(icon.clone())
                .tooltip("EAMA")
                .menu(&menu)
                .show_menu_on_left_click(cfg!(target_os = "macos"))
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "open" => show_home(app),
                    #[cfg(any(windows, target_os = "macos"))]
                    "update" => updates::request(app, updates::Request::Check),
                    #[cfg(any(windows, target_os = "macos"))]
                    "install" => updates::request(app, updates::Request::Install),
                    "quit" => {
                        app.state::<hub::Hub>().stop();
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if !cfg!(target_os = "macos") && matches!(
                        event,
                        TrayIconEvent::Click {
                            button: MouseButton::Left,
                            button_state: MouseButtonState::Up,
                            ..
                        }
                    ) {
                        show_home(tray.app_handle());
                    }
                })
                .build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if window.label() == "bar" {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    api.prevent_close();
                    show_home(window.app_handle());
                }
            }
            if window.label() == "home" {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    if window.hide().is_ok() {
                        api.prevent_close();
                        alerts::reset(window.app_handle());
                        window.state::<hub::Hub>().stop();
                        let _ = window.emit("home-visibility", false);
                    }
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            alerts::minimize_to_bar,
            alerts::restore_home,
            alerts::bar_status,
            alerts::show_notification,
            alerts::dismiss_notification,
            alerts::play_chime,
            app_update,
            size_workspace,
            screen_setup,
            tools::jetson_login,
            read_status,
            open_desktop,
            open_ssh,
            start_preview,
            stop_preview,
            preview_status,
            session_timeline,
            tracking_action
        ])
        .build(tauri::generate_context!())
        .expect("Could not start EAMA")
        .run(|_app, _event| {
            #[cfg(target_os = "macos")]
            if let tauri::RunEvent::Reopen { .. } = _event {
                show_home(_app);
            }
        });
}
