"""Your Wrapped: what you listened to in a week, a month, a year or all along, as numbers for the show (wrapped.js).

It counts what was played here (plays.py) and, when you bring it in, what you played on Spotify. Spotify sends that when you ask for
it: "Account data" has the last year (a few days), "Extended streaming history" has all of it (up to 30 days). Of those files only
the song, the artist, the album, the time and how long you listened are kept, in spotify_history.json next to the app's other notes.
Where you were, on what device and the rest of what's in them isn't. Nothing is sent anywhere.
"""

import collections
import datetime
import json
import re
import threading
import time
import zipfile
from pathlib import Path

import organizer

FILES = re.compile(r"(?:Streaming_?History.*|endsong_\d+)\.json$", re.I)
HEARD = 30                        # seconds: what Spotify counts as a play, and this app too
BIG = 400_000_000                 # a file larger than this isn't one of theirs
MONTHS = 24                       # months to choose from

simple = organizer.simple


def rows_in(data):
    """[(when it ended, seconds, title, artist, album, Spotify id)] from one of Spotify's lists, in either of its two forms."""
    out = []
    for r in data if isinstance(data, list) else []:
        if not isinstance(r, dict):
            continue
        try:
            if "ts" in r:                                                      # the extended history
                title, artist, album = r.get("master_metadata_track_name"), r.get("master_metadata_album_artist_name"), r.get("master_metadata_album_album_name")
                end = datetime.datetime.strptime(str(r["ts"])[:19], "%Y-%m-%dT%H:%M:%S")
                ms, uri = r.get("ms_played"), str(r.get("spotify_track_uri") or "")
            else:                                                              # the account data: the last year
                title, artist, album, uri = r.get("trackName"), r.get("artistName"), "", ""
                end = datetime.datetime.strptime(str(r["endTime"])[:16], "%Y-%m-%d %H:%M")
                ms = r.get("msPlayed")
            seconds = int(ms or 0) // 1000
            if not title or not artist or seconds < HEARD:                     # (podcasts have no title here)
                continue
            out.append((int(end.replace(tzinfo=datetime.timezone.utc).timestamp()), min(seconds, 86400), str(title)[:300], str(artist)[:200], str(album or "")[:300],
                        uri.rsplit(":", 1)[-1] if uri.startswith("spotify:track:") else ""))
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    return out


def read_file(path):
    """Every play in the .zip Spotify sent, in one .json out of it, or in a folder where it was unpacked."""
    path, found, seen = Path(path), [], 0
    wrong = organizer._Plain("There's no listening history in that file. Choose the .zip Spotify sent you. If it only has playlists in it, ask Spotify again and tick “Account data” or “Extended streaming history”.")
    try:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    if FILES.search(info.filename.rsplit("/", 1)[-1]) and info.file_size < BIG:
                        seen += 1
                        found += rows_in(json.loads(z.read(info).decode("utf-8-sig")))
        else:
            # one of several: the others next to it belong to it
            for p in sorted(q for q in path.parent.glob("*.json") if FILES.search(q.name)) if FILES.search(path.name) else [path]:
                if p.stat().st_size < BIG:
                    seen += 1
                    found += rows_in(json.loads(p.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, RecursionError):
        raise organizer._Plain("That file couldn't be read. Choose the .zip file Spotify sent you.")
    if not found:
        raise wrong
    return found


class History:
    """What you played on Spotify: {"songs": [[title, artist, album, id]], "plays": [[when it began, song, seconds]]}, the oldest first."""

    def __init__(self, folder, lock):
        self.store, self.lock, self.n = Path(folder) / "spotify_history.json", lock, 0
        self.songs, self.plays, self.loaded = [], [], False

    def load(self):
        with self.lock:
            if self.loaded:
                return
            kept = organizer.Organizer._load(self.store)
            songs, plays = kept.get("songs"), kept.get("plays")
            if isinstance(songs, list) and isinstance(plays, list):
                self.songs = [s for s in songs if isinstance(s, list) and len(s) == 4]
                if len(self.songs) == len(songs):
                    self.plays = [p for p in plays if isinstance(p, list) and len(p) == 3 and isinstance(p[1], int) and 0 <= p[1] < len(songs)]
            self.loaded = True

    def about(self):
        self.load()
        with self.lock:
            return {"plays": len(self.plays), "from": self.plays[0][0] if self.plays else 0, "to": self.plays[-1][0] if self.plays else 0}

    def add(self, rows):
        """Adds what isn't in yet. The same play in both of Spotify's files, or in a file that's brought in twice, counts once. How many were new."""
        self.load()
        with self.lock:
            songs, at = [list(s) for s in self.songs], {}
            for i, (title, artist, album, ident) in enumerate(songs):
                at[(simple(title), simple(artist))] = i
            key = lambda i, end: (i, end // 60)
            have = {key(i, when + seconds) for when, i, seconds in self.plays}
            fresh = []
            for end, seconds, title, artist, album, ident in sorted(rows, key=lambda r: (not r[5], r[0])):       # the fuller file first
                name = (simple(title) or title, simple(artist) or artist)
                i = at.get(name)
                if i is None:
                    i = at[name] = len(songs)
                    songs.append([title, artist, album, ident])
                else:
                    songs[i][2], songs[i][3] = songs[i][2] or album, songs[i][3] or ident
                minute = end // 60
                if any((i, m) in have for m in (minute - 1, minute, minute + 1)):
                    continue
                have.add((i, minute))
                fresh.append([end - seconds, i, seconds])
            self.songs, self.plays = songs, sorted(self.plays + fresh)
            self.n += 1
            organizer.Organizer._write(self.store, {"songs": self.songs, "plays": self.plays})
            return len(fresh)

    def forget(self):
        with self.lock:
            self.songs, self.plays, self.loaded = [], [], True
            self.n += 1
            organizer.Organizer._write(self.store, {"songs": [], "plays": []})


# ---- the periods -------------------------------------------------------------------------

def span(which, today=None):
    """(first day, the day after the last) of "2026", "2026-12", "2026-12-28" (the week that starts that day) or "all"."""
    if which == "all":
        return datetime.date(1970, 1, 1), datetime.date(9999, 1, 1)
    parts = [int(x) for x in which.split("-")]
    if len(parts) == 1:
        return datetime.date(parts[0], 1, 1), datetime.date(parts[0] + 1, 1, 1)
    if len(parts) == 2:
        first = datetime.date(parts[0], parts[1], 1)
        return first, (first + datetime.timedelta(days=32)).replace(day=1)
    first = datetime.date(*parts)
    return first, first + datetime.timedelta(days=7)


def before(which):
    """The period in front of this one, or "" (there's none before "all")."""
    if which == "all":
        return ""
    first, _ = span(which)
    last = first - datetime.timedelta(days=1)
    return {4: "%d" % last.year, 7: last.strftime("%Y-%m")}.get(len(which), (first - datetime.timedelta(days=7)).isoformat())


def monday(day):
    return day - datetime.timedelta(days=day.weekday())


def kind_of_listener(f):
    """(name, what it says) for how somebody listened. `f` has the shares it goes by; the first one that fits."""
    pc = lambda x: "%d%%" % round(x * 100)
    hour = lambda h: "%d %s" % (h % 12 or 12, "AM" if h < 12 else "PM")
    for name, fits, words in (
            ("The Devotee", f["top_artist"] >= .25 and f["artists"] >= 3, "%s of everything you played was by %s. When you find someone good, you stay." % (pc(f["top_artist"]), f["artist"])),
            ("The Night Owl", f["night"] >= .33, "%s of your listening happened between 10 PM and 5 AM. The best songs come out after dark." % pc(f["night"])),
            ("The Early Bird", f["morning"] >= .33, "%s of your listening happened between 5 and 10 AM. You start the day with a soundtrack." % pc(f["morning"])),
            ("The Repeater", f["again"] >= 6, "You played each song %s times on average. If it's good once, it's good again." % ("%.1f" % f["again"]).rstrip("0").rstrip(".")),
            ("The Explorer", f["again"] <= 2 and f["songs"] >= 40, "%s different songs, and you rarely played one twice. You're always looking for the next one." % format(f["songs"], ",")),
            ("The Weekender", f["weekend"] >= .45, "%s of your listening was on Saturdays and Sundays. The week can wait." % pc(f["weekend"])),
            ("The Marathoner", f["a_day"] >= 180, "%s on the days you listened, on average. Silence isn't really your thing." % ("%d hours" % round(f["a_day"] / 60)))):
        if fits:
            return {"name": name, "words": words}
    return {"name": "The Regular", "words": "Music all over the day, most of all around %s. It's simply always with you." % hour(f["peak"])}


class Wrapped:
    def __init__(self, folder, lock, plays, songs, choose):
        """`songs()`: the library. `choose()`: asks for a file, (path, why not)."""
        self.lock, self.plays, self.songs, self.choose = lock, plays, songs, choose
        self.spotify = History(folder, lock)
        self.kept = {}                            # the rows, put together once until something changes
        self.busy = threading.Lock()

    # ---- all plays, from both places ----------------------------------------------------
    def rows(self):
        """[(when, seconds, song key)], {song key: about it}, the oldest first."""
        self.spotify.load()
        library = self.songs()
        with self.lock:
            mine, theirs, names = [tuple(r) for r in self.plays.rows], list(self.spotify.plays), list(self.spotify.songs)
        sign = (len(mine), mine[-1][0] if mine else 0, mine[-1][4] if mine else 0, len(theirs), self.spotify.n, len(library))
        if self.kept.get("sign") == sign:
            return self.kept["rows"], self.kept["about"]
        by_file, by_id, by_name = {}, {}, {}
        for s in library:
            by_file[s["file"]] = s
            if s.get("spotify"):
                by_id.setdefault(s["spotify"], s)
            for who in {s["home"], s["artist"].split(", ")[0]}:
                by_name.setdefault((simple(s["title"]), simple(who)), s)
        about, rows = {}, []

        def known(song, title, artist, album):
            who = (song and song["home"]) or artist.split(", ")[0] or "Unknown artist"
            title = (song and song["title"]) or title
            key = simple(title) + "|" + simple(who)
            if key not in about:
                about[key] = {"title": title, "artist": who, "album": (song and song["album"]) or album, "file": song["file"] if song else "",
                              "genre": (song and (song["genre"] or song.get("style"))) or "", "mood": (song and song.get("mood")) or ""}
            elif song and not about[key]["file"]:
                about[key].update(file=song["file"], genre=song["genre"] or song.get("style") or "", mood=song.get("mood") or "", album=song["album"] or about[key]["album"])
            return key

        for when, file, title, artist, seconds in mine:
            rows.append((when, seconds, known(by_file.get(file) or by_name.get((simple(title), simple(artist.split(", ")[0]))), title, artist, "")))
        keys = [known(by_id.get(ident) or by_name.get((simple(title), simple(artist))), title, artist, album) for title, artist, album, ident in names]
        rows += [(when, seconds, keys[i]) for when, i, seconds in theirs]
        rows.sort()
        self.kept = {"sign": sign, "rows": rows, "about": about}
        return rows, about

    def choices(self):
        """What can be looked at: how much there is in each year and month, this week and all along."""
        rows, _ = self.rows()
        years, months, week = collections.Counter(), collections.Counter(), 0
        since = time.mktime(monday(datetime.date.today()).timetuple())
        for when, seconds, _ in rows:
            t = time.localtime(when)
            years["%d" % t.tm_year] += seconds
            months["%d-%02d" % (t.tm_year, t.tm_mon)] += seconds
            week += seconds if when >= since else 0
        listed = lambda c: [{"id": k, "minutes": round(v / 60)} for k, v in sorted(c.items(), reverse=True)]
        return {"week": {"id": monday(datetime.date.today()).isoformat(), "minutes": round(week / 60)}, "months": listed(months)[:MONTHS], "years": listed(years),
                "all": {"id": "all", "minutes": round(sum(years.values()) / 60)}, "spotify": self.spotify.about(),
                "own": self.plays.rows[0][0] if self.plays.rows else 0, "since": rows[0][0] if rows else 0}

    # ---- the numbers of one of them ---------------------------------------------------------
    def make(self, which):
        if which != "all" and not re.fullmatch(r"\d{4}(-\d\d(-\d\d)?)?", which or ""):
            raise organizer._Plain("Choose a week, a month or a year.")
        try:
            first, after = span(which)
        except (ValueError, OverflowError):
            raise organizer._Plain("Choose a week, a month or a year.")
        rows, about = self.rows()
        stamp = lambda d: time.mktime(d.timetuple()) if 1970 < d.year < 9999 else (0 if d.year <= 1970 else 1e12)
        lo, hi = stamp(first), stamp(after)
        mine = [r for r in rows if lo <= r[0] < hi]
        if not mine:
            return {"which": which, "plays": 0}
        n, long, by_day, hours, week, artist_n, artist_s, album_n, day_song = (collections.Counter() for _ in range(9))
        for when, seconds, key in mine:
            t, a = time.localtime(when), about[key]
            day = datetime.date(t.tm_year, t.tm_mon, t.tm_mday)
            n[key] += 1
            long[key] += seconds
            by_day[day] += seconds
            hours[t.tm_hour] += seconds
            week[t.tm_wday] += seconds
            artist_n[a["artist"]] += 1
            artist_s[a["artist"]] += seconds
            if a["album"]:
                album_n[(a["album"], a["artist"])] += 1
            day_song[(day, key)] += 1
        total = sum(long.values())
        song = lambda key, **more: dict({k: about[key][k] for k in ("title", "artist", "album", "file")}, n=n[key], minutes=round(long[key] / 60), **more)
        best = sorted(n, key=lambda k: (-n[k], -long[k], k))
        face = {}                                     # a song of each artist and album that's here, for its picture
        for key in best:
            a = about[key]
            if a["file"]:
                face.setdefault(a["artist"], a["file"])
                face.setdefault((a["album"], a["artist"]), a["file"])
        big = max(by_day, key=lambda d: (by_day[d], d))
        days = sorted(by_day)
        run = best_run = (days[0], 1)
        for was, d in zip(days, days[1:]):
            run = (run[0], run[1] + 1) if (d - was).days == 1 else (d, 1)
            best_run = run if run[1] > best_run[1] else best_run
        kinds = collections.Counter()
        for key in n:
            for g in {x.strip() for x in re.split(r"[;,/]", about[key]["genre"]) if x.strip()}:
                kinds[g[:1].upper() + g[1:]] += long[key]
        with_kind = sum(long[k] for k in n if about[k]["genre"])
        earlier = [r for r in rows if r[0] < lo]
        old_songs, old_artists = {r[2] for r in earlier}, {about[r[2]]["artist"] for r in earlier}
        prev = before(which)
        was = 0
        if prev:
            a, b = span(prev)
            was = sum(r[1] for r in rows if stamp(a) <= r[0] < stamp(b))
        opening = mine[0]
        top = artist_n.most_common(1)[0][0]
        share = lambda hs: sum(hours[h] for h in hs) / total
        first_day, last_day = max(first, days[0]) if which == "all" else first, min(after, days[-1] + datetime.timedelta(days=1)) if which == "all" else after
        return {
            "which": which, "plays": len(mine), "minutes": round(total / 60), "songs_n": len(n), "artists_n": len(artist_n), "days_n": len(by_day),
            "from": days[0].isoformat(), "to": days[-1].isoformat(), "start": first_day.isoformat(), "end": last_day.isoformat(),
            "songs": [song(k) for k in best[:5]],
            "artists": [{"name": a, "n": artist_n[a], "minutes": round(artist_s[a] / 60), "file": face.get(a, "")} for a in sorted(artist_n, key=lambda a: (-artist_n[a], -artist_s[a], a))[:5]],
            "albums": [{"name": a, "artist": w, "n": k, "file": face.get((a, w), "")} for (a, w), k in album_n.most_common(5)],
            "genres": [{"name": g, "share": round(v / with_kind, 3)} for g, v in kinds.most_common(5)] if with_kind else [], "genre_known": round(with_kind / total, 2),
            "earlier": bool(earlier), "first": dict(song(opening[2]), when=opening[0]),
            "big": {"day": big.isoformat(), "minutes": round(by_day[big] / 60), "song": song(max((k for d, k in day_song if d == big), key=lambda k: (day_song[(big, k)], n[k])))},
            "run": {"from": best_run[0].isoformat(), "days": best_run[1]},
            "hours": [round(hours[h] / 60) for h in range(24)], "week": [round(week[d] / 60) for d in range(7)], "days": {d.isoformat(): round(v / 60) for d, v in by_day.items()},
            "new_songs": sum(1 for k in n if k not in old_songs) if earlier else 0, "new_artists": sum(1 for a in artist_n if a not in old_artists) if earlier else 0,
            "was": {"which": prev, "minutes": round(was / 60)} if was else None,
            "you": kind_of_listener({"top_artist": artist_n[top] / len(mine), "artist": top, "artists": len(artist_n), "night": share((22, 23, 0, 1, 2, 3, 4)), "morning": share((5, 6, 7, 8, 9)),
                                     "again": len(mine) / len(n), "songs": len(n), "weekend": (week[5] + week[6]) / total if (last_day - first_day).days > 13 else 0,
                                     "a_day": total / 60 / len(by_day), "peak": max(range(24), key=lambda h: hours[h])}),
            "own": self.plays.rows[0][0] if self.plays.rows else 0, "spotify": self.spotify.about()}

    # ---- bringing in Spotify's file ------------------------------------------------------------
    def bring(self):
        path, why = self.choose()
        if not path:
            return {"ok": not why, "message": why or ""}
        return self.take(path)

    def take(self, path):
        if not self.busy.acquire(blocking=False):
            raise organizer._Plain("It's reading a file already.")
        try:
            new = self.spotify.add(read_file(path))
        finally:
            self.busy.release()
        a = self.spotify.about()
        when = lambda t: datetime.date.fromtimestamp(t).strftime("%B %Y")
        return {"message": "%s from %s to %s are in." % (("%s plays" % format(new, ",")) if new != 1 else "1 play", when(a["from"]), when(a["to"])) if new else "Everything in that file was in already.", "new": new, "spotify": a}
