mod hub;
mod session;
mod status;
mod tools;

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
fn start_preview(
    window: WebviewWindow,
    hub: State<'_, hub::Hub>,
    source: Option<hub::Source>,
) -> Result<(), String> {
    check_home(&window)?;
    if !window.is_visible().unwrap_or(false) {
        return Err("Open Home before starting the camera.".into());
    }
    let source = source.unwrap_or(hub::Source::Camera);
    let script = if matches!(source, hub::Source::Demo) {
        let resources = window
            .path()
            .resource_dir()
            .map_err(|_| "Demo files unavailable.")?;
        Some(resources.join("posture/demo.py"))
    } else {
        None
    };
    hub.start(script, source)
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
) -> Result<(), String> {
    check_home(&window)?;
    hub.send(action)
}

fn show_home(app: &AppHandle) {
    if let Some(home) = app.get_webview_window("home") {
        let _ = home.show();
        let _ = home.unminimize();
        let _ = home.set_focus();
        let _ = home.emit("home-visibility", true);
    }
}

pub fn run() {
    tauri::Builder::default()
        .manage(hub::Hub::default())
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            show_home(app)
        }))
        .setup(|app| {
            let open = MenuItem::with_id(app, "open", "Open EAMA", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quit EAMA", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open, &quit])?;
            let icon = app.default_window_icon().ok_or("EAMA icon is missing")?;

            TrayIconBuilder::new()
                .icon(icon.clone())
                .tooltip("EAMA")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "open" => show_home(app),
                    "quit" => {
                        app.state::<hub::Hub>().stop();
                        app.exit(0);
                    }
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if matches!(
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
            if window.label() == "home" {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    if window.hide().is_ok() {
                        api.prevent_close();
                        window.state::<hub::Hub>().stop();
                        let _ = window.emit("home-visibility", false);
                    }
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            read_status,
            open_desktop,
            open_ssh,
            start_preview,
            stop_preview,
            preview_status,
            session_timeline,
            tracking_action
        ])
        .run(tauri::generate_context!())
        .expect("Could not start EAMA");
}
