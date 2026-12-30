"""Checks every artist in your library for releases that aren't complete.

With a big library this takes a while, so what's been found is written down as it goes: stop
it whenever you like, and it carries on from there. Nothing in the library is touched.
"""

import collections
import json
import threading
import time
import traceback
from pathlib import Path

import catalog
import organizer
import tempfile
from library_sorter import TYPES, real_folders

FRESH = 30 * 86400               # an artist checked within a month isn't asked about again


def artists(songs):
    """Your artists, the ones with the most songs first: [{"name", "albums", "titles"}]"""
    found = collections.defaultdict(list)
    for s in songs:
        if s["home"] and not s["review"] and not s["locked"]:
            found[s["home"]].append(s)
    out = []
    for name, mine in found.items():
        if organizer.simple(organizer.plain(name)) in ("variousartists", "unknownartist", "unknown", ""):
            continue
        albums = {catalog.release_key(s["album"]) for s in mine if s["album"]}
        for s in mine:
            inner = real_folders(s["file"].split("/")[:-1])
            if len(inner) > 1:
                albums.add(catalog.release_key(inner[-1]))
        out.append({"name": name, "albums": sorted(a for a in albums if a),
                    "titles": sorted({organizer.title_key(s["title"]) for s in mine}), "n": len(mine)})
    return sorted(out, key=lambda a: (-a["n"], a["name"].casefold()))


class Sweep:
    """`read(args, on_event)` reads Spotify; `owned()` says what's on this PC; `options()` gives kinds and sizes."""

    def __init__(self, folder, lock, changed, book, read, owned, options):
        self.store, self.lock, self.changed, self.book = Path(folder) / "sweep.json", lock, changed, book
        self.read, self.owned, self.options = read, owned, options
        self.status, self.step, self.error, self.run, self.at, self.total = "idle", "", "", 0, 0, 0
        self.stopping = False
        kept = organizer.Organizer._load(self.store)
        self.done = kept.get("done") if isinstance(kept.get("done"), dict) else {}
        self.lost = kept.get("lost") if isinstance(kept.get("lost"), list) else []
        self.releases = [r for r in kept.get("releases") or [] if isinstance(r, dict) and r.get("songs")]

    @property
    def busy(self):
        return self.status == "running"

    def snapshot(self):
        with self.lock:
            part = [r for r in self.releases if self._partial(r)]
            return {"status": self.status, "step": self.step, "error": self.error, "run": self.run, "at": self.at,
                    "total": self.total, "checked": len(self.done), "lost": len(self.lost), "count": len(part),
                    "songs": sum(len(r["missing"]) for r in part)}

    @staticmethod
    def _partial(r):
        return 0 < r["have"] < len(r["songs"])

    def save(self):
        with self.lock:
            data = {"done": dict(self.done), "lost": list(self.lost), "releases": list(self.releases)}
        organizer.Organizer._write(self.store, data)

    def rows(self, find=""):
        words = organizer.plain(find).casefold().split()
        with self.lock:
            rows = [{"id": r["id"], "artist": r["artist"], "name": r["name"], "kind": r["kind"], "year": r["year"],
                     "have": r["have"], "total": len(r["songs"]), "missing": [s["title"] for s in r["missing"]]}
                    for r in self.releases if self._partial(r)]
        rows = [r for r in rows if all(w in organizer.plain(r["artist"] + " " + r["name"]).casefold() for w in words)]
        rows.sort(key=lambda r: (r["artist"].casefold(), r["name"].casefold()))
        return {"rows": rows[:3000], "total": len(rows)}

    def wanted(self, ids):
        with self.lock:
            songs = [dict(s) for r in self.releases if r["id"] in ids for s in r["missing"]]
        return organizer.without_repeats(songs)

    def forget(self):
        with self.lock:
            if self.busy:
                return
            self.done, self.lost, self.releases, self.status, self.error = {}, [], [], "idle", ""
            self.run += 1
        self.save()
        self.changed()

    def start(self, kinds, again=False):
        kinds = [k for k in TYPES if k in kinds]
        if not kinds:
            return False, "Tick Albums, EPs or Singles first."
        if again:
            self.forget()
        with self.lock:
            if self.busy:
                return False, "It's already checking."
            self.status, self.step, self.error, self.stopping = "running", "Looking through your music…", "", False
        self.changed()
        threading.Thread(target=self._run, args=(kinds,), daemon=True).start()
        return True, ""

    def recheck(self):
        """Look at the music folder again, without asking Spotify again."""
        if self.releases and not self.busy:
            threading.Thread(target=self._count, args=(list(self.releases),), daemon=True).start()

    def _count(self, releases):
        owned = self.owned()
        for r in releases:
            missing = [s for s in r["songs"] if not owned.find(s)]
            with self.lock:
                r["missing"], r["have"] = missing, len(r["songs"]) - len(missing)
        with self.lock:
            self.run += 1
        self.save()
        self.changed()

    def _run(self, kinds):
        error = ""
        try:
            songs = self.book.songs or self.book.read() or []
            everyone = artists(songs)
            now = time.time()
            todo = [a for a in everyone if now - self.done.get(a["name"], 0) > FRESH]
            with self.lock:
                self.total, self.at = len(everyone), len(everyone) - len(todo)
                self.step = "Asking Spotify…"
            self.changed()
            owned, heard = self.owned(), [0]

            def on_event(event):
                name = event.get("at")
                if not name:
                    return
                heard[0] += 1
                fresh = []
                for r in event.get("releases") or []:
                    r["artist"] = name
                    r["songs"] = [dict(s, album=r["name"]) for s in r["songs"]]
                    r["missing"] = [s for s in r["songs"] if not owned.find(s)]
                    r["have"] = len(r["songs"]) - len(r["missing"])
                    fresh.append(r)
                with self.lock:
                    if not event.get("error"):
                        self.done[name] = int(time.time())
                        ids = {r["id"] for r in fresh}
                        self.releases = [r for r in self.releases if r["artist"] != name and r["id"] not in ids] + [
                            r for r in fresh if self._partial(r)]
                        self.lost = [n for n in self.lost if n != name] + ([] if event.get("found") else [name])
                    self.at += 1
                    self.step = "Checked %s" % name
                    self.run += 1
                if heard[0] % 10 == 0:
                    self.save()
                self.changed()

            job = dict(self.options(), kinds=kinds)
            stuck = 0
            while todo and not self.stopping and stuck < 3:      # the reader can give up half-way: carry on after it
                before = heard[0]
                with tempfile.TemporaryDirectory(prefix="MusicDownloader-", ignore_cleanup_errors=True) as temp:
                    path = Path(temp) / "artists.json"
                    path.write_text(json.dumps(dict(job, artists=todo[:100])), encoding="utf-8")
                    self.read(["--sweep", str(path)], on_event)
                n = heard[0] - before
                stuck = 0 if n else stuck + 1
                todo = todo[max(n, 1):]
            if stuck and not heard[0]:
                error = "Spotify couldn't be reached. Check your internet connection, then try again."
        except organizer._Plain as exc:
            error = str(exc)
        except Exception:
            traceback.print_exc()
            error = "Something unexpected went wrong. Click Check all again: it carries on from here."
        finally:
            self.save()
            with self.lock:
                self.status, self.error, self.step = "error" if error else "done", error, ""
                self.run += 1
            self.changed()
