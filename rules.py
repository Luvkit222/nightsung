"""My rules: what you told the assistant to always or never do, and how each one is followed.

A rule is a plain sentence plus what it means to the app. The ones the app can follow itself
(leave an artist alone, put slowed versions in Singles...) are followed by code, every time, with
no AI. Any other is kept in mind when the assistant answers.
"""

import itertools
import re
import threading
import time
from pathlib import Path

import library_sorter
import organizer

KINDS = ("protect", "place", "genre", "no_new", "note")
MOST = 60


def _people(s):
    return _main(s) | organizer.artist_keys([s.get("artist") or ""]) - {""}


def _main(s):
    """Whose song it is, leaving out the guests on it."""
    return {organizer.simple(x) for x in (s.get("home"), s.get("artist")) if x} - {""}


def _free(file):
    """Not in a folder that's never touched."""
    parts = file.split("/")
    return not (len(parts) > 1 and library_sorter.skip_top_folder(parts[0])) and \
        "unreleased" not in (p.strip().casefold() for p in parts[:-1])


def _says(title, words):
    return bool(re.search(r"(?<!\w)%s(?!\w)" % re.escape(organizer.plain(words).casefold()), organizer.plain(title).casefold()))


class Rules:
    """`library()` is a library_sorter.Library; `saved()` is called when they change."""

    def __init__(self, rows, saved):
        self.saved, self.lock, self.rev = saved, threading.RLock(), 0
        self.rows = [r for r in rows if isinstance(r, dict) and r.get("id") and r.get("kind") in KINDS][:MOST]
        self.ids = itertools.count(max([int(r["id"][1:]) for r in self.rows if re.fullmatch(r"r\d+", str(r["id"]))] or [0]) + 1)

    # ---- the list -------------------------------------------------------------
    @staticmethod
    def check(given):
        """A rule as it's kept, or (None, why it can't be one)."""
        words = lambda k, n=100: re.sub(r"\s+", " ", str(given.get(k) or "")).strip()[:n]
        r = {"kind": given.get("kind"), "text": words("text", 240), **{k: words(k) for k in ("artist", "version", "genre", "title")}}
        r["to"] = given.get("to") if given.get("to") in library_sorter.TYPES else ""
        if r["kind"] not in KINDS:
            r["kind"] = "note"
        if r["kind"] in ("protect", "no_new", "genre") and not r["artist"]:
            r["kind"] = "note"
        if r["kind"] == "genre" and not r["genre"]:
            r["kind"] = "note"
        if r["kind"] == "place" and not (r["to"] and (r["artist"] or r["version"] or r["genre"] or r["title"])):
            r["kind"] = "note"
        if not r["text"]:
            r["text"] = sentence(r)
        return (r, "") if r["text"] else (None, "Say what the rule is first.")

    def add(self, given):
        r, why = self.check(given)
        if r is None:
            return None, why
        with self.lock:
            same = next((x for x in self.rows if x["kind"] == r["kind"] and all(x.get(k) == r[k] for k in ("artist", "version", "genre", "title"))
                         and (r["kind"] != "note" or x["text"].casefold() == r["text"].casefold())), None)
            if same:
                same.update(r)                # the same songs: the newer wish counts
                r = same
            elif len(self.rows) >= MOST:
                return None, "That's a lot of rules. Remove one first."
            else:
                r = dict(r, id="r%d" % next(self.ids), when=int(time.time()))
                self.rows.append(r)
            self.rev += 1
        self.saved()
        return r, ""

    def remove(self, ident):
        with self.lock:
            gone = next((r for r in self.rows if r["id"] == ident), None)
            if gone:
                self.rows.remove(gone)
                self.rev += 1
        if gone:
            self.saved()
        return gone

    def edit(self, ident, given):
        r, why = self.check(given)
        if r is None:
            return None, why
        with self.lock:
            old = next((x for x in self.rows if x["id"] == ident), None)
            if old is None:
                return None, "That rule isn't there any more."
            old.update(r)
            self.rev += 1
        self.saved()
        return old, ""

    def list(self):
        with self.lock:
            return [dict(r, how=how(r)) for r in self.rows]

    def of(self, kind):
        with self.lock:
            return [dict(r) for r in self.rows if r["kind"] == kind]

    # ---- following them ------------------------------------------------------------
    def protected(self, songs=()):
        """A test: is this file one of an artist's you said never to touch?"""
        names = {organizer.simple(r["artist"]) for r in self.of("protect")} - {""}
        if not names:
            return lambda file: False
        known = {s["file"] for s in songs if names & _people(s)}
        return lambda file: file in known or "/" in file and organizer.simple(file.split("/")[0]) in names

    def skips(self, artist):
        """Is this an artist whose new music you don't want?"""
        names = {organizer.simple(r["artist"]) for r in self.of("no_new")} - {""}
        return bool(names) and bool(names & ({organizer.simple(artist)} | organizer.artist_keys([artist])))

    @staticmethod
    def _fits(r, s):
        if r["artist"] and organizer.simple(r["artist"]) not in _main(s):
            return False
        if r["version"] and r["version"].casefold() != (s["version"] or "").casefold() and not _says(s["title"], r["version"]):
            return False
        if r["genre"] and r["genre"].casefold() not in (s["genre"] or "").casefold():
            return False
        return not r["title"] or _says(s["title"], r["title"])

    @staticmethod
    def _is_in(file, kind):
        return any(library_sorter.same_key(p) == library_sorter.same_key(kind) for p in file.split("/")[1:-1])

    def placed(self, songs):
        """The files that are where a rule wants them, so nothing else should move them."""
        rules = self.of("place")
        return {s["file"] for s in songs if rules and any(self._is_in(s["file"], r["to"]) and self._fits(r, s) for r in rules)}

    def work(self, songs, library, editable):
        """[(rule's id, {"file", "to" or "tags"})]: what has to change for the rules to be followed."""
        out, done, safe = [], set(), self.protected(songs)
        places, kinds = self.of("place"), self.of("genre")
        for s in songs:
            file = s["file"]
            if s.get("review") or s.get("locked") or not _free(file) or safe(file):
                continue
            if library.use_types:
                for r in places[::-1]:                  # the newest one first
                    if file not in done and self._fits(r, s):
                        done.add(file)
                        if not self._is_in(file, r["to"]):
                            to = self._to(library, s, r["to"])
                            if to and to != file:
                                out.append((r["id"], {"file": file, "to": to}))
                        break
            for r in kinds[::-1]:
                if organizer.simple(r["artist"]) in _main(s):
                    if (s["genre"] or "").casefold() != r["genre"].casefold() and editable(file):
                        out.append((r["id"], {"file": file, "tags": {"genre": r["genre"]}}))
                    break
        return out

    @staticmethod
    def _to(library, s, kind):
        """Where a song goes to be one of its artist's Singles (or EPs, or Albums)."""
        artist = s["home"] or s["artist"]
        album = s["title"] if kind == "Singles" else s["album"] or s["title"]
        if not artist or not album:
            return ""
        if library.usual:
            dest, _, loose = library.release_folder(library.artist_folder(artist), kind, album)
        else:
            dest, loose = library.folder_for(artist, kind, album, s.get("year") or "", s.get("genre") or "")
        base = library.inside(dest, loose).relative_to(library.root).as_posix()
        to = base + "/" + s["file"].rpartition("/")[2]
        # the folder it ends up in has to be one of that kind, or it'd be moved again and again
        return to if Rules._is_in(to, kind) and not (Path(library.root) / to).exists() else ""


def _which(r):
    what = " ".join(x for x in (r["version"].lower(), r["genre"], "songs") if x)
    return what + (" called “%s”" % r["title"] if r["title"] else "") + (" by %s" % r["artist"] if r["artist"] else "")


def sentence(r):
    """A rule in words, when nobody gave any."""
    return {"protect": "Never touch %s" % r["artist"], "no_new": "No new music from %s" % r["artist"],
            "genre": "%s is always %s" % (r["artist"], r["genre"]), "place": "Put %s in %s" % (_which(r), r["to"])}.get(r["kind"], "")


def how(r):
    """What the app does about it."""
    return {
        "protect": "I leave %s's songs and folders alone. You can still change one song yourself." % r["artist"],
        "no_new": "I don't list or download new music by %s." % r["artist"],
        "genre": "I set the genre of every %s song to %s." % (r["artist"], r["genre"]),
        "place": "I move %s into the artist's %s folder." % (_which(r), r["to"]),
        "note": "I keep this in mind when we talk."}[r["kind"]]
