"""Playlists copied from Spotify: the same songs in the same order, as a playlist here.

A copy remembers every song of the Spotify playlist, also those that aren't on this PC yet. When one of them comes in later,
it takes its own place in the playlist. What you change in the playlist here stays changed.

Read without signing in, so a playlist has to be public. For private ones there's the data file Spotify sends you when you ask
for it (Account, Privacy, "Download your data"): it has all of your playlists in it.
"""

import json
import re
import threading
import time
import traceback
import urllib.parse
import zipfile
from pathlib import Path

import library_sorter
import organizer

USER_RE = re.compile(r"open\.spotify\.com/(?:intl-[\w-]+/)?user/([^/?#\s]+)", re.I)
LIST_RE = re.compile(r"open\.spotify\.com/(?:intl-[\w-]+/)?playlist/([A-Za-z0-9]{22})", re.I)
MOST = 200                                    # playlists at once


def lists_in_file(path):
    """[{"name", "songs"}] from Spotify's data file: every playlist in its own order, and your Liked Songs."""
    path, found = Path(path), []
    try:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    name = info.filename.rsplit("/", 1)[-1]
                    if re.match(r"(?:YourLibrary|Playlist\d*)\.json$", name, re.I) and info.file_size < 200_000_000:
                        found.append(json.loads(z.read(info).decode("utf-8-sig")))
        elif path.stat().st_size < 200_000_000:
            found.append(json.loads(path.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError):
        raise organizer._Plain("That file couldn't be read. Choose the .zip file Spotify emailed you.")
    lists, liked = [], []

    def song(uri, title, artist):
        ident = str(uri or "").rsplit(":", 1)[-1]
        if str(uri).startswith("spotify:track:") and organizer.ID_RE.match(ident) and title:
            return {"id": ident, "title": str(title), "artists": [str(artist or "")], "seconds": 0}

    for data in found:
        if not isinstance(data, dict):
            continue
        liked += [song(t.get("uri"), t.get("track"), t.get("artist")) for t in data.get("tracks") or [] if isinstance(t, dict)]
        for p in data.get("playlists") or []:
            if isinstance(p, dict):
                tracks = [e["track"] for e in p.get("items") or [] if isinstance(e, dict) and isinstance(e.get("track"), dict)]
                songs = [song(t.get("trackUri"), t.get("trackName"), t.get("artistName")) for t in tracks]
                lists.append({"name": str(p.get("name") or "Playlist"), "songs": songs})
    if any(liked):
        lists.insert(0, {"name": "Liked Songs", "songs": liked})
    out = [{"name": p["name"], "songs": once(p["songs"])} for p in lists]
    out = [p for p in out if p["songs"]]
    if not out:
        raise organizer._Plain("There are no playlists in that file. Choose the .zip file Spotify emailed you.")
    return out[:MOST]


def once(songs):
    """Each song once, in order; what couldn't be read is left out."""
    out = {}
    for s in songs:
        if s and s.get("id"):
            out.setdefault(s["id"], s)
    return list(out.values())


def weave(files, songs, placed, found):
    """The playlist's files with the songs that were just found put in: each behind the one that comes before it on Spotify."""
    files, placed = list(files), dict(placed)
    order = [s["id"] for s in songs]
    for i, ident in enumerate(order):
        file = found.get(ident)
        if not file or ident in placed:
            continue
        placed[ident] = file
        if file in files:
            continue
        before = next((placed[x] for x in reversed(order[:i]) if placed.get(x) in files), None)
        after = next((placed[x] for x in order[i + 1:] if placed.get(x) in files), None)
        files.insert(files.index(before) + 1 if before else files.index(after) if after else len(files), file)
    return files, placed


class Copied:
    def __init__(self, app, extras):
        self.app, self.x, self.book, self.lock = app, extras, app.book, app.lock
        self.file, self.covers = extras.folder / "copied.json", extras.folder / "list_covers"
        kept = organizer.Organizer._load(self.file).get("lists") or {}
        self.lists = {k: v for k, v in kept.items() if isinstance(v, dict) and isinstance(v.get("songs"), list)}
        self.state = {"status": "idle", "step": "", "at": 0, "total": 0, "told": "", "n": 0}
        self.read, self.seen, self.filling = [], None, False         # what was in the data file; the library as it was at the last look

    def snapshot(self):
        return dict(self.state)

    def save(self):
        with self.lock:
            data = json.loads(json.dumps({"lists": self.lists}))
        organizer.Organizer._write(self.file, data)

    def tell(self, **news):
        with self.lock:
            self.state.update(news)
        self.x.changed()

    def _finder(self):
        """A function that says which file on this PC a Spotify song is, or ""."""
        owned = self.app._owned(Path(self.book.library()))
        with self.lock:
            there = {s["file"] for s in self.book.songs}

        def find(song):
            file = owned.find(dict(song, album=""))
            return file if file in there else ""
        return find

    # ---- looking ---------------------------------------------------------------------------------
    def look(self, text):
        text = str(text or "").strip()
        who = USER_RE.search(text)
        if who:
            return self._profile(urllib.parse.unquote(who.group(1)))
        kind, _, why = self.app.check_link(text)
        if kind != "playlist":
            raise organizer._Plain("That's a link to %s. Paste one to a playlist, or to your profile." % {"track": "a song", "album": "an album", "artist": "an artist"}[kind] if kind in ("track", "album", "artist")
                                   else "That isn't a link to a Spotify playlist or profile. In Spotify, choose ··· then Share, then Copy link.")
        got = self.x.getting.look(text)
        return {"kind": "playlist", "link": got["link"], "name": got["name"], "by": got["by"], "cover": got["cover"], "count": len(got["rows"]), "have": got["have"],
                "here": self._here(got["link"]), "rows": [{"title": r["title"], "by": ", ".join(r["artists"]), "have": r["have"]} for r in got["rows"][:1000]]}

    def _here(self, link):
        with self.lock:
            return next((p["name"] for p in self.book.lists if (self.lists.get(p["id"]) or {}).get("link") == link), "")

    def _profile(self, user):
        got = {}
        self.app._run_reader(["--profile", user], lambda e: got.update(e))
        if got.get("error") or not got.get("lists"):
            raise organizer._Plain("There's nobody at that link on Spotify." if "404" in str(got.get("error"))
                                   else "Spotify didn't answer. Try again in a moment." if got.get("error")
                                   else "%s has no public playlists. In Spotify, open a playlist, choose ··· and then Make public or Add to profile." % (got.get("name") or "This profile"))
        import getting
        return {"kind": "several", "name": got.get("name") or user, "lists": [
            {"key": p["link"], "name": p["name"], "by": p["by"], "own": p["own"], "cover": getting.tidy_cover(p["cover"]), "here": self._here(p["link"])} for p in got["lists"][:MOST]]}

    def choose_file(self):
        picked, why = self.app.pick("file", str(Path.home() / "Downloads"))
        if not picked:
            return {"kind": "none", "told": why or ""}
        return self.open_file(picked)

    def open_file(self, path):
        lists, find = lists_in_file(path), self._finder()
        with self.lock:
            self.read = lists
        return {"kind": "several", "name": "Your Spotify data", "lists": [
            {"key": "file:%d" % i, "name": p["name"], "by": "", "own": True, "cover": "", "count": len(p["songs"]), "have": sum(1 for s in p["songs"] if find(s)), "here": ""} for i, p in enumerate(lists)]}

    # ---- copying ---------------------------------------------------------------------------------
    def start(self, keys, get, keep):
        keys = [k for k in dict.fromkeys(keys) if isinstance(k, str) and (re.fullmatch(r"file:\d{1,3}", k) or LIST_RE.search(k))][:MOST]
        if not keys:
            return "Tick a playlist first."
        with self.lock:
            if self.state["status"] != "idle":
                return "It's still copying. One moment."
            self.state.update(status="running", step="Reading Spotify…", at=0, total=len(keys), told="")
        self.x.changed()
        threading.Thread(target=self._copy, args=(keys, get, keep), daemon=True).start()

    def _copy(self, keys, get, keep):
        made, bad, short, left = [], 0, 0, []
        try:
            find = self._finder()
            for i, key in enumerate(keys):
                self.tell(at=i, step="Reading Spotify…")
                try:
                    if key.startswith("file:"):
                        got = dict(self.read[int(key[5:])], link="", by="", cover="")
                    else:
                        link = "https://open.spotify.com/playlist/" + LIST_RE.search(key).group(1)
                        got = self.x.getting.looked.get(link)
                        if not got or time.time() - got["when"] > 600:
                            got = self.x.getting._read(link, "playlist")
                    self.tell(step="Making “%s”…" % got["name"])
                    p, missing = self.make(got, find)
                    made.append(p["name"])
                    short += len(missing)
                    if missing and get:
                        self.app.add_songs(missing, p["name"], cover=got.get("cover") or "", by=got.get("by") or "")
                    if keep and got["link"]:
                        self.x.follow_copy(got["link"], got["name"], [s["id"] for s in once(got["songs"])])
                        with self.lock:
                            self.lists[p["id"]]["keep"] = True
                        self.save()
                except organizer._Plain as exc:
                    bad, left = bad + 1, left + [str(exc)]
                except IndexError:
                    bad += 1
            told = "Copied “%s”." % made[0] if len(made) == 1 else "Copied %d playlists." % len(made) if made else ""
            if short:
                told += " %s on this PC yet: %s" % ("1 song isn't" if short == 1 else "%d songs aren't" % short, "they're downloading, and take their place as they land." if get else "they take their place when you get them.")
            if bad:
                told = (told + " %s couldn't be read." % ("One" if bad == 1 else bad) if made else left[0] if left else "That couldn't be read.").strip()
        except Exception:
            traceback.print_exc()
            told = "That didn't work. Try again."
        self.tell(status="idle", step="", at=0, total=0, told=told, n=self.state["n"] + 1)

    def make(self, got, find):
        """The playlist here, new or brought up to date. (it, the songs that aren't on this PC)"""
        songs = [{"id": s["id"], "title": s["title"], "artists": list(s.get("artists") or []), "seconds": s.get("seconds") or 0} for s in once(got["songs"])]
        with self.lock:
            old = next((p for p in self.book.lists if got["link"] and (self.lists.get(p["id"]) or {}).get("link") == got["link"]), None)
        if old:
            return old, self.update(old, songs)
        found = {s["id"]: f for s in songs for f in [find(s)] if f}
        files, placed = weave([], songs, {}, found)
        p, _ = self.book.save_list(got["name"], files, link=got["link"], wanted=len(songs))
        with self.lock:
            self.lists[p["id"]] = {"link": got["link"], "by": got.get("by") or "", "songs": songs, "placed": placed, "keep": False, "when": int(time.time())}
        self.save()
        if got.get("cover"):
            try:
                import cloud
                self.set_cover(p["id"], cloud.picture(got["cover"]) or b"")
            except (OSError, ValueError):
                pass                                 # then it shows the covers of its songs
        return p, [s for s in songs if s["id"] not in placed]

    def update(self, p, songs, find=None):
        """The Spotify playlist changed: new songs come in, and what was taken out there goes out here. The songs that are missing."""
        find = find or self._finder()
        with self.lock:
            kept = self.lists[p["id"]]
            now, placed = {s["id"] for s in songs}, dict(kept["placed"])
            gone = {f for i, f in placed.items() if i not in now} - {f for i, f in placed.items() if i in now}
            placed = {i: f for i, f in placed.items() if i in now}
            files = [f for f in p["files"] if f not in gone]
        found = {s["id"]: f for s in songs if s["id"] not in placed for f in [find(s)] if f}
        files, placed = weave(files, songs, placed, found)
        with self.lock:
            kept.update(songs=songs, placed=placed, when=int(time.time()))
        if files != p["files"]:
            self.book.save_list(p["name"], files, ident=p["id"], link=kept["link"], wanted=len(songs))
        self.save()
        return [s for s in songs if s["id"] not in placed]

    def synced(self, link, songs, find=None):
        """A playlist you follow was read again (newest.py)."""
        with self.lock:
            mine = [p for p in self.book.lists if (self.lists.get(p["id"]) or {}).get("link") == link and self.lists[p["id"]].get("keep")]
        for p in mine:
            self.update(p, once(songs), find)

    # ---- songs that come in later ----------------------------------------------------------------
    def settle(self):
        """Put songs that have landed since in their places. Quick when nothing's new."""
        with self.lock:
            here = {p["id"] for p in self.book.lists}
            open_ = [i for i, c in self.lists.items() if i in here and len(c["placed"]) < len(c["songs"])]
            sign = (len(self.book.songs), self.book.run, self.book.library())
            if not open_ or sign == self.seen or self.filling or not self.book.songs:
                return
            self.seen, self.filling = sign, True

        def go():
            try:
                find, hit = self._finder(), False
                for ident in open_:
                    p = self.book.playlist(ident)
                    if p and ident in self.lists:
                        n = len(self.lists[ident]["placed"])
                        self.update(p, self.lists[ident]["songs"], find)
                        hit = hit or len(self.lists[ident]["placed"]) != n
                if hit:
                    self.tell(n=self.state["n"] + 1, told="")
            except Exception:
                traceback.print_exc()
            finally:
                self.filling = False

        threading.Thread(target=go, daemon=True).start()

    def about(self, ident):
        """What the page shows with a playlist: how many of its songs aren't here yet, and the picture it has."""
        with self.lock:
            c = self.lists.get(ident)
            out = {"spotify": bool(c), "missing": len(c["songs"]) - len(c["placed"]) if c else 0, "keep": bool(c and c.get("keep")), "link": c["link"] if c else ""}
        try:
            out["cover"] = int((self.covers / (ident + ".jpg")).stat().st_mtime * 10)
        except OSError:
            out["cover"] = 0
        return out

    def missing(self, ident):
        with self.lock:
            c = self.lists.get(ident)
            return [dict(s) for s in c["songs"] if s["id"] not in c["placed"]] if c else []

    def follow(self, moved):
        with self.lock:
            hit = False
            for c in self.lists.values():
                for i, f in c["placed"].items():
                    if f in moved:
                        c["placed"][i], hit = moved[f], True
        if hit:
            self.save()

    def forget(self, ident):
        """The playlist was removed: it isn't kept the same as Spotify any more either."""
        with self.lock:
            c = self.lists.pop(ident, None)
        self.set_cover(ident, b"")
        if c:
            self.save()
            if c.get("keep") and c["link"] and not self._here(c["link"]):
                self.x.do_follow_remove({"link": c["link"]})

    # ---- a playlist's own picture ------------------------------------------------------------------
    def cover(self, ident):
        if not re.fullmatch(r"p\d{1,20}", ident or ""):
            return None
        try:
            return (self.covers / (ident + ".jpg")).read_bytes()
        except OSError:
            return None

    def set_cover(self, ident, picture):
        """Give a playlist a picture, or take it away (nothing)."""
        if not re.fullmatch(r"p\d{1,20}", ident or ""):
            return False
        place = self.covers / (ident + ".jpg")
        if not picture:
            place.unlink(missing_ok=True)
            return True
        if len(picture) > 3_000_000 or not (picture[:3] == b"\xff\xd8\xff" or picture[:4] == b"\x89PNG"):
            return False
        self.covers.mkdir(parents=True, exist_ok=True)
        new = place.with_suffix(".tmp")
        new.write_bytes(picture)
        new.replace(place)
        return True
