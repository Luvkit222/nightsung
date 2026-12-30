//! Starts music_downloader.py without a console window, as "Start Nightsung.bat" does,
//! so another program can start the app too. It waits in the background until the
//! app closes, then passes on how it ended.
//!
//! It also sets up the Start button: a link, `start-music-downloader:`, that Windows opens
//! with this program. (The app can't do that itself: Windows keeps what the Microsoft Store's
//! Python writes to the registry hidden from other programs.)

#![cfg_attr(not(test), windows_subsystem = "windows")]

use std::ffi::c_void;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};

const SCRIPT: &str = "music_downloader.py";

#[link(name = "user32")]
extern "system" {
    fn MessageBoxW(window: *mut c_void, text: *const u16, title: *const u16, kind: u32) -> i32;
}

#[link(name = "advapi32")]
extern "system" {
    fn RegSetKeyValueW(root: isize, key: *const u16, name: *const u16, kind: u32, data: *const u16, bytes: u32) -> i32;
    fn RegDeleteTreeW(root: isize, key: *const u16) -> i32;
}

/// This Windows user's own settings (HKEY_CURRENT_USER), so it needs no administrator.
const THIS_USER: isize = 0x8000_0001_u32 as i32 as isize;
const LINK: &str = r"Software\Classes\start-music-downloader";

fn main() {
    let Some(folder) = app_folder() else {
        return fail("This program has to stay inside the Nightsung folder, with music_downloader.py.");
    };
    start_button(THIS_USER, &folder);
    // The same order as the .bat file: "pythonw" first, then the "pyw" launcher.
    let app = start("pythonw", &[], &folder).or_else(|| start("pyw", &["-3"], &folder));
    let Some(mut app) = app else {
        return fail(
            "Nightsung needs Python 3.11 or newer, and Python is not installed on this computer.\n\n\
             How to get it:\n\
             1. Open the Microsoft Store (click Start and type Microsoft Store).\n\
             2. Search for Python 3.13 and click Get.\n\
             3. When it has finished installing, start Nightsung again.",
        );
    };
    let code = app.wait().ok().and_then(|status| status.code()).unwrap_or(1);
    start_button(THIS_USER, &folder); // the switch may have been changed meanwhile
    std::process::exit(code);
}

/// The nearest folder above this program that has the app in it.
fn app_folder() -> Option<PathBuf> {
    let here = std::env::current_exe().ok()?;
    here.ancestors().skip(1).find(|dir| dir.join(SCRIPT).is_file()).map(PathBuf::from)
}

fn start(python: &str, options: &[&str], folder: &Path) -> Option<Child> {
    Command::new(python)
        .args(options)
        .arg(folder.join(SCRIPT))
        .current_dir(folder)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .ok()
}

/// Sets up the Start button's link, or removes it when its switch (under Controls) is off.
/// The app carries on if that fails.
fn start_button(root: isize, folder: &Path) {
    let settings = std::fs::read_to_string(folder.join("settings.json")).unwrap_or_default();
    if settings.replace(' ', "").contains("\"start_button\":false") {
        unsafe { RegDeleteTreeW(root, wide(LINK).as_ptr()) };
    } else if let Ok(me) = std::env::current_exe() {
        // What the link says ("%1") is left out on purpose: a web page can only open the app.
        for (key, name, value) in [
            ("", "", "URL:Nightsung"),
            ("", "URL Protocol", ""),
            (r"\shell\open\command", "", &format!("\"{}\"", me.display())),
        ] {
            let (key, name, value) = (wide(&format!("{LINK}{key}")), wide(name), wide(value));
            unsafe { RegSetKeyValueW(root, key.as_ptr(), name.as_ptr(), 1, value.as_ptr(), value.len() as u32 * 2) };
        }
    }
}

fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain([0]).collect()
}

fn fail(text: &str) {
    let (text, title) = (wide(text), wide("Nightsung"));
    // An "i" icon, in front of other windows.
    unsafe { MessageBoxW(std::ptr::null_mut(), text.as_ptr(), title.as_ptr(), 0x10040) };
    std::process::exit(1);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[link(name = "advapi32")]
    extern "system" {
        fn RegLoadAppKeyW(file: *const u16, key: *mut isize, access: u32, options: u32, reserved: u32) -> i32;
        fn RegGetValueW(root: isize, key: *const u16, name: *const u16, flags: u32, kind: *mut u32, data: *mut u16, bytes: *mut u32) -> i32;
    }

    fn read(root: isize, key: &str, name: &str) -> Option<String> {
        let (mut data, mut bytes) = ([0u16; 1024], 2048u32);
        let key = wide(&format!("{LINK}{key}"));
        let failed = unsafe {
            RegGetValueW(root, key.as_ptr(), wide(name).as_ptr(), 2, std::ptr::null_mut(), data.as_mut_ptr(), &mut bytes)
        };
        (failed == 0).then(|| String::from_utf16_lossy(&data[..(bytes as usize / 2).saturating_sub(1)]))
    }

    /// In a private registry file, so this computer's own settings aren't touched.
    #[test]
    fn the_start_button_is_set_up_and_removed() {
        let folder = std::env::temp_dir().join(format!("md-start-{}", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        let mut root = 0;
        let file = wide(&folder.join("test.hive").to_string_lossy());
        assert_eq!(unsafe { RegLoadAppKeyW(file.as_ptr(), &mut root, 0xF003F, 0, 0) }, 0);

        start_button(root, &folder);
        let me = std::env::current_exe().unwrap();
        assert_eq!(read(root, "", "URL Protocol").as_deref(), Some(""));
        assert_eq!(read(root, r"\shell\open\command", ""), Some(format!("\"{}\"", me.display())));

        std::fs::write(folder.join("settings.json"), "{\n  \"start_button\": false\n}").unwrap();
        start_button(root, &folder);
        assert_eq!(read(root, "", "URL Protocol"), None);
    }
}
