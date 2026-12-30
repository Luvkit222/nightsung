@echo off
rem Starts Nightsung without leaving a console window open.
setlocal
cd /d "%~dp0"

rem The starter also makes the Start button on the app's screen work. (The second name is the one it had before.)
for %%n in (nightsung-starter music-downloader) do if exist "%~dp0target\release\%%n.exe" (
    start "" "%~dp0target\release\%%n.exe"
    exit /b 0
)

rem Prefer "pythonw" (same Python as the "python" command), then the "pyw" launcher.
where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "%~dp0music_downloader.py"
    exit /b 0
)
where pyw >nul 2>nul
if not errorlevel 1 (
    start "" pyw -3 "%~dp0music_downloader.py"
    exit /b 0
)

rem No Python found: show a plain message. (One that's too old says so itself, in the first lines of music_downloader.py.)
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "Add-Type -AssemblyName System.Windows.Forms; [void][System.Windows.Forms.MessageBox]::Show('Nightsung needs Python 3.11 or newer, and Python is not installed on this computer.' + [Environment]::NewLine + [Environment]::NewLine + 'How to get it:' + [Environment]::NewLine + '1. Open the Microsoft Store (click Start and type Microsoft Store).' + [Environment]::NewLine + '2. Search for Python 3.13 and click Get. Or get it from python.org/downloads.' + [Environment]::NewLine + '3. When it has finished installing, double-click this file again.', 'Nightsung', 'OK', 'Information')"
exit /b 1
