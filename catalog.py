"""Which of an artist's albums, EPs and singles aren't complete on this PC.

Only looks: nothing on the PC is moved or changed.
"""

import os
import re
import threading
import time
import traceback
from pathlib import Path

import _finish_update
_finish_update.at_start()       # before anything else of the app: version 1.0.0's music_downloader.py doesn't do it, and loads this file first

import organizer
from library_sorter import EP_RE, FOLDERS, TYPES, skip_top_folder, real_folders

_NUMBER = re.compile(r"^(?:\d{1,2}-)?(\d{1,3}) ?[-.] ")


def kind_of(release, single_max=3, album_min=10):
    """Albums, EPs or Singles, by the same rules your downloads are sorted with."""
    n = release["total"]
    if n <= single_max:
        return "Singles"
    if n >= album_min:
        return "Albums"
    if release["type"] in ("EP", "SINGLE") or EP_RE.search(release["name"]):
        return "EPs"
    return "Albums"


def release_key(name):
    """"Album (Deluxe Edition)" = "Album - EP" = "album"."""
    name = organizer.plain(name)
    return organizer.simple(re.sub(r"\s*[(\[][^)\]]*[)\]]|\s+-\s+(?:single|ep)\s*$", "", name, flags=re.I)) or organizer.simple(name)


def gaps(root, stopped=lambda: False, style=FOLDERS[0][1]):
    """Artists whose releases skip track numbers, like 01, 02, 05: something's probably missing.

    Only looks at file names, so it's quick and needs no internet.
    """
    root, found = Path(root), {}
    at = [("{artist}" in p) for p in style.split("/")].index(True)
    for base, dirs, files in os.walk(root):
        if stopped():
            return []
        parts = Path(base).relative_to(root).parts
        if not parts:
            dirs[:] = [d for d in dirs if not skip_top_folder(d)]
        dirs[:] = [d for d in dirs if d.casefold() not in ("unreleased", "videos")]
        if len(parts) <= at or (len(parts) == at + 1 and "{album}" in style) or "Singles" in parts:
            continue
        numbers = {int(m.group(1)) for f in files if (m := _NUMBER.match(f))}
        if len(numbers) >= 2 and len(numbers) < max(numbers) <= 60:
            one = found.setdefault(parts[at], {"artist": parts[at], "missing": 0, "releases": []})
            one["missing"] += max(numbers) - len(numbers)
            one["releases"].append(real_folders(parts)[-1])
    return sorted(found.values(), key=lambda a: (-a["missing"], a["artist"].casefold()))


class Catalog:
    """`reader(who, kinds, on_event)` reads Spotify; `owned(root)` says what's on this PC."""

    def __init__(self, lock, changed, library, reader, owned, library_gone):
        self.lock, self.changed, self.library = lock, changed, library
        self.reader, self.owned, self.library_gone = reader, owned, library_gone
        self.status, self.step, self.error, self.run, self.when = "idle", "", "", 0, ""
        self.artist, self.others, self.kinds = {}, [], list(TYPES)
        self.releases, self.note, self.stopping = [], "", False
        self.gap_list, self.gap_status = [], "idle"
        self.style = lambda: FOLDERS[0][1]

    @property
    def busy(self):
        return self.status == "running"

    def snapshot(self):
        with self.lock:
            return {"status": self.status, "step": self.step, "error": self.error, "run": self.run,
                    "when": self.when, "artist": dict(self.artist), "others": list(self.others),
                    "kinds": list(self.kinds), "note": self.note,
                    "gaps": {"status": self.gap_status, "count": len(self.gap_list)},
                    "counts": {k: len(self._group(k)) for k in ("partial", "none", "complete")}}

    def _group(self, which):
        test = {"all": lambda r: True, "partial": lambda r: 0 < r["have"] < len(r["songs"]), "none": lambda r: not r["have"],
                "complete": lambda r: r["have"] >= len(r["songs"])}.get(which)
        return [r for r in self.releases if r["songs"] and test(r)] if test else []

    def rows(self, which):
        with self.lock:
            out = []
            for r in self._group(which):
                gone = {id(s) for s in r["missing"]}
                out.append({"id": r["id"], "name": r["name"], "kind": r["kind"], "year": r["year"], "have": r["have"],
                            "total": len(r["songs"]), "missing": [s["title"] for s in r["missing"]], "cover": r.get("cover") or "",
                            "songs": [[s["title"], id(s) not in gone] for s in r["songs"]]})
            return out

    def wanted(self, ids):
        """The missing songs of these releases, each once."""
        with self.lock:
            songs = [dict(s) for r in self.releases if r["id"] in ids for s in r["missing"]]
        return organizer.without_repeats(songs)

    def forget(self):
        with self.lock:
            if not self.busy:
                self.releases, self.artist, self.status, self.error, self.gap_list = [], {}, "idle", "", []
                self.gap_status = "idle"
        self.changed()

    def find_gaps(self):
        with self.lock:
            if self.gap_status == "running":
                return
            self.gap_status = "running"
        self.changed()

        def work():
            found = gaps(self.library(), lambda: self.stopping, self.style())
            with self.lock:
                self.gap_list, self.gap_status = found, "done"
            self.changed()
        threading.Thread(target=work, daemon=True).start()

    # ---- checking an artist ------------------------------------------------
    def start(self, who, kinds):
        who, kinds = who.strip(), [k for k in TYPES if k in kinds]
        if not who:
            return False, "Type an artist's name, or paste their Spotify link."
        if not kinds:
            return False, "Tick Albums, EPs or Singles first."
        with self.lock:
            if self.busy:
                return False, "It's already checking."
            self.status, self.step, self.error, self.kinds = "running", "Asking Spotify…", "", kinds
        self.changed()
        threading.Thread(target=self._run, args=(who, kinds), daemon=True).start()
        return True, ""

    def recheck(self):
        """Look at the music folder again, without asking Spotify again."""
        if self.releases and not self.busy and not self.stopping:
            threading.Thread(target=self._count, daemon=True).start()

    def _say(self, step):
        with self.lock:
            self.step = step
        self.changed()

    def _count(self):
        owned = self.owned(Path(self.library()))
        with self.lock:
            releases = list(self.releases)
        for r in releases:
            missing = [s for s in r["songs"] if not owned.find(s)]
            with self.lock:
                r["missing"], r["have"] = missing, len(r["songs"]) - len(missing)
        with self.lock:
            self.run += 1
            self.when = time.strftime("%I:%M %p").lstrip("0")
        self.changed()

    def _run(self, who, kinds):
        error, artist, others, releases, lists, problem = "", {}, [], [], {}, [""]
        unread = [0]

        def on_event(event):
            if event.get("artist"):
                artist.update(event["artist"])
                others.extend(event.get("others") or [])
                self._say("Reading %s's releases…" % artist["name"])
            elif "releases" in event:
                releases.extend(event["releases"])
                artist["listed"], artist["total"] = event.get("listed") or 0, event.get("total") or 0
            elif event.get("release"):
                lists[event["release"]] = event.get("songs") or []
                unread[0] += bool(event.get("error"))
                self._say("Reading release %d of %d…" % (len(lists), len(releases)))
            elif event.get("error"):
                problem[0] = str(event["error"])

        try:
            if not Path(self.library()).is_dir():
                raise LookupError(self.library_gone())
            self.reader(who, kinds, on_event)
            if self.stopping:
                return
            if not artist:
                raise LookupError("Spotify has no artist called “%s”. Try pasting the artist's Spotify link." % who[:80]
                                  if problem[0] == "no artist" else organizer.plain_problem(problem[0]).replace(
                                      "Compare", "Check"))
            for r in releases:
                r["songs"] = [dict(s, album=r["name"]) for s in lists.get(r["id"], ())]
                r["missing"], r["have"] = list(r["songs"]), 0
            note = []
            if artist.get("total", 0) > artist.get("listed", 0):
                note.append("Spotify says there are %d releases but only listed %d, so this may be cut short."
                            % (artist["total"], artist["listed"]))
            if unread[0] or len(lists) < len(releases):
                note.append("%d of the releases couldn't be read. Click Check again in a minute." % max(
                    unread[0], len(releases) - len(lists)))
            self._say("Looking through your music…")
            with self.lock:
                self.artist, self.others, self.releases = artist, others, releases
                self.note = " ".join(note)
            self._count()
        except LookupError as exc:
            error = str(exc.args[0]) if exc.args else "Something went wrong. Click Check again."
        except Exception:
            traceback.print_exc()
            error = "Something unexpected went wrong. Click Check again."
        finally:
            with self.lock:
                self.status, self.error, self.step = "error" if error else "done", error, ""
            self.changed()
