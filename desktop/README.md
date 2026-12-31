# The window

Nightsung runs in a window of its own: a small program in Rust, on top of [Tauri](https://tauri.app/). It's only a window. It starts `music_downloader.py`, shows "Starting Nightsung…" until that answers, and then shows the app's page. The real work is in the Python files one folder up.

- Opening it again brings the open window to the front.
- Links to other websites open in your normal browser. YouTube links open in a panel next to the app (`src\side.rs`), with cookies of its own.
- Closing the window doesn't stop a download: the app finishes it in the background and then closes by itself.
- The program finds the app by looking in the folders above it, so it has to stay inside Nightsung's folder.

## Build the setup and the zip

You need Windows, [Rust](https://rustup.rs/), [Inno Setup 6.7 or newer](https://jrsoftware.org/isdl.php), git and Python 3.11 or newer.

1. Commit your change. Both files are made from the last commit, never from what's lying around.
2. Run `installer\build.ps1` in PowerShell. It takes a few minutes and about 1.5 GB of free space.
3. The result is in `installer\out`: `Nightsung-Setup-<version>.exe` and `Nightsung-<version>.zip`, with the same files in them. Ones made earlier move to `installer\out\old`.

The script builds the window program from scratch, keeps your PC's folder names out of it, and looks through every file for your Windows user name. It stops with a plain sentence when something isn't right. Change nothing while it runs.

## Build only the window

```
cd desktop
cargo build --release
```

That gives `desktop\target\release\Nightsung.exe`. The app opens in it by itself from then on.

## Bring out a new version

1. Raise the number in `version.txt`, `desktop\Cargo.toml`, `desktop\Cargo.lock` and `desktop\tauri.conf.json`, write what's new in `CHANGELOG.md`, and commit.
2. Run the checks (`python test_auto_sort.py`), then build the setup and the zip.
3. Tag the commit with the same number, such as `v1.1.1`, and push the tag. **That's the moment it goes out:** installed copies look at the tags. Then add the two files to a release on GitHub.
