//! The bar at the top of the window. Windows paints it in its own colour, whatever the app looks like. This gives it the
//! colour of the app's menu, and leaves out the small icon and name: the app shows both right below. The page says which
//! colour (titlebar.js). It needs Windows 11; Windows 10 keeps its own bar.

use std::sync::atomic::{AtomicIsize, Ordering};

use tauri::{Url, WebviewWindow};

/// The window's number at Windows. Kept, so nothing has to be asked of the window while it is busy opening an address.
static WINDOW: AtomicIsize = AtomicIsize::new(0);

/// "1a0f0f" as red, green and blue.
fn colour(text: &str) -> Option<[u8; 3]> {
    if text.len() != 6 || !text.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    let part = |at: usize| u8::from_str_radix(&text[at..at + 2], 16).ok();
    Some([part(0)?, part(2)?, part(4)?])
}

/// Dark enough for white buttons.
fn is_dark([r, g, b]: [u8; 3]) -> bool {
    u32::from(r) * 299 + u32::from(g) * 587 + u32::from(b) * 114 < 140_000
}

/// Once, when the window is there: the starting screen's own colour.
pub fn start(window: &WebviewWindow) {
    #[cfg(windows)]
    if let Ok(handle) = window.hwnd() {
        WINDOW.store(handle.0 as isize, Ordering::SeqCst);
    }
    let _ = window;
    paint([16, 16, 17]);
}

pub fn set(url: &Url) {
    if let Some(rgb) = url.query_pairs().find(|(name, _)| name == "c").and_then(|(_, value)| colour(&value)) {
        paint(rgb);
    }
}

#[cfg(windows)]
fn paint(rgb: [u8; 3]) {
    use std::ffi::c_void;

    #[link(name = "dwmapi")]
    extern "system" {
        fn DwmSetWindowAttribute(window: *mut c_void, what: u32, value: *const c_void, size: u32) -> i32;
    }
    #[link(name = "uxtheme")]
    extern "system" {
        fn SetWindowThemeAttribute(window: *mut c_void, kind: i32, value: *const c_void, size: u32) -> i32;
    }
    const DARK_BUTTONS: u32 = 20;
    const BORDER: u32 = 34;
    const BAR: u32 = 35;
    const TEXT: u32 = 36;

    let handle = WINDOW.load(Ordering::SeqCst) as *mut c_void;
    if handle.is_null() {
        return;
    }
    let give = |what: u32, value: u32| {
        // SAFETY: the window is ours (for one that has closed, Windows only says no), and each of these takes four bytes.
        unsafe { DwmSetWindowAttribute(handle, what, (&raw const value).cast(), 4) }
    };
    let as_windows = |[r, g, b]: [u8; 3]| u32::from(r) | u32::from(g) << 8 | u32::from(b) << 16;
    if give(BAR, as_windows(rgb)) != 0 {
        return; // Windows 10
    }
    let dark = is_dark(rgb);
    give(BORDER, as_windows(rgb));
    give(TEXT, if dark { 0x00F1_F1F1 } else { 0x0016_1616 });
    give(DARK_BUTTONS, u32::from(dark));
    let hide: [u32; 2] = [0b11, 0b11]; // no name, no icon: the taskbar keeps both
    // SAFETY: WTA_NONCLIENT (1) takes these two numbers, flags and mask.
    unsafe { SetWindowThemeAttribute(handle, 1, hide.as_ptr().cast(), 8) };
}

#[cfg(not(windows))]
fn paint(_rgb: [u8; 3]) {
    let _ = WINDOW.load(Ordering::SeqCst);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn colours() {
        assert_eq!(colour("1a0F0f"), Some([26, 15, 15]));
        for bad in ["", "fff", "1a0f0g", "+a0f0f", "1a0f0f0", "ééé"] {
            assert_eq!(colour(bad), None, "{bad}");
        }
        assert!(is_dark([26, 15, 15]) && !is_dark([238, 238, 235]));
    }
}
