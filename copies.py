"""Other copies of a song: finds them online, fetches one, and turns it into a music file.

    python copies.py <job.json>

    {"do": "search", "title", "artist", "query", "seconds"}   -> {"found": [...]}
    {"do": "fetch", "link", "folder"}                         -> {"p": 0.4}, ... {"file": path}
    {"do": "make", "file", "to"}                              -> {"file": path}
    {"do": "cloud", "link"}                                   -> {"name", "found": [...]}   a SoundCloud list

Prints "@@COPY@@{json}" lines; {"error": text} when something went wrong. Runs on its own, so
the app never waits for it.
"""

import concurrent.futures
import json
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import organizer
import tube

MARK = "@@COPY@@"
TOKEN = re.compile(r"\w+")


def report(**event):
    sys.stdout.write("\n" + MARK + json.dumps(event) + "\n")
    sys.stdout.flush()


def words(text):
    return {t for t in TOKEN.findall(organizer.plain(text).casefold().replace("'", "").replace("’", ""))
            if t not in ("the", "a", "and", "feat", "ft", "of", "by", "x")}


def quiet():
    out = dict(quiet=True, no_warnings=True, noprogress=True, retries=5,
               logger=type("Quiet", (), {k: staticmethod(lambda *a, **k: None)
                                         for k in ("debug", "info", "warning", "error")})())
    try:
        from spotdl.utils.deno import get_local_deno_yt_dlp_options
        out.update(get_local_deno_yt_dlp_options())
    except Exception:
        pass
    out.update(tube.options())
    return out


def ffmpeg():
    from spotdl.utils.ffmpeg import get_ffmpeg_path
    return str(get_ffmpeg_path() or "ffmpeg")


# ---- looking ---------------------------------------------------------------------

def youtube_music(query):
    import songfinder
    return [{"source": "YouTube Music", "title": f["title"], "by": ", ".join(f["artists"]), "album": f["album"],
             "seconds": f["seconds"], "link": f["link"], "views": ""} for f in songfinder.SITES.youtube(query, "songs", 6)]


def flat(query):
    import yt_dlp
    with yt_dlp.YoutubeDL(dict(quiet(), extract_flat=True)) as ydl:
        return [e for e in (ydl.extract_info(query, download=False) or {}).get("entries") or [] if e]


def youtube(query):
    return [{"source": "YouTube", "title": e.get("title") or "", "by": e.get("channel") or e.get("uploader") or "", "album": "",
             "seconds": round(e.get("duration") or 0), "link": "https://www.youtube.com/watch?v=" + e["id"],
             "views": count(e.get("view_count"))} for e in flat("ytsearch10:" + query)
            if e.get("id") and e.get("duration")]          # no length: it's live, not a song


def soundcloud(query):
    out = []
    for e in flat("scsearch8:" + query):
        link = (e.get("webpage_url") or "").split("?")[0]
        if re.match(r"https://soundcloud\.com/[^/]+/[^/]+$", link) and (e.get("duration") or 0) > 31:    # 30 seconds: a preview
            out.append({"source": "SoundCloud", "title": e.get("title") or "", "by": e.get("uploader") or "", "album": "",
                        "seconds": round(e["duration"]), "link": link, "views": count(e.get("view_count"))})
    return out


def archive(query):
    """Songs kept by the Internet Archive: free concerts, net labels and old records."""
    import songfinder
    said = " ".join(sorted(words(query)))
    if not said:
        return []
    ask = urllib.parse.urlencode([("q", "mediatype:audio AND (%s)" % " AND ".join(re.findall(r"\w+", said))), ("fl[]", "identifier"), ("fl[]", "title"), ("fl[]", "creator"),
                                  ("rows", "3"), ("output", "json"), ("sort[]", "downloads desc")])
    found, out = json.loads(songfinder.fetch("https://archive.org/advancedsearch.php?" + ask, timeout=10)), []
    for d in ((found.get("response") or {}).get("docs") or [])[:3]:
        ident = str(d.get("identifier") or "")
        if not re.fullmatch(r"[\w.-]+", ident):
            continue
        info = json.loads(songfinder.fetch("https://archive.org/metadata/" + ident, timeout=10))
        by = d.get("creator") or ""
        by = ", ".join(by) if isinstance(by, list) else by
        for f in [f for f in info.get("files") or [] if str(f.get("name", "")).lower().endswith(".mp3")][:200]:
            title = str(f.get("title") or Path(f["name"]).stem)
            if f.get("private") or len(words(title) & words(query)) < min(2, len(words(title))) or not words(title) <= words(query + " " + by) | {"live"}:
                continue
            long = str(f.get("length") or "0")
            seconds = sum(float(x or 0) * 60 ** i for i, x in enumerate(reversed(long.split(":")))) if re.fullmatch(r"[\d:.]+", long) else 0
            out.append({"source": "Internet Archive", "title": title, "by": str(f.get("artist") or by), "album": str(d.get("title") or ""), "seconds": round(seconds),
                        "link": "https://archive.org/download/%s/%s" % (ident, urllib.parse.quote(f["name"])), "views": ""})
            if len(out) >= 4:
                return out
    return out


def get_json(url, timeout=10):
    import songfinder
    return json.loads(songfinder.fetch(url, timeout=timeout))


def audius(query, most=6):
    """Audius: musicians put their own songs there, free for anybody."""
    ask = urllib.parse.urlencode({"query": query, "app_name": "music", "limit": most})
    return [audius_row(t) for t in get_json("https://api.audius.co/v1/tracks/search?" + ask).get("data") or []
            if t.get("is_streamable") and not t.get("is_stream_gated") and re.fullmatch(r"/[\w.-]+/[\w-]+", t.get("permalink") or "")][:most]


def audius_row(t):
    art = (t.get("artwork") or {}).get("480x480") or ""
    return {"source": "Audius", "title": t.get("title") or "", "by": (t.get("user") or {}).get("name") or "", "album": "", "seconds": round(t.get("duration") or 0),
            "link": "https://audius.co" + t["permalink"], "views": count(t.get("play_count")), "art": art if art.startswith("https://") else ""}


def hearthis(query, most=5):
    found = get_json("https://api-v2.hearthis.at/search?" + urllib.parse.urlencode({"t": query, "count": most}))
    out = []
    for t in found if isinstance(found, list) else []:
        link = t.get("permalink_url") or ""
        if re.fullmatch(r"https://hearthis\.at/[\w.-]+/[\w-]+/?", link):
            out.append({"source": "hearthis.at", "title": t.get("title") or "", "by": (t.get("user") or {}).get("username") or "", "album": "",
                        "seconds": int(t.get("duration") or 0), "link": link, "views": count(int(t.get("playback_count") or 0)), "art": ""})
    return out[:most]


# These know what songs there are, with the album and the picture; the sound itself comes from elsewhere.
def deezer(query, most=8):
    return [deezer_row(t) for t in get_json("https://api.deezer.com/search?" + urllib.parse.urlencode({"q": query, "limit": most})).get("data") or [] if t.get("title")]


def deezer_row(t, album=""):
    by = (t.get("artist") or {}).get("name") or ""
    return {"source": "Deezer", "title": t["title"], "artists": [by], "by": by, "album": (t.get("album") or {}).get("title") or album,
            "seconds": t.get("duration") or 0, "link": "", "views": "", "art": (t.get("album") or {}).get("cover_big") or ""}


def apple(query, most=8):
    ask = urllib.parse.urlencode({"term": query, "media": "music", "entity": "song", "limit": most, "country": "US"})
    return [apple_row(t) for t in get_json("https://itunes.apple.com/search?" + ask).get("results") or [] if t.get("trackName")]


def apple_row(t):
    by = t.get("artistName") or ""
    return {"source": "Apple Music", "title": t["trackName"], "artists": [by], "by": by, "album": re.sub(r" - (Single|EP)$", "", t.get("collectionName") or ""),
            "seconds": round((t.get("trackTimeMillis") or 0) / 1000), "link": "", "views": "", "art": (t.get("artworkUrl100") or "").replace("100x100", "600x600")}


def spotify(query):
    import songfinder
    return [{"source": "Spotify", "title": f["title"], "artists": f["artists"], "by": ", ".join(f["artists"]), "album": f["album"], "seconds": f["seconds"],
             "link": "", "views": "", "art": f["art"], "spotify": f["link"].rsplit("/", 1)[-1]} for f in songfinder.SITES.spotify(query, 8)]


SITES = (youtube_music, youtube, soundcloud, audius, archive)
EVERYWHERE = (("Spotify", spotify), ("Apple Music", apple), ("Deezer", deezer), ("YouTube Music", youtube_music), ("YouTube", youtube),
              ("SoundCloud", soundcloud), ("Audius", audius), ("hearthis.at", hearthis), ("Internet Archive", archive))


def everywhere(job):
    """Ask every site about each thing that's wanted. Says each site's answer as it comes."""
    with concurrent.futures.ThreadPoolExecutor(len(EVERYWHERE)) as pool:
        waiting = {pool.submit(ask, query): (n, name) for n, query in enumerate(job["queries"]) for name, ask in EVERYWHERE}
        for future in concurrent.futures.as_completed(waiting):
            n, name = waiting[future]
            try:
                report(q=n, site=name, rows=future.result())
            except Exception as exc:
                report(q=n, site=name, rows=[], trouble="%s: %s" % (type(exc).__name__, str(exc)[:200]))


# ---- what's at a link ------------------------------------------------------------------

def read(job):
    """The songs at a link from any of these sites: one song, an album or a playlist."""
    link = job["link"]
    url = urllib.parse.urlparse(link)
    host, parts, asked = (url.hostname or "").lower(), [p for p in url.path.split("/") if p], urllib.parse.parse_qs(url.query)
    if host == "deezer.com":
        kind, ident = (parts[-2:] + ["", ""])[:2]
        if kind not in ("track", "album", "playlist") or not ident.isdigit():
            return report(error="unreadable")
        got = get_json("https://api.deezer.com/%s/%s" % (kind, ident))
        if kind == "track":
            rows = [deezer_row(got)] if got.get("title") else []
        else:
            rows = [dict(deezer_row(t, got.get("title") or ""), art=(t.get("album") or {}).get("cover_big") or got.get("cover_big") or "")
                    for t in (got.get("tracks") or {}).get("data") or [] if t.get("title")]
        return report(rows=rows, name=got.get("title") or "")
    if host in ("music.apple.com", "itunes.apple.com"):
        ident = (asked.get("i") or [parts[-1].replace("id", "") if parts else ""])[0]
        if not ident.isdigit() or not {"album", "song"} & set(parts):
            return report(error="unreadable")
        got = get_json("https://itunes.apple.com/lookup?" + urllib.parse.urlencode(
            {"id": ident, "entity": "song", "country": parts[0] if re.fullmatch(r"[a-z]{2}", parts[0]) else "US", "limit": 200}))
        rows = [apple_row(t) for t in got.get("results") or [] if t.get("wrapperType") == "track" and t.get("trackName")]
        return report(rows=rows, name=rows[0]["album"] if rows else "")
    if host == "audius.co":
        got = get_json("https://api.audius.co/v1/resolve?" + urllib.parse.urlencode({"url": "https://audius.co" + url.path, "app_name": "music"})).get("data")
        rows = [t for t in (got if isinstance(got, list) else [got]) if isinstance(t, dict)]
        return report(rows=[audius_row(t) for x in rows for t in x.get("tracks") or [x] if t.get("permalink") and t.get("is_streamable")], name="")
    if host == "archive.org":
        if len(parts) < 2 or parts[0] not in ("details", "download") or not re.fullmatch(r"[\w.-]+", parts[1]):
            return report(error="unreadable")
        return archive_item(parts)
    import yt_dlp
    site = {"youtube.com": "YouTube", "music.youtube.com": "YouTube Music", "youtu.be": "YouTube", "hearthis.at": "hearthis.at"}.get(
        host, "SoundCloud" if host.endswith("soundcloud.com") else "Bandcamp")
    if site == "SoundCloud":
        return cloud({"link": link})
    rows = []
    with yt_dlp.YoutubeDL(dict(quiet(), extract_flat="in_playlist", noplaylist=bool(asked.get("v")), playlistend=500)) as ydl:
        info = ydl.extract_info(link, download=False) or {}
    for e in (info.get("entries") if "entries" in info else [info]) or []:
        title = e and (e.get("track") or e.get("title")) or ""
        if not title or title in ("[Private video]", "[Deleted video]"):
            continue
        at = (e.get("webpage_url") or e.get("url") or "").split("?")[0]
        if site.startswith("YouTube"):
            at = "https://www.youtube.com/watch?v=" + e["id"]
        rows.append({"source": site, "title": title, "by": e.get("artist") or e.get("channel") or e.get("uploader") or info.get("artist") or info.get("uploader") or "",
                     "artists": [e["artist"]] if e.get("track") and e.get("artist") else [], "album": e.get("album") or (info.get("title") if site == "Bandcamp" and "entries" in info else "") or "",
                     "seconds": round(e.get("duration") or 0), "link": at, "views": "", "art": e.get("thumbnail") or ""})
    report(rows=rows, name=info.get("title") or "")


def archive_item(parts):
    """The songs in one collection at the Internet Archive."""
    info = get_json("https://archive.org/metadata/" + parts[1])
    about, rows = info.get("metadata") or {}, []
    by = about.get("creator") or ""
    by, only = (by[0] if isinstance(by, list) and by else by), urllib.parse.unquote("/".join(parts[2:])) if parts[0] == "download" else ""
    for f in info.get("files") or []:
        name, long = str(f.get("name") or ""), str(f.get("length") or "0")
        if name.lower().endswith(".mp3") and not f.get("private") and only in ("", name):
            rows.append({"source": "Internet Archive", "title": str(f.get("title") or Path(name).stem), "by": str(f.get("artist") or f.get("creator") or by), "album": str(about.get("title") or ""),
                         "seconds": round(sum(float(x or 0) * 60 ** i for i, x in enumerate(reversed(long.split(":"))))) if re.fullmatch(r"[\d:.]+", long) else 0,
                         "link": "https://archive.org/download/%s/%s" % (parts[1], urllib.parse.quote(name)), "views": "", "art": ""})
    report(rows=rows[:500], name=str(about.get("title") or ""))


def count(n):
    n = n or 0
    for size, word in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= size:
            return "%s%s" % (("%.1f" % (n / size)).replace(".0", ""), word)
    return str(n) if n else ""


def fit(job, f):
    """How well a copy fits the song, so the likeliest come first."""
    title, by = words(job.get("title") or job.get("query") or ""), words(job.get("artist") or "")
    said = words(f["title"] + " " + f["by"])
    score = 50 * (len(title & said) / len(title) if title else .5) + 25 * (len(by & said) / len(by) if by else .5)
    if job.get("seconds") and f["seconds"]:
        off = abs(job["seconds"] - f["seconds"])
        score += 15 if off <= 3 else 8 if off <= 12 else 0 if off <= 45 else -10
    if organizer.version_of(f["title"]) != organizer.version_of(job.get("title") or ""):
        score -= 18
    return score + {"YouTube Music": 6, "YouTube": 2}.get(f["source"], 0)


def search(job):
    query = job.get("query") or " ".join(x for x in (job.get("artist"), job.get("title")) if x)
    found, trouble = {}, []
    with concurrent.futures.ThreadPoolExecutor(len(SITES)) as pool:
        for future in [pool.submit(site, query) for site in SITES]:
            try:
                for f in future.result():
                    old = found.setdefault(f["link"], f)
                    old["views"] = old["views"] or f["views"]
            except Exception as exc:
                trouble.append("%s: %s" % (type(exc).__name__, exc))
    if not found and trouble:
        return report(error=trouble[0])
    out = sorted(found.values(), key=lambda f: -fit(job, f))[:20]
    for f in out:
        f["version"], f["fit"] = organizer.version_of(f["title"]), round(fit(job, f))
    report(found=out)


# ---- getting one --------------------------------------------------------------------

def fetch(job):
    if job["link"].startswith("https://audius.co/"):
        return fetch_audius(job)
    import yt_dlp
    told = [0.0]

    def moved(data):
        size = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
        if data.get("status") == "downloading" and size and time.monotonic() - told[0] > 0.5:
            told[0] = time.monotonic()
            report(p=round(min(1, (data.get("downloaded_bytes") or 0) / size), 3))

    # m4a first: every browser can play it, and it needn't be converted twice
    with yt_dlp.YoutubeDL(dict(quiet(), paths={"home": job["folder"]}, outtmpl="copy.%(ext)s", progress_hooks=[moved],
                               format="ba[ext=m4a][protocol!*=m3u8]/ba[ext=mp3][protocol!*=m3u8]/ba/b", noplaylist=True)) as ydl:
        info = ydl.extract_info(job["link"], download=True)
    made = (info.get("requested_downloads") or [{}])[0].get("filepath") or ""
    if not made or not Path(made).is_file():
        raise RuntimeError("nothing was downloaded")
    report(file=made, title=info.get("title") or "", by=info.get("uploader") or "", date=info.get("upload_date") or "")


def fetch_audius(job):
    import urllib.request
    import songfinder
    got = get_json("https://api.audius.co/v1/resolve?" + urllib.parse.urlencode({"url": job["link"], "app_name": "music"}))["data"]
    ask = urllib.request.Request("https://api.audius.co/v1/tracks/%s/stream?app_name=music" % re.sub(r"\W", "", got["id"]), headers={"User-Agent": songfinder.AGENT})
    to, size = Path(job["folder"]) / "copy.mp3", 0
    with urllib.request.urlopen(ask, timeout=30) as reply, open(to, "wb") as out:
        while size < 300_000_000:
            part = reply.read(1 << 18)
            if not part:
                break
            out.write(part)
            size += len(part)
    if size < 20_000:
        raise RuntimeError("nothing was downloaded")
    report(file=str(to), title=got.get("title") or "", by=(got.get("user") or {}).get("name") or "", date="")


def make(job):
    """A clean MP3 or M4A, with nothing inside but the music."""
    source, to = job["file"], job["to"]
    args = [ffmpeg(), "-y", "-v", "error", "-i", source, "-vn", "-map", "0:a:0", "-map_metadata", "-1"]
    if to.lower().endswith(".mp3"):
        args += ["-c:a", "copy"] if source.lower().endswith(".mp3") else ["-c:a", "libmp3lame", "-b:a", "192k"]
    else:
        args += ["-c:a", "copy"] if source.lower().endswith((".m4a", ".mp4")) else ["-c:a", "aac", "-b:a", "192k"]
        args += ["-movflags", "+faststart"]
    done = subprocess.run(args + [to], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                          creationflags=0x08000000 if sys.platform == "win32" else 0)
    if done.returncode or not Path(to).is_file():
        raise RuntimeError("ffmpeg: " + done.stderr.strip()[-300:])
    report(file=to)


# ---- songs an artist never put out ------------------------------------------------------

def unreleased(job):
    """Everything on YouTube and SoundCloud that might be an unreleased song by the artist."""
    artist = job["artist"]
    asks = [("YouTube", "ytsearch20:%s %s" % (artist, w)) for w in ("unreleased", "unreleased song", "demo", "leaked", "snippet")] + [
        ("SoundCloud", "scsearch%d:%s %s" % (n, artist, w)) for n, w in ((30, "unreleased"), (15, "demo"), (15, ""))]
    found, trouble, homes = {}, [], set()

    def add(source, e, by=""):
        link = "https://www.youtube.com/watch?v=" + e["id"] if source == "YouTube" and e.get("id") else (e.get("webpage_url") or e.get("url") or "").split("?")[0]
        by = e.get("channel") or e.get("uploader") or by
        if not e.get("duration") or source == "SoundCloud" and not re.match(r"https://soundcloud\.com/[^/]+/[^/]+$", link):
            return
        found.setdefault(link, {"source": source, "title": e.get("title") or "", "by": by, "seconds": round(e["duration"]), "link": link, "views": count(e.get("view_count"))})
        if source == "SoundCloud" and organizer.simple(by) == organizer.simple(artist):
            homes.add(link.rsplit("/", 1)[0])

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for source, future in [(s, pool.submit(flat, q)) for s, q in asks]:
            try:
                for e in future.result():
                    add(source, e)
            except Exception as exc:
                trouble.append("%s: %s" % (type(exc).__name__, exc))
    for home in list(homes)[:2]:               # the artist's own page: loose songs that never reached Spotify
        try:
            import yt_dlp
            with yt_dlp.YoutubeDL(dict(quiet(), extract_flat=True, playlistend=100)) as ydl:
                for e in (ydl.extract_info(home + "/tracks", download=False) or {}).get("entries") or []:
                    if e and e.get("duration"):
                        add("SoundCloud", e, artist)
        except Exception as exc:
            trouble.append("%s: %s" % (type(exc).__name__, exc))
    if not found and trouble:
        return report(error=trouble[0])
    report(found=list(found.values()))


# ---- somebody's SoundCloud ---------------------------------------------------------------

def cloud(job):
    """Every song on a SoundCloud page: likes, a playlist, a profile's songs, or one song."""
    import yt_dlp
    sets = re.compile(r"/sets/|/playlists/")
    with yt_dlp.YoutubeDL(dict(quiet(), extract_flat=True)) as ydl:
        info = ydl.extract_info(job["link"], download=False) or {}
        entries = [e for e in (info.get("entries") if "entries" in info else [info]) or [] if e]
        name, ids, more, skipped = info.get("title") or "", [], [], 0
        for e in entries:
            if sets.search(e.get("url") or e.get("webpage_url") or ""):
                more.append(e.get("url") or e.get("webpage_url"))
            elif str(e.get("id") or "").isdigit():
                ids.append(str(e["id"]))
        for link in more[:20]:                  # whole playlists among the likes
            try:
                ids += [str(e["id"]) for e in (ydl.extract_info(link, download=False) or {}).get("entries") or [] if e and str(e.get("id") or "").isdigit()]
            except Exception:
                skipped += 1
        skipped += max(0, len(more) - 20)
        ids = list(dict.fromkeys(ids))
        report(p=0, total=len(ids))
        ie, about = ydl.get_info_extractor("Soundcloud"), {}
        ie.initialize()
        for at in range(0, len(ids), 50):
            for t in ie._call_api("https://api-v2.soundcloud.com/tracks", "songs", query={"ids": ",".join(ids[at:at + 50]), "client_id": ie._CLIENT_ID}) or []:
                about[str(t.get("id"))] = t
            report(p=min(len(ids), at + 50), total=len(ids))
            time.sleep(0.2)
    out = []
    for ident in ids:
        t = about.get(ident)
        if t and t.get("title") and t.get("permalink_url"):
            out.append({"id": "sc" + ident, "title": t["title"], "by": (t.get("user") or {}).get("username") or "", "artist": (t.get("publisher_metadata") or {}).get("artist") or "",
                        "seconds": round((t.get("full_duration") or t.get("duration") or 0) / 1000), "link": t["permalink_url"].split("?")[0],
                        "locked": t.get("policy") in ("SNIP", "BLOCK"), "art": t.get("artwork_url") or "", "genre": t.get("genre") or ""})
    report(found=out, name=name, gone=len(ids) - len(out), skipped=skipped)


if __name__ == "__main__":
    task = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    try:
        {"search": search, "fetch": fetch, "make": make, "unreleased": unreleased, "cloud": cloud, "everywhere": everywhere, "read": read}[task["do"]](task)
    except Exception as exc:
        report(error="%s: %s" % (type(exc).__name__, exc))
