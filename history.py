"""How your library has been getting on: one line a day, and how many songs were added each week."""

import datetime
import os
import time
from pathlib import Path

import organizer

DAYS, WEEKS = 400, 12


class History:
    """`library()` is the music folder: each one has its own past."""

    def __init__(self, folder, library):
        self.store, self.library = Path(folder) / "health.json", library
        kept = organizer.Organizer._load(self.store).get("folders")
        self.folders = kept if isinstance(kept, dict) else {}
        self.weeks, self.weeks_for = None, None

    @property
    def days(self):
        return self.folders.setdefault(str(self.library()), {})

    def note(self, report):
        """Remember today. `report` is what the Health page shows."""
        if report.get("overall") is None or not report.get("songs"):
            return
        today = time.strftime("%Y-%m-%d")
        new = {"overall": report["overall"], "songs": report["songs"],
               "rows": {r["id"]: r["percent"] for r in report["rows"] if r.get("percent") is not None}}
        if self.days.get(today) == new:
            return
        self.days[today] = new
        for old in sorted(self.days)[:-DAYS]:
            del self.days[old]
        organizer.Organizer._write(self.store, {"folders": self.folders})

    @property
    def noted_today(self):
        return time.strftime("%Y-%m-%d") in self.days

    def past(self):
        """[{"day", "overall", "songs"}], oldest first."""
        return [{"day": d, "overall": v["overall"], "songs": v["songs"]} for d, v in sorted(self.days.items())]

    def then(self):
        """What to compare today with: a week ago, or the oldest day there is."""
        before = [d for d in sorted(self.days) if d < time.strftime("%Y-%m-%d")]
        if not before:
            return None
        week = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
        at = next((d for d in reversed(before) if d <= week), before[0])
        return dict(self.days[at], day=at)

    def added(self, root, songs, run):
        """Songs added in each of the last weeks, going by when their files were made."""
        now_for = (str(root), run, time.strftime("%Y-%m-%d"))
        if self.weeks_for == now_for:
            return self.weeks
        today = datetime.date.today()
        monday = today - datetime.timedelta(days=today.weekday())
        starts = [monday - datetime.timedelta(days=7 * i) for i in range(WEEKS - 1, -1, -1)]
        counts = [0] * WEEKS
        for s in songs:
            try:
                made = datetime.date.fromtimestamp(os.stat(Path(root) / s["file"]).st_ctime)
            except (OSError, ValueError, OverflowError):
                continue
            at = (made - starts[0]).days // 7
            if 0 <= at < WEEKS:
                counts[at] += 1
        self.weeks = [{"week": d.isoformat(), "n": n} for d, n in zip(starts, counts)]
        self.weeks_for = now_for
        return self.weeks


def tidied(rounds):
    """What's been tidied up so far, from the list of changes that can be undone."""
    out = {"moved": 0, "named": 0, "details": 0, "covers": 0}
    for r in rounds:
        for c in r.get("changes") or []:
            if c.get("side"):
                continue
            if "cover_was" in c:
                out["covers"] += 1
            elif "tags_was" in c or "was" in c:
                out["details"] += 1
            elif "from" in c:
                out["moved" if c["from"].rpartition("/")[0] != c["to"].rpartition("/")[0] else "named"] += 1
    return out
