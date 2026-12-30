@echo off
rem Runs the auto-sort test with made-up files and shows pass or fail for each.
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if not errorlevel 1 (
    python -B "%~dp0test_auto_sort.py"
) else (
    py -3 -B "%~dp0test_auto_sort.py"
)
pause
