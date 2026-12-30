"""Finds music on every site at once: Spotify, Apple Music, Deezer, YouTube Music, YouTube,
SoundCloud, Audius, hearthis.at and the Internet Archive.

The same song on several sites is one row. A song that's on Spotify is downloaded the usual way,
with its cover and details. Any other comes straight from the site it's on; one that only Apple
Music or Deezer knows is fetched from the best copy elsewhere. Nothing is downloaded until chosen.
"""

import itertools
import re
import threading
import traceback
import urllib.parse

import cloud
import copies
import hints
import library_sorter
import organizer

ORDER = [name for name, _ in copies.EVERYWHERE] + ["Bandcamp"]
KNOWN = ("Spotify", "Apple Music", "Deezer", "YouTube Music")         # these write names properly
HOSTS = ("deezer.com", "music.apple.com", "itunes.apple.com", "audius.co", "archive.org", "youtube.com", "music.youtube.com", "youtu.be",
         "soundcloud.com", "on.soundcloud.com", "hearthis.at")
KEPT = 1500


def is_link(text):
    return bool(re.match(r"\s*(?:https?://|www\.)\S+\s*$|\s*[\w-]+(?:\.[\w-]+)*\.(?:com|be|co|at|org)/\S+\s*$", text, re.I))


def check_link(text):
    """(a link I can read, "") or ("", why not)."""
    text = text.strip().strip("<>\"'")
    if not re.match(r"https?://", text, re.I):
        text = "https://" + text
    try:
        url = urllib.parse.urlparse(text)
        host = re.sub(r"^(?:www|m)\.", "", (url.hostname or "").lower())
    except ValueError:
        host = ""
    if host in ("open.spotify.com", "spotify.link"):
        return "", "That's a Spotify link. Paste it under Add music."
    if host in HOSTS or re.fullmatch(r"[\w-]+\.bandcamp\.com", host):
        return "https://%s%s%s" % (host, url.path, "?" + url.query if url.query else ""), ""
    return "", "I can read links from Spotify, YouTube, SoundCloud, Apple Music, Deezer, Bandcamp, Audius, hearthis.at and the Internet Archive."


def row_of(f):
    """One site's answer as a song: its real title and artists."""
    if f.get("artists"):
        title, people = f["title"], [a for a in f["artists"] if a]
    elif f["source"] in ("YouTube Music", "Internet Archive"):
        title, people = f["title"], [a.strip() for a in f["by"].split(", ") if a.strip()]
    else:
        title, people = cloud.names_of(f)
    return {"title": title, "artists": people or ["Unknown artist"], "album": f.get("album") or "", "seconds": f.get("seconds") or 0, "art": f.get("art") or "",
            "spotify": f.get("spotify") or "", "places": [{"source": f["source"], "link": f.get("link") or "", "said": f["title"], "by": f.get("by") or ""}]}


def same(a, b):
    if organizer.title_key(a["title"]) != organizer.title_key(b["title"]) or organizer.version_of(a["title"]) != organizer.version_of(b["title"]):
        return False
    if not organizer.artist_keys(a["artists"]) & organizer.artist_keys(b["artists"]):
        return False
    return not a["seconds"] or not b["seconds"] or abs(a["seconds"] - b["seconds"]) <= 6


def merge(found):
    """Every site's answers, the same song once."""
    rows = []
    for f in sorted(found, key=lambda f: ORDER.index(f["source"]) if f["source"] in ORDER else 99):
        if not f.get("title"):
            continue
        r = row_of(f)
        old = next((x for x in rows if same(x, r)), None)
        if old is None:
            rows.append(r)
            continue
        if r["places"][0]["source"] not in {p["source"] for p in old["places"]}:
            old["places"] += r["places"]
        for key in ("album", "seconds", "art", "spotify"):
            old[key] = old[key] or r[key]
    return rows


def score(query, r):
    """How well a song answers what was typed."""
    want, said = copies.words(query), copies.words(" ".join([r["title"]] + r["artists"] + [r["places"][0]["said"], r["album"]]))
    part = len(want & said) / len(want) if want else 0
    if part < .5:
        return 0
    points = 100 * part + 5 * min(5, len(r["places"])) + (8 if r["spotify"] else 0) - 2 * min(6, len(copies.words(r["title"]) - want))
    other = organizer.version_of(r["title"])
    if other and not copies.words(other) & want:
        points -= 18
    if hints.UNLIKE.search(r["title"]) and not hints.UNLIKE.search(query):
        points -= 22
    return points - (15 if r["seconds"] > 900 else 0)


def search_again(why):
    """Why a song didn't come. These songs have no Try again button: you search for them once more."""
    return re.sub(r"\b(?:click )?try again\b", lambda m: ("S" if m[0][0].isupper() else "s") + "earch for it again", why, flags=re.I)


class Finder:
    def __init__(self, app, more):
        self.app, self.more, self.lock, self.changed = app, more, app.lock, app.changed
        self.rows, self.numbers = {}, itertools.count(1)
        self.todo, self.now, self.done, self.total, self.told, self.n, self.trouble = [], "", 0, 0, "", 0, []
        self.alive, self.mine = False, {"landed": []}         # mine: its songs that are in the library now

    # ---- for the screen -------------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {"status": "running" if self.alive else "idle", "now": self.now, "done": self.done, "total": self.total, "told": self.told, "n": self.n,
                    "landed": len(self.mine["landed"])}

    def _keep(self, rows):
        """Remember songs that were found, so they can be asked for. What the page needs of each."""
        owned, out = self.app._owned(self.app.book.library()), []
        for r in rows:
            r = dict(r, id="f%d" % next(self.numbers))
            have = owned.find({"id": r["spotify"] or "-", "title": r["title"], "artists": r["artists"], "seconds": r["seconds"]})
            with self.lock:
                self.rows[r["id"]] = r
                for old in list(self.rows)[:-KEPT]:
                    del self.rows[old]
            out.append({"id": r["id"], "title": r["title"], "artists": r["artists"], "album": r["album"], "seconds": r["seconds"], "have": bool(have), "art": r["art"],
                        "spotify": bool(r["spotify"]), "sites": [p["source"] for p in r["places"]],
                        "hear": next((p["link"] for p in r["places"] if p["link"]), ""), "version": organizer.version_of(r["title"])})
        return out

    # ---- looking -----------------------------------------------------------------
    def _everywhere(self, queries):
        """What turned up for each query, and the sites that didn't answer."""
        found, silent = [[] for _ in queries], set()

        def each(event):
            if "q" in event:
                found[event["q"]] += event["rows"]
                if event.get("trouble"):
                    silent.add(event["site"])

        self.more.copies({"do": "everywhere", "queries": queries}, each)
        return found, sorted(silent, key=ORDER.index)

    def look(self, query):
        (found,), silent = self._everywhere([query])
        if not found and len(silent) == len(copies.EVERYWHERE):
            raise organizer._Plain("The music sites couldn't be reached. Check your internet connection, then try again.")
        rated = sorted(((score(query, r), r) for r in merge(found)), key=lambda x: -x[0])
        rows = [r for s, r in rated if s >= 45][:40]
        if not rows:
            raise organizer._Plain("Nothing that fits turned up anywhere. Check the spelling, or try fewer words.")
        return {"rows": self._keep(rows), "silent": silent, "name": ""}

    def read(self, text):
        link, why = check_link(text)
        if not link:
            raise organizer._Plain(why)
        got = {}
        self.more.copies({"do": "read", "link": link}, got.update)
        found = got.get("rows")
        if found is None and got.get("found") is not None:          # a SoundCloud list
            found = [dict(f, source="SoundCloud", album="", artists=[], by=f.get("artist") or f["by"]) for f in got["found"] if not f.get("locked")]
        if not found:
            raise organizer._Plain("There are no songs I can read at that link. If it's a private list, make it public first.")
        rows, seen = [], set()
        for f in found[:500]:
            r = row_of(f)
            key = r["places"][0]["link"] or (r["title"], r["artists"][0])
            if key not in seen:
                seen.add(key)
                rows.append(r)
        return {"rows": self._keep(rows), "silent": [], "name": got.get("name") or ""}

    def rescue(self, wanted):
        """Songs Spotify doesn't have, [{artist, title}]: the best answer from anywhere else for each, or None."""
        out = []
        for at in range(0, len(wanted), 6):
            part = wanted[at:at + 6]
            found, _ = self._everywhere([" ".join(x for x in (w.get("artist"), w["title"]) if x)[:150] for w in part])
            for w, answers in zip(part, found):
                fits = [r for r in merge(answers) if self._fits(w, r)]
                out.append(max(fits, key=lambda r: len(r["places"]), default=None))
        kept = iter(self._keep([r for r in out if r]))
        return [next(kept) if r else None for r in out]

    @staticmethod
    def _fits(w, r):
        if organizer.title_key(r["title"]) != organizer.title_key(w["title"]) or organizer.version_of(r["title"]) != organizer.version_of(w["title"]):
            return False
        if w.get("artist") and not organizer.artist_keys(r["artists"] + [p["by"] for p in r["places"]]) & organizer.artist_keys([w["artist"]]):
            return False
        return not hints.UNLIKE.search(r["places"][0]["said"]) or bool(hints.UNLIKE.search(w["title"]))

    # ---- getting -------------------------------------------------------------------
    def get(self, ids, name="Songs you picked"):
        with self.lock:
            rows = [self.rows[i] for i in ids if i in self.rows]
        if not rows:
            return False, "Tick some songs first. If the app was just restarted, look again."
        told, ok = [], False
        easy, hard = [r for r in rows if r["spotify"]], [r for r in rows if not r["spotify"]]
        if easy:
            ok, msg = self.app.add_songs([{"id": r["spotify"], "title": r["title"], "artists": r["artists"], "seconds": r["seconds"]} for r in easy], name, "You have them already.")
            told.append(msg)
        if hard:
            with self.lock:
                here = {r["id"] for r in self.todo}
                fresh = [r for r in hard if r["id"] not in here]
                if not self.alive:
                    self.done, self.total, self.trouble, self.mine, self.told = 0, 0, [], {"landed": []}, ""      # the last try's note is over
                self.todo += fresh
                self.total += len(fresh)
                start, self.alive = not self.alive, True
            if start:
                threading.Thread(target=self._work, daemon=True).start()
            told.append("%s on the way from other sites." % library_sorter.songs(len(hard)))
            ok = True
        self.changed()
        return ok, " ".join(told)

    def stop(self):
        with self.lock:
            self.total -= len(self.todo)
            self.todo = []
        self.changed()

    def _work(self):
        queued = 0
        while True:
            with self.lock:
                names = [r for r in self.todo if not r.get("asked") and not any(p["link"] for p in r["places"])]
            if names:
                queued += self._on_spotify(names)
            with self.lock:
                if not self.todo:
                    good, bad = self.done - len(self.trouble) - queued, self.trouble
                    self.alive, self.now = False, ""
                    self.told = " ".join(x for x in ("%s added to your library." % library_sorter.songs(good) if good else "",
                                                     "%s found on Spotify and added to the queue." % library_sorter.songs(queued) if queued else "",
                                                     "Couldn't get " + " ".join(bad[:3]) if bad else "") if x)
                    self.n += 1
                    break
                r = self.todo.pop(0)
                self.now = r["title"]
            self.changed()
            try:
                self._one(r)
            except Exception as exc:
                if not isinstance(exc, ValueError):
                    traceback.print_exc()
                with self.lock:
                    self.trouble.append("“%s”: %s" % (r["title"], search_again(str(exc)) if isinstance(exc, ValueError) else "something went wrong."))
            with self.lock:
                self.done += 1
        if good:
            self.app.book.look(again=True)
        self.changed()

    def _on_spotify(self, rows):
        """Songs only known by name: the ones Spotify has join the queue. How many."""
        with self.lock:
            for r in rows:
                r["asked"] = True
            self.now = rows[0]["title"]
        self.changed()
        try:
            found = {h["asked"]: h for h in self.more._on_spotify([{"artist": r["artists"][0], "title": r["title"]} for r in rows])["rows"]}
        except Exception:
            traceback.print_exc()
            return 0
        hits = []
        for r in rows:
            h = found.get(" - ".join((r["artists"][0], r["title"])))
            if h and h["sure"] and organizer.same_length(r, h) and organizer.version_of(h["title"]) == organizer.version_of(r["title"]):
                hits.append((r, h))
        if hits:
            self.app.add_songs([{"id": h["id"], "title": h["title"], "artists": h["artists"], "seconds": h["seconds"]} for _, h in hits], "Songs you picked")
            with self.lock:
                gone = {r["id"] for r, _ in hits}
                self.todo = [r for r in self.todo if r["id"] not in gone]
                self.done += len(gone)
        self.changed()
        return len(hits)

    def _one(self, r):
        link = next((p["link"] for p in r["places"] if p["link"]), "")
        if not link:                                  # only its name is known: the best copy of it anywhere
            found = [f for f in self.more.swapper.find(r["title"], r["artists"][0], r["seconds"])
                     if (f.get("fit") or 0) >= hints.GOOD and not hints.warning(r["title"], r["artists"][0], r["seconds"], f)]
            if not found:
                raise ValueError("no good copy turned up.")
            link = found[0]["link"]
        self.more.getting.landed(self.mine, cloud.put_in_library(self.app, self.more, dict(r, link=link)))
