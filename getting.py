"""What the Download page needs to know before and while music comes in.

    look     what's at a Spotify or SoundCloud link: its name, cover, songs, and which ones you have
    room     is the music folder there, and is there space left on its drive?
    files    the songs of one download that are in your library already, so they can be played
    picture  a cover by its address (or a Spotify song), through the app, so the page never asks other sites
"""

import collections
import json
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cloud
import finder
import library_sorter
import organizer
import scdl_get

SPOTIFY = re.compile(r"https://open\.spotify\.com/(track|album|playlist|artist)/([A-Za-z0-9]{10,40})$")
SMALL = "00001e02"                   # Spotify's 300 x 300 covers; 0000b273 is the 640 one
MP3, VIDEO = 24_000, 330_000         # about this many bytes a second of music, and of a 1080p video
TIGHT, FULL = 5_000_000_000, 700_000_000          # free space worth mentioning, and too little to go on
KEPT, PICTURES = 60, 300
LAND_EVERY = 15                      # seconds between adding new songs to the library list


def tidy_cover(address):
    """A cover's address on the one host that has them all, in a sensible size."""
    m = re.search(r"/image/(ab67616d)[0-9a-f]{8}([0-9a-f]{24})", address or "")
    if m:
        return "https://i.scdn.co/image/%s%s%s" % (m.group(1), SMALL, m.group(2))
    m = re.match(r"https://image-cdn-\w+\.spotifycdn\.com/image/([0-9a-f]+)$", address or "")
    return "https://i.scdn.co/image/" + m.group(1) if m else address or ""


def said_by(link):
    """What Spotify or SoundCloud say about a link at once, without signing in: {"name", "by", "cover"}."""
    site = "https://soundcloud.com/oembed?format=json&url=" if "soundcloud.com/" in link else "https://open.spotify.com/oembed?url="
    with urllib.request.urlopen(urllib.request.Request(site + urllib.parse.quote(link, safe=""), headers={"User-Agent": "Mozilla/5.0"}), timeout=10) as reply:
        got = json.loads(reply.read(200_000).decode("utf-8"))
    name, who, pic = (str(got.get(k) or "")[:500] for k in ("title", "author_name", "thumbnail_url"))
    if who and name.endswith(" by " + who):                                # SoundCloud says both in one line
        name = name[:-len(" by " + who)]
    return {"name": name[:200], "by": who[:200], "cover": "" if "placeholder" in pic else tidy_cover(pic)}


def drive_of(folder):
    m = re.match(r"([A-Za-z]:)", str(folder))
    return m.group(1).upper() if m else ""


def size(n):
    return "%.1f GB" % (n / 1e9) if n < 9.95e9 else "%d GB" % (n / 1e9)


class Getting:
    def __init__(self, app, more):
        self.app, self.more, self.lock = app, more, app.lock
        self.looked = collections.OrderedDict()           # link -> what's there
        self.pictures = collections.OrderedDict()         # address -> a cover (b"" when there is none)
        self.covers = {}                                  # Spotify song -> its cover's address
        self.reading = threading.Semaphore(2)
        self.room_at, self.room_is = 0.0, {}
        self.fresh, self.landed_at, self.landing = [], 0.0, False

    # ---- is there room? -----------------------------------------------------------
    def room(self):
        """The music folder: is it there, and how much space is left? Looked up every few seconds."""
        now = time.time()
        if now - self.room_at < 5 and self.room_is:
            return self.room_is
        folder = str(self.app.settings.get("save_folder") or "")
        out = {"drive": drive_of(folder), "free": None, "gone": False, "stop": "", "tight": False}
        try:
            root = Path(folder)
            place = next((p for p in (root, *root.parents) if p.is_dir()), None) if folder else Path.home()
            if place is None:
                out["gone"] = True
                out["stop"] = "The %s drive isn't plugged in" % out["drive"] if out["drive"] else "The music folder can't be found"
            else:
                out["free"] = shutil.disk_usage(place).free
                out["tight"] = out["free"] < TIGHT
                if out["free"] < FULL:
                    out["stop"] = "The %s drive is full" % (out["drive"] or "music")
        except OSError:
            pass                                          # can't tell: carry on as usual
        self.room_at, self.room_is = now, out
        return out

    def blocked(self):
        """Why downloads have to wait, or "". They carry on by themselves once it's solved."""
        return self.room()["stop"]

    def snapshot(self):
        return {"room": dict(self.room())}

    @staticmethod
    def needs(seconds, videos=False):
        return int(seconds * (MP3 + (VIDEO if videos else 0)))

    # ---- looking before you get -----------------------------------------------------
    def first(self, text):
        """Name and cover, straight away."""
        link = self._link(text)
        kept = self.looked.get(link)
        if kept:
            return {"name": kept["name"], "cover": kept["cover"], "by": kept.get("by") or ""}
        try:
            got = said_by(link)
        except (OSError, ValueError):
            return {"name": "", "cover": ""}
        return got

    def _link(self, text):
        kind, url, why = self.app.check_link(text)
        if kind:
            return url
        link = scdl_get.check_link(text)[0] if "soundcloud.com" in text.lower() else ""
        if not link:
            raise organizer._Plain(why or "I can't read that link.")
        return link

    def look(self, text):
        """Everything at a Spotify link, with the songs you have already."""
        link = self._link(text)
        m = SPOTIFY.match(link)
        if not m:
            return dict(self.first(link), link=link, kind="soundcloud", rows=[])
        with self.lock:
            kept = self.looked.get(link)
        if not kept or time.time() - kept["when"] > 600:
            kept = self._read(link, m.group(1))
        return self._told(kept)

    def several(self, links):
        """A few links at once: just the name and cover of each, in the same order. One that can't be read stays bare."""
        def one(text):
            try:
                link = self._link(text)
            except organizer._Plain:
                return {"asked": text, "name": "", "cover": "", "kind": ""}
            m = SPOTIFY.match(link)
            return dict(self.first(link), asked=text, link=link, kind=m.group(1) if m else "soundcloud")

        with ThreadPoolExecutor(6) as pool:
            return {"links": list(pool.map(one, list(dict.fromkeys(links))[:40]))}

    def _read(self, link, kind):
        got, songs = {}, []

        def heard(event):
            if "look" in event:
                got.update(event["look"])
            if "songs" in event:
                songs.extend(event["songs"])
            if "error" in event:
                got["error"] = event["error"]

        with self.reading:
            self.app._run_reader(["--look", link, str(self.app.option("single_max")), str(self.app.option("album_min"))], heard)
        if not got.get("name"):
            raise organizer._Plain("Spotify says there's nothing at that link. If it's a private playlist, make it public first." if re.search(r"404|not found", got.get("error") or "", re.I)
                                   else "Spotify didn't answer. You can still press Download, or look again in a moment.")
        kept = {"link": link, "kind": kind, "name": got["name"], "by": got.get("by") or "", "cover": tidy_cover(got.get("cover")), "said": got.get("said") or "",
                "year": got.get("year") or "", "total": got.get("total") or len(songs), "songs": songs, "releases": got.get("releases") or [], "when": time.time()}
        with self.lock:
            self.looked[link] = kept
            for old in list(self.looked)[:-KEPT]:
                del self.looked[old]
            for s in songs:
                if s.get("cover"):
                    self.covers[s["id"]] = tidy_cover(s["cover"])
        return kept

    def _told(self, kept):
        out = {k: kept[k] for k in ("link", "kind", "name", "by", "cover", "said", "year", "total")}
        if kept["kind"] == "artist":
            return dict(out, rows=[{"id": r["id"], "title": r["name"], "under": " · ".join(x for x in (r["kind"].rstrip("s") if r["kind"] != "Singles" else "Single", str(r["year"] or "")) if x),
                                    "total": r["total"], "cover": tidy_cover(r.get("cover"))} for r in kept["releases"]])
        root = Path(self.app.settings.get("save_folder") or ".")
        owned, rows = self.app._owned(root) if root.is_dir() else None, []
        seen = set()
        for s in kept["songs"]:
            if s["id"] in seen:
                continue
            seen.add(s["id"])
            rows.append({"id": s["id"], "title": s["title"], "artists": s["artists"], "seconds": s["seconds"], "have": bool(owned and owned.find(dict(s, album="")))})
        wanted = sum(r["seconds"] for r in rows if not r["have"])
        videos = self.app.option("videos")
        return dict(out, rows=rows, have=sum(r["have"] for r in rows), bytes=self.needs(wanted), video_bytes=self.needs(wanted, True) - self.needs(wanted), videos=videos)

    def some(self, link, ids):
        """Only the ticked ones of a list, or the ticked releases of an artist."""
        with self.lock:
            kept = self.looked.get(link)
        if not kept:
            return False, "Look at that link again first."
        wanted = set(ids)
        if kept["kind"] == "artist":
            links = ["https://open.spotify.com/album/" + r["id"] for r in kept["releases"] if r["id"] in wanted]
            got = self.app.add_links("\n".join(links), "")
            for r in kept["releases"]:
                self._dress("https://open.spotify.com/album/" + r["id"], r["name"], kept["name"], tidy_cover(r.get("cover")), r["total"])
            return bool(got["added"]), "%d %s added." % (got["added"], "release" if got["added"] == 1 else "releases") if got["added"] else "They're in the list already."
        songs = [{k: s[k] for k in ("id", "title", "artists", "seconds")} for s in kept["songs"] if s["id"] in wanted]
        return self.app.add_songs(songs, kept["name"], "Tick some songs first.", cover=kept["cover"], by=kept["by"])

    def _dress(self, url, name, by, cover, total=0):
        """Give a link that's waiting in the queue its name and cover."""
        with self.lock:
            for it in self.app.queue:
                if it["url"] == url and not it["cover"]:
                    it["cover"], it["by"], it["name"] = cover, by, it["name"] or name
                    it["expect"] = it["expect"] or total
        self.app.changed()

    def dress_later(self, urls):
        """Names and covers for links that were just added without a look."""
        def go():
            for url in urls:
                with self.lock:
                    kept = self.looked.get(url)
                if kept:
                    self._dress(url, kept["name"], kept["by"], kept["cover"], kept["total"] if kept["kind"] != "artist" else 0)
                    continue
                try:
                    got = said_by(url)
                except (OSError, ValueError):
                    continue
                self._dress(url, got["name"], got["by"], got["cover"])

        threading.Thread(target=go, daemon=True).start()

    # ---- the songs of one download ------------------------------------------------
    def songs(self, ident):
        """Every song of one download and how it went, for when its row is opened."""
        with self.lock:
            it = self.app._find(ident)
            if it is None:
                raise organizer._Plain("That download isn't in the list any more.")
            songs = {s["id"]: s for s in it["songs"]}         # what was asked for, and what's known of each by now
            for key, s in it["known"].items():
                songs[key] = {**songs.get(key, {}), **s}
            rows, one = list(songs.values()), it["cover"] if it["kind"] in ("album", "track") else ""
            failed = {s["id"]: s.get("why") or "" for s in self.app.failed.songs.values()}
            got, over = set(it["got"]), it["status"] not in ("waiting", "downloading")
            return {"rows": [{"id": s["id"], "title": s["title"], "artists": s.get("artists") or [], "seconds": s.get("seconds") or 0,
                              "album": s.get("album") or "", "by": s.get("by") or "", "cover": self.covers.get(s["id"]) or one,
                              "state": "done" if s["id"] in got else "failed" if s["id"] in failed and over else "", "why": failed.get(s["id"], "") if over else ""} for s in rows[:2000]]}

    def know_covers(self, releases, ids):
        """The covers of releases whose missing songs were just added, so the page can show them before the download starts."""
        with self.lock:
            for r in releases:
                if r["id"] in ids and r.get("cover"):
                    for s in r["missing"]:
                        self.covers.setdefault(s["id"], tidy_cover(r["cover"]))

    def files(self, ident):
        """Its songs that can be played: as they landed while more are coming, in the list's own order once it's over."""
        with self.lock:
            # 0: what came from SoundCloud, -1: what came from other sites
            it = self.more.scdl.mine if ident == 0 else self.more.finder.mine if ident == -1 else self.app._find(ident)
            files = list(it["landed"]) if it else []
            over = bool(it) and it.get("status") not in (None, "waiting", "downloading")
            place = {song: n for n, song in enumerate(it.get("known") or [s["id"] for s in it.get("songs") or []])} if over else {}
        self._land()
        there = {s["file"]: s for s in self.app.book.get(files)}
        files = [f for f in files if f in there]
        if place:                    # an album plays from its first song, not from the one that happened to land first
            files.sort(key=lambda f: place.get(there[f].get("spotify"), len(place)))
        return {"files": files}

    def landed(self, it, path):
        """A song of this download is in the library now: show it there soon, so it can be played."""
        try:
            file = Path(path).relative_to(Path(self.app.book.library())).as_posix()
        except ValueError:
            return
        with self.lock:
            it["landed"].append(file)
            self.fresh.append(file)
            if self.landing:
                return
            self.landing = True
        wait = max(0.0, self.landed_at + LAND_EVERY - time.time())

        def go():
            time.sleep(wait)
            self._land()

        threading.Thread(target=go, daemon=True).start()

    def _land(self):
        with self.lock:
            files, self.fresh, self.landing = self.fresh, [], False
            self.landed_at = time.time()
        if files and self.app.book.songs or files and self.app.book.when:
            self.app.book.add(files)

    # ---- covers -----------------------------------------------------------------------
    def picture(self, address="", song=""):
        """A cover's bytes, or None."""
        if song:
            if not re.fullmatch(r"[A-Za-z0-9]{22}", song):
                return None
            address = self.covers.get(song)
            if address is None:
                try:
                    address = said_by("https://open.spotify.com/track/" + song)["cover"]
                except (OSError, ValueError):
                    return None                       # (asked again next time)
                self.covers[song] = address
        address = tidy_cover(address)
        with self.lock:
            kept = self.pictures.get(address)
        if kept is None:
            try:
                kept = cloud.picture(address) or b""
            except (OSError, ValueError):
                return None
            with self.lock:
                self.pictures[address] = kept
                while len(self.pictures) > PICTURES:
                    self.pictures.popitem(last=False)
        return kept or None
