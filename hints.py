"""Likely copies of the songs that couldn't be downloaded, found ahead of time.

While nothing is downloading, each song in the Failed list is looked for on YouTube Music, YouTube,
SoundCloud and the Internet Archive. The best few are shown on the song. Nothing is downloaded
until you pick one.
"""

import re
import threading
import time
import traceback
from pathlib import Path

import copies
import organizer
import swapper

LOOK_AGAIN = 14 * 86400          # a song is looked for again after two weeks
MOST = 60                        # songs looked for each time the app is open
KEPT = 4                         # copies shown for each song
GOOD = 55                        # how well a copy must fit (copies.fit)
UNLIKE = re.compile(r"\b(cover|karaoke|instrumental|nightcore|8d|reaction|tutorial|mashup|piano|lesson|acapella|type beat|fan ?made|parody)\b", re.I)


def warning(title, artist, seconds, found):
    """What to watch out for with a copy, in a few words; "" when it looks right."""
    said = found.get("title") or ""
    if found.get("other"):
        return "This one is marked “%s”." % found["other"]
    if not found.get("version") and organizer.version_of(title):
        return "This looks like the ordinary version, not the %s one." % organizer.version_of(title).lower()
    odd = UNLIKE.search(said)
    if odd and not re.search(r"\b%s\b" % re.escape(odd.group(1)), title, re.I):
        word = odd.group(1).lower()
        return "Might be a cover by somebody else." if word == "cover" else "Might be a %s version." % word
    off = found["seconds"] - seconds if seconds and found.get("seconds") else 0
    if abs(off) > 12:
        long = "%d seconds" % abs(off) if abs(off) < 100 else "About %d minutes" % max(2, round(abs(off) / 60))
        return "%s %s than it should be." % (long, "longer" if off > 0 else "shorter")
    if artist and not copies.words(artist) & copies.words(said + " " + (found.get("by") or "")):
        return "It doesn't mention %s." % artist
    if not found.get("seconds"):
        return "It doesn't say how long it is."
    return ""


class Hints:
    def __init__(self, app, find, folder, can_look):
        """`find(title, artist, seconds)` looks online; `can_look()` says whether now is a good time."""
        self.app, self.find, self.can_look = app, find, can_look
        self.store, self.closing, self.looked = Path(folder) / "failed_hints.json", False, 0
        kept = organizer.Organizer._load(self.store).get("songs")
        self.kept = kept if isinstance(kept, dict) else {}
        self.now = ""                            # the song that's being looked for
        self.wait = threading.Event()

    def start(self):
        threading.Thread(target=self._work, daemon=True).start()

    def close(self):
        self.closing = True
        self.wait.set()

    def of(self, ident):
        """None: not looked for yet. []: nothing turned up."""
        kept = self.kept.get(ident)
        return kept.get("found") if isinstance(kept, dict) else None

    def forget(self, ident):
        """Look for this one again, first."""
        self.kept.pop(ident, None)
        self.looked = min(self.looked, MOST - 1)
        self.wait.set()

    def look(self, song):
        """The best few copies of one song."""
        artist = (song.get("artists") or [""])[0]
        out = []
        for f in self.find(song["title"], artist, song.get("seconds") or 0):
            if (f.get("fit") or 0) >= GOOD and len(out) < KEPT:
                out.append({"source": f["source"], "title": f["title"], "by": f["by"], "seconds": f["seconds"], "link": f["link"],
                            "off": f.get("off") or 0, "views": f.get("views") or "",
                            "warn": warning(song["title"], artist, song.get("seconds") or 0, f)})
        return sorted(out, key=lambda f: bool(f["warn"]))       # the ones with nothing wrong first

    def _next(self):
        now = time.time()
        for s in reversed(self.app.failed.pick()):
            kept = self.kept.get(s["id"])
            if not kept or now - (kept.get("when") or 0) > LOOK_AGAIN:
                return s
        return None

    def _work(self):
        self.wait.wait(20)
        while not self.closing:
            self.wait.clear()
            pause = 15
            try:
                song = self._next() if self.looked < MOST and self.can_look() else None
                if song:
                    pause = 3
                    self.looked += 1
                    self.now = song["id"]
                    self.app.changed()
                    try:
                        found = self.look(song)
                    except swapper.CantSwap:              # no internet, most likely
                        self.looked -= 1
                        found, pause = None, 300
                    finally:
                        self.now = ""
                    if found is not None:
                        here = {s["id"] for s in self.app.failed.pick()}
                        self.kept = {k: v for k, v in self.kept.items() if k in here}
                        self.kept[song["id"]] = {"when": int(time.time()), "found": found}
                        organizer.Organizer._write(self.store, {"songs": self.kept})
                    self.app.changed()
            except Exception:
                traceback.print_exc()
                pause = 120
            self.wait.wait(pause)
