# Looks inside a finished window program, and stops with one plain sentence when it must not go into a setup file.
# build.ps1 runs this on the very file it packs, and on each other file of the setup (-PackedAs). By hand: installer\check-window.ps1 <the exe>
# The names it looks for are read from Windows when it runs. Never write one in here: this file is public.
param(
    [Parameter(Mandatory = $true)][string]$File,
    [string[]]$Folders = @(),                       # more folders of this PC that must not be in it
    [string[]]$Names = @([Environment]::UserName, (Split-Path -Leaf ([Environment]::GetFolderPath("UserProfile")))),
    [string]$PackedAs                               # any other file of the setup, by its name in there: only names and folders count
)
$ErrorActionPreference = "Stop"
$bytes = [IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $File).ProviderPath)

# A program holds text in more than one form: one byte a letter, UTF-8, and wide (two bytes a letter, from an even or an odd spot).
$wide = [Text.Encoding]::Unicode
$texts = @(
    [Text.Encoding]::Default.GetString($bytes)
    [Text.Encoding]::UTF8.GetString($bytes)
    $wide.GetString($bytes)
    if ($bytes.Length) { $wide.GetString($bytes, 1, $bytes.Length - 1) }
    "$PackedAs"                                     # the file's own name counts too
)
function Test-Holds([string]$pattern) {
    foreach ($text in $texts) { if ([regex]::IsMatch($text, $pattern, "IgnoreCase, CultureInvariant")) { return $true } }
    return $false
}

$what = if ($PackedAs) { "The file $PackedAs" } else { "The window program" }

# The user name counts as a word of its own: a short one can also sit inside an ordinary word of a library's word list.
# A name that every program holds as a word (like User) tells nothing about anyone, so only its folder counts, below.
$ordinary = "user", "admin", "administrator", "owner", "guest", "home", "test", "pc", "public", "default", "local", "desktop", "windows", "build", "cargo", "nightsung"
foreach ($name in $Names | Where-Object { $_ -and $_ -notin $ordinary } | Select-Object -Unique) {
    if (Test-Holds ("(?<![a-z0-9])" + [regex]::Escape($name) + "(?![a-z0-9])")) {
        throw "$what holds the Windows user name of this PC, so it can't go into a setup file. Is that name also an ordinary word? Then say what to look for instead, like your full name: installer\build.ps1 -Names ""Full Name"""
    }
}

# Any user folder, whoever's it is, and the folders it was built from. One slash or two, either way round.
$patterns = @("[\\/]Users[\\/]")
foreach ($folder in @([Environment]::GetFolderPath("UserProfile")) + $Folders) {
    $parts = @("$folder" -split "[\\/]+" | Where-Object { $_ })
    if ($parts.Count -gt 1) { $patterns += ($parts | ForEach-Object { [regex]::Escape($_) }) -join "[\\/]+" }
}
foreach ($pattern in $patterns) {
    if (Test-Holds $pattern) { throw "$what holds a folder of this PC, so it can't go into a setup file." }
}
if ($PackedAs) { return }

# A program built for a test has another name, so that it never wakes the real one: it must not go out by mistake.
if (Test-Holds "local(\.[a-z0-9\-]+)*?[.\-]test") { throw "The window program has a test name, so it can't go into a setup file." }
if (-not (Test-Holds "local\.musicdownloader\.desktop")) { throw "The window program doesn't have its real name (local.musicdownloader.desktop), so it can't go into a setup file." }
if (Test-Holds "update_test_from") { throw "The window program knows the test switch update_test_from.txt, so it can't go into a setup file." }
