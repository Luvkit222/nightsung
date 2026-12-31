"""What you've listened to: for "Your music story", and for playlists that build themselves.

It's only kept on this PC, in plays.json. A song counts once you've heard half a minute of it,
or half of it if it's short.
"""

import collections
import datetime
import os
import random
import threading
import time
from pathlib import Path

import places
import organizer

MOST = 50_000                 # plays that are kept
LONG = 100                    # songs in a playlist that builds itself
A_WHILE = 60 * 86400

# id, name, what it says, the moods that fit
LISTS = (
    ("late", "Late night", "Quiet, dreamy and sad songs.", ("chill", "dreamy", "sad", "romantic")),
    ("gym", "Gym", "Loud, fast and angry songs.", ("energetic", "angry")),
    ("happy", "Feel good", "Happy songs.", ("happy",)),
    ("while", "Haven't heard in a while", "Songs you haven't played for two months, or ever.", ()),
    ("most", "Most played", "The songs you've played the most.", ()),
    ("new", "New this month", "Songs that came in the last 30 days.", ()),
)


class Plays:
    def __init__(self, folder, lock):
        self.store, self.lock = Path(folder) / "plays.json", lock
        self.rows = [r for r in organizer.Organizer._load(self.store).get("plays") or []
                     if isinstance(r, list) and len(r) == 5]          # [when, file, title, artist, seconds heard]
        for r in self.rows:
            r[3] = organizer.with_commas(str(r[3] or ""))
        self.now, self.n = None, 0

    # ---- listening ------------------------------------------------------------------
    def playing(self, song):
        """The page has started `song`, or stopped (None)."""
        when = time.time()
        with self.lock:
            now = self.now
            if now and now["at"]:
                now["got"], now["at"] = now["got"] + when - now["at"], 0
                self._count()
            if song is None:
                return
            if now and now["file"] == song["file"] and now["got"] < (song["seconds"] or 1e9):
                now["at"] = when
                return
            self._settle()
            self.now = {"file": song["file"], "title": song["title"], "artist": song["artist"], "seconds": song["seconds"] or 0,
                        "at": when, "got": 0, "when": when}

    def _settle(self):
        self._count()
        self.now = None

    def _count(self):
        """Put down the song that's playing, once enough of it has been heard."""
        now = self.now
        if now is None:
            return
        got = now["got"] + (time.time() - now["at"] if now["at"] else 0)
        if now["seconds"]:
            got = min(got, now["seconds"])
        if now.get("row"):
            now["row"][4] = int(got)
            organizer.Organizer._write(self.store, {"plays": self.rows})
        elif got >= min(30, (now["seconds"] or 60) / 2):
            now["row"] = self.add(now["when"], now["file"], now["title"], now["artist"], got)

    def add(self, when, file, title, artist, seconds):
        self.rows.append([int(when), file, title, artist, int(seconds)])
        del self.rows[:-MOST]
        self.n += 1
        organizer.Organizer._write(self.store, {"plays": self.rows})
        return self.rows[-1]

    def finish(self):
        with self.lock:
            self._settle()

    def follow(self, moved):
        with self.lock:
            n = 0
            for r in self.rows:
                if r[1] in moved:
                    r[1] = moved[r[1]]
                    n += 1
            if self.now:
                self.now["file"] = moved.get(self.now["file"], self.now["file"])
            if n:
                organizer.Organizer._write(self.store, {"plays": self.rows})

    def counts(self, files=None):
        """{file: how many times it was played}, for these files or all of them."""
        want = set(files) if files is not None else None
        with self.lock:
            found = collections.Counter(r[1] for r in self.rows if want is None or r[1] in want)
        return dict(found)

    def last(self):
        """{file: when it was last played}"""
        with self.lock:
            return {r[1]: r[0] for r in self.rows}

    # ---- your music story ---------------------------------------------------------------
    def story(self, month, here=()):
        """What you played in a month ("2026-12"; "" is the latest)."""
        with self.lock:
            rows = list(self.rows)
        day = lambda r: datetime.datetime.fromtimestamp(r[0])
        months = sorted({day(r).strftime("%Y-%m") for r in rows}, reverse=True)
        month = month if month in months else (months[0] if months else time.strftime("%Y-%m"))
        mine = [r for r in rows if day(r).strftime("%Y-%m") == month]
        first = {}
        for r in rows:
            first.setdefault(organizer.simple(r[3] + r[2]), r[0])
        songs, artists, minutes, days, hours, start = {}, collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter(), {}
        for r in mine:
            key = organizer.simple(r[3] + r[2])
            s = songs.setdefault(key, {"file": r[1], "title": r[2], "artist": r[3], "n": 0})
            s["n"], s["file"] = s["n"] + 1, r[1]
            name = organizer.simple(r[3]) or "?"
            start.setdefault(name, r[3] or "Unknown artist")
            artists[name] += 1
            minutes[name] += r[4]
            days[day(r).day] += 1
            hours[day(r).hour] += 1
        for s in songs.values():
            s["here"] = not here or s["file"] in here
        last = (datetime.date(int(month[:4]), int(month[5:]), 28) + datetime.timedelta(days=4)).replace(day=1) - datetime.timedelta(days=1)
        return {"months": months, "month": month, "plays": len(mine), "minutes": sum(r[4] for r in mine) // 60,
                "songs": sorted(songs.values(), key=lambda s: -s["n"])[:10], "different": len(songs),
                "artists": [{"name": start[k], "n": n, "minutes": round(minutes[k] / 60)} for k, n in artists.most_common(10)],
                "days": [days[d] for d in range(1, last.day + 1)],
                "hours": [hours[h] for h in range(24)],
                "new": sum(1 for k in songs if datetime.datetime.fromtimestamp(first[k]).strftime("%Y-%m") == month),
                "since": rows[0][0] if rows else 0}


class SelfLists:
    """Playlists that build themselves, once a day. `songs()` is the library with its moods."""

    def __init__(self, folder, book, plays, songs):
        self.store, self.book, self.plays, self.songs = Path(folder) / "selflists.json", book, plays, songs
        kept = organizer.Organizer._load(self.store)
        self.on = {k: v for k, v in (kept.get("on") or {}).items() if isinstance(v, dict)}
        self.mine = [m for m in kept.get("mine") or [] if isinstance(m, dict) and m.get("id") and m.get("name")]
        self.lock = threading.Lock()

    def save(self):
        organizer.Organizer._write(self.store, {"on": self.on, "mine": self.mine})

    def _about(self, key):
        for ident, name, help_, moods in LISTS:
            if ident == key:
                return {"id": ident, "name": name, "help": help_, "moods": moods}
        m = next((m for m in self.mine if m["id"] == key), None)
        return dict(m, moods=tuple(m.get("moods") or ())) if m else None

    def rows(self):
        out = []
        for key in [l[0] for l in LISTS] + [m["id"] for m in self.mine]:
            a, on = self._about(key), self.on.get(key) or {}
            p = self.book.playlist(on.get("list") or "-")
            help_ = a.get("help") or self._says(a)
            out.append({"id": key, "name": a["name"], "help": help_, "on": bool(p), "songs": len(p["files"]) if p else 0,
                        "list": p["id"] if p else "", "day": on.get("day") or "", "mine": key.startswith("mine")})
        return out

    @staticmethod
    def _says(a):
        bits = []
        if a.get("moods"):
            bits.append(" or ".join(a["moods"]))
        if a.get("genre"):
            bits.append(a["genre"])
        if a.get("unheard"):
            bits.append("not played for two months")
        return (", ".join(bits) or "any song").capitalize() + "."

    def choose(self, key, songs=None, day=""):
        """The songs for a playlist today."""
        a = self._about(key)
        songs = [s for s in (self.songs() if songs is None else songs) if not s["review"]]
        pick = random.Random(key + (day or time.strftime("%Y-%m-%d")))
        if key == "most":
            count = collections.Counter(r[1] for r in self.plays.rows)
            here = {s["file"] for s in songs}
            return [f for f, _ in count.most_common() if f in here][:LONG]
        if key == "new":
            root, then, out = Path(self.book.library()), time.time() - 30 * 86400, []
            for s in songs:
                try:
                    at = os.stat(places.at(root, s["file"]))
                    at = getattr(at, "st_birthtime", at.st_ctime)
                except OSError:
                    continue
                if at > then:
                    out.append((at, s["file"]))
            return [f for _, f in sorted(out, reverse=True)][:LONG]
        if key == "while" or a.get("unheard"):
            last, then = self.plays.last(), time.time() - A_WHILE
            songs = [s for s in songs if last.get(s["file"], 0) < then]
        if a.get("moods"):
            songs = [s for s in songs if s.get("mood") in a["moods"]]
        if a.get("genre"):
            want = a["genre"].casefold()
            songs = [s for s in songs if want in (s["genre"] or "").casefold() or want in (s.get("style") or "").casefold()]
        pick.shuffle(songs)
        out, each = [], collections.Counter()      # not more than a few by the same artist
        for most in (4, 1000):
            for s in songs:
                who = organizer.simple(s["home"] or s["artist"])
                if len(out) < LONG and s["file"] not in out and each[who] < most:
                    out.append(s["file"])
                    each[who] += 1
            if len(out) >= 40:
                break
        return out

    def make(self, key):
        """Build one now. Returns (how many songs, a problem)."""
        a = self._about(key)
        if a is None:
            return 0, "That playlist isn't there any more."
        files = self.choose(key)
        if not files:
            return 0, ("Play some music first, then it can build itself." if key == "most" else
                       "No songs fit yet. Find the mood of your songs under Organize, Smart sort, then try again." if a.get("moods") else "No songs fit.")
        with self.lock:
            ident = (self.on.get(key) or {}).get("list") or ""
            if not self.book.playlist(ident):
                ident = ""
            p, problem = self.book.save_list(a["name"], files, ident)
            self.on[key] = {"list": p["id"], "day": time.strftime("%Y-%m-%d")}
            self.save()
        return len(files), problem

    def off(self, key):
        """Stop building it. The playlist itself stays until you remove it."""
        with self.lock:
            self.on.pop(key, None)
            self.save()

    def add(self, name, moods, genre, unheard):
        with self.lock:
            m = {"id": "mine%d" % (time.time() * 1000), "name": name[:80], "moods": moods, "genre": genre[:40], "unheard": unheard}
            self.mine = (self.mine + [m])[-30:]
            self.save()
        return m["id"]

    def remove(self, key):
        with self.lock:
            self.mine = [m for m in self.mine if m["id"] != key]
            self.on.pop(key, None)
            self.save()

    def by_itself(self):
        """The ones that are on, if it's a new day."""
        today = time.strftime("%Y-%m-%d")
        for key, v in list(self.on.items()):
            if v.get("day") == today:
                continue
            if not self.book.playlist(v.get("list") or "-"):       # you removed it
                self.off(key)
            else:
                self.make(key)
