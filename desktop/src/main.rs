// Nightsung in its own desktop window.
//
// This is only a window. The real work is still done by music_downloader.py (the "engine"),
// a small web server on this computer. On start we show a splash page, find the engine
// (or start it), then show the engine's page in this window.
#![cfg_attr(not(test), windows_subsystem = "windows")]

mod bar;
mod mini;
mod ready;
mod side;
mod visit;

use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU16, Ordering};
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant};

use tauri::webview::{NewWindowResponse, PageLoadEvent, PermissionKind, PermissionResponse};
use tauri::{AppHandle, Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};

const SCRIPT: &str = "music_downloader.py";
const RUN_FILE: &str = ".running.json";
const LOG_FILE: &str = "music_downloader.log";
const START_TIMEOUT: Duration = Duration::from_secs(40);

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// The nearest folder above this program that holds music_downloader.py.
fn app_folder() -> Option<PathBuf> {
    let here = std::env::current_exe().ok()?;
    here.ancestors().skip(1).find(|dir| dir.join(SCRIPT).is_file()).map(PathBuf::from)
}

/// The engine's port, from the note it leaves in .running.json.
fn running_port(dir: &Path) -> Option<u16> {
    let text = std::fs::read_to_string(dir.join(RUN_FILE)).ok()?;
    let info: serde_json::Value = serde_json::from_str(&text).ok()?;
    let port = info.get("port")?.as_u64()?;
    u16::try_from(port).ok().filter(|p| *p != 0)
}

fn engine_addr(port: u16) -> SocketAddr {
    SocketAddr::from(([127, 0, 0, 1], port))
}

/// True when GET http://127.0.0.1:{port}/ answers 200 OK.
fn engine_answers(port: u16) -> bool {
    let Ok(mut stream) = TcpStream::connect_timeout(&engine_addr(port), Duration::from_millis(800)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));
    let request = format!("GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n");
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }
    // Read the whole answer (so the engine doesn't see a cut-off connection).
    let mut data = Vec::new();
    let mut chunk = [0u8; 16 * 1024];
    let mut body_end: Option<usize> = None;
    loop {
        match stream.read(&mut chunk) {
            Ok(0) | Err(_) => break,
            Ok(n) => data.extend_from_slice(&chunk[..n]),
        }
        if body_end.is_none() {
            if let Some(head_len) = data.windows(4).position(|w| w == b"\r\n\r\n").map(|i| i + 4) {
                let head = String::from_utf8_lossy(&data[..head_len]).to_ascii_lowercase();
                let length = head
                    .lines()
                    .find_map(|l| l.strip_prefix("content-length:"))
                    .and_then(|v| v.trim().parse::<usize>().ok());
                body_end = Some(length.map_or(usize::MAX, |len| head_len + len));
            }
        }
        if matches!(body_end, Some(end) if data.len() >= end) || data.len() > 32 << 20 {
            break;
        }
    }
    data.starts_with(b"HTTP/1.1 200") || data.starts_with(b"HTTP/1.0 200")
}

/// Start the engine the same way the launcher does: pythonw, then "pyw -3". No console window.
fn start_engine(dir: &Path) -> std::io::Result<()> {
    let mut last_error = None;
    for (program, first_args) in [("pythonw", &[][..]), ("pyw", &["-3"][..])] {
        let mut command = Command::new(program);
        command
            .args(first_args)
            .arg(SCRIPT)
            .current_dir(dir)
            .env("MD_SHELL", "1")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(CREATE_NO_WINDOW);
        }
        match command.spawn() {
            Ok(_) => return Ok(()),
            Err(error) => last_error = Some(error),
        }
    }
    Err(last_error.unwrap_or_else(|| std::io::Error::other("no Python found")))
}

/// The launch animation for the starting screen: launch.js from the app's folder, with the choice from Settings and the picture
/// with your covers. It only runs on the starting screen itself; the app's page asks for launch.js by its own.
fn launch_script(dir: &Path) -> String {
    let small = |name: &str, most: u64| {
        let file = dir.join(name);
        std::fs::metadata(&file).ok().filter(|m| m.len() <= most)?;
        std::fs::read(file).ok()
    };
    let Some(code) = small("launch.js", 1 << 20).and_then(|b| String::from_utf8(b).ok()) else {
        return String::new();
    };
    let settings: serde_json::Value = small("settings.json", 8 << 20)
        .and_then(|b| serde_json::from_slice(&b).ok())
        .unwrap_or_default();
    let style = settings.get("launch").and_then(|v| v.as_str()).unwrap_or("hole");
    if style == "off" {
        return String::new();
    }
    let art = small("launch_covers.jpg", 2 << 20)
        .filter(|_| matches!(style, "covers" | "surprise"))
        .map(|jpg| format!("data:image/jpeg;base64,{}", base64(&jpg)));
    let start = serde_json::json!({ "style": style, "art": art });
    format!(
        "if (location.protocol === 'tauri:' || location.hostname === 'tauri.localhost') {{ window.NIGHTSUNG_START = {start};\n{code}\n}}"
    )
}

fn base64(data: &[u8]) -> String {
    const LETTERS: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for part in data.chunks(3) {
        let n = (u32::from(part[0]) << 16) | (u32::from(*part.get(1).unwrap_or(&0)) << 8) | u32::from(*part.get(2).unwrap_or(&0));
        for i in 0..4 {
            out.push(if i <= part.len() { LETTERS[(n >> (18 - 6 * i)) as usize & 63] as char } else { '=' });
        }
    }
    out
}

/// Show a plain message on the splash page (it runs the page's own showError function).
fn show_error(window: &WebviewWindow, splash_ready: &AtomicBool, title: &str, text: &str) {
    let started = Instant::now();
    while !splash_ready.load(Ordering::SeqCst) && started.elapsed() < Duration::from_secs(5) {
        thread::sleep(Duration::from_millis(100));
    }
    let js = format!(
        "window.showError && window.showError({}, {});",
        serde_json::Value::from(title),
        serde_json::Value::from(text)
    );
    let _ = window.eval(js);
}

/// Find or start the engine, then show its page. Runs on its own thread.
fn connect(app: AppHandle, window: WebviewWindow, engine_port: Arc<AtomicU16>, splash_ready: Arc<AtomicBool>) {
    let Some(dir) = app_folder() else {
        show_error(
            &window,
            &splash_ready,
            "Can't find Nightsung",
            "This program has to stay inside the Nightsung folder (next to music_downloader.py).",
        );
        return;
    };

    let mut port = running_port(&dir).filter(|p| engine_answers(*p));
    if port.is_none() {
        if start_engine(&dir).is_err() {
            show_error(
                &window,
                &splash_ready,
                "Python is missing",
                "Nightsung needs Python 3.11 or newer.\nOpen the Microsoft Store, search for Python 3.13 and click Get. Then open Nightsung again.",
            );
            return;
        }
        // A first start can be slow: after a while this window says so once, and keeps looking.
        let mut late = Some(Instant::now() + START_TIMEOUT);
        while port.is_none() {
            if late.is_some_and(|at| Instant::now() >= at) {
                late = None;
                let log = dir.join(LOG_FILE);
                show_error(
                    &window,
                    &splash_ready,
                    "This is taking longer than usual",
                    &format!(
                        "Nightsung opens here by itself as soon as it's ready.\nIf it doesn't, the details are in this file:\n{}",
                        log.display()
                    ),
                );
            }
            thread::sleep(Duration::from_millis(400));
            port = running_port(&dir).filter(|p| engine_answers(*p));
        }
    }
    let Some(port) = port else { return };

    engine_port.store(port, Ordering::SeqCst);
    show_page(&window, &splash_ready, port);
    watch_engine(app, port);
}

/// Show the app's page in place of the starting screen. A plain navigate would leave the starting screen in the window's
/// history, and the back button of a mouse then leads to it. The starting screen does it itself (openApp), once its animation is over.
fn show_page(window: &WebviewWindow, splash_ready: &AtomicBool, port: u16) {
    let address = format!("http://127.0.0.1:{port}/");
    let there = || window.url().is_ok_and(|url| is_engine(&url, port));
    let started = Instant::now();
    while !splash_ready.load(Ordering::SeqCst) && started.elapsed() < Duration::from_secs(5) {
        thread::sleep(Duration::from_millis(20));
    }
    if splash_ready.load(Ordering::SeqCst) {
        let to = serde_json::Value::from(address.as_str());
        let _ = window.eval(format!("window.openApp ? openApp({to}) : location.replace({to})"));
        for _ in 0..140 {
            thread::sleep(Duration::from_millis(50));
            if there() {
                return;
            }
        }
    }
    if let Ok(url) = Url::parse(&address) {
        let _ = window.navigate(url);
    }
}

/// When the engine stops (for example for an update), close this window too.
fn watch_engine(app: AppHandle, port: u16) {
    let mut misses = 0;
    loop {
        thread::sleep(Duration::from_millis(1500));
        if TcpStream::connect_timeout(&engine_addr(port), Duration::from_secs(1)).is_ok() {
            misses = 0;
        } else {
            misses += 1;
            if misses >= 3 {
                app.exit(0);
                return;
            }
        }
    }
}

fn is_engine(url: &Url, engine_port: u16) -> bool {
    engine_port != 0
        && url.scheme() == "http"
        && matches!(url.host_str(), Some("127.0.0.1") | Some("localhost"))
        && url.port_or_known_default() == Some(engine_port)
}

fn is_splash(url: &Url) -> bool {
    url.scheme() == "tauri" || url.host_str() == Some("tauri.localhost")
}

/// Links that leave Nightsung open in the normal browser instead.
fn open_outside(url: &Url) {
    if matches!(url.scheme(), "http" | "https" | "mailto") {
        let _ = tauri_plugin_opener::open_url(url.as_str(), None::<&str>);
    }
}

/// The page asks this window for something with an address under /nightsung/. True when it was one of those.
fn asked(app: &AppHandle, url: &Url, port: u16) -> bool {
    if !is_engine(url, port) {
        return false;
    }
    let Some(what) = url.path().strip_prefix("/nightsung/") else {
        return false;
    };
    if what == "bar" {
        bar::set(url); // only a colour, and in the order they come
        return true;
    }
    // Not on this thread: it draws the windows, and making or closing one here would get it stuck.
    let (app, what, url) = (app.clone(), what.to_owned(), url.clone());
    thread::spawn(move || match what.as_str() {
        "youtube" => visit::open(&app),
        "youtube-done" => visit::done(&app, false),
        "youtube-again" => visit::done(&app, true),
        "youtube-forget" => visit::forget(&app),
        "toast" => ready::show(&app, port, &url),
        "mini" => mini::open(&app, port),
        "mini-move" => mini::drag(&app),
        "mini-close" => mini::close(&app),
        "mini-app" => focus_main(&app),
        "side" => side::open(&app, port, &url),
        "side-close" => side::close(&app),
        other if other.starts_with("side-") => side::act(&app, other, &url),
        _ => {}
    });
    true
}

fn focus_main(app: &AppHandle) {
    if let Some(window) = app.get_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
    }
}

fn main() {
    tauri::Builder::default()
        // Opening it again just brings the open window to the front.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| focus_main(app)))
        // The engine's page may read the clipboard (paste links) and show notifications.
        .on_permission_request(|webview, kind| {
            let from_engine = webview
                .url()
                .map(|u| u.scheme() == "http" && matches!(u.host_str(), Some("127.0.0.1") | Some("localhost")))
                .unwrap_or(false);
            match kind {
                _ if webview.label() != "main" => PermissionResponse::Deny, // YouTube's window gets no camera and so on
                PermissionKind::ClipboardRead | PermissionKind::Notifications if from_engine => {
                    PermissionResponse::Allow
                }
                _ => PermissionResponse::Default,
            }
        })
        .setup(|app| {
            ready::hello(app.handle());
            let engine_port = Arc::new(AtomicU16::new(0));
            let splash_ready = Arc::new(AtomicBool::new(false));

            let nav_port = engine_port.clone();
            let ready = splash_ready.clone();
            let arrived = Arc::new(AtomicBool::new(false)); // the app's page has been shown
            let was_shown = arrived.clone();
            let (asked_port, asked_app) = (engine_port.clone(), app.handle().clone());
            let launch = app_folder().map(|dir| launch_script(&dir)).unwrap_or_default();
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("Nightsung")
                .inner_size(1280.0, 860.0)
                .min_inner_size(900.0, 620.0)
                .center()
                .theme(Some(tauri::Theme::Dark))
                .background_color(tauri::window::Color(16, 16, 17, 255))
                .on_navigation(move |url| {
                    let port = nav_port.load(Ordering::SeqCst);
                    if is_splash(url) {
                        return !arrived.load(Ordering::SeqCst); // never back to the starting screen
                    }
                    if is_engine(url, port) || url.as_str() == "about:blank" {
                        return true;
                    }
                    open_outside(url);
                    false
                })
                // the page can tell that it's in this window, and gets to see what's dropped on it
                .initialization_script("window.NIGHTSUNG_WINDOW = 4;")
                .initialization_script(launch)
                .disable_drag_drop_handler()
                .on_new_window(move |url, _features| {
                    if !asked(&asked_app, &url, asked_port.load(Ordering::SeqCst)) {
                        open_outside(&url);
                    }
                    NewWindowResponse::Deny
                })
                .on_page_load(move |_window, payload| {
                    if payload.event() == PageLoadEvent::Finished {
                        if is_splash(payload.url()) {
                            ready.store(true, Ordering::SeqCst);
                        } else if payload.url().scheme() == "http" {
                            was_shown.store(true, Ordering::SeqCst);
                        }
                    }
                })
                .build()?;
            bar::start(&window);

            // YouTube's window may be open or hidden: it goes when this one closes
            let closing = app.handle().clone();
            window.on_window_event(move |event| {
                match event {
                    WindowEvent::Destroyed => closing.exit(0),
                    WindowEvent::Resized(_) | WindowEvent::ScaleFactorChanged { .. } => side::resized(&closing),
                    _ => {}
                }
            });

            let handle = app.handle().clone();
            thread::spawn(move || connect(handle, window, engine_port, splash_ready));
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("Nightsung's window couldn't start");
}
