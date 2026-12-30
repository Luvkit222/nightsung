"""When the assistant's routine runs, and the task in Windows that wakes the PC for it."""

import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
TASK, OLD_TASKS = "Nightsung assistant", ("Music Downloader assistant", "Afterspin assistant")      # from when the app was called that
NO_WINDOW = 0x08000000


def clean(kept, jobs, normal):
    """A schedule with nothing odd in it. `jobs`: the ones there are; `normal`: the ones that are on to start with."""
    kept = kept if isinstance(kept, dict) else {}
    days = sorted({d for d in kept.get("days") or () if type(d) is int and 0 <= d < 7}) if isinstance(kept.get("days"), list) else []
    picked = kept.get("jobs")
    time = kept.get("time") if isinstance(kept.get("time"), str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", kept["time"]) else "03:00"
    return {"on": kept.get("on") is True, "days": days or list(range(7)), "time": time, "wake": kept.get("wake") is True,
            "jobs": [j for j in jobs if j in picked] if isinstance(picked, list) else [j for j in jobs if j in normal],
            "last": kept["last"] if type(kept.get("last")) in (int, float) else 0}


def _at(day, s):
    h, m = map(int, s["time"].split(":"))
    return datetime.datetime.combine(day, datetime.time(h, m))


def latest(s, now):
    """The last time it should have run, as a moment; or 0."""
    today = datetime.datetime.fromtimestamp(now)
    for back in range(8):
        at = _at(today.date() - datetime.timedelta(days=back), s)
        if at <= today and at.weekday() in s["days"]:
            return at.timestamp()
    return 0


def upcoming(s, now):
    """The next time it runs, as a moment; 0 when it's off."""
    if not s["on"]:
        return 0
    today = datetime.datetime.fromtimestamp(now)
    for ahead in range(9):
        at = _at(today.date() + datetime.timedelta(days=ahead), s)
        if at > today and at.weekday() in s["days"]:
            return at.timestamp()
    return 0


def due(s, now):
    return s["on"] and latest(s, now) > s["last"]


# --------------------------------------------------------------------------
# Waking the PC
# --------------------------------------------------------------------------

def wake_script(s, script):
    """What's asked of Windows: a task that wakes the PC and starts the app quietly; or that there's no such task."""
    gone = "Unregister-ScheduledTask -TaskName '%s' -Confirm:$false -ErrorAction SilentlyContinue;"
    old = "".join(gone % name for name in OLD_TASKS)
    if not (s["on"] and s["wake"]):
        return old + gone % TASK + " exit 0"
    quote = lambda t: "'" + str(t).replace("'", "''") + "'"
    exe = Path(sys.executable)
    quiet = exe.with_name("pythonw.exe")
    return (old + "$ErrorActionPreference='Stop';"
            "$a=New-ScheduledTaskAction -Execute %s -Argument %s -WorkingDirectory %s;"
            "$t=New-ScheduledTaskTrigger -Weekly -DaysOfWeek %s -At '%s';"
            "$s=New-ScheduledTaskSettingsSet -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero);"
            "Register-ScheduledTask -TaskName '%s' -Action $a -Trigger $t -Settings $s -Force | Out-Null" % (
                quote(quiet if quiet.exists() else exe), quote('"%s" --quiet' % script), quote(Path(script).parent),
                ",".join(DAYS[d] for d in s["days"]), s["time"], TASK))


def set_wake(s, script):
    """Ask Windows. "" or why it wouldn't."""
    if os.name != "nt" or os.environ.get("MD_NO_WINDOW") == "1":      # a test never changes Windows
        return ""
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", wake_script(s, script)],
                              capture_output=True, creationflags=NO_WINDOW, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return "Windows didn't answer. Try again."
    return "" if done.returncode == 0 else "Windows wouldn't set the wake-up. Everything else still works while the app is open."
