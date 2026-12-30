"""Runs spotDL exactly as usual, and also reports which songs it found, how far along each
one is and where it saved it. The app reads those "@@LIVE@@" lines.

Started with "--library <file>", it first leaves out the songs you already have, so nothing
is downloaded twice. "--pace <file>" keeps it from asking YouTube for more than it likes (gentle.py).
It makes no extra requests, and downloads exactly as spotDL would. If a future spotDL is built
differently, the reports simply stop and the download carries on.
"""

import json
import sys
import time

MARK = "@@LIVE@@"


def report(**event):
    try:
        sys.stdout.write("\n" + MARK + json.dumps(event) + "\n")
        sys.stdout.flush()
    except Exception:
        pass


def song_id(song):
    return str(song.url or song.song_id or song.display_name)


def watch(cls, name, tell, after=False):
    """Call tell(...) just before (or after) cls.name(...) runs. tell can't break it."""
    original = getattr(cls, name)

    def wrapped(self, *args, **kwargs):
        def safely():
            try:
                tell(self, *args, **kwargs)
            except Exception:
                pass
        if not after:
            safely()
        result = original(self, *args, **kwargs)
        if after:
            safely()
        return result

    setattr(cls, name, wrapped)


def ask_once():
    """Before every look-up, spotDL asks a website for a code that rarely changes. That site
    has gone, so each look-up lost 3 seconds before using the code it already has. Now it
    asks once and remembers the answer."""
    try:
        import spotapi.client as client
        import threading
        ask, lock, kept = client.get_latest_totp_secret, threading.Lock(), []

        def remembered():
            with lock:
                if not kept:
                    kept.append(ask())
                return kept[0]

        client.get_latest_totp_secret = remembered
    except Exception:
        pass


def about(song):
    """What the app wants to know about a song."""
    artists = list(song.artists or ([song.artist] if song.artist else []))
    return {"id": song_id(song), "title": song.name or "", "artist": song.artist or (artists or [""])[0],
            "artists": artists, "seconds": round(song.duration or 0), "album": song.album_name or "",
            "count": getattr(song, "tracks_count", 0) or 0, "by": getattr(song, "album_artist", "") or "",
            "in": song.list_name or "", "cover": song.cover_url or ""}


def leave_out_owned(found, library_file):
    """The songs you don't have yet. Says which ones it left out, and why."""
    import organizer
    with open(library_file, encoding="utf-8") as fh:
        owned = organizer.Owned.load(json.load(fh))
    keep, taken = [], organizer.Repeats(owned.rule == "library")
    for song in found:
        try:
            facts = dict(about(song), id=song_id(song).rstrip("/").rsplit("/", 1)[-1])
            file = owned.find(facts)
            twice = not file and taken.seen(facts)
        except Exception:
            file = twice = ""
        if file or twice:
            report(e="owned", id=song_id(song), file=file or "", why="It's in this list twice" if twice else "")
        else:
            keep.append(song)
    return keep


def why(error):
    """The whole story: spotDL's own words, then what YouTube said underneath."""
    words, seen = [], set()
    while error is not None and id(error) not in seen and len(words) < 4:
        seen.add(id(error))
        words.append("%s: %s" % (type(error).__name__, error))
        error = error.__cause__ or error.__context__
    return "\n".join(words)[:1500]


def keep_pace(pace_file):
    """Wait for a turn before each question to YouTube, and stop asking once it keeps saying no."""
    import gentle
    import live_sort
    from spotdl.providers.audio.base import AudioProvider, AudioProviderError
    with open(pace_file, encoding="utf-8") as fh:
        note = json.load(fh)
    gate, ask = gentle.Gate(bool(note.get("careful")), note.get("starts") or ()), AudioProvider.get_download_metadata

    def in_turn(self, url, *args, **kwargs):
        if "youtube.com/" not in str(url) and "youtu.be/" not in str(url):
            return ask(self, url, *args, **kwargs)
        if not gate.turn():
            raise AudioProviderError(gentle.REFUSED)
        try:
            answer = ask(self, url, *args, **kwargs)
        except Exception as exc:
            gate.answer(live_sort.robot_check(why(exc)))
            raise
        gate.answer(False)
        return answer

    AudioProvider.get_download_metadata = in_turn


def choose_lanes(pace_file):
    """Automatic speed: how many songs at once is found out along the way."""
    import lanes
    from spotdl.download.downloader import Downloader
    with open(pace_file, encoding="utf-8") as fh:
        most = json.load(fh).get("lanes")
    if not most:
        return None
    road = lanes.Lanes(most=most, tell=lambda n: report(e="lanes", n=n))
    report(e="lanes", n=road.now)
    get_one = Downloader.search_and_download

    def in_lane(self, song, *args, **kwargs):
        road.enter()
        try:
            return get_one(self, song, *args, **kwargs)
        finally:
            road.leave()

    Downloader.search_and_download = in_lane
    return road


def install(library_file="", pace_file=""):
    ask_once()
    road = None
    if pace_file:
        try:
            road = choose_lanes(pace_file)
        except Exception as exc:
            report(e="note", text="Couldn't choose the speed by itself: %r" % exc)
    if pace_file:
        try:
            keep_pace(pace_file)
        except Exception as exc:
            report(e="note", text="Couldn't set the pace for YouTube: %r" % exc)
    import spotdl.download.downloader as module
    from spotdl.download.downloader import Downloader
    from spotdl.download.progress_handler import SongTracker

    get_all = Downloader.download_multiple_songs

    def get_new_ones(self, found, *args, **kwargs):
        try:
            archive = getattr(self, "url_archive", ())        # songs a Try again doesn't need
            found = [s for s in found if s.url not in archive]
            report(e="songs", songs=[about(s) for s in found])
            if library_file:
                found = leave_out_owned(found, library_file)
            report(e="get", n=len(found))
        except Exception as exc:
            report(e="note", text="Couldn't check your library for songs you already have: %r" % exc)
        return get_all(self, found, *args, **kwargs) if found else []

    Downloader.download_multiple_songs = get_new_ones

    make_name = module.create_file_name     # (it forgets the folders of a song with a very long name)

    def name_with_folders(song, template, *args, **kwargs):
        made = make_name(song, template, *args, **kwargs)
        folders = template.replace("\\", "/").rpartition("/")[0]
        if folders and made.name == str(made):
            try:
                from spotdl.utils.formatter import create_path_object, format_query
                ext = args[0] if args else kwargs.get("file_extension")
                return create_path_object(format_query(song=song, template=folders, santitize=True, file_extension=ext)) / made
            except Exception:
                pass
        return made

    module.create_file_name = name_with_folders

    look_up = module.reinit_song            # (a song whose details can't be looked up fails silently)

    def look_up_or_tell(song):
        try:
            return look_up(song)
        except Exception as exc:
            report(e="error", id=song_id(song), text=why(exc))
            raise

    module.reinit_song = look_up_or_tell

    def step(tracker, share, doing, **more):
        now = time.monotonic()
        moved = abs(share - getattr(tracker, "_told", -1)) >= 0.03
        if moved or doing != getattr(tracker, "_doing", "") or now - getattr(tracker, "_when", 0) >= 0.5:
            tracker._told, tracker._doing, tracker._when = share, doing, now
            report(e="step", id=song_id(tracker.song), p=round(share, 3), doing=doing, **more)

    def downloading(tracker, data, *_, **__):
        size = data.get("total_bytes") or data.get("total_bytes_estimate")
        if data.get("status") == "downloading" and size:
            got = data.get("downloaded_bytes") or 0
            if road:
                road.heard(song_id(tracker.song), int(got))
            step(tracker, 0.2 + 0.6 * min(1, got / size), "Downloading", got=int(got), size=int(size),
                 speed=int(data.get("speed") or 0), left=data.get("eta"))

    watch(SongTracker, "notify_searching", lambda t, *a, **k: step(t, 0.1, "Finding"))
    watch(SongTracker, "notify_getting_meta", lambda t, *a, **k: step(t, 0.2, "Finding"))
    watch(SongTracker, "yt_dlp_progress_hook", downloading)
    watch(SongTracker, "ffmpeg_progress_hook",
          lambda t, done, *a, **k: step(t, 0.8 + 0.15 * done / 100, "Converting"))
    watch(SongTracker, "notify_conversion_complete", lambda t, *a, **k: step(t, 0.95, "Adding details"))
    watch(SongTracker, "set_path", lambda t, path, *a, **k:
          report(e="file", id=song_id(t.song), path=str(path)), after=True)
    watch(SongTracker, "notify_download_skip", lambda t, *a, **k: report(e="skip", id=song_id(t.song)))
    watch(SongTracker, "notify_error", lambda t, message, error, *a, **k: report(
        e="error", id=song_id(t.song), text=why(error)))


if __name__ == "__main__":
    library = pace = ""
    if sys.argv[1:2] == ["--library"]:
        library = sys.argv[2]
        del sys.argv[1:3]
    if sys.argv[1:2] == ["--pace"]:
        pace = sys.argv[2]
        del sys.argv[1:3]
    from spotdl.console import console_entry_point
    try:
        install(library, pace)
    except Exception:
        pass
    console_entry_point()
