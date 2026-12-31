//! The mini player: a small window without a frame that stays on top of the others. It shows the engine's mini.html, which
//! talks to the app's page by itself; all this does is open it, move it, close it, and remember where you put it.

use std::fs;
use std::path::PathBuf;

use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, PhysicalPosition, Url, WebviewUrl, WebviewWindowBuilder, WindowEvent};

const LABEL: &str = "mini";
const WIDE: f64 = 400.0;
const HIGH: f64 = 116.0;

fn place(app: &AppHandle) -> Option<PathBuf> {
    Some(app.path().app_local_data_dir().ok()?.join("mini.json"))
}

/// Where it was the last time, as long as that's still on a screen. Otherwise the lower right corner.
fn spot(app: &AppHandle) -> Option<PhysicalPosition<i32>> {
    let screens = app.available_monitors().ok()?;
    let kept = place(app)
        .and_then(|file| fs::read(file).ok())
        .and_then(|raw| serde_json::from_slice::<(i32, i32)>(&raw).ok());
    if let Some((x, y)) = kept {
        let seen = screens.iter().any(|s| {
            let (at, size, k) = (s.position(), s.size(), s.scale_factor());
            x >= at.x - 40 && y >= at.y && x + (WIDE * k / 2.0) as i32 <= at.x + size.width as i32 && y + (HIGH * k) as i32 <= at.y + size.height as i32
        });
        if seen {
            return Some(PhysicalPosition::new(x, y));
        }
    }
    let screen = app.primary_monitor().ok()??;
    let (at, size, k) = (screen.position(), screen.size(), screen.scale_factor());
    Some(PhysicalPosition::new(
        at.x + size.width as i32 - ((WIDE + 24.0) * k) as i32,
        at.y + size.height as i32 - ((HIGH + 72.0) * k) as i32,
    ))
}

pub fn open(app: &AppHandle, port: u16) {
    if let Some(there) = app.get_webview_window(LABEL) {
        let _ = there.show();
        let _ = there.set_focus();
        return;
    }
    let Ok(page) = Url::parse(&format!("http://127.0.0.1:{port}/mini.html")) else { return };
    let asking = app.clone();
    let made = WebviewWindowBuilder::new(app, LABEL, WebviewUrl::External(page))
        .title("Nightsung mini player")
        .inner_size(WIDE, HIGH)
        .resizable(false)
        .maximizable(false)
        .minimizable(false)
        .decorations(false)
        .always_on_top(true)
        .visible(false) // until it's in its place
        .background_color(tauri::window::Color(29, 29, 31, 255))
        .on_navigation(move |url| crate::is_engine(url, port))
        .on_new_window(move |url, _features| {
            crate::asked(&asking, &url, port);
            NewWindowResponse::Deny
        })
        .build();
    let Ok(window) = made else { return };
    if let Some(at) = spot(app) {
        let _ = window.set_position(at);
    }
    let _ = window.show();
    let handle = app.clone();
    window.clone().on_window_event(move |event| {
        // when it goes, not at every step on the way
        if let WindowEvent::CloseRequested { .. } = event {
            if let (Ok(at), Some(file)) = (window.outer_position(), place(&handle)) {
                let _ = file.parent().map(fs::create_dir_all);
                let _ = fs::write(file, format!("[{},{}]", at.x, at.y));
            }
        }
    });
}

pub fn drag(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(LABEL) {
        let _ = window.start_dragging();
    }
}

pub fn close(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(LABEL) {
        let _ = window.close();
    }
}
