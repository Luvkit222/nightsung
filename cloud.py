"""SoundCloud next to the music on this PC: what's in somebody's likes or playlists that you don't have.

Reading a page changes nothing. Songs you choose come from Spotify when the very same song is there,
because that brings its cover and details, and straight from SoundCloud when it isn't.
"""

import re
import threading
import time
import traceback
import urllib.parse
import urllib.request
from pathlib import Path

import library_sorter
import organizer
import smart
import tagger

ASKS = ("missing", "ask", "both", "ignored", "locked")


def check_link(text):
    """(a clean link, "") or ("", why not)."""
    text = text.strip().strip("<>\"'")
    if not re.match(r"https?://", text, re.I):
        text = "https://" + text
    try:
        url = urllib.parse.urlparse(text)
        host = re.sub(r"^(?:www|m)\.", "", (url.hostname or "").lower())
    except ValueError:
        host = ""
    if host == "on.soundcloud.com" and re.fullmatch(r"/\w+/?", url.path):
        return "https://on.soundcloud.com" + url.path, ""
    if host != "soundcloud.com":
        return "", "That isn't a SoundCloud link. Open the likes, a playlist or a profile on SoundCloud, then copy its address."
    parts = [p for p in url.path.split("/") if p]
    if not parts or parts[0] in ("you", "discover", "search", "stream", "upload", "feed", "charts"):
        return "", "That address only works for you. Open your own profile on SoundCloud, then copy its address."
    if not all(re.fullmatch(r"[\w-]+", p) for p in parts):
        return "", "That isn't a SoundCloud link I can read."
    if len(parts) == 1:
        parts.append("likes")                      # a profile: the songs its owner likes
    out = "https://soundcloud.com/" + "/".join(parts[:4])
    secret = (urllib.parse.parse_qs(url.query).get("secret_token") or [""])[0]
    if re.fullmatch(r"s-\w+", secret) and secret not in parts:
        out += "/" + secret
    return out, ""


def names_of(f):
    """(title, [artists]) of a song on SoundCloud, where titles often say "Artist - Title"."""
    said = smart.clean(f["title"])
    by = re.sub(r"\s*-\s*topic$|vevo$", "", f.get("by") or "", flags=re.I).strip()
    people = [f["artist"].strip()] if (f.get("artist") or "").strip() else []
    parts = [p.strip() for p in re.split(r"\s+[-–—~]\s+", said, maxsplit=1)]
    title = said
    if len(parts) == 2 and all(parts):
        mine = organizer.artist_keys([by] + people)
        if organizer.artist_keys([parts[1]]) & mine and not organizer.artist_keys([parts[0]]) & mine:
            title, who = parts                     # "Title - Artist"
        elif organizer.version_of("x - " + parts[1]) and len(parts[1].split()) < 3 and organizer.title_key(parts[1]) != organizer.title_key(parts[0]):
            title, who = said, ""                  # "Title - Live"
        else:
            who, title = parts
        if who and not organizer.artist_keys(people) & organizer.artist_keys([who]):
            people.insert(0, who)
    if by and not organizer.artist_keys(people) & organizer.artist_keys([by]):
        people.append(by)
    return title or f["title"], people or ["Unknown artist"]


class Cloud:
    """`more` is the Extras: it finds songs on Spotify, runs copies.py, and files a song."""

    def __init__(self, app, more):
        self.app, self.more, self.lock, self.changed = app, more, app.lock, app.changed
        self.store = Path(app.book.folder) / "soundcloud.json"
        kept = organizer.Organizer._load(self.store)
        self.link = kept.get("link") if isinstance(kept.get("link"), str) else ""
        self.same = dict(kept.get("same") or {})
        self.different, self.ignored = set(kept.get("different") or []), dict(kept.get("ignored") or {})
        self.status, self.step, self.error, self.told, self.run, self.name, self.when = "idle", "", "", "", 0, "", ""
        self.at, self.total, self.stopping = 0, 0, False
        self.songs, self.files, self.result, self.notes = [], [], None, ""
        self.site = "SoundCloud"

    # ---- for the screen ------------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {"status": self.status, "step": self.step, "error": self.error, "told": self.told, "run": self.run, "name": self.name,
                    "link": self.link, "when": self.when, "at": self.at, "total": self.total, "notes": self.notes,
                    "counts": dict({k: len(self.result[k]) for k in ASKS}, all=len(self.songs)) if self.result else None}

    def rows(self, which, find=""):
        words = organizer.plain(find).casefold().split()
        with self.lock:
            rows = list((self.result or {}).get(which) or [])
        rows = [r for r in rows if all(w in organizer.plain(" ".join((r["title"], r["artist"], r.get("file") or ""))).casefold() for w in words)]
        return {"rows": rows[:2000], "total": len(rows)}

    def save(self):
        with self.lock:
            data = {"link": self.link, "same": self.same, "different": sorted(self.different), "ignored": self.ignored}
        organizer.Organizer._write(self.store, data)

    def forget(self):
        """Another music folder."""
        with self.lock:
            if self.status != "running":
                self.result, self.files, self.told, self.error = None, [], "", ""
                self.run += 1

    def _say(self, step, at=0, total=0):
        with self.lock:
            self.step, self.at, self.total = step, at, total
        self.changed()

    def _begin(self, step, work, *args):
        with self.lock:
            if self.status == "running":
                return False, "It's busy with %s already. Wait a moment." % self.site
            self.status, self.step, self.error, self.told, self.at, self.total, self.stopping = "running", step, "", "", 0, 0, False
            self.notes = ""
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
                self.run += 1
            self.changed()

        threading.Thread(target=go, daemon=True).start()
        return True, ""

    # ---- comparing ---------------------------------------------------------------
    def start(self, text):
        link, why = check_link(text)
        if not link:
            return False, why
        with self.lock:
            if self.status != "running":
                if link != self.link:
                    self.result = None
                self.link = link
        self.save()
        return self._begin("Reading SoundCloud…", self._read, link)

    def _read(self, link):
        got = {}

        def each(event):
            got.update(event)
            if "total" in event:
                self._say("Reading SoundCloud… %s songs" % format(event["total"], ","), event["p"], event["total"])

        self.more.copies({"do": "cloud", "link": link}, each)
        if "found" not in got:
            raise organizer._Plain(problem(got.get("error") or ""))
        if not got["found"]:
            raise organizer._Plain("There are no songs at that link, or they're private. On SoundCloud, make the list public first.")
        songs = []
        for f in got["found"]:
            title, people = names_of(f)
            songs.append({"id": f["id"], "title": title, "artists": people, "seconds": f["seconds"], "link": f["link"], "said": f["title"],
                          "by": f["by"], "locked": bool(f["locked"]), "art": f.get("art") or ""})
        notes = [x for x in ("%s no longer there." % songs_are(got["gone"]) if got.get("gone") else "",
                             "%d playlists among them weren't looked into. Paste a playlist's own link to check it." % got["skipped"] if got.get("skipped") else "") if x]
        files = self._files()
        with self.lock:
            self.songs, self.files, self.name, self.notes = songs, files, got.get("name") or "", " ".join(notes)
            self.when = time.strftime("%I:%M %p").lstrip("0")
        self._sort()

    def _files(self):
        root = Path(self.app.book.library())
        if not root.is_dir():
            raise organizer._Plain("Your music library folder can't be found. Plug in its drive first.")
        self._say("Looking through your music…")
        cleanup = self.app.cleanup
        files, cache, _ = organizer.scan(root, cleanup._cache(root), lambda n: self._say(
            "Looking through your music… %s songs so far" % format(n, ",")), lambda: self.stopping, full=True)
        if not self.stopping:
            cleanup._keep_cache(root, cache)
        return files

    def _sort(self):
        with self.lock:
            songs, files, same, different, ignored = self.songs, self.files, dict(self.same), set(self.different), set(self.ignored)
        found = organizer.compare(songs, files, same, different, self.app.option("versions"), self.app.option("length"))
        by = {s["id"]: s for s in songs}
        out = {k: [] for k in ASKS}
        out["both"], out["ask"] = found["both"], found["ask"]
        for r in found["ask"]:
            r["why"] = r["why"].replace("Spotify's", "the one on " + self.site)
        for r in found["missing"]:
            s = by[r["id"]]
            r.update(link=s["link"], said=s["said"], by=s["by"], locked=s["locked"])
            out["ignored" if r["id"] in ignored else "locked" if s["locked"] else "missing"].append(r)
        with self.lock:
            self.result = out
            self.run += 1
        self.changed()

    def recheck(self):
        """The music folder changed: look again without asking SoundCloud again."""
        if self.result is not None and self.status != "running":
            def work(told):
                files = self._files()
                with self.lock:
                    self.files, self.told = files, told
                self._sort()
            self._begin("Looking through your music…", work, self.told)

    def decide(self, ident, file, is_same):
        with self.lock:
            if is_same:
                self.same[ident] = file
                self.different.discard("%s|%s" % (ident, file))
            else:
                self.different.add("%s|%s" % (ident, file))
                self.same.pop(ident, None)
        self.save()
        if self.result is not None:
            self._sort()

    def ignore(self, ids, on):
        with self.lock:
            for r in (self.result or {}).get("missing" if on else "ignored") or []:
                if ids is None or r["id"] in ids:
                    if on:
                        self.ignored[r["id"]] = r["title"]
                    else:
                        self.ignored.pop(r["id"], None)
        self.save()
        if self.result is not None:
            self._sort()

    # ---- getting what's missing ------------------------------------------------------
    def get(self, ids):
        with self.lock:
            rows = [dict(r) for k in ("missing", "locked") for r in (self.result or {}).get(k) or []
                    if (k == "missing" if ids is None else r["id"] in ids)]
        if not rows:
            return False, "Nothing is missing."
        return self._begin("Looking on Spotify first…", self._get, rows)

    def _get(self, rows):
        queue, rest = [], []
        for at in range(0, len(rows), 50):
            self._say("Looking on Spotify first…", at, len(rows))
            part = rows[at:at + 50]
            found = {r["asked"]: r for r in self.more._on_spotify([{"artist": r["artists"][0], "title": r["title"]} for r in part])["rows"]}
            for r in part:
                hit = found.get(" - ".join((r["artists"][0], r["title"])))
                if hit and hit["sure"] and organizer.same_length(r, hit) and organizer.version_of(hit["title"]) == organizer.version_of(r["title"]):
                    queue.append(hit)
                elif not r["locked"]:
                    rest.append(r)
        told = []
        if queue:
            ok, msg = self.app.add_songs([{"id": h["id"], "title": h["title"], "artists": h["artists"], "seconds": h["seconds"]}
                                          for h in queue if not h["have"]], "Missing songs from SoundCloud", "You have them already.")
            told.append("%s found on Spotify%s" % (library_sorter.songs(len(queue)), ", and added to the queue." if ok else ". " + msg))
        done, why, live = 0, "", None
        if rest:                                        # they're in the Live sort too
            art = {s["id"]: s.get("art") or "" for s in self.songs}
            live = self.app.live_also("sc")
            live.found([{"id": r["id"], "title": r["title"], "artist": ", ".join(r["artists"]), "cover": art.get(r["id"], "").replace("-large.", "-t300x300.")} for r in rest])
        for i, r in enumerate(rest):
            if self.stopping:
                break
            live.step(r["id"], 0)
            self._say("Downloading “%s” from SoundCloud…" % r["title"], i, len(rest))
            try:
                self._one(r, live)
                done += 1
                with self.lock:
                    self.result["missing"] = [x for x in self.result["missing"] if x["id"] != r["id"]]
                    self.run += 1
            except Exception as exc:
                why = str(exc) if isinstance(exc, ValueError) else "Something went wrong."
                live.failed(r["id"], why)
                if not isinstance(exc, ValueError):
                    traceback.print_exc()
        if live:
            live.finish(self.stopping)
        if done:
            told.append("%s came straight from SoundCloud." % library_sorter.songs(done))
            self.app.book.look(again=True)
        if rest and done < len(rest):
            told.append("%d couldn't be downloaded%s" % (len(rest) - done, ": " + why if why else "."))
        unheard = len(rows) - len(queue) - len(rest)
        if unheard:
            told.append("%s only for people who pay SoundCloud, and not on Spotify." % songs_are(unheard))
        with self.lock:
            self.told = " ".join(told)

    def _one(self, r, live=None):
        put_in_library(self.app, self.more, dict(r, art=next((s["art"] for s in self.songs if s["id"] == r["id"]), "")), live)


def put_in_library(app, more, r, live=None):
    """Fetch one song {title, artists, seconds, link, art} from where it is, and file it. Returns its place."""
    root, swapper = Path(app.book.library()), more.swapper
    if not root.is_dir():
        raise ValueError(app._library_gone())
    source = swapper.clip(swapper.hear(r["link"]))
    made = source.with_name("cloud.mp3")
    if not swapper._ask({"do": "make", "file": str(source), "to": str(made)}).get("file"):
        raise ValueError("That one couldn't be turned into a music file.")
    artist = r["artists"][0]
    tagger.write(made, {"title": r["title"], "artist": ", ".join(r["artists"]), "albumartist": artist, "album": r["title"]})
    try:
        data = picture(r.get("art") or "")
        if data:
            tagger.set_cover(made, data)
    except (OSError, ValueError):
        pass                                        # it goes without
    more.fill_genre(made)
    library = library_sorter.Library(root, options=app.library_options())
    place = root / more.checkup._place(library, {"file": "x.mp3", "tags": [
        r["title"], [artist], r["seconds"], "", r["title"], artist, 1, 1, "", False, ""]}, set())
    new = not place.parent.exists()
    library._make_folder(place.parent)
    library._move(made, place)
    if live:
        live.landed(r["id"], place, root, new)
    return place


def picture(address):
    """A song's cover from the site it's on."""
    address = address.replace("-large.", "-t500x500.") if "sndcdn.com" in address else address
    if not re.match(r"https://(?:[\w-]+\.)*(?:sndcdn\.com|scdn\.co|spotifycdn\.com|dzcdn\.net|deezer\.com|mzstatic\.com|bcbits\.com|open-audio-validator\.com)/", address):
        return None
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"}), timeout=15) as reply:
        data = reply.read(5_000_000)
    return data if data[:4] == b"\x89PNG" or data[:2] == b"\xff\xd8" else None


def songs_are(n):
    return "1 song is" if n == 1 else "%d songs are" % n


def problem(text):
    if re.search(r"404|not found|unable to download json", text, re.I):
        return "SoundCloud says there's nothing at that link. It may be private: make it public, or copy its address again."
    if re.search(r"resolve|timed? ?out|unreachable|connection|getaddrinfo", text, re.I):
        return "SoundCloud couldn't be reached. Check your internet connection, then try again."
    return "SoundCloud didn't give a usable answer. Check the link, then try again in a minute."
