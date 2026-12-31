//! "Your album is ready": a Windows message with a Play button.

use std::io::Read;
use std::path::PathBuf;
use std::time::Duration;

use tauri::{AppHandle, Manager, Url};

/// What the page sent along: ?title=…&line=…&id=…&cover=/api/pic?…
struct Told {
    title: String,
    line: String,
    id: String,
    cover: String,
}

fn told(url: &Url) -> Option<Told> {
    let get = |name: &str, most: usize| -> String {
        url.query_pairs().find(|(k, _)| k == name).map(|(_, v)| v.chars().filter(|c| !c.is_control()).take(most).collect()).unwrap_or_default()
    };
    let told = Told { title: get("title", 80), line: get("line", 200), id: get("id", 12), cover: get("cover", 2000) };
    // the number goes into a line of script below, so it has to be just a number
    (!told.title.is_empty() && !told.id.is_empty() && told.id.bytes().all(|b| b.is_ascii_digit())).then_some(told)
}

/// The cover, through the engine (it keeps covers it has fetched). None: the message shows without one.
fn cover(app: &AppHandle, port: u16, address: &str) -> Option<PathBuf> {
    if !address.starts_with("/api/pic?") || address.contains([' ', '\r', '\n']) {
        return None;
    }
    let mut stream = std::net::TcpStream::connect_timeout(&crate::engine_addr(port), Duration::from_secs(1)).ok()?;
    stream.set_read_timeout(Some(Duration::from_secs(6))).ok()?;
    std::io::Write::write_all(&mut stream, format!("GET {address} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n").as_bytes()).ok()?;
    let mut data = Vec::new();
    stream.take(4 << 20).read_to_end(&mut data).ok()?;
    let start = data.windows(4).position(|w| w == b"\r\n\r\n")? + 4;
    let picture = &data[start..];
    let kind = if picture.starts_with(&[0xff, 0xd8]) {
        "jpg"
    } else if picture.starts_with(b"\x89PNG") {
        "png"
    } else {
        return None;
    };
    let file = app.path().app_local_data_dir().ok()?.join(format!("ready.{kind}"));
    std::fs::create_dir_all(file.parent()?).ok()?;
    std::fs::write(&file, picture).ok()?;
    Some(file)
}

/// Windows wants to know whose message it is: the app's name and icon, for this Windows user only.
#[cfg(windows)]
fn introduce(app: &AppHandle) -> Option<String> {
    let id = app.config().identifier.clone();
    let key = windows_registry::CURRENT_USER.create(format!(r"Software\Classes\AppUserModelId\{id}")).ok()?;
    key.set_string("DisplayName", "Nightsung").ok()?;
    let icon = crate::app_folder()?.join("desktop").join("icons").join("128x128.png");
    if icon.is_file() {
        let _ = key.set_string("IconUri", icon.to_string_lossy());
    }
    Some(id)
}

/// At the start, not with the first message: Windows drops a message from an app it has only just met.
pub fn hello(app: &AppHandle) {
    #[cfg(windows)]
    let _ = introduce(app);
    #[cfg(not(windows))]
    let _ = app;
}

#[cfg(windows)]
pub fn show(app: &AppHandle, port: u16, url: &Url) {
    use tauri_winrt_notification::{IconCrop, Toast};
    let (Some(told), Some(name)) = (told(url), introduce(app)) else { return };
    let mut toast = Toast::new(&name).title(&told.title).text1(&told.line).add_button("Play", "play").add_button("Show", "show");
    if let Some(picture) = cover(app, port, &told.cover) {
        toast = toast.icon(&picture, IconCrop::Square, "");
    }
    let (handle, id) = (app.clone(), told.id);
    let shown = toast
        .on_activated(move |what| {
            crate::focus_main(&handle);
            if let Some(main) = crate::side::webview(&handle, "main") {
                let _ = main.eval(match what.as_deref() {
                    Some("play") => format!("window.MD && MD.offers && MD.offers.play({id})"),
                    _ => "window.MD && MD.goTo && MD.goTo('download')".to_owned(),
                });
            }
            Ok(())
        })
        .show();
    if let Err(error) = shown {
        eprintln!("Windows message: {error}");
    }
}

#[cfg(not(windows))]
pub fn show(_app: &AppHandle, _port: u16, _url: &Url) {}

#[cfg(test)]
mod tests {
    use super::told;

    #[test]
    fn the_number_is_only_a_number() {
        let ask = |q: &str| told(&format!("http://127.0.0.1:5000/nightsung/toast?{q}").parse().unwrap());
        assert!(ask("title=Your+album+is+ready&line=x&id=12").is_some());
        assert!(ask("title=Hi&id=1);alert(1").is_none());
        assert!(ask("title=Hi").is_none());
        assert!(ask("id=3").is_none());
    }
}
