//! YouTube next to the app, in the same window.
//!
//! Three pages share the window: the app's own, a slim frame with the buttons (the engine's yt.html), and YouTube's real page on
//! top of that frame. YouTube's page belongs to YouTube: it has its own cookies, gets no way to ask this program for anything,
//! and all that's read from it is its address, its title and whether a video is playing.

use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

use tauri::webview::{NewWindowResponse, WebviewBuilder};
use tauri::{AppHandle, Manager, PhysicalPosition, PhysicalSize, Rect, Url, Webview, WebviewUrl, Window};

use crate::visit::belongs;

const FRAME: &str = "yt-frame";
const PAGE: &str = "yt-page";
const HOME: &str = "https://www.youtube.com/";
const TOP: f64 = 46.0; // the bar with the buttons
const EDGE: f64 = 6.0; // where it's dragged wider
const LEAST: f64 = 380.0;
const APP_LEAST: f64 = 560.0; // what's left for the app
const CORNER: (f64, f64) = (432.0, 243.0); // the small player, without its bar
const CORNER_TOP: f64 = 38.0;

struct State {
    open: bool,
    corner: bool,
    wide: f64,
    last: String, // where YouTube was, for the next time
    grown: f64,   // how much wider the window was made for it
}

static STATE: Mutex<State> = Mutex::new(State { open: false, corner: false, wide: 0.0, last: String::new(), grown: 0.0 });
static VISIT: AtomicU64 = AtomicU64::new(0); // counts up each time it opens or closes, so an old watcher stops

fn state<T>(change: impl FnOnce(&mut State) -> T) -> T {
    change(&mut STATE.lock().unwrap_or_else(|e| e.into_inner()))
}

fn note(app: &AppHandle) -> Option<PathBuf> {
    Some(app.path().app_local_data_dir().ok()?.join("side.json"))
}

pub fn webview(app: &AppHandle, label: &str) -> Option<Webview> {
    app.get_window("main")?.webviews().into_iter().find(|w| w.label() == label)
}

/// One value of the question part of an address.
fn asked_for(url: &Url, name: &str) -> Option<String> {
    url.query_pairs().find(|(k, _)| k == name).map(|(_, v)| v.into_owned())
}

/// Only YouTube and Google's sign-in, never another place.
fn address(text: &str) -> Option<Url> {
    Url::parse(text).ok().filter(|u| u.scheme() == "https" && belongs(u))
}

/// The window changed its size.
pub fn resized(app: &AppHandle) {
    if state(|s| s.open) {
        arrange(app);
    }
}

/// Everything in its place, for the window as it is now.
pub fn arrange(app: &AppHandle) {
    let Some(window) = app.get_window("main") else { return };
    let Some(main) = webview(app, "main") else { return };
    let (Ok(size), Ok(k)) = (window.inner_size(), window.scale_factor()) else { return };
    let (w, h) = (f64::from(size.width), f64::from(size.height));
    if w < 1.0 || h < 1.0 {
        return; // minimized
    }
    let put = |view: &Webview, x: f64, y: f64, w: f64, h: f64| {
        let _ = view.set_bounds(Rect {
            position: PhysicalPosition::new(x.round() as i32, y.round() as i32).into(),
            size: PhysicalSize::new(w.max(1.0).round() as u32, h.max(1.0).round() as u32).into(),
        });
    };
    let (open, corner, wide) = state(|s| (s.open, s.corner, s.wide));
    let (Some(frame), Some(page), true) = (webview(app, FRAME), webview(app, PAGE), open) else {
        put(&main, 0.0, 0.0, w, h);
        return;
    };
    if corner {
        let (cw, ch) = ((CORNER.0 * k).min(w * 0.6), CORNER.1 * k);
        let (x, y) = (w - cw - 22.0 * k, (h - ch - (CORNER_TOP + 112.0) * k).max(0.0));
        put(&main, 0.0, 0.0, w, h);
        put(&frame, x, y, cw, ch + CORNER_TOP * k);
        put(&page, x, y + CORNER_TOP * k, cw, ch);
    } else {
        let side = (wide * k).min(w - APP_LEAST * k).max(LEAST * k).min(w * 0.8);
        put(&main, 0.0, 0.0, w - side, h);
        put(&frame, w - side, 0.0, side, h);
        put(&page, w - side + EDGE * k, TOP * k, side - EDGE * k, h - TOP * k);
    }
}

/// Makes room for it: a window that isn't as wide as the screen grows, and gets back to its size afterwards.
fn grow(window: &Window, by: f64) -> f64 {
    if window.is_maximized().unwrap_or(true) || window.is_fullscreen().unwrap_or(true) {
        return 0.0;
    }
    let (Ok(size), Ok(at), Ok(k), Ok(Some(screen))) = (window.inner_size(), window.outer_position(), window.scale_factor(), window.current_monitor()) else {
        return 0.0;
    };
    let most = f64::from(screen.size().width) - 24.0 * k;
    let now = f64::from(size.width);
    let to = (now + by * k).min(most);
    if to - now < 40.0 {
        return 0.0;
    }
    let _ = window.set_size(PhysicalSize::new(to as u32, size.height));
    let right = f64::from(at.x) + to - f64::from(screen.position().x) - f64::from(screen.size().width);
    if right > 0.0 {
        let _ = window.set_position(PhysicalPosition::new(at.x - right as i32 - (12.0 * k) as i32, at.y));
    }
    (to - now) / k
}

/// Open it, at an address or where it was.
pub fn open(app: &AppHandle, port: u16, url: &Url) {
    let to = asked_for(url, "u").and_then(|u| address(&u));
    if state(|s| s.open) {
        if let (Some(page), Some(to)) = (webview(app, PAGE), to) {
            let _ = page.navigate(to);
        }
        crate::focus_main(app);
        return;
    }
    let Some(window) = app.get_window("main") else { return };
    let Some(main) = webview(app, "main") else { return };
    let kept: serde_json::Value = note(app)
        .and_then(|f| std::fs::read(f).ok())
        .and_then(|raw| serde_json::from_slice(&raw).ok())
        .unwrap_or_default();
    let wide = kept.get("wide").and_then(|v| v.as_f64()).unwrap_or(470.0).clamp(LEAST, 1400.0);
    let before = state(|s| s.last.clone());
    let start = to.or_else(|| address(&before)).unwrap_or_else(|| HOME.parse().expect("a fixed address"));
    let Ok(frame) = Url::parse(&format!("http://127.0.0.1:{port}/yt.html")) else { return };
    let (asking, away) = (app.clone(), PhysicalPosition::new(0, 0));
    let small = PhysicalSize::new(1u32, 1u32);
    let made = window.add_child(
        WebviewBuilder::new(FRAME, WebviewUrl::External(frame))
            .background_color(tauri::window::Color(20, 20, 21, 255))
            .on_navigation(move |url| crate::is_engine(url, port))
            .on_new_window(move |url, _features| {
                crate::asked(&asking, &url, port);
                NewWindowResponse::Deny
            }),
        away,
        small,
    );
    if let Err(error) = made {
        eprintln!("YouTube's frame: {error}");
        return;
    }
    let popups = app.clone();
    let mut builder = WebviewBuilder::new(PAGE, WebviewUrl::External(start))
        .background_color(tauri::window::Color(15, 15, 15, 255))
        .on_navigation(|url| {
            let good = belongs(url);
            if !good {
                crate::open_outside(url); // a link in a description: in the normal browser
            }
            good
        })
        .on_new_window(move |url, _features| {
            if belongs(&url) {
                if let Some(page) = webview(&popups, PAGE) {
                    thread::spawn(move || page.navigate(url));
                }
            } else {
                crate::open_outside(&url);
            }
            NewWindowResponse::Deny
        })
        .on_download(|_webview, _event| false);
    if let Ok(places) = app.path().app_local_data_dir() {
        builder = builder.data_directory(places.join("youtube-side")); // its own cookies, apart from the app's and the visit's
    }
    let page = match window.add_child(builder, away, small) {
        Ok(page) => page,
        Err(error) => {
            eprintln!("YouTube next to the app: {error}");
            if let Some(frame) = webview(app, FRAME) {
                let _ = frame.close();
            }
            return;
        }
    };
    let _ = page.set_zoom(0.8);
    let _ = main.set_auto_resize(false);
    let grown = grow(&window, wide);
    state(|s| {
        s.open = true;
        s.corner = false;
        s.wide = wide;
        s.grown = grown;
    });
    arrange(app);
    watch(app.clone());
}

/// Tells the frame, once a second, where YouTube is and whether a video plays.
fn watch(app: AppHandle) {
    let mine = VISIT.fetch_add(1, Ordering::SeqCst) + 1;
    const LOOK: &str = "(()=>{try{const v=document.querySelector('#movie_player video, #shorts-player video, video.html5-main-video');\
        return JSON.stringify({u:location.href,t:document.title,p:!!(v&&!v.paused&&!v.ended&&!v.muted&&v.currentTime>0),at:v&&isFinite(v.currentTime)?Math.floor(v.currentTime):0})}catch(e){return ''}})()";
    thread::spawn(move || {
        while VISIT.load(Ordering::SeqCst) == mine {
            thread::sleep(Duration::from_millis(900));
            let Some(page) = webview(&app, PAGE) else { return };
            let to = app.clone();
            let _ = page.eval_with_callback(LOOK, move |said| {
                if VISIT.load(Ordering::SeqCst) != mine {
                    return;
                }
                // a text inside a text; nothing in it is run, it only gets to the frame as data
                let Some(now) = serde_json::from_str::<String>(&said).ok().and_then(|s| serde_json::from_str::<serde_json::Value>(&s).ok()) else { return };
                let text = |k: &str| now.get(k).and_then(|v| v.as_str()).unwrap_or("").chars().take(500).collect::<String>();
                let (u, at) = (text("u"), now.get("at").and_then(|v| v.as_u64()).unwrap_or(0));
                if let Some(url) = address(&u) {
                    state(|s| s.last = again_at(&url, at));
                }
                let about = serde_json::json!({ "url": u, "title": text("t"), "playing": now.get("p").and_then(|v| v.as_bool()).unwrap_or(false), "corner": state(|s| s.corner) });
                if let Some(frame) = webview(&to, FRAME) {
                    let _ = frame.eval(format!("window.now && window.now({about})"));
                }
            });
        }
    });
}

/// The same video from where it was, when it's opened again.
fn again_at(url: &Url, at: u64) -> String {
    let mut url = url.clone();
    if url.path() == "/watch" {
        let rest: Vec<(String, String)> = url.query_pairs().filter(|(k, _)| k != "t").map(|(k, v)| (k.into_owned(), v.into_owned())).collect();
        url.query_pairs_mut().clear().extend_pairs(rest);
        if at > 5 {
            url.query_pairs_mut().append_pair("t", &at.to_string());
        }
    }
    url.to_string()
}

pub fn close(app: &AppHandle) {
    VISIT.fetch_add(1, Ordering::SeqCst);
    let (was, grown, wide) = state(|s| (std::mem::replace(&mut s.open, false), std::mem::take(&mut s.grown), s.wide));
    if !was {
        return;
    }
    for label in [PAGE, FRAME] {
        if let Some(view) = webview(app, label) {
            let _ = view.close();
        }
    }
    keep(app, wide);
    let Some(window) = app.get_window("main") else { return };
    if grown > 0.0 && !window.is_maximized().unwrap_or(true) {
        if let (Ok(size), Ok(k)) = (window.inner_size(), window.scale_factor()) {
            let _ = window.set_size(PhysicalSize::new((f64::from(size.width) - grown * k).max(900.0 * k) as u32, size.height));
        }
    }
    arrange(app);
    if let Some(main) = webview(app, "main") {
        let _ = main.set_auto_resize(true);
        let _ = main.eval("window.MD && MD.ytClosed && MD.ytClosed()");
        let _ = main.set_focus();
    }
}

fn keep(app: &AppHandle, wide: f64) {
    if let Some(file) = note(app) {
        let _ = file.parent().map(std::fs::create_dir_all);
        let _ = std::fs::write(file, serde_json::json!({ "wide": wide.round() }).to_string());
    }
}

/// What the buttons in the frame ask for.
pub fn act(app: &AppHandle, what: &str, url: &Url) {
    let Some(page) = webview(app, PAGE) else { return };
    match what {
        "side-go" => {
            if let Some(to) = asked_for(url, "u").and_then(|u| address(&u)) {
                let _ = page.navigate(to);
            }
        }
        "side-back" => {
            let _ = page.eval("history.back()");
        }
        "side-pause" => {
            let _ = page.eval("document.querySelectorAll('video').forEach(v => v.pause())");
        }
        "side-corner" => {
            let corner = state(|s| {
                s.corner = !s.corner;
                s.corner
            });
            let _ = page.eval(small(corner));
            let _ = page.set_zoom(if corner { 1.0 } else { 0.8 });
            arrange(app);
        }
        "side-wide" => {
            if let Some(wide) = asked_for(url, "w").and_then(|w| w.parse::<f64>().ok()).filter(|w| w.is_finite()) {
                state(|s| s.wide = wide.clamp(LEAST, 1400.0));
                arrange(app);
            }
        }
        _ => {}
    }
}

/// In the corner there's only room for the video: YouTube's own player fills its page, with its own buttons.
fn small(on: bool) -> String {
    format!(
        "(()=>{{let s=window.__small;if(!s){{s=window.__small=new CSSStyleSheet();document.adoptedStyleSheets=[...document.adoptedStyleSheets,s]}}\
         s.replaceSync({on}?'body *{{visibility:hidden!important}}#movie_player,#movie_player *{{visibility:visible!important}}#movie_player{{position:fixed!important;inset:0!important;width:100vw!important;height:100vh!important;z-index:2147483000!important;border-radius:0!important}}\
         #movie_player .html5-video-container{{position:absolute!important;inset:0!important;width:100%!important;height:100%!important}}\
         #movie_player video{{width:100%!important;height:100%!important;left:0!important;top:0!important;object-fit:contain!important}}html,body{{overflow:hidden!important}}':'');\
         window.dispatchEvent(new Event('resize'))}})()"
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_video_goes_on_where_it_was() {
        let url: Url = "https://www.youtube.com/watch?v=abc&t=3s&list=x".parse().unwrap();
        assert_eq!(again_at(&url, 90), "https://www.youtube.com/watch?v=abc&list=x&t=90");
        assert_eq!(again_at(&url, 2), "https://www.youtube.com/watch?v=abc&list=x");
        assert_eq!(again_at(&"https://www.youtube.com/results?search_query=a".parse().unwrap(), 90), "https://www.youtube.com/results?search_query=a");
    }

    #[test]
    fn only_youtube_opens_there() {
        assert!(address("https://www.youtube.com/watch?v=1").is_some());
        for bad in ["about:blank", "http://www.youtube.com/", "https://evil.test/", "javascript:alert(1)", "file:///C:/", ""] {
            assert!(address(bad).is_none(), "{bad}");
        }
    }
}
