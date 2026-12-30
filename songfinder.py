"""Looks songs up on music websites. Runs on its own, so the app never waits for it.

Started with a file of jobs: {"do": ..., "songs": [{"id", "title", "artist", "album", "seconds"}]}.
Prints "@@FIND@@{json}" lines, one or more per song. It only sends names (and, to identify a
song by listening, a fingerprint of its sound).
    match   {"id", "found": [{"source", "title", "artists", "album", "seconds", "link", "art", "views"}]}
    words   {"id", "synced", "plain", "source"}
    cover   {"id", "file", "source", "title", "artists", "album"}     the picture, saved in "folder"
    listen  {"id", "found": [...]}
    lyrics  {"id", "found": [...]}                    a song with these words; "fit" is how much of them, 0 to 1
    genre   {"id", "genre", "source"}
"""

import concurrent.futures
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MARK = "@@FIND@@"
AGENT = "MusicLibraryHelper/1.0"
LOCK = threading.Lock()


def report(**event):
    with LOCK:
        sys.stdout.write("\n" + MARK + json.dumps(event) + "\n")
        sys.stdout.flush()


def fetch(url, limit=4_000_000, timeout=15):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return reply.read(limit)


class Sites:
    def __init__(self):
        self._yt = self._spotify = None
        self.lock, self.next, self.spotify_lock = threading.Lock(), 0.0, threading.Lock()

    @property
    def yt(self):
        with self.lock:
            if self._yt is None:
                from ytmusicapi import YTMusic      # came with spotDL
                self._yt = YTMusic()
            return self._yt

    def youtube(self, query, what, limit=6):
        out = []
        for r in self.yt.search(query, filter=what, limit=limit)[:limit]:
            art = (r.get("thumbnails") or [{}])[-1].get("url") or ""
            if r.get("videoId") and r.get("title"):
                out.append({"source": "YouTube Music" if what == "songs" else "YouTube", "title": r["title"],
                            "artists": [a["name"] for a in r.get("artists") or [] if a.get("name")],
                            "album": (r.get("album") or {}).get("name") or "", "seconds": r.get("duration_seconds") or 0,
                            "link": "https://www.youtube.com/watch?v=" + r["videoId"], "views": r.get("views") or "",
                            "art": re.sub(r"=w\d+-h\d+.*$", "=w600-h600-l90-rj", art) if what == "songs" else ""})
        return out

    def spotify(self, query, limit=5):
        with self.spotify_lock:
            if self._spotify is None:
                import spotdl_live
                spotdl_live.ask_once()
                from spotapi import Song
                self._spotify = Song()
            data = self._spotify.query_songs(query, limit=limit)
        out = []
        for i in data["data"]["searchV2"]["tracksV2"]["items"]:
            d = (i.get("item") or {}).get("data") or {}
            if d.get("name") and str(d.get("uri", "")).startswith("spotify:track:"):
                album = d.get("albumOfTrack") or {}
                art = sorted((album.get("coverArt") or {}).get("sources") or [], key=lambda a: -(a.get("width") or 0))
                out.append({"source": "Spotify", "title": d["name"], "album": album.get("name") or "",
                            "artists": [a["profile"]["name"] for a in d["artists"]["items"]],
                            "seconds": round((d.get("duration") or {}).get("totalMilliseconds", 0) / 1000),
                            "link": "https://open.spotify.com/track/" + d["uri"].rsplit(":", 1)[-1], "views": "",
                            "art": art[0]["url"] if art else ""})
        return out

    def musicbrainz(self, title, artist=""):
        """One question a second at most, as they ask."""
        quote = lambda t: '"%s"' % re.sub(r'(["\\])', r"\\\1", t)
        query = "recording:" + quote(title) + (" AND artist:" + quote(artist) if artist else "")
        with self.lock:
            wait, self.next = max(0, self.next - time.monotonic()), max(self.next, time.monotonic()) + 1.1
        time.sleep(wait)
        data = json.loads(fetch("https://musicbrainz.org/ws/2/recording/?" + urllib.parse.urlencode(
            {"query": query, "fmt": "json", "limit": "4"}), timeout=8))
        return [{"source": "MusicBrainz", "title": r["title"], "seconds": round((r.get("length") or 0) / 1000),
                 "artists": [c["name"] for c in r.get("artist-credit") or [] if isinstance(c, dict)],
                 "album": ((r.get("releases") or [{}])[0]).get("title") or "", "art": "", "views": "",
                 "link": "https://musicbrainz.org/recording/" + r["id"]}
                for r in data.get("recordings") or [] if r.get("score", 0) >= 80]


SITES = Sites()


def quietly(fn, *args):
    try:
        return fn(*args)
    except Exception:
        return []


def match(song, job):
    query = song.get("query") or " ".join(x for x in (song.get("artist"), song.get("title")) if x)
    found = quietly(SITES.youtube, query, "videos", 8) + quietly(SITES.youtube, query, "songs", 5)
    found += quietly(SITES.spotify, query)
    if song.get("title") and not song.get("covers"):
        found += quietly(SITES.musicbrainz, song["title"], song.get("artist") or "")
    if song.get("original"):                  # whose song a cover is of
        found += [dict(f, original=True) for f in quietly(SITES.spotify, song["original"])]
    report(id=song["id"], found=found)


def words(song, job):
    report(id=song["id"], **lookup(song))


def lookup(song):
    """The words of a song: {"synced", "plain", "source"}"""
    synced = plain = source = ""
    ask = {"track_name": song["title"], "artist_name": song["artist"]}
    try:
        try:
            got = [json.loads(fetch("https://lrclib.net/api/get?" + urllib.parse.urlencode(
                dict(ask, album_name=song.get("album") or "", duration=song.get("seconds") or 0))))]
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            got = json.loads(fetch("https://lrclib.net/api/search?" + urllib.parse.urlencode(ask)))
        want = song.get("seconds") or 0
        good = [g for g in got if isinstance(g, dict) and (not want or not g.get("duration") or abs(g["duration"] - want) <= 4)]
        good.sort(key=lambda g: not g.get("syncedLyrics"))
        if good:
            synced, plain = good[0].get("syncedLyrics") or "", good[0].get("plainLyrics") or ""
            source = "LRCLIB"
            if good[0].get("instrumental") and not synced and not plain:
                return {"synced": "", "plain": "", "source": "", "instrumental": True}
    except Exception:
        pass
    if not synced and not plain:
        try:
            for f in SITES.youtube(song["artist"] + " " + song["title"], "songs", 3):
                import organizer
                if (organizer.title_key(f["title"]) != organizer.title_key(song["title"])
                        or not organizer.artist_keys(f["artists"]) & organizer.artist_keys([song["artist"]])
                        or (song.get("seconds") and abs(f["seconds"] - song["seconds"]) > 4)):
                    continue
                page = SITES.yt.get_watch_playlist(f["link"].rsplit("=", 1)[-1]).get("lyrics")
                got = SITES.yt.get_lyrics(page, timestamps=True) if page else None
                lines = (got or {}).get("lyrics")
                if isinstance(lines, str):
                    plain = lines
                elif lines:
                    stamp = lambda ms: "[%02d:%02d.%02d]" % (ms // 60000, ms // 1000 % 60, ms % 1000 // 10)
                    synced = "\n".join(stamp(x.start_time) + x.text for x in lines)
                    plain = "\n".join(x.text for x in lines)
                source = "YouTube Music"
                break
        except Exception:
            pass
    if synced and not plain:
        plain = re.sub(r"^(?:\[[^\]]*\])+ ?", "", synced, flags=re.M)
    return {"synced": synced, "plain": plain, "source": source}


def threes(text):
    w = re.findall(r"[^\W_]+", re.sub(r"['’]", "", text.casefold()))
    return {tuple(w[i:i + 3]) for i in range(len(w) - 2)}


def lyrics(song, job):
    """Which song has these words (written down by ear, so some are wrong)?"""
    said = song["text"].split()
    size = 9
    pieces = [said[i:i + size] for i in range(0, max(1, len(said) - size + 1), size)]
    pieces.sort(key=lambda p: -len({x.casefold() for x in p}))
    found, seen = [], set()
    for p in pieces[:4]:
        for f in quietly(SITES.youtube, " ".join(p), "songs", 4) + quietly(SITES.spotify, " ".join(p), 4):
            key = re.sub(r"\W+", "", (f["title"] + (f["artists"] or [""])[0]).casefold())
            if f["artists"] and key not in seen:
                seen.add(key)
                found.append(f)
    heard = threes(song["text"])
    best = []
    for f in found[:14]:
        theirs = lookup({"title": re.sub(r"\s*[(\[](?:feat|ft|with)\b[^)\]]*[)\]]", "", f["title"], flags=re.I), "artist": f["artists"][0],
                         "album": f["album"], "seconds": f["seconds"]})["plain"]
        fit = len(heard & threes(theirs)) / len(heard) if theirs and heard else 0
        if fit >= .1:
            best.append(dict(f, fit=round(fit, 2), off=abs(f["seconds"] - (song.get("seconds") or f["seconds"]))))
    best.sort(key=lambda f: (-round(f["fit"], 1), f["off"]))
    report(id=song["id"], found=best[:3])


def cover(song, job):
    import organizer
    found = quietly(SITES.spotify, song["artist"] + " " + song["title"]) + quietly(
        SITES.youtube, song["artist"] + " " + song["title"], "songs", 4)
    for f in found:
        if (f["art"] and organizer.title_key(f["title"]) == organizer.title_key(song["title"])
                and organizer.artist_keys(f["artists"]) & organizer.artist_keys([song["artist"]])
                and (not song.get("seconds") or not f["seconds"] or abs(f["seconds"] - song["seconds"]) <= 6)):
            try:
                data = fetch(f["art"])
            except Exception:
                continue
            if data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG":
                name = re.sub(r"\W", "", song["key"]) + ".img"
                Path(job["folder"], name).write_bytes(data)
                return report(id=song["id"], file=name, source=f["source"], title=f["title"], artists=f["artists"],
                              album=f["album"])
    report(id=song["id"], file="")


def mix(song, job):
    """The YouTube video a song (often a mix) was taken from: who uploaded it, and when."""
    import copies
    import organizer
    want = copies.words(song["query"])
    best = None
    for f in copies.youtube(song["query"]):
        theirs = copies.words(f["title"] + " " + f["by"])
        fits = len(want & theirs) / len(want) if want else 0
        off = abs(f["seconds"] - song["seconds"]) if song.get("seconds") else None
        if fits < 0.5 or off is not None and off > max(15, song["seconds"] * .02) and (fits < .8 or off > song["seconds"] * .25):
            continue
        score = 60 * fits + (0 if off is None else 36 if off <= 3 else 24 if off <= 15 else 0)
        if organizer.version_of(f["title"]) != organizer.version_of(song["query"]):
            score -= 10
        if best is None or score > best[0]:
            best = (score, f)
    if not best:
        return report(id=song["id"], found=[])
    import yt_dlp
    with yt_dlp.YoutubeDL(dict(copies.quiet(), skip_download=True)) as ydl:
        info = ydl.extract_info(best[1]["link"], download=False, process=False)
    day = info.get("upload_date") or ""
    report(id=song["id"], found=[dict(best[1], sure=min(97, round(best[0])), title=info.get("title") or best[1]["title"],
                                      by=info.get("channel") or info.get("uploader") or best[1]["by"],
                                      date="-".join((day[:4], day[4:6], day[6:8])) if len(day) == 8 else "")])


def spotify(song, job):
    report(id=song["id"], found=SITES.spotify(song["query"], max(1, min(int(song.get("limit") or 5), 30))))


def length(song, job):
    """How long Spotify says a song is."""
    import organizer
    found = [f for f in SITES.spotify(song["artist"] + " " + song["title"])
             if organizer.title_key(f["title"]) == organizer.title_key(song["title"])
             and organizer.artist_keys(f["artists"]) & organizer.artist_keys([song["artist"]])]
    report(id=song["id"], found=found)


GENRES = []


def genre(song, job):
    with SITES.lock:
        if not GENRES:
            import genres
            GENRES.append(genres.Finder())
    kind, source = GENRES[0].find(song["title"], song["artist"], song.get("seconds") or 0)
    report(id=song["id"], genre=kind, source=source)


def clip(path, at):
    """Twelve seconds of a song or video's sound, in a file of its own; or ""."""
    import os
    import subprocess
    import tempfile
    import copies
    handle, piece = tempfile.mkstemp(suffix=".wav", prefix="MusicDownloader-")
    os.close(handle)
    try:
        subprocess.run([copies.ffmpeg(), "-y", "-v", "error", "-ss", "%.1f" % at, "-i", path, "-t", "12", "-vn", "-ac", "1", "-ar", "16000", piece],
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=90, creationflags=0x08000000 if sys.platform == "win32" else 0)
        if os.path.getsize(piece) > 100_000:
            return piece
    except (OSError, subprocess.SubprocessError):
        pass
    Path(piece).unlink(missing_ok=True)
    return ""


def listen(songs, job):
    sys.path.insert(0, job["engine"])
    import asyncio

    async def ask(shazam, path):
        return (await shazam.recognize(path)).get("track") or {}

    async def hear(shazam, song):
        """The song itself; then, if it isn't known by its start (or it's a video), a piece from its middle."""
        path, long = song["path"], song.get("seconds") or 0
        video = path.lower().endswith((".mp4", ".m4v", ".webm", ".mov", ".mkv"))
        track = {} if video else await ask(shazam, path)
        for at in ((.2, .55) if video else (.55,)):
            if track.get("title") or not (video or long > 60):
                break
            piece = clip(path, long * at)
            if piece:
                try:
                    await asyncio.sleep(1.2)
                    track = await ask(shazam, piece)
                finally:
                    Path(piece).unlink(missing_ok=True)
        return track

    async def main():
        from shazamio import Shazam
        shazam = Shazam()
        for song in songs:
            found = []
            try:
                track = await hear(shazam, song)
                if track.get("title"):
                    meta = {m.get("title"): m.get("text") for s in track.get("sections") or [] for m in s.get("metadata") or []}
                    found.append({"source": "Shazam", "title": track["title"], "artists": [track.get("subtitle") or ""],
                                  "album": meta.get("Album") or "", "seconds": 0, "link": track.get("url") or "", "views": "",
                                  "art": (track.get("images") or {}).get("coverart") or ""})
                report(id=song["id"], found=found)
            except Exception as exc:
                report(id=song["id"], found=[], error="%s: %s" % (type(exc).__name__, exc))
            await asyncio.sleep(1.2)           # gently

    asyncio.run(main())


def main(job):
    if job["do"] == "listen":
        return listen(job["songs"], job)
    work = {"spotify": spotify, "match": match, "words": words, "cover": cover, "mix": mix, "length": length, "genre": genre, "lyrics": lyrics}[job["do"]]

    def one(song):
        try:
            work(song, job)
        except Exception as exc:
            report(id=song["id"], error="%s: %s" % (type(exc).__name__, exc))

    with concurrent.futures.ThreadPoolExecutor({"words": 6, "genre": 5, "length": 5, "match": 5}.get(job["do"], 3)) as pool:
        list(pool.map(one, job["songs"]))


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
