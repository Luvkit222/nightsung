"""The newest parts, mixed into Extras: the Home page, liked songs, even volume, playlists you
follow, new music that downloads by itself, copying to a USB stick, playlist files, finding a song
by its words, the quality check and the space your music takes.
"""

import collections
import datetime
import os
import re
import shutil
import subprocess
import threading
import time
import traceback
from pathlib import Path

import copies
import library_sorter
import organizer
import places
import smart
import tagger

LOUD = -14.0                     # how loud every song is played (LUFS), when Even volume is on
PLAYLIST_RE = re.compile(r"https?://open\.spotify\.com/(?:intl-[\w-]+/)?playlist/([A-Za-z0-9]{22})")
EVERY = 6 * 3600                 # how often a followed playlist is read again
WEEK = 7 * 86400
FAKE = 17500                     # a song with nothing above this (Hz) was made from a copy of about 128 kbps
LOSSY = (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".webm")
LOSSLESS = (".flac", ".wav", ".aiff", ".aif", ".alac")
KINDS = ("Albums", "EPs", "Singles", "Unreleased")
VIDEOS = (".mp4", ".mkv", ".webm", ".mov", ".avi")
STAMP_RE = re.compile(r"\[\d+:\d+(?:[.:]\d+)?\]|<\d+:\d+(?:[.:]\d+)?>")
TAG_LINE_RE = re.compile(r"^\s*\[(?:ar|ti|al|by|offset|length|re|ve|au):[^\]]*\]\s*$", re.I | re.M)


def picture_size(data):
    """(width, height) of a JPEG or PNG picture, or None."""
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        if data[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                kind = data[i + 1]
                if kind in (0xD8, 0x01) or 0xD0 <= kind <= 0xD7:
                    i += 2
                    continue
                size = int.from_bytes(data[i + 2:i + 4], "big")
                if kind in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
                i += 2 + size
    except (IndexError, TypeError):
        pass
    return None


def measure_loudness(path):
    """How loud a song is overall (LUFS), or None."""
    done = subprocess.run([copies.ffmpeg(), "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", "ebur128",
                           "-f", "null", "-"], **dict(smart.QUIETLY, timeout=600))
    found = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", done.stderr.decode("utf-8", "replace"))
    return round(float(found[-1]), 1) if found else None


def cutoff_of(path, seconds):
    """The highest sound a song really has, in Hz (a copy made from a low-quality one has nothing above
    about 16 kHz, whatever its file says). None when it can't be heard."""
    import numpy
    rate, size = 44100, 4096
    total = None
    for at in (0.3, 0.55, 0.8):
        start = max(0.0, (seconds or 120) * at - 5)
        raw = subprocess.run([copies.ffmpeg(), "-v", "error", "-ss", "%.1f" % start, "-t", "10", "-i", str(path), "-map", "0:a:0",
                              "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"], **smart.QUIETLY).stdout
        wave = numpy.frombuffer(raw[:len(raw) // 4 * 4], dtype=numpy.float32)
        if len(wave) < size * 4 or float(numpy.abs(wave).max()) < 0.01:
            continue
        frames = wave[:len(wave) // size * size].reshape(-1, size) * numpy.hanning(size)
        power = (numpy.abs(numpy.fft.rfft(frames, axis=1)) ** 2).mean(axis=0)
        total = power if total is None else total + power
    if total is None:
        return None
    db = 10 * numpy.log10(total + 1e-20)
    hz = numpy.arange(len(db)) * rate / size
    ref = float(numpy.mean(db[(hz >= 2000) & (hz <= 6000)]))
    bands = [(lo, float(numpy.mean(db[(hz >= lo) & (hz < lo + 250)]))) for lo in range(10000, 21750, 250)]
    loud = [i for i, (lo, level) in enumerate(bands) if level > ref - 60]
    if not loud:
        return 10000
    top = loud[-1]
    if top >= len(bands) - 3:
        return 22050
    steep = bands[top][1] - min(level for lo, level in bands[top + 1:top + 5])
    return int(bands[top][0] + 250) if steep > 20 else 22050


def plain_words(text):
    """The words of a song without timings and tags, one line each."""
    text = TAG_LINE_RE.sub("", text or "")
    return "\n".join(x for x in (STAMP_RE.sub("", line).strip() for line in text.splitlines()) if x)


class Newest:
    def start_newest(self):
        self.likes_file, self.loud_file = self.folder / "likes.json", self.folder / "loudness.json"
        self.newest_file, self.quality_file = self.folder / "newest.json", self.folder / "quality.json"
        self.likes = [f for f in organizer.Organizer._load(self.likes_file).get("files") or [] if isinstance(f, str)]   # newest last
        self.likes_run = 1
        self.loud = {k: v for k, v in (organizer.Organizer._load(self.loud_file).get("songs") or {}).items() if isinstance(v, (int, float))}
        self.loud_state, self.loud_stop = {"status": "idle", "done": 0, "total": 0}, False
        kept = organizer.Organizer._load(self.newest_file)
        self.follows = [f for f in kept.get("follows") or [] if isinstance(f, dict) and f.get("link")]
        self.auto_new, self.auto_got = kept.get("auto_new") is True, set(kept.get("auto_got") or [])
        self.follow_state = {"status": "idle", "step": ""}
        self.carry = {"status": "idle", "to": str(kept.get("carry_to") or ""), "done": 0, "total": 0, "copied": 0, "there": 0,
                      "error": "", "told": ""}
        self.carry_stop = False
        self.quality = {k: v for k, v in (organizer.Organizer._load(self.quality_file).get("songs") or {}).items() if isinstance(v, list) and len(v) == 4}
        self.quality_state, self.quality_stop = {"status": "idle", "done": 0, "total": 0, "error": "", "found": 0}, False
        self.words_index, self.words_state = {}, {"status": "idle", "done": 0, "total": 0, "run": -1}
        self.space_kept, self.week_kept = (0, "", None), (0, -1, [])

    # ---- keeping things -----------------------------------------------------------------------------
    def _save_likes(self):
        with self.lock:
            data = {"files": list(self.likes)}
        organizer.Organizer._write(self.likes_file, data)

    def _save_loud(self):
        with self.lock:
            data = {"songs": dict(self.loud)}
        organizer.Organizer._write(self.loud_file, data)

    def _save_newest(self):
        with self.lock:
            data = {"follows": [dict(f) for f in self.follows], "auto_new": self.auto_new, "auto_got": sorted(self.auto_got)[-5000:],
                    "carry_to": self.carry["to"]}
        organizer.Organizer._write(self.newest_file, data)

    def _save_quality(self):
        with self.lock:
            data = {"songs": dict(self.quality)}
        organizer.Organizer._write(self.quality_file, data)

    def newest_snapshot(self):
        with self.lock:
            return {"likes": self.likes_run, "liked": len(self.likes), "loud": dict(self.loud_state, known=len(self.loud)),
                    "follow": dict(self.follow_state, n=len(self.follows)), "auto_new": self.auto_new, "carry": dict(self.carry),
                    "quality": dict(self.quality_state), "wordsearch": {k: self.words_state[k] for k in ("status", "done", "total")}}

    def newest_follow(self, moved):
        """Songs got new names: what's known about them follows."""
        if not moved:
            return
        with self.lock:
            self.likes = [moved.get(f, f) for f in self.likes]
            self.loud = {moved.get(f, f): v for f, v in self.loud.items()}
            self.quality = {moved.get(f, f): v for f, v in self.quality.items()}
            self.words_index = {moved.get(f, f): v for f, v in self.words_index.items()}
            self.likes_run += 1
        self._save_likes()
        self._save_loud()
        self._save_quality()

    def newest_close(self):
        self.loud_stop = self.carry_stop = self.quality_stop = True

    def newest_look_after(self):
        """Now and then, when nothing is downloading."""
        due = [f["link"] for f in self.follows if time.time() - (f.get("last") or 0) > EVERY]
        if due:
            self._check_follows(due)
        if self.auto_new:
            self._auto_new()

    # ==== Home ===========================================================================================
    def _week(self, songs):
        """The songs that came in the last seven days, newest first."""
        when, run, files = self.week_kept
        if time.time() - when < 600 and run == self.book.run:
            return files
        root, found = Path(self.book.library()), []
        for f in songs:
            try:
                st = os.stat(places.at(root, f))
            except OSError:
                continue
            came = max(st.st_ctime, st.st_mtime) if os.name == "nt" else st.st_mtime
            if came > time.time() - WEEK:
                found.append((came, f))
        files = [f for _, f in sorted(found, reverse=True)]
        self.week_kept = (time.time(), self.book.run, files)
        return files

    def do_home(self, data):
        with self.lock:
            songs = {s["file"]: s for s in self.book.songs if not s["review"]}
            rows = list(self.plays.rows)
            likes = [f for f in self.likes if f in songs]
        recent, seen = [], set()
        for r in reversed(rows):
            if r[1] in songs and r[1] not in seen:
                seen.add(r[1])
                recent.append(r[1])
                if len(recent) == 18:
                    break
        since, by, pic = time.time() - 90 * 86400, collections.Counter(), {}
        for r in rows:
            s = songs.get(r[1])
            if s and r[0] >= since:
                who = s["home"] or s["artist"]
                by[who] += 1
                if who not in pic or s["art"] and not songs[pic[who]]["art"]:
                    pic[who] = r[1]
        artists = [{"name": w, "plays": n, "file": pic[w]} for w, n in by.most_common(12)]
        if len(artists) < 6:                     # not much listened to yet: the artists you have most of
            many = collections.Counter(s["home"] or s["artist"] for s in songs.values() if s["home"] or s["artist"])
            for w, n in many.most_common(12):
                if w not in by and len(artists) < 12:
                    f = next((s["file"] for s in songs.values() if (s["home"] or s["artist"]) == w and s["art"]), None) or \
                        next(s["file"] for s in songs.values() if (s["home"] or s["artist"]) == w)
                    artists.append({"name": w, "plays": 0, "songs": n, "file": f})
        ago = time.time() - 365 * 86400
        then = collections.Counter(r[1] for r in rows if abs(r[0] - ago) <= 3 * 86400 and r[1] in songs)
        week = self._week(list(songs))
        return {"recent": recent, "week": week[:30], "week_n": len(week), "artists": artists,
                "then": [f for f, _ in then.most_common(18)], "then_day": datetime.date.fromtimestamp(ago).strftime("%B %d, %Y").replace(" 0", " "),
                "releases": self.new.rows()["rows"][:12], "liked": likes[::-1][:30], "liked_n": len(likes), "plays": len(rows),
                "news_on": bool(self.app.option("new_music"))}

    # ==== Liked songs ======================================================================================
    def do_likes(self, data):
        with self.lock:
            return {"files": list(self.likes), "run": self.likes_run}

    def do_likes_set(self, data):
        files = [f for f in self._files(data) if f and self.book.find(f)]
        if not files:
            raise self.plain("That song isn't in your library any more.")
        on = data.get("on") is True
        with self.lock:
            if on:
                have = set(self.likes)
                self.likes += [f for f in files if f not in have]
            else:
                drop = set(files)
                self.likes = [f for f in self.likes if f not in drop]
            self.likes_run += 1
        self._save_likes()
        self.changed()
        n = len(files)
        return {"message": ("Added to Liked songs." if on else "Taken out of Liked songs.") if n == 1 else
                ("%d songs added to Liked songs." if on else "%d songs taken out of Liked songs.") % n}

    # ==== Even volume ========================================================================================
    def do_loud(self, data):
        """How loud songs are (LUFS); with measure, the first one that isn't known is measured now."""
        files = self._files(data)[:500]
        with self.lock:
            known = {f: self.loud[f] for f in files if f in self.loud}
        if data.get("measure") is True and files and files[0] not in known:
            path = self.book.path(files[0])
            if path:
                try:
                    lufs = measure_loudness(path)
                except (OSError, subprocess.SubprocessError):
                    lufs = None
                if lufs is not None:
                    with self.lock:
                        self.loud[files[0]] = known[files[0]] = lufs
                    self._save_loud()
        return {"songs": known, "target": LOUD}

    def do_loud_all(self, data):
        with self.lock:
            if self.loud_state["status"] == "running":
                return False, "It's measuring them already."
            todo = [s["file"] for s in self.book.songs if s["file"] not in self.loud and not s["review"]]
            if not todo:
                return True, "Every song is measured already."
            self.loud_state, self.loud_stop = {"status": "running", "done": 0, "total": len(todo)}, False
        threading.Thread(target=self._loud_go, args=(todo,), daemon=True).start()
        self.changed()
        return {"message": "Measuring %s. Music keeps playing meanwhile." % library_sorter.songs(len(todo))}

    def do_loud_stop(self, data):
        self.loud_stop = True

    def _loud_go(self, todo):
        try:
            for i, f in enumerate(todo):
                if self.loud_stop or self.closing:
                    break
                path = self.book.path(f)
                lufs = None
                if path:
                    try:
                        lufs = measure_loudness(path)
                    except (OSError, subprocess.SubprocessError):
                        pass
                with self.lock:
                    if lufs is not None:
                        self.loud[f] = lufs
                    self.loud_state["done"] = i + 1
                if i % 25 == 24:
                    self._save_loud()
                    self.changed()
        except Exception:
            traceback.print_exc()
        finally:
            self._save_loud()
            with self.lock:
                self.loud_state["status"] = "idle"
            self.changed()

    # ==== Playlists you follow ===============================================================================
    def do_follow(self, data):
        with self.lock:
            return {"lists": [{k: f.get(k) for k in ("link", "name", "added", "last", "got", "count", "error")} for f in self.follows]}

    def do_follow_add(self, data):
        link = str(data.get("link") or "").strip()
        m = PLAYLIST_RE.search(link)
        if not m:
            if re.search(r"youtu\.?be", link, re.I):
                raise self.plain("Only Spotify playlists can be followed: this app downloads songs through Spotify links, "
                                 "so it can't read a YouTube playlist.")
            raise self.plain("That isn't a Spotify playlist link. In Spotify, open the playlist, click ··· then Share, then Copy link to playlist.")
        link = "https://open.spotify.com/playlist/" + m.group(1)
        with self.lock:
            if any(f["link"] == link for f in self.follows):
                raise self.plain("You follow that playlist already.")
            self.follows.append({"link": link, "name": "", "added": int(time.time()), "last": 0, "tried": [], "got": 0, "count": 0,
                                 "error": "", "fresh": True, "now": data.get("now") is True})
        self._save_newest()
        threading.Thread(target=self._check_follows, args=([link],), daemon=True).start()
        self.changed()
        return {"message": "Following it. Reading the playlist…"}

    def follow_copy(self, link, name, known):
        """A playlist you copied is to stay the same as on Spotify: from now on, its new songs come by themselves."""
        with self.lock:
            if any(f["link"] == link for f in self.follows):
                return
            self.follows.append({"link": link, "name": name, "added": int(time.time()), "last": int(time.time()), "tried": known[-20000:], "got": 0, "count": len(known), "error": ""})
        self._save_newest()
        self.changed()

    def do_follow_remove(self, data):
        link = str(data.get("link") or "")
        with self.lock:
            self.follows = [f for f in self.follows if f["link"] != link]
        self._save_newest()
        self.changed()
        return {"message": "Not following it any more. Songs it brought stay."}

    def do_follow_check(self, data):
        if not self.follows:
            return False, "You don't follow any playlists yet."
        threading.Thread(target=self._check_follows, daemon=True).start()
        return {"message": "Reading the playlists you follow…"}

    def _check_follows(self, links=None):
        with self.lock:
            if self.follow_state["status"] == "running":
                return
            todo = [f for f in self.follows if links is None or f["link"] in links]
            if not todo:
                return
            self.follow_state = {"status": "running", "step": "Reading the playlists you follow…"}
        self.changed()
        try:
            got, names, errors = collections.defaultdict(list), {}, {}

            def on_event(e):
                i = e.get("list")
                if not isinstance(i, int) or i >= len(todo):
                    return
                if e.get("error"):
                    errors[i] = e["error"]
                if e.get("name"):
                    names[i] = e["name"]
                got[i].extend(s for s in e.get("songs") or [] if isinstance(s, dict) and s.get("id"))

            self.app._read_spotify([f["link"] for f in todo], on_event)
            owned = self.app._owned(Path(self.book.library()))
            for i, f in enumerate(todo):
                songs = got.get(i) or []
                with self.lock:
                    f["last"] = int(time.time())
                    if not songs:
                        f["error"] = "Spotify couldn't read it. It may be private or deleted, or the internet is down." if i in errors else "It's empty."
                        continue
                    f["error"], f["name"], f["count"] = "", names.get(i) or f.get("name") or "", len(songs)
                    tried, first, now = set(f.get("tried") or []), f.pop("fresh", False), f.pop("now", False)
                want = [] if first and not now else [
                    s for s in songs if s["id"] not in tried and not owned.find(s) and not self.rules.skips((s.get("artists") or [""])[0])]
                with self.lock:
                    f["tried"] = list(dict.fromkeys(list(f.get("tried") or []) + [s["id"] for s in songs]))[-20000:]
                    f["got"] = (f.get("got") or 0) + len(want)
                if len(songs) and i not in errors:
                    self.copied.synced(f["link"], songs)
                if want:
                    self.app.add_songs(want, "New in “%s”" % (f["name"] or "a playlist you follow"), "")
        except Exception:
            traceback.print_exc()
        finally:
            with self.lock:
                self.follow_state = {"status": "idle", "step": ""}
            self._save_newest()
            self.changed()

    # ==== New releases that download by themselves =====================================================
    def do_auto_new(self, data):
        on = data.get("on") is True
        with self.lock:
            self.auto_new = on
            if on:                     # from now on: the ones listed already are yours to pick
                self.auto_got |= {r["id"] for r in self.new.list}
        self._save_newest()
        if on and not self.app.option("new_music"):
            self.app.choose({"new_music": True})
        self.changed()
        return {"message": "From now on, new releases from your artists download by themselves. The ones listed already stay for you to pick."
                if on else "New releases won't download by themselves any more."}

    def _auto_new(self):
        rows = self.new._rows()
        with self.lock:
            ids = {r["id"] for r in rows} - self.auto_got
            self.auto_got |= ids
        if not ids:
            return 0
        self._save_newest()
        songs = self.new.wanted(ids)
        if songs:
            self.app.add_songs(songs, "New music from your artists", "")
        return len(songs)

    # ==== Copying to a USB stick or phone =================================================================
    def do_carry_choose(self, data):
        picked, why = self.app.pick("carry", self.carry["to"])
        if not picked:
            return False, why
        to, home = Path(picked).resolve(), Path(self.book.library()).resolve()
        if to == home or home in to.parents or to in home.parents:
            return False, "Choose a folder outside your music folder: a USB stick, an SD card, or a phone that shows up as a drive."
        with self.lock:
            self.carry["to"], self.carry["told"], self.carry["error"] = str(to), "", ""
        self._save_newest()
        self.changed()
        return {"message": ""}

    def _carry_files(self, data):
        what = str(data.get("what") or "all")
        with self.lock:
            songs = [s for s in self.book.songs if not s["review"]]
            lists = [dict(p) for p in self.book.lists]
            likes = set(self.likes)
        here = {s["file"] for s in songs}
        chosen = []
        if what == "liked":
            files = [s["file"] for s in songs if s["file"] in likes]
            chosen.append(("Liked songs", [s["file"] for s in songs if s["file"] in likes]))
        elif what == "lists":
            ids = set(data.get("lists") or [])
            chosen = [(p["name"], [f for f in p["files"] if f in here]) for p in lists if p["id"] in ids]
            files = [f for _, fs in chosen for f in fs]
        elif what == "artists":
            names = {organizer.plain(str(n)).casefold() for n in data.get("artists") or []}
            files = [s["file"] for s in songs if organizer.plain(s["home"] or s["artist"]).casefold() in names]
        else:
            files = [s["file"] for s in songs]
            chosen = [(p["name"], [f for f in p["files"] if f in here]) for p in lists]
        return list(dict.fromkeys(files)), [c for c in chosen if c[1]]

    def do_carry_plan(self, data):
        files, chosen = self._carry_files(data)
        root, size = Path(self.book.library()), 0
        for f in files:
            try:
                size += os.path.getsize(places.at(root, f))
            except OSError:
                pass
        free = None
        if self.carry["to"] and Path(self.carry["to"]).is_dir():
            free = shutil.disk_usage(self.carry["to"]).free
        return {"n": len(files), "bytes": size, "free": free, "lists": len(chosen)}

    def do_carry_start(self, data):
        to = Path(self.carry["to"]) if self.carry["to"] else None
        if not to or not to.is_dir():
            return False, "Choose where they go first. If it's a USB stick, plug it in."
        files, chosen = self._carry_files(data)
        if not files:
            return False, "There are no songs to copy in what you chose."
        with self.lock:
            if self.carry["status"] == "running":
                return False, "It's copying already."
            self.carry.update(status="running", done=0, total=len(files), copied=0, there=0, error="", told="")
            self.carry_stop = False
        threading.Thread(target=self._carry_go, args=(files, chosen, to), daemon=True).start()
        self.changed()
        return {"message": ""}

    def do_carry_stop(self, data):
        self.carry_stop = True

    def _carry_go(self, files, chosen, to):
        root, error = Path(self.book.library()), ""
        try:
            for i, f in enumerate(files):
                if self.carry_stop or self.closing:
                    break
                src, dst = places.at(root, f), to / f.lstrip(places.STAR)
                with self.lock:
                    self.carry["done"] = i
                if i % 20 == 0:
                    self.changed()
                try:
                    size = os.path.getsize(src)
                except OSError:
                    continue
                if os.path.lexists(dst):                   # there already: never replaced
                    with self.lock:
                        self.carry["there"] += 1
                    continue
                if shutil.disk_usage(to).free < size + 8 * 1024 * 1024:
                    error = "It's full. %s were copied; the rest didn't fit." % library_sorter.songs(self.carry["copied"])
                    break
                self._carry_one(src, dst)
                if dst.exists():
                    with self.lock:
                        self.carry["copied"] += 1
            if not error and not self.carry_stop:
                for name, fs in chosen:                    # playlists the car stereo or phone can open
                    home = to / "Playlists"
                    home.mkdir(exist_ok=True)
                    text = "#EXTM3U\n" + "".join("../%s\n" % f for f in (f.lstrip(places.STAR) for f in fs) if (to / f).exists())
                    place = home / (library_sorter.safe_name(name) + ".m3u")
                    if place.exists():
                        if place.read_text(encoding="utf-8", errors="replace") == text:
                            continue
                        place = library_sorter.free_name(home, place.name)
                    place.write_text(text, encoding="utf-8")
        except OSError as exc:
            error = "Copying stopped: %s. What's been copied so far is fine." % library_sorter.plain_reason(exc)
        except Exception:
            traceback.print_exc()
            error = "Something unexpected went wrong. What's been copied so far is fine."
        finally:
            with self.lock:
                c = self.carry
                c["status"], c["error"], c["done"] = "idle", error, c["total"] if not error and not self.carry_stop else c["done"]
                c["told"] = "" if error else ("Stopped. " if self.carry_stop else "Done. ") + "%s copied, %s there already." % (
                    library_sorter.songs(c["copied"]), format(c["there"], ","))
            self.changed()

    def _carry_one(self, src, dst):
        """Copy one file by way of a .part file, so a half-copied song never looks finished."""
        dst.parent.mkdir(parents=True, exist_ok=True)
        part = dst.with_name(dst.name + ".part")
        try:
            with open(src, "rb") as a, open(part, "wb") as b:
                while True:
                    piece = a.read(1 << 20)
                    if not piece or self.carry_stop:
                        break
                    b.write(piece)
            if self.carry_stop:
                return
            shutil.copystat(src, part)
            if not os.path.lexists(dst):
                os.rename(part, dst)
        finally:
            if part.exists():
                part.unlink()

    # ==== Playlists saved as files ===========================================================================
    def do_lists_add(self, data):
        """Add songs to the end of a playlist this app made. Songs already in it stay where they are."""
        p = self.book.playlist(str(data.get("id") or ""))
        if not p:
            return False, "That playlist isn't here any more."
        have = set(p["files"])
        add = [f for f in self._files(data) if f and f not in have and self.book.find(f)]
        if not add:
            return True, "Already in “%s”." % p["name"]
        q, why = self.book.save_list(p["name"], p["files"] + add, ident=p["id"], link=p.get("link") or "", wanted=p.get("wanted") or 0)
        if why:
            return False, why
        return True, ("Added to “%s”." % q["name"]) if len(add) == 1 else "%d songs added to “%s”." % (len(add), q["name"])

    def do_lists_export(self, data):
        ids, liked = set(data.get("ids") or []), data.get("liked") is True
        with self.lock:
            songs = {s["file"]: s for s in self.book.songs}
            chosen = [(p["name"], [f for f in p["files"] if f in songs]) for p in self.book.lists if p["id"] in ids]
            if liked:
                chosen.append(("Liked songs", [f for f in self.likes if f in songs]))
        chosen = [c for c in chosen if c[1]]
        if not chosen:
            return False, "Pick a playlist with songs in it first."
        picked, why = self.app.pick("lists", str(Path.home() / "Music"))
        if not picked:
            return False, why
        root, to, made = Path(self.book.library()), Path(picked), []
        try:
            for name, files in chosen:
                lines = ["#EXTM3U", "#PLAYLIST:" + name]
                for f in files:
                    s = songs[f]
                    lines += ["#EXTINF:%d,%s - %s" % (s["seconds"] or -1, s["artist"], s["title"]), str(places.at(root, f))]
                place = library_sorter.free_name(to, library_sorter.safe_name(name) + ".m3u8")
                place.write_text("\n".join(lines) + "\n", encoding="utf-8")
                made.append(place.name)
        except OSError as exc:
            return False, "They couldn't be saved there: %s." % library_sorter.plain_reason(exc)
        return {"message": "Saved %s in %s. VLC, Windows Media Player and other music players open them." % (
            "“%s”" % made[0] if len(made) == 1 else "%d playlist files" % len(made), to)}

    # ==== Finding a song by its words ========================================================================
    def _words_build(self):
        with self.lock:
            st = self.words_state
            if st["status"] == "running" or st["run"] == self.book.run and st["status"] == "done":
                return
            self.words_state = {"status": "running", "done": 0, "total": len(self.book.songs), "run": self.book.run}
        threading.Thread(target=self._words_go, daemon=True).start()

    def _words_go(self):
        root = Path(self.book.library())
        with self.lock:
            files = [s["file"] for s in self.book.songs]
        index = {}
        try:
            for i, f in enumerate(files):
                if self.closing:
                    return
                path = places.at(root, f)
                synced, plain = tagger.words_beside(path)
                text = plain or synced
                if not text:
                    text = tagger.lyrics(path) or tagger.timed_words(path)
                if text:
                    lines = plain_words(text)
                    index[f] = (organizer.plain(lines).casefold(), lines)
                if i % 100 == 99:
                    with self.lock:
                        self.words_state["done"] = i + 1
                        self.words_index.update(index)
                    self.changed()
        except Exception:
            traceback.print_exc()
        finally:
            with self.lock:
                self.words_index = index if len(index) or not self.words_index else dict(self.words_index, **index)
                self.words_state.update(status="done", done=len(files))
            self.changed()

    def do_wordsearch(self, data):
        q = organizer.plain(str(data.get("q") or "")).casefold().strip()
        if len(q) < 3:
            raise self.plain("Type a few of the words you remember.")
        self._words_build()
        words = q.split()
        with self.lock:
            index = dict(self.words_index)
            songs = {s["file"]: s for s in self.book.songs}
            st = dict(self.words_state)
        found = []
        for f, (hay, lines) in index.items():
            s = songs.get(f)
            if not s or not all(w in hay for w in words):
                continue
            whole = q in hay
            best, score = "", -1
            for line in lines.splitlines():
                low = organizer.plain(line).casefold()
                n = (len(words) + 1 if q in low else 0) + sum(w in low for w in words)
                if n > score:
                    best, score = line, n
            found.append((whole, score, s["title"].casefold(), {"file": f, "title": s["title"], "artist": s["artist"], "line": best[:200]}))
        found.sort(key=lambda x: (not x[0], -x[1], x[2]))
        return {"songs": [x[3] for x in found[:60]], "total": len(found), "with_words": len(index),
                "reading": st["status"] == "running", "done": st["done"], "of": st["total"]}

    # ==== Copies that aren't the quality they say =============================================================
    def do_quality(self, data):
        with self.lock:
            songs = {s["file"]: s for s in self.book.songs}
            rows = [(f, v) for f, v in self.quality.items() if f in songs and v[3] and v[3] <= FAKE]
            seen = sum(1 for f in self.quality if f in songs)
        out = []
        for f, (size, when, kbps, cut) in rows:
            s, lossless = songs[f], f.lower().endswith(LOSSLESS)
            if not (lossless or kbps >= 256):
                continue
            guess = "128 kbps or less" if cut <= 16250 else "about 128 kbps"
            out.append({"file": f, "title": s["title"], "artist": s["artist"], "kbps": kbps, "cutoff": cut, "lossless": lossless,
                        "why": "Nothing above %.1f kHz, like a copy of %s, but the file says %s." % (
                            cut / 1000, guess, "it's lossless" if lossless else "%d kbps" % kbps)})
        out.sort(key=lambda r: (r["artist"].casefold(), r["title"].casefold()))
        return {"rows": out, "checked": seen, "total": len(songs)}

    def do_quality_start(self, data):
        try:
            import numpy  # noqa: F401
        except ImportError:
            return False, "This check needs a part of Python (NumPy) that isn't on this PC, so it can't run."
        files = self._files(data) if data.get("files") or data.get("file") else None
        with self.lock:
            if self.quality_state["status"] == "running":
                return False, "It's checking them already."
            todo = [s for s in self.book.songs if not s["review"] and (files is None or s["file"] in files)
                    and s["file"].lower().endswith(LOSSY + LOSSLESS)]
            self.quality_state, self.quality_stop = {"status": "running", "done": 0, "total": len(todo), "error": "", "found": 0}, False
        threading.Thread(target=self._quality_go, args=(todo,), daemon=True).start()
        self.changed()
        return {"message": ""}

    def do_quality_stop(self, data):
        self.quality_stop = True

    def _quality_go(self, todo):
        root, error = Path(self.book.library()), ""
        try:
            for i, s in enumerate(todo):
                if self.quality_stop or self.closing:
                    break
                with self.lock:
                    self.quality_state["done"] = i
                if i % 10 == 0:
                    self.changed()
                path = places.at(root, s["file"])
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                kept = self.quality.get(s["file"])
                if kept and kept[0] == st.st_size and kept[1] == int(st.st_mtime):
                    continue
                kbps, cut = 0, 0
                try:
                    info = tagger._open(path).info
                    kbps = int(round((getattr(info, "bitrate", 0) or 0) / 1000))
                except Exception:
                    pass
                lossless = s["file"].lower().endswith(LOSSLESS)
                if lossless or kbps >= 256:
                    try:
                        cut = cutoff_of(path, s["seconds"]) or 0
                    except (OSError, subprocess.SubprocessError, ValueError):
                        cut = 0
                with self.lock:
                    self.quality[s["file"]] = [st.st_size, int(st.st_mtime), kbps, cut]
                    if cut and cut <= FAKE and (lossless or kbps >= 256):
                        self.quality_state["found"] += 1
                if i % 25 == 24:
                    self._save_quality()
        except Exception:
            traceback.print_exc()
            error = "Something unexpected went wrong. What was checked is kept."
        finally:
            self._save_quality()
            with self.lock:
                self.quality_state.update(status="idle", done=self.quality_state["total"] if not self.quality_stop else self.quality_state["done"], error=error)
            self.changed()

    # ==== The space your music takes ============================================================================
    def do_space(self, data):
        root = Path(self.book.library())
        when, at, kept = self.space_kept
        if kept and at == str(root) and time.time() - when < 120 and not data.get("again"):
            return kept
        if not root.is_dir():
            raise self.plain("Your music library folder can't be found. Plug in its drive first.")
        artists, kinds, types = collections.Counter(), collections.Counter(), collections.Counter()
        counts, total, n = collections.Counter(), 0, 0
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            parts = Path(base).relative_to(root).parts
            for f in files:
                try:
                    size = os.path.getsize(os.path.join(base, f))
                except OSError:
                    continue
                total, n = total + size, n + 1
                top = parts[0] if parts else "(loose in the music folder)"
                artists[top] += size
                counts[top] += 1
                ext = os.path.splitext(f)[1].lower()
                kind = next((k for k in KINDS if k in parts[1:]), None)
                kinds["Music videos" if ext in VIDEOS else kind or ("Other songs" if library_sorter.is_audio(Path(f)) else "Other files")] += size
                types[ext.lstrip(".").upper() or "(none)"] += size
        disk = shutil.disk_usage(root)
        answer = {"total": total, "files": n, "free": disk.free, "disk": disk.total,
                  "artists": [{"name": a, "bytes": b, "files": counts[a]} for a, b in artists.most_common(20)], "folders": len(artists),
                  "kinds": [{"name": k, "bytes": b} for k, b in kinds.most_common()], "types": [{"name": k, "bytes": b} for k, b in types.most_common(8)]}
        self.space_kept = (time.time(), str(root), answer)
        return answer
