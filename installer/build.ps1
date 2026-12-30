# Builds installer\out\Nightsung-Setup-<version>.exe and Nightsung-<version>.zip from the last commit. Both hold the same files.
# Only files saved in git go in (so no settings, playlists, logs or keys), plus the desktop window program, which is built here too.
param(
    [string[]]$Names = @()                          # only when check-window.ps1 asks for it: what to look for instead of the Windows user name
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$app = Split-Path -Parent $here
$stage = Join-Path $here "stage"
$zip = Join-Path $here "stage.zip"
$out = Join-Path $here "out"
# The build has a folder of its own, outside Temp (other programs may write there), and starts empty each time. So a program or
# a part from an earlier build is never packed. A short folder, because the linker stops at paths over 260 letters.
$build = Join-Path $env:LOCALAPPDATA "nightsung-build"
$window = Join-Path $build "release\Nightsung.exe"

# First of all, setups made earlier go to out\old: whatever stops this script, a setup in "out" is always the one it just made.
$past = Join-Path $out "old"
foreach ($file in @(Get-ChildItem $out -Filter "Nightsung-*" -File -ErrorAction SilentlyContinue)) {
    New-Item -ItemType Directory -Force $past | Out-Null
    Move-Item -Force -LiteralPath $file.FullName (Join-Path $past ("{0} (old, made {1:yyyy-MM-dd HH.mm.ss}){2}" -f $file.BaseName, $file.LastWriteTime, $file.Extension))
}

if (Test-Path (Join-Path $app "update_test_from.txt")) { throw "This copy of Nightsung has the test switch update_test_from.txt in it. Take that file out first, then run this again." }
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { throw "Inno Setup 6 is needed to build the setup." }
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) { throw "Rust is needed to build the window program (rustup.rs)." }

# The setup holds the last commit and the window program built from it: nothing else may be lying around.
function Confirm-Clean {
    $dirty = git -C $app status --porcelain --untracked-files=normal
    if ($LASTEXITCODE) { throw "The setup is built from the last commit, and git can't read this folder." }
    if ($dirty) { throw "Some changes aren't committed, and the setup is built from the last commit. Commit them first:`n$($dirty -join "`n")" }
    # Files that git skips (.gitignore) don't show above, but Tauri packs all of desktop\splash and uses tauri.windows.conf.json by itself.
    $hidden = @(git -C $app status --porcelain --ignored -- desktop) -notmatch "^!! desktop/(target|gen)/$"
    if ($LASTEXITCODE) { throw "The setup is built from the last commit, and git can't read the desktop folder." }
    if ($hidden) { throw "Git skips these, but they could end up in the window program. Take them out of the desktop folder first:`n$($hidden -join "`n")" }
    if (Test-Path (Join-Path $app "desktop\tauri.windows.conf.json")) { throw "desktop\tauri.windows.conf.json would quietly change the window program. Take that file out first, then run this again." }
}
function Clear-Build {
    $there = Get-Item -LiteralPath $build -Force -ErrorAction SilentlyContinue
    if (-not $there) { return }
    if ($there.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "The build folder (nightsung-build in %LOCALAPPDATA%) is a link to another place. Take that link away first, then run this again." }
    try { Remove-Item -Recurse -Force -LiteralPath $build }      # takes away a link inside it, and leaves what the link points to
    catch { throw "The build folder (nightsung-build in %LOCALAPPDATA%) can't be emptied. Close what uses it, then run this again. $($_.Exception.Message)" }
}
$commit = git -C $app rev-parse HEAD
Confirm-Clean
Clear-Build
New-Item -ItemType Directory $build | Out-Null

# The compiler writes the folder of every source file into the program, and those hold the Windows user name.
# --remap-path-prefix gives them a neutral name instead (the rustc book, "Remap source paths"). When more than one fits,
# the last one counts, so the widest folder comes first. The flags go in with CARGO_ENCODED_RUSTFLAGS: it has its own
# separator, so a folder name may hold spaces. The neutral names are words that nobody has as a user name.
$cargoHome = if ($env:CARGO_HOME) { $env:CARGO_HOME } else { Join-Path $env:USERPROFILE ".cargo" }
$flags = foreach ($pair in @($env:USERPROFILE, "/zzhome"), @($cargoHome, "/zzcargo"), @($app, "/zzapp"), @($build, "/zzbuild")) {
    "--remap-path-prefix=$($pair[0])=$($pair[1])"
    "--remap-path-prefix=$($pair[0].Replace('\', '/'))=$($pair[1])"
}
$settings = @{
    CARGO_ENCODED_RUSTFLAGS = $flags -join [char]0x1f
    CARGO_BUILD_BUILD_DIR   = $build
    CARGO_BUILD_TARGET      = $null                 # would put the program in another folder
    TAURI_CONFIG            = $null                 # would give the program another name (for a test)
}
$before = @{}
foreach ($name in $settings.Keys) {
    $before[$name] = [Environment]::GetEnvironmentVariable($name)
    [Environment]::SetEnvironmentVariable($name, $settings[$name])
}
Push-Location (Join-Path $app "desktop")
try {
    # tauri/custom-protocol is Tauri's own switch for a finished program (its build tool sets it too).
    # Without it, Tauri writes the project folder into the program as text, where the remapping can't reach it.
    # A virus scanner may hold a brand-new file for a moment, and cargo stops at that. The next go carries on where this one was.
    foreach ($go in 1..3) {
        cargo build --release --locked --features tauri/custom-protocol --target-dir $build
        $failed = $LASTEXITCODE
        if (-not $failed) { break }
        Start-Sleep 2
    }
} finally {
    Pop-Location
    foreach ($name in $before.Keys) { [Environment]::SetEnvironmentVariable($name, $before[$name]) }
}
if ($failed) { throw "The window program didn't build. The lines above say why." }
if (-not (Test-Path $window)) { throw "The build ended well, but its window program isn't in the usual place. A cargo setting on this PC (build.target) may put it somewhere else." }

# The build takes minutes: a change in that time could be in the program and not in the rest, or the other way round.
if ((git -C $app rev-parse HEAD) -ne $commit) { throw "There is a new commit since the build started, so the window program may not fit it. Run this again." }
Confirm-Clean

$want = (Get-Content (Join-Path $app "version.txt") -Raw).Trim()
$has = (Get-Item $window).VersionInfo.FileVersion
if ($has -notlike "$want*") { throw "The window program says version $has, but version.txt says $want. Make them the same (desktop\Cargo.toml and desktop\tauri.conf.json), then run this again." }

try {
    if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
    New-Item -ItemType Directory $stage | Out-Null
    git -C $app archive --format=zip -o $zip $commit
    Expand-Archive $zip $stage

    # Things only needed to build the app, not to run it. The in-app update skips the same files: keep DEV_ONLY in _finish_update.py the same.
    $devOnly = "installer", "src", "docs", ".github", "Cargo.toml", "Cargo.lock", ".gitignore", "test_auto_sort.py", "Test auto-sort.bat",
               "desktop\src", "desktop\Cargo.toml", "desktop\Cargo.lock", "desktop\build.rs", "desktop\capabilities",
               "desktop\tauri.conf.json", "desktop\splash"
    foreach ($p in $devOnly) {
        $full = Join-Path $stage $p
        if (Test-Path $full) { Remove-Item -Recurse -Force $full }
    }
    if (Test-Path (Join-Path $stage "update_test_from.txt")) { throw "update_test_from.txt is a test switch and must never go into a setup file." }
    $dest = $stage                                               # beside the app's other files, where people find it
    Copy-Item $window $dest

    # The last look, at the very files that go in: no user name and no folder of this PC. The window program also has its real name and no test switch.
    $look = Join-Path $here "check-window.ps1"
    $known = @{ Folders = $app, $cargoHome, $build }
    if ($Names) { $known.Names = $Names }
    & $look -File (Join-Path $dest "Nightsung.exe") @known
    foreach ($file in Get-ChildItem -LiteralPath $stage -Recurse -File -Force) { & $look -File $file.FullName -PackedAs $file.FullName.Substring($stage.Length + 1) @known }

    $version = (Get-Content (Join-Path $stage "version.txt") -Raw).Trim()
    $setup = Join-Path $out "Nightsung-Setup-$version.exe"
    & $iscc "/DAppVersion=$version" (Join-Path $here "nightsung.iss")
    if ($LASTEXITCODE) {
        if (Test-Path $setup) { Remove-Item -Force $setup }     # half a setup is no setup
        throw "The setup didn't build."
    }

    # The same files as a zip, for who would rather not install anything: one folder, and a note on how to start.
    $note = "Nightsung $version", "",
            "1. Unpack this whole folder first: right-click the zip and choose Extract All. Keep everything together.",
            "2. Double-click Nightsung.",
            "3. Does it say that Python is missing? Open the Microsoft Store, search for Python 3.13 and click Get. Then open Nightsung again.", "",
            "Windows may warn you the first time, because this program isn't signed. Got it from https://github.com/Luvkit222/nightsung ?",
            "Then choose More info, and Run anyway.", "",
            "Your settings, playlists and likes are kept in this folder. To remove Nightsung, delete the folder. Your music stays."
    [IO.File]::WriteAllLines((Join-Path $stage "Start here.txt"), $note)
    $pack = Join-Path $out "Nightsung-$version.zip"
    # Every file gets the time of the commit, in UTC: a zip holds no time zone, and this PC's own clock says something about who made it.
    $when = [DateTimeOffset]::FromUnixTimeSeconds([long](git -C $app log -1 --format=%ct $commit))
    Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
    $half = "$pack.part"
    if (Test-Path $half) { Remove-Item -Force $half }
    $made = [IO.Compression.ZipFile]::Open($half, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($file in Get-ChildItem -LiteralPath $stage -Recurse -File -Force | Sort-Object FullName) {
            $entry = $made.CreateEntry("Nightsung/" + $file.FullName.Substring($stage.Length + 1).Replace('\', '/'), [IO.Compression.CompressionLevel]::Optimal)
            $entry.LastWriteTime = $when
            $from = $file.OpenRead(); $to = $entry.Open()
            try { $from.CopyTo($to) } finally { $to.Dispose(); $from.Dispose() }
        }
    } finally { $made.Dispose() }
    Move-Item -Force -LiteralPath $half $pack
} finally {
    foreach ($left in $zip, $stage) { if (Test-Path $left) { Remove-Item -Recurse -Force $left } }
}
Get-Item $setup, $pack
try { Clear-Build }                                             # over a gigabyte
catch { Write-Warning "The setup is good. Only the build folder (nightsung-build in %LOCALAPPDATA%) couldn't be emptied; the next build tries that again. $($_.Exception.Message)" }
