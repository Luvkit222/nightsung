//! YouTube's own window.
//!
//! When YouTube wants proof that you're not a robot, only you can give it. This opens YouTube's real page in a
//! second window. You do what it asks, and YouTube's pass (its cookies, only youtube.com's) goes to the engine,
//! which shows it to YouTube while downloading (tube.py). Nothing here answers the check, and the app's own page
//! can't look into that window.

use std::io::{Read, Write};
use std::net::TcpStream;
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::{Duration, Instant};

use tauri::webview::{NewWindowResponse, PageLoadEvent};
use tauri::{AppHandle, Manager, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};

const LABEL: &str = "youtube";
const HOME: &str = "https://www.youtube.com/";
/// The first video on YouTube. A video's page is where YouTube asks for the check, its front page never does.
const START: &str = "https://www.youtube.com/watch?v=jNQXAC9IVRw";
/// Without sound. The rest is what wry always passes.
const SILENT: &str = "--mute-audio --disable-features=msWebOOUI,msPdfOOUI,msSmartScreenProtection";
/// A page of YouTube's without any scripts: the pass stays as it is after it's read there.
const QUIET: &str = "https://www.youtube.com/robots.txt";

static BUSY: AtomicBool = AtomicBool::new(false);
static LOADED: AtomicBool = AtomicBool::new(false);

/// YouTube, and Google's pages for signing in to it.
fn belongs(url: &Url) -> bool {
    if url.as_str() == "about:blank" {
        return true;
    }
    let host = url.host_str().unwrap_or("").to_ascii_lowercase();
    let under = |name: &str| host == name || host.ends_with(&format!(".{name}"));
    // google.com, google.pl, google.co.uk: the part after "google." is a country's
    let google = host
        .split("google.")
        .last()
        .filter(|_| host.starts_with("google.") || host.contains(".google."))
        .is_some_and(|end| end == "com" || end.len() == 2 || (end.len() <= 6 && (end.starts_with("co.") || end.starts_with("com."))));
    url.scheme() == "https" && (under("youtube.com") || under("youtu.be") || google)
}

fn window(app: &AppHandle, visible: bool, start: &str) -> tauri::Result<WebviewWindow> {
    if let Some(open) = app.get_webview_window(LABEL) {
        return Ok(open);
    }
    let start: Url = start.parse().expect("a fixed address");
    let places = app.path().app_local_data_dir()?.join("youtube"); // its own cookies, apart from the app's page
    LOADED.store(false, Ordering::SeqCst);
    let popups = app.clone();
    let made = WebviewWindowBuilder::new(app, LABEL, WebviewUrl::External(start))
        .title("YouTube")
        .inner_size(1060.0, 780.0)
        .min_inner_size(480.0, 480.0)
        .center()
        .visible(false) // open() shows it, once it's in its place
        .focused(visible)
        .data_directory(places)
        .additional_browser_args(SILENT)
        .on_navigation(|url| {
            let good = belongs(url);
            if good {
                LOADED.store(false, Ordering::SeqCst);
            }
            good
        })
        .on_new_window(move |url, _features| {
            if belongs(&url) {
                if let Some(open) = popups.get_webview_window(LABEL) {
                    thread::spawn(move || open.navigate(url));
                }
            }
            NewWindowResponse::Deny
        })
        .on_download(|_webview, _event| false)
        .on_page_load(|window, payload| {
            if payload.event() == PageLoadEvent::Finished {
                LOADED.store(true, Ordering::SeqCst);
                // the address in the title: you can see whose page you type on
                let _ = window.set_title(&format!("{} (opened by Nightsung)", payload.url().host_str().unwrap_or("YouTube")));
            }
        })
        .build()?;
    if visible {
        in_front_of_app(app, &made);
    }
    let handle = app.clone();
    made.on_window_event(move |event| {
        if let WindowEvent::CloseRequested { api, .. } = event {
            api.prevent_close(); // closing it means "I'm done"
            let handle = handle.clone();
            thread::spawn(move || done(&handle, false));
        }
    });
    Ok(made)
}

/// In the middle of the app's window, also when that's on another screen.
fn in_front_of_app(app: &AppHandle, made: &WebviewWindow) {
    let Some(main) = app.get_webview_window("main") else { return };
    if main.is_minimized().unwrap_or(false) {
        return;
    }
    if let (Ok(at), Ok(big), Ok(small)) = (main.outer_position(), main.outer_size(), made.outer_size()) {
        let x = at.x + (big.width as i32 - small.width as i32) / 2;
        let y = at.y + ((big.height as i32 - small.height as i32) / 2).max(0);
        let _ = made.set_position(tauri::PhysicalPosition::new(x, y));
    }
}

fn wait_for_page(most: Duration) {
    let started = Instant::now();
    while !LOADED.load(Ordering::SeqCst) && started.elapsed() < most {
        thread::sleep(Duration::from_millis(100));
    }
}

/// Show YouTube's page.
pub fn open(app: &AppHandle) {
    match window(app, true, START) {
        Ok(open) => {
            let _ = open.unminimize();
            let _ = open.show();
            let _ = open.set_focus();
        }
        Err(error) => eprintln!("YouTube's window: {error}"),
    }
}

/// You did what YouTube asked: hand its pass to the engine and close the window.
pub fn done(app: &AppHandle, quiet: bool) {
    if BUSY.swap(true, Ordering::SeqCst) {
        return;
    }
    let was_open = app.get_webview_window(LABEL);
    let again = was_open.is_none();
    let found = match was_open {
        Some(open) => {
            let _ = open.hide();
            Ok(open)
        }
        None => window(app, false, HOME), // the visit from last time, without showing a window
    };
    if let Ok(open) = found {
        if again {
            wait_for_page(Duration::from_secs(15));
            thread::sleep(Duration::from_secs(2));
        }
        LOADED.store(false, Ordering::SeqCst);
        if let Ok(url) = QUIET.parse() {
            let _ = open.navigate(url);
        }
        wait_for_page(Duration::from_secs(8));
        let _ = tell(&serde_json::json!({ "cookies": pass(&open), "quiet": quiet }));
        let _ = open.destroy();
    }
    BUSY.store(false, Ordering::SeqCst);
}

/// Sign out and forget everything that window kept.
pub fn forget(app: &AppHandle) {
    if BUSY.swap(true, Ordering::SeqCst) {
        return;
    }
    if let Ok(open) = window(app, false, "about:blank") {
        let _ = open.hide();
        let _ = open.clear_all_browsing_data();
        thread::sleep(Duration::from_millis(1200));
        let _ = open.destroy();
    }
    BUSY.store(false, Ordering::SeqCst);
}

/// What YouTube gave this visit. Only what it would get back itself: nothing of Google's.
fn pass(open: &WebviewWindow) -> Vec<serde_json::Value> {
    let Ok(url) = HOME.parse() else { return Vec::new() };
    let Ok(cookies) = open.cookies_for_url(url) else { return Vec::new() };
    cookies
        .iter()
        .map(|c| {
            serde_json::json!({
                "name": c.name(),
                "value": c.value(),
                "domain": c.domain().unwrap_or("youtube.com"),
                "path": c.path().unwrap_or("/"),
                "secure": c.secure().unwrap_or(true),
                "expires": c.expires_datetime().map_or(0, |t| t.unix_timestamp()),
            })
        })
        .collect()
}

/// To the engine, with the key from its note. It only listens on this computer.
fn tell(body: &serde_json::Value) -> Option<()> {
    let text = std::fs::read_to_string(crate::app_folder()?.join(crate::RUN_FILE)).ok()?;
    let note: serde_json::Value = serde_json::from_str(&text).ok()?;
    let port = u16::try_from(note.get("port")?.as_u64()?).ok()?;
    let token = note.get("token")?.as_str()?.to_owned();
    let body = body.to_string();
    let mut stream = TcpStream::connect_timeout(&crate::engine_addr(port), Duration::from_secs(2)).ok()?;
    stream.set_read_timeout(Some(Duration::from_secs(10))).ok()?;
    let head = format!(
        "POST /api/more/tube/take HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nX-MD-Token: {token}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
        body.len()
    );
    stream.write_all(head.as_bytes()).ok()?;
    stream.write_all(body.as_bytes()).ok()?;
    let mut answer = Vec::new();
    let _ = stream.read_to_end(&mut answer);
    Some(())
}

#[cfg(test)]
mod tests {
    use super::belongs;

    #[test]
    fn only_youtube_and_googles_sign_in() {
        for good in ["https://www.youtube.com/", "https://accounts.google.com/signin", "https://accounts.youtube.com/x", "https://consent.google.pl/", "https://www.google.co.uk/sorry", "about:blank"] {
            assert!(belongs(&good.parse().unwrap()), "{good}");
        }
        for bad in ["http://www.youtube.com/", "https://youtube.com.evil.test/", "https://notgoogle.com/", "https://google.evil.test/", "https://accounts.google.com.evil.test/", "file:///C:/x", "http://127.0.0.1:5000/"] {
            assert!(!belongs(&bad.parse().unwrap()), "{bad}");
        }
    }
}
