"""Finds and downloads music videos, for the app.

    python videos.py <jobs.json>      {"height": 1080, "songs": [{id, title, artists, seconds, folder}]}

Prints "@@VIDEO@@{json}" lines:
    {"e": "step", "id", "p", "doing", "speed", "left", "got", "size"}
    {"e": "file", "id", "path"}       downloaded, in the song's `folder`
    {"e": "none", "id"}               there's no music video that clearly fits
    {"e": "error", "id", "text"}

    {"do": "find", "query", "song"}                prints {"e": "found", "rows": [...]}: every video, to choose from
    {"do": "get", "link", "folder", "height"}      prints the events above for the one chosen

By itself, only a video whose name has the song's title, from the artist (or naming the artist), of about
the right length is taken. A guess is never downloaded.
"""

import json
import re
import sys
import time
from pathlib import Path

import organizer
import tube

MARK = "@@VIDEO@@"
SAYS_VIDEO = re.compile(r"\b(?:official|music)\b.{0,12}\bvideo\b|\bM/?V\b|\bvideo ?clip\b", re.I)
NOT_IT = re.compile(r"\b(?:lyrics?|letra|legendado|audio|visuali[sz]er|live|cover|reaction|karaoke|instrumental|"
                    r"teaser|trailer|behind the scenes|making of|amv|nightcore|slowed|sped|8d|3d|loop|"
                    r"dance practice|tutorial|performance|remix|full album|\d+ hours?)\b", re.I)


def report(**event):
    sys.stdout.write("\n" + MARK + json.dumps(event) + "\n")
    sys.stdout.flush()


def score(song, found):
    """How sure it is that `found` is the song's music video; 0 means it isn't."""
    name, channel = found.get("title") or "", found.get("channel") or found.get("uploader") or ""
    key = organizer.title_key(song["title"])
    if not key or key not in organizer.simple(organizer.plain(name)):
        return 0
    if NOT_IT.search(_without(name, song["title"])):
        return 0
    people = organizer.artist_keys(song["artists"])
    by = organizer.simple(organizer.plain(re.sub(r"\s*-\s*topic$|vevo$|official$", "", channel, flags=re.I)))
    if re.search(r"-\s*topic$", channel, re.I):
        return 0                                  # these are only the song with its cover
    theirs = any(p == by or (len(p) > 3 and p in by) for p in people)
    named = any(len(p) > 1 and p in organizer.simple(organizer.plain(name)) for p in people)
    if not theirs and not named:
        return 0
    length, wanted = found.get("duration") or 0, song.get("seconds") or 0
    if length and wanted and not wanted * 0.75 - 10 <= length <= wanted * 1.6 + 75:
        return 0
    says = bool(SAYS_VIDEO.search(name))
    if not says:
        return 0
    return 2 + 3 * theirs + bool(found.get("channel_is_verified")) + ("official" in name.lower())


def _without(name, title):
    """The video's name without the song's own title, so a song called "Live" isn't turned away."""
    return re.sub(re.escape(title), " ", name, flags=re.I)


def look(ydl, song):
    query = "ytsearch8:%s %s official music video" % (song["artists"][0], song["title"])
    entries = (ydl.extract_info(query, download=False) or {}).get("entries") or []
    best = max(entries, key=lambda e: score(song, e or {}), default=None)
    return best["id"] if best and score(song, best) >= 3 else None


FAN = re.compile(r"\bfan[\s-]?(?:made|edit|video|film|cam)?\b|\bunofficial\b|\bamv\b|\bmade by me\b|\bmy (?:edit|version|video)\b|\banimat\w+|\bedit\b", re.I)
LYRIC = re.compile(r"\b(?:lyrics?|letra|legendado|paroles|karaoke)\b", re.I)
STAGE = re.compile(r"\b(?:live|concert|performance|session|acoustic|tour|festival)\b", re.I)
STILL = re.compile(r"\b(?:official )?audio\b|\bvisuali[sz]er\b", re.I)
NEVER = re.compile(r"\b(?:reaction|reacts?|reacting|review|tutorial|lesson|behind the scenes|making of|teaser|trailer|\d+ hours?|full album|type beat)\b", re.I)


def kind_of(song, found):
    """What sort of video it is: official, fan, lyrics, live, still (a picture with the song), or "" for another thing."""
    name, channel = found.get("title") or "", found.get("channel") or found.get("uploader") or ""
    rest = _without(name, song["title"])
    key = organizer.title_key(song["title"])
    simple = organizer.simple(organizer.plain(name))
    if not key or key not in simple and organizer.simple(organizer.plain(song["title"])) not in simple or NEVER.search(rest):
        return ""
    people = [p for p in organizer.artist_keys(song["artists"]) if len(p) > 1]
    by = organizer.simple(organizer.plain(re.sub(r"\s*-\s*topic$|vevo$|official$", "", channel, flags=re.I)))
    theirs = any(p == by or (len(p) > 3 and p in by) for p in people)
    if not theirs and not any(p in simple for p in people):
        return ""
    if re.search(r"-\s*topic$", channel, re.I):
        return ""
    length, wanted = found.get("duration") or 0, song.get("seconds") or 0
    if not length or wanted and not wanted * 0.5 - 10 <= length <= wanted * 2 + 120:
        return ""
    if LYRIC.search(rest):
        return "lyrics"
    if STAGE.search(rest):
        return "live"
    if STILL.search(rest):
        return "still"
    return "official" if theirs and not FAN.search(rest) else "fan"


def find(job):
    """Every video of a song, official and fan-made, to choose from."""
    import concurrent.futures
    import copies
    song = job["song"]
    name = "%s %s" % (song["artists"][0], song["title"])
    asks = [job["query"]] if job.get("query") else [name + " official music video", name + " fan made music video", name + " music video edit", name + " amv"]
    found, trouble = {}, []
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for future in [pool.submit(copies.flat, "ytsearch12:" + q) for q in asks]:
            try:
                for e in future.result():
                    kind = kind_of(song, e) or ("fan" if job.get("query") and e.get("duration") else "")
                    if e.get("id") and kind:
                        found.setdefault(e["id"], {
                            "id": e["id"], "link": "https://www.youtube.com/watch?v=" + e["id"], "title": e.get("title") or "",
                            "by": e.get("channel") or e.get("uploader") or "", "seconds": round(e.get("duration") or 0),
                            "views": copies.count(e.get("view_count")), "n": e.get("view_count") or 0, "kind": kind, "sure": score(song, e)})
            except Exception as exc:
                trouble.append("%s: %s" % (type(exc).__name__, exc))
    if not found and trouble:
        return report(e="error", id="", text=trouble[0])
    order = {"official": 0, "fan": 1, "lyrics": 2, "live": 3, "still": 4}
    report(e="found", rows=sorted(found.values(), key=lambda r: (order[r["kind"]], -r["sure"], -r["n"]))[:40])


def main(jobs):
    if jobs.get("do") == "find":
        return find(jobs)
    import yt_dlp
    if jobs.get("do") == "get":
        jobs = {"height": jobs.get("height"), "songs": [{"id": "v", "link": jobs["link"], "folder": jobs["folder"]}]}
    tools = {}
    try:
        from spotdl.utils.deno import get_local_deno_yt_dlp_options
        from spotdl.utils.ffmpeg import get_ffmpeg_path
        tools.update(get_local_deno_yt_dlp_options())
        tools["ffmpeg_location"] = str(get_ffmpeg_path())
    except Exception:
        pass
    quiet = dict(tools, quiet=True, no_warnings=True, noprogress=True, retries=5,
                 logger=type("Quiet", (), {k: staticmethod(lambda *a, **k: None)
                                           for k in ("debug", "info", "warning", "error")})(), **tube.options())
    height = int(jobs.get("height") or 1080)
    for song in jobs["songs"]:
        ident = song["id"]
        try:
            report(e="step", id=ident, p=0.05, doing="Looking for the video")
            with yt_dlp.YoutubeDL(dict(quiet, extract_flat=True)) as ydl:
                video = song["link"].rpartition("=")[2] if song.get("link") else look(ydl, song)
            if not video:
                report(e="none", id=ident)
                continue
            parts, told = {}, [0.0]

            def moved(data):
                size = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                name = data.get("filename") or ""
                parts[name] = (data.get("downloaded_bytes") or 0, size)
                if data.get("status") == "downloading" and time.monotonic() - told[0] >= 0.5:
                    told[0] = time.monotonic()
                    got, all_ = (sum(x[i] for x in parts.values()) for i in (0, 1))
                    report(e="step", id=ident, p=round(0.1 + 0.8 * min(1, got / all_), 3) if all_ else 0.1,
                           doing="Downloading", got=int(got), size=int(all_),
                           speed=int(data.get("speed") or 0), left=data.get("eta"))

            folder = Path(song["folder"])
            folder.mkdir(parents=True, exist_ok=True)
            for turn in range(3):                 # YouTube refuses some kinds of a video now and then: ask for another
                kinds = {} if turn < 1 else {"extractor_args": {"youtube": {"player_client": [["web_safari"], ["tv", "android_vr"]][turn - 1]}}}
                try:
                    with yt_dlp.YoutubeDL(dict(
                            quiet, paths={"home": str(folder)}, outtmpl="%(id)s.%(ext)s", progress_hooks=[moved],
                            format="bv*[ext=mp4][height<=%d]+ba[ext=m4a]/b[ext=mp4][height<=%d]/bv*[height<=%d]+ba/b" % (
                                height, height, height),
                            merge_output_format="mp4", overwrites=False, **kinds)) as ydl:
                        info = ydl.extract_info("https://www.youtube.com/watch?v=" + video, download=True)
                    break
                except yt_dlp.utils.DownloadError:
                    if turn == 2:
                        raise
                    parts.clear()
            made = (info.get("requested_downloads") or [{}])[0].get("filepath") or ""
            if not made or not Path(made).is_file():
                raise RuntimeError("the video file wasn't made")
            report(e="file", id=ident, path=made)
        except Exception as exc:
            report(e="error", id=ident, text="%s: %s" % (type(exc).__name__, exc))


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
