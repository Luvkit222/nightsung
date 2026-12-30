"""Songs an artist never put out: finds them online, files the ones you choose as "Song (Unreleased)",
and takes "(Unreleased)" off again once the song has come out.

It gathers what's on YouTube and SoundCloud under the artist's name, then crosses off everything
Spotify has and everything you have. What's left is a guess, so you listen first and choose.
"""

import json
import os
import re
import threading
import time
import traceback
from pathlib import Path

import library_sorter
import organizer
import tagger

MARK, FOUND = "@@COPY@@", "@@FIND@@"
NAMED = re.compile(r"\s*[(\[]\s*unreleased\s*[)\]]", re.I)
NOT_ONE = re.compile(r"\b(?:reaction|reacts?|reacting|review|type ?beat|mix(?:tape)?|megamix|playlist|compilation|full album|\d+ hours?|interview|tutorial|"
                     r"ranking|ranked|karaoke|cover|remix|mashup|slowed|sped|nightcore|8d|instrumental|podcast|documentary|top \d+|\d+ (?:songs|unreleased)|"
                     r"unreleased (?:songs|tracks|music|mix|album|compilation|collection)|every unreleased|all unreleased|best of|ai cover)\b", re.I)
LABELS = (("demo", re.compile(r"\b(?:demo|og version|original version|early version|rough|ruff)\b", re.I)), ("snippet", re.compile(r"\b(?:snippet|preview|teaser|clip|tease)\b", re.I)),
          ("live", re.compile(r"\b(?:live|concert|tour|festival|performing|performance|session)\b", re.I)))
LITTER = re.compile(r"\b(?:unreleased|leak(?:ed|s)?|demo|snippet|preview|teaser|og|cdq|hq|hd|4k|lq|official|audio|video|music|visuali[sz]er|lyrics?|full|song|track|new|free|download|prod\.?(?: by)?.*|"
                    r"best quality|extended|unheard|rare|lost|never released|not released|\d{4})\b", re.I)


def split(text):
    return [p.strip() for p in re.split(r"\s+[-–—|~•:]+\s*|:\s+|\s*\|\s*", re.sub(r"[(\[{][^)\]}]*[)\]}]", " ", text)) if p.strip()]


def whose(artist):
    """Matches "Nova Hale", and "Nova Hale x Someone" or "Someone & Nova Hale"."""
    who = re.escape(organizer.plain(artist))
    return re.compile(r"^(?:%s(?:\s*(?:[x×&+,]|and|ft\.?|feat\.?|with|w/)\s+.{1,40})?|.{1,40}\s(?:[x×&+,]|and|ft\.?|feat\.?|with|w/)\s+%s)$" % (who, who), re.I)


def clean(title, artist):
    """"nova hale - paper skies (unreleased) [prod. x]" -> "paper skies" """
    text = organizer.plain(title)
    quoted = re.search(r"[\"“']([^\"”']{2,60})[\"”']", text)
    if quoted:
        text = quoted.group(1)
    parts = split(text)
    mine = organizer.simple(artist)
    parts = [p for p in parts if organizer.simple(LITTER.sub(" ", p)) not in ("", mine) and not whose(artist).match(p)] or parts
    text = parts[0] if parts else text
    text = re.sub(r"^\s*%s\s*[-:']?\s*" % re.escape(artist), "", text, flags=re.I)
    text = re.sub(r"\b(?:feat|ft)\.?\s.*$", "", LITTER.sub(" ", text), flags=re.I)
    return re.sub(r"\s+", " ", re.sub(r"[#*_]+", " ", text)).strip(" -–|~.,:'\"“”!") if organizer.simple(text) != mine else ""


def sift(found, artist, official, owned):
    """The songs among `found` that Spotify doesn't have and you don't. `official`, `owned`: title keys."""
    mine, songs = organizer.simple(organizer.plain(artist)), {}
    for f in found:
        said = organizer.plain(f["title"])
        by = organizer.simple(organizer.plain(re.sub(r"\s*-\s*topic$|vevo$|official$|music$", "", f["by"], flags=re.I)))
        theirs = by == mine
        if NOT_ONE.search(said) or not 30 <= f["seconds"] <= 600 or re.search(r"-\s*topic$", f["by"], re.I):
            continue
        parts = split(said)
        if not theirs and not ((len(parts) > 1 and any(whose(artist).match(p) for p in parts) or re.search(r"\bby %s\b" % re.escape(organizer.plain(artist)), said, re.I))
                               and re.search(r"\b(?:unreleased|leak\w*|demo|snippet|unheard|live)\b", said, re.I)):
            continue
        title = clean(f["title"], artist)
        key = organizer.title_key(title)
        if len(key) < 2 or len(title) > 70 or key in official or key in owned or key == mine:
            continue
        label = next((name for name, test in LABELS if test.search(said)), "")
        if f["seconds"] < 75 and not label:
            label = "snippet"
        label = label or ("artist" if theirs else "unsure")
        copy = {"link": f["link"], "said": f["title"], "by": f["by"], "seconds": f["seconds"], "views": f["views"], "source": f["source"], "label": label, "theirs": theirs}
        songs.setdefault(key, {"title": title, "copies": []})["copies"].append(copy)
    rank = {"artist": 0, "demo": 1, "unsure": 2, "live": 3, "snippet": 4}
    out = []
    for s in songs.values():
        s["copies"].sort(key=lambda c: (rank[c["label"]], not c["theirs"], -c["seconds"]))
        out.append(dict(s["copies"][0], id=s["copies"][0]["link"], title=s["title"], copies=s["copies"][:6]))
    out.sort(key=lambda r: (rank[r["label"]], -len(r["copies"]), r["title"].casefold()))
    return out[:200]


class Unreleased:
    """`read(args, on_event)` reads Spotify; `run(script, args, on_line, started)` runs a program of this app."""

    def __init__(self, app, swapper, checkup, cleanup, read, run):
        self.app, self.book, self.lock, self.changed = app, app.book, app.lock, app.changed
        self.swapper, self.checkup, self.cleanup, self.read, self.run = swapper, checkup, cleanup, read, run
        self.status, self.step, self.told, self.error, self.n, self.artist = "idle", "", "", "", 0, ""
        self.rows, self.out, self.at, self.total, self.proc, self.stopping = [], [], 0, 0, None, False
        self.looked = 0.0

    def snapshot(self):
        with self.lock:
            return {"status": self.status, "step": self.step, "told": self.told, "error": self.error, "run": self.n, "artist": self.artist,
                    "count": len(self.rows), "out": len(self.out), "at": self.at, "total": self.total}

    def _begin(self, step, work, *args):
        with self.lock:
            if self.status == "running":
                return False, "It's busy. Wait a moment, then try again."
            self.status, self.step, self.told, self.error, self.at, self.total, self.stopping = "running", step, "", "", 0, 0, False
        self.changed()

        def go():
            error = ""
            try:
                work(*args)
            except organizer._Plain as exc:
                error = str(exc)
            except Exception:
                traceback.print_exc()
                error = "Something unexpected went wrong. Try again."
            with self.lock:
                self.status, self.step, self.error = "idle", "", error
                self.n += 1
            self.changed()

        threading.Thread(target=go, daemon=True).start()
        return True, ""

    def _say(self, step, at=0, total=0):
        with self.lock:
            self.step, self.at, self.total = step, at, total
        self.changed()

    def _ask(self, script, job, mark, each):
        path = Path(self.book.folder) / ("unreleased_%d.json" % (time.time() * 1000))
        path.write_text(json.dumps(job), encoding="utf-8")

        def on_line(line):
            if line.startswith(mark):
                try:
                    each(json.loads(line[len(mark):]))
                except ValueError:
                    pass

        try:
            self.run(script, [str(path)], on_line)
        finally:
            path.unlink(missing_ok=True)

    # ---- finding them ---------------------------------------------------------------
    def find(self, artist):
        artist = re.sub(r"\s+", " ", artist).strip()[:80]
        if not artist or artist.startswith("http"):
            return False, "Type the artist's name."
        return self._begin("Asking Spotify what %s has put out…" % artist, self._find, artist)

    def _find(self, artist):
        titles, got = set(), [False, ""]

        def on_event(event):
            if event.get("songs") is not None or event.get("release") or event.get("artist") or event.get("releases"):
                got[0] = True
            if event.get("error"):
                got[1] = event["error"]
            for s in event.get("songs") or []:
                titles.add(organizer.title_key(s["title"]))
            for r in event.get("releases") or []:
                titles.add(organizer.title_key(r.get("name") or ""))

        self.read(["--artist", artist, "Albums,EPs,Singles", "3", "10"], on_event)
        found = {}

        def each(event):
            for f in event.get("found") or []:
                found.setdefault(f["link"], f)

        self._say("Looking on YouTube and SoundCloud…")
        self._ask("copies.py", {"do": "unreleased", "artist": artist}, MARK, each)
        if not found:
            raise organizer._Plain("I couldn't find anything by %s on YouTube or SoundCloud. Check the spelling and your internet connection." % artist)
        songs = self.book.songs or self.book.read() or []
        mine = organizer.simple(artist)
        owned = {organizer.title_key(NAMED.sub("", s["title"])) for s in songs if mine in (organizer.simple(s["home"]), organizer.simple(s["artist"]))
                 or mine in organizer.simple(s["artist"])}
        rows = sift(found.values(), artist, titles, owned)
        with self.lock:
            self.rows, self.artist = rows, artist
            self.told = ("%s that might never have come out. Listen before you choose: fan titles are often wrong." % library_sorter.songs(len(rows)) if rows else
                         "Nothing turned up that isn't on Spotify or on this PC already.") + (
                             "" if got[0] else " Spotify couldn't be read this time, so some of these may be out already.")

    # ---- getting the ones you choose -------------------------------------------------
    def get(self, ids):
        with self.lock:
            rows = [dict(r) for r in self.rows if r["id"] in ids]
            artist = self.artist
        if not rows:
            return False, "Tick some songs first."
        return self._begin("Downloading…", self._get, rows, artist)

    def _get(self, rows, artist):
        root = Path(self.book.library())
        if not root.is_dir():
            raise organizer._Plain("Your music library folder can't be found. Plug in its drive first.")
        done, why = [], ""
        for i, r in enumerate(rows):
            if self.stopping:
                break
            self._say("Downloading “%s”…" % r["title"], i, len(rows))
            try:
                done.append(self._one(root, r, artist))
                with self.lock:
                    self.rows = [x for x in self.rows if x["id"] != r["id"]]
            except Exception as exc:
                why = str(exc) if isinstance(exc, ValueError) else "Something went wrong"
                if not isinstance(exc, ValueError):
                    traceback.print_exc()
        with self.lock:
            self.told = "%s filed%s." % (library_sorter.songs(len(done)), ", with “(Unreleased)” after the name" if done else "") + (
                " %d couldn't be: %s" % (len(rows) - len(done), why) if len(done) < len(rows) and why else "")
        if done:
            self.book.look(again=True)

    def _one(self, root, r, artist):
        source = self.swapper.clip(self.swapper.hear(r["link"]))
        made = source.with_name("unreleased.mp3")
        if not self.swapper._ask({"do": "make", "file": str(source), "to": str(made)}).get("file"):
            raise ValueError("That one couldn't be turned into a music file.")
        title = r["title"] + " (Unreleased)"
        tagger.write(made, {"title": title, "artist": artist, "albumartist": artist, "album": title})
        library = library_sorter.Library(root, options=self.app.library_options())
        place = root / self.checkup._place(library, {"file": "x.mp3", "tags": [title, [artist], r["seconds"], "", title, artist, 1, 1, "", False, ""]}, set())
        library._make_folder(place.parent)
        library._move(made, place)
        return place

    # ---- when one comes out ----------------------------------------------------------
    def check(self):
        """Has any "(Unreleased)" song of yours come out?"""
        songs = [s for s in self.book.songs or [] if NAMED.search(s["title"]) and not s["locked"] and s["artist"]]
        if not songs:
            with self.lock:
                self.out = []
            return True, ""
        return self._begin("Checking whether any have come out…", self._check, songs)

    def _check(self, songs):
        out = []

        def each(reply):
            s = songs[reply["id"]]
            title = NAMED.sub("", s["title"]).strip()
            for f in reply.get("found") or []:
                if organizer.title_key(f["title"]) == organizer.title_key(title) and organizer.artist_keys(f["artists"]) & organizer.artist_keys([s["artist"]]):
                    out.append({"id": s["file"], "file": s["file"], "title": s["title"], "artist": s["artist"], "now": title, "album": f.get("album") or "", "link": f["link"]})
                    return

        self._ask("songfinder.py", {"do": "spotify", "songs": [{"id": i, "query": "%s %s" % (s["artist"], NAMED.sub("", s["title"]))} for i, s in enumerate(songs)]}, FOUND, each)
        with self.lock:
            self.out, self.looked = out, time.time()

    def name_back(self, ids):
        """Take "(Unreleased)" off the ones that are out now. It can be undone."""
        with self.lock:
            rows = [r for r in self.out if ids is None or r["id"] in ids]
        work = []
        for r in rows:
            tags = {"title": r["now"]}
            song = self.book.find(r["file"])
            if song and NAMED.search(song["album"]):
                tags["album"] = NAMED.sub("", song["album"]).strip()
            stem, ext = os.path.splitext(r["file"])
            parts = [NAMED.sub("", p).strip() or p for p in stem.split("/")]
            work.append({"file": r["file"], "to": "/".join(parts) + ext, "tags": tags})
        if not work:
            return False, "Tick some songs first."
        ok, msg = self.cleanup.make(work, "Naming")
        if ok:
            with self.lock:
                self.out = [r for r in self.out if r not in rows]
                self.n += 1
        return ok, msg
