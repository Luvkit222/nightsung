"""Checks the auto-sort with made-up files in a temporary folder.

Nothing is downloaded, and your real music library is never opened.
Double-click "Test auto-sort.bat" to run it.
"""

import collections
import contextlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import library_sorter as ls
import music_downloader as md
import organizer as org

# No check asks a real site whether the internet is there: the app's look at it is played here, and counted.
REAL_ONLINE, REAL_PROBE, ASKED = md.live_sort.online, md.live_sort._probe, []
NOBODY = lambda url, *a, **k: ASKED.append(url)
md.live_sort.online, md.live_sort._probe = (lambda: None), NOBODY

RESULTS = []
CHECKS = []


def check(title):
    def add(fn):
        CHECKS.append((title, fn))
        return fn
    return add


def expect(got, wanted, what="result"):
    if got != wanted:
        raise AssertionError("%s was %r, but should be %r" % (what, got, wanted))


def put(path, text="new"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def library(root, musicbrainz=None):
    return ls.Library(root, release_type=lambda a, r: musicbrainz, tries=2, pause=0.05)


def download(root, artist, tracks, release, number, title, ext=".mp3"):
    """A made-up finished download, where spotDL would have put it."""
    return put(Path(root) / "_Incoming" / artist / str(tracks) / release / ("%02d - %s%s" % (number, title, ext)))


def file_release(root, artist, tracks, release, musicbrainz=None):
    lib = library(root, musicbrainz)
    out = [lib.file_song(download(root, artist, tracks, release, n, "Song %d" % n))
           for n in range(1, tracks + 1)]
    expect({r.kind for r in out}, {"filed"}, "what happened")
    return out


def tree(root):
    return sorted(p.relative_to(root).as_posix() for p in Path(root).rglob("*") if p.is_file())


def filed_under(root, kind, artist, release, tracks):
    expect(tree(root), ["%s/%s/%s/%02d - Song %d.mp3" % (artist, kind, release, n, n)
                        for n in range(1, tracks + 1)], "where the songs are")


# ---- the six you asked for ------------------------------------------------

@check("1 track: goes to Singles")
def _(root):
    out = file_release(root, "Nova", 1, "One Night")
    filed_under(root, "Singles", "Nova", "One Night", 1)
    expect(ls.summary(out), "Filed in Nova > Singles > One Night", "the row")


@check("3 tracks: goes to Singles")
def _(root):
    file_release(root, "Nova", 3, "Three Songs")
    filed_under(root, "Singles", "Nova", "Three Songs", 3)


@check("5 tracks with \"EP\" in the title: goes to EPs")
def _(root):
    out = file_release(root, "Nova", 5, "Summer EP")
    filed_under(root, "EPs", "Nova", "Summer EP", 5)
    expect(out[0].check_type, False, "check type")


@check("8 tracks, MusicBrainz says Album: goes to Albums")
def _(root):
    out = file_release(root, "Nova", 8, "Eight", "Albums")
    filed_under(root, "Albums", "Nova", "Eight", 8)
    expect(out[0].check_type, False, "check type")


@check("8 tracks, MusicBrainz says EP: goes to EPs")
def _(root):
    file_release(root, "Nova", 8, "Eight", "EPs")
    filed_under(root, "EPs", "Nova", "Eight", 8)


@check("8 tracks, MusicBrainz can't be reached: goes to Albums, marked \"check type\"")
def _(root):
    out = file_release(root, "Nova", 8, "Eight")
    filed_under(root, "Albums", "Nova", "Eight", 8)
    expect(out[0].check_type, True, "check type")


@check("5 tracks, MusicBrainz can't be reached: goes to EPs, marked \"check type\"")
def _(root):
    out = file_release(root, "Nova", 5, "Deep Blue")   # "Deep" must not count as "EP"
    filed_under(root, "EPs", "Nova", "Deep Blue", 5)
    expect(out[0].check_type, True, "check type")


@check("12 tracks: goes to Albums")
def _(root):
    file_release(root, "Nova", 12, "Twelve")
    filed_under(root, "Albums", "Nova", "Twelve", 12)


@check("Only 1 song of a 12-track album downloaded: still goes to Albums")
def _(root):
    library(root).file_song(download(root, "Nova", 12, "Twelve", 7, "Seven"))
    expect(tree(root), ["Nova/Albums/Twelve/07 - Seven.mp3"], "where the song is")


@check("Artist and release folders in different letter case: the existing ones are used")
def _(root):
    put(Path(root) / "THE NOVAS" / "albums" / "first light" / "01 - Dawn.mp3", "old")
    library(root).file_song(download(root, "The Novas", 12, "First Light", 2, "Noon"))
    names = [p.name for p in Path(root).iterdir() if p.name != "_Incoming"]
    expect(names, ["THE NOVAS"], "the artist folders")
    expect((Path(root) / "THE NOVAS/albums/first light/02 - Noon.mp3").exists(), True, "song filed")


@check("Song already in the library (as another audio type): your copy is left alone")
def _(root):
    mine = put(Path(root) / "Nova" / "Albums" / "Twelve" / "03 - Don't Stop.flac", "MY COPY")
    r = library(root).file_song(download(root, "Nova", 12, "Twelve", 3, "Don't Stop"))
    expect(r.kind, "owned", "what happened")
    expect(mine.read_text(), "MY COPY", "your copy")
    expect(tree(root), ["Nova/Albums/Twelve/03 - Don't Stop.flac",
                        "_Incoming/Already in library/03 - Don't Stop.mp3"], "where things are")
    expect(ls.summary([r]), "Already in your library", "the row")


# ---- the rest of the rules ------------------------------------------------

@check("The same song twice: neither copy in \"Already in library\" is overwritten")
def _(root):
    put(Path(root) / "Nova/Albums/Twelve/03 - Stop.mp3", "MY COPY")
    for text in ("first", "second"):
        p = download(root, "Nova", 12, "Twelve", 3, "Stop")
        p.write_text(text)
        library(root).file_song(p)
    aside = Path(root) / "_Incoming/Already in library"
    expect(sorted(p.read_text() for p in aside.iterdir()), ["first", "second"], "the copies")


@check("Release already filed under another type: that folder is used")
def _(root):
    put(Path(root) / "Nova/EPs/Twelve/01 - Song 1.mp3", "old")
    library(root).file_song(download(root, "Nova", 12, "Twelve", 2, "Song 2"))
    expect((Path(root) / "Nova/EPs/Twelve/02 - Song 2.mp3").exists(), True, "song filed")
    expect((Path(root) / "Nova/Albums").exists(), False, "a second folder")


@check("Library that keeps singles loose: new singles go straight into Singles")
def _(root):
    for n in (1, 2):
        put(Path(root) / ("Other/Singles/01 - Loose %d.mp3" % n))
    put(Path(root) / "Other/Singles/In a folder/01 - In a folder.mp3")
    r = library(root).file_song(download(root, "Nova", 1, "One Night", 1, "One Night"))
    expect((Path(root) / "Nova/Singles/01 - One Night.mp3").exists(), True, "song filed")
    expect(ls.summary([r]), "Filed in Nova > Singles", "the row")


@check("Library that keeps singles in folders: new singles get their own folder")
def _(root):
    for n in (1, 2):
        put(Path(root) / ("Other/Singles/Single %d/01 - Single %d.mp3" % (n, n)))
    put(Path(root) / "Other/Singles/01 - Loose.mp3")
    library(root).file_song(download(root, "Nova", 1, "One Night", 1, "One Night"))
    expect((Path(root) / "Nova/Singles/One Night/01 - One Night.mp3").exists(), True, "song filed")


@check("Folders starting with \"_\", \"Review\" and \"Duplicate Review Files\" are never used")
def _(root):
    for name in ("_Stuff", "Review", "Duplicate Review Files"):
        put(Path(root) / name / "Albums/Twelve/01 - Mine.mp3", "MINE")
    for artist in ("_Stuff", "Review", "duplicate review files"):
        library(root).file_song(download(root, artist, 12, "Twelve", 2, "Song 2"))
    for name in ("_Stuff", "Review", "Duplicate Review Files"):
        expect(tree(Path(root) / name), ["Albums/Twelve/01 - Mine.mp3"], name)


@check("\"Unreleased\" is never touched, even with the same release inside")
def _(root):
    put(Path(root) / "Nova/Unreleased/Twelve/01 - Demo.mp3", "MINE")
    library(root).file_song(download(root, "Nova", 12, "Twelve", 1, "Demo"))
    expect(tree(Path(root) / "Nova/Unreleased"), ["Twelve/01 - Demo.mp3"], "Unreleased")
    expect((Path(root) / "Nova/Albums/Twelve/01 - Demo.mp3").exists(), True, "song filed")


@check("Odd characters: your \"Joey $$\" and \"What_\" folders are still found")
def _(root):
    put(Path(root) / "Joey $$/Albums/What_/01 - Mine.mp3")
    library(root).file_song(download(root, "Joey", 12, "What", 2, "Song 2"))
    expect((Path(root) / "Joey $$/Albums/What_/02 - Song 2.mp3").exists(), True, "song filed")


@check("A file that's in use: stays in _Incoming and says so in plain words")
def _(root):
    p = download(root, "Nova", 12, "Twelve", 1, "Busy")
    with open(p):
        r = library(root).file_song(p)
    expect(r.kind, "stuck", "what happened")
    expect(p.exists(), True, "still in _Incoming")
    expect("used by another program" in ls.summary([r]), True, "the words " + ls.summary([r]))
    expect((Path(root) / "Nova").exists(), False, "an empty artist folder left behind")


@check("A path that's too long: stays in _Incoming and says so in plain words")
def _(root):
    p = download(root, "N", 12, "R", 1, "Long")
    old, ls.MAX_PATH = ls.MAX_PATH, len(str(root)) + 10
    try:
        r = library(root).file_song(p)
    finally:
        ls.MAX_PATH = old
    expect((r.kind, p.exists()), ("stuck", True), "what happened")
    expect("too long" in r.reason, True, "the words")


@check("A playlist: each song goes under its own artist")
def _(root):
    lib = library(root)
    out = [lib.file_song(download(root, "Artist %d" % (n % 9), 12, "Album", n, "Song %d" % n))
           for n in range(1, 25)]
    expect(ls.summary(out), "24 songs filed across 9 artists", "the row")
    expect(len(tree(root)), 24, "songs filed")


# ---- whole downloads, with a pretend spotDL --------------------------------

def run_app(root, script, auto=True, cancel=False, retry_of=None, link="playlist", options=None):
    """Runs the app's real download code; `script` plays the part of spotDL."""
    home = Path(root) / "app"
    home.mkdir(exist_ok=True)
    md.SETTINGS_FILE, md.LOG_FILE = home / "settings.json", home / "log.txt"
    music = Path(root) / "Music"
    music.mkdir(exist_ok=True)
    md.save_settings({"save_folder": str(music), "format": "mp3", "auto_sort": auto, "auto_retry": False, "split_av": False,
                      "left_in_incoming": md.load_settings().get("left_in_incoming", []), **(options or {})})
    app = md.App()
    item = app._new_item(link, "https://open.spotify.com/%s/0000000000" % link, "mp3")
    if retry_of:
        item["left"], item["archive"] = retry_of["left"], retry_of["archive"]
    app.args = None
    play_link(app, item, music, script, cancel)
    return app, item, music


def play_link(app, item, music, script, cancel=False):
    """One link through the app's real download code; `script` plays the part of spotDL."""
    item["started"] = time.time()

    def fake(args, on_line, cwd, **_):
        app.args, app.cwd = args, Path(cwd)
        def song(line, artist=None, tracks=12, album="Album", n=1, title=None):
            if artist:
                put(app.cwd / artist / str(tracks) / album / ("%02d - %s.mp3" % (n, title)), line)
            on_line(line)
        code = script(song, app)
        if cancel:
            item["cancel"] = True
        return code or 0
    real, md.run_streamed = md.run_streamed, fake
    real_mb, ls.MUSICBRAINZ.release_type = ls.MUSICBRAINZ.release_type, lambda a, r: None
    try:
        app._download(item, music)
    finally:
        md.run_streamed, ls.MUSICBRAINZ.release_type = real, real_mb


@check("A whole download: songs land in _Incoming, then file themselves")
def _(root):
    def spotdl(song, app):
        song("Found 2 songs in Mix (Playlist)")
        for n, who in enumerate(("Ann", "Bob"), 1):
            song("%s - Tune: Searching for song" % who)
        song("Ann - Tune: Done", "Ann", n=1, title="Tune")
        song("Bob - Tune: Done", "Bob", n=1, title="Tune")
    app, item, music = run_app(root, spotdl)
    expect(app.args[app.args.index("--output") + 1].startswith(str(music / "_Incoming")), True, "_Incoming used")
    expect(tree(music), ["Ann/Albums/Album/01 - Tune.mp3", "Bob/Albums/Album/01 - Tune.mp3"], "where the songs are")
    expect((item["status"], item["message"]), ("done", "2 songs filed across 2 artists"), "the row")
    expect(list((music / "_Incoming").iterdir()), [], "what's left in _Incoming")


@check("A song is filed as soon as it's done, while others are still downloading")
def _(root):
    seen = []
    def spotdl(song, app):
        song("Ann - A: Searching for song")
        song("Bob - B: Searching for song")
        song("Ann - A: Done", "Ann", title="A")
        for _ in range(100):
            if (app.cwd.parent / "Ann/Albums/Album/01 - A.mp3").exists():
                seen.append(True)
                break
            time.sleep(0.02)
        song("Bob - B: Done", "Bob", title="B")
    run_app(root, spotdl)
    expect(seen, [True], "filed early")


@check("Cancelled: finished songs are filed, a half-finished file is kept aside")
def _(root):
    def spotdl(song, app):
        song("Found 2 songs in Mix (Playlist)")
        song("Ann - Done Song: Searching for song")
        song("Ann - Done Song: Done", "Ann", n=1, title="Done Song")
        song("Ann - Half Song: Searching for song", "Ann", n=2, title="Half Song")
    _, item, music = run_app(root, spotdl, cancel=True)
    expect(tree(music), ["Ann/Albums/Album/01 - Done Song.mp3",
                         "_Incoming/Unfinished/02 - Half Song.mp3"], "where things are")
    expect(item["status"], "cancelled", "the row")


@check("Your own file sitting in _Incoming is never moved")
def _(root):
    put(Path(root) / "Music/_Incoming/mine/12/stuff/01 - Tune.mp3", "MINE")
    put(Path(root) / "Music/_Incoming/notes.mp3", "MINE")
    def spotdl(song, app):
        song("Ann - Tune: Searching for song")
        song("Ann - Tune: Done", "Ann", title="Tune")
    _, _, music = run_app(root, spotdl, link="track")
    expect(tree(music), ["Ann/Albums/Album/01 - Tune.mp3", "_Incoming/mine/12/stuff/01 - Tune.mp3",
                         "_Incoming/notes.mp3"], "where things are")


@check("Retry files a song that was stuck, without downloading it again")
def _(root):
    real, ls.Library._move = ls.Library._move, lambda *a: (_ for _ in ()).throw(PermissionError(13, "busy"))
    def spotdl(song, app):
        song("Ann - Tune: Searching for song")
        song("Ann - Tune: Done", "Ann", title="Tune")
    try:
        _, first, music = run_app(root, spotdl, link="track")
    finally:
        ls.Library._move = real
    expect(first["status"], "problems", "the first try")
    expect(len(tree(music)), 1, "songs still in _Incoming")
    _, again, music = run_app(root, lambda song, app: 0, retry_of=first, link="track")
    expect((again["status"], again["message"]), ("done", "Filed in Ann > Albums > Album"), "the retry")
    expect(tree(music), ["Ann/Albums/Album/01 - Tune.mp3"], "where the song is")


@check("A song that fails: the others are filed and the row says so")
def _(root):
    def spotdl(song, app):
        song("Ann - Good: Searching for song")
        song("Ann - Good: Done", "Ann", title="Good")
        song("Bob - Bad: Searching for song")
        song("LookupError: No results found for song: Bob - Bad")
    _, item, _ = run_app(root, spotdl)
    expect(item["status"], "problems", "the row")
    expect(item["message"].startswith("Filed in Ann > Albums > Album. 1 song couldn't be downloaded."),
           True, "the words " + item["message"])


@check("Switch off: works exactly like today, no sorting")
def _(root):
    def spotdl(song, app):
        song("Ann - Tune: Searching for song")
        song("Ann - Tune: Done")
    app, item, music = run_app(root, spotdl, auto=False, link="track")
    expect(app.args[app.args.index("--output") + 1], str(music / md.TEMPLATES["track"]), "where spotDL saves")
    expect("--archive" in app.args, False, "extra options")
    expect((music / "_Incoming").exists(), False, "_Incoming")
    expect(item["message"], "1 saved.", "the row")


# ---- the Live sort and the plain-English reasons ---------------------------

def says(**event):
    """A line from the program that runs spotDL, for the Live sort."""
    return md.LIVE_MARK + md.json.dumps(event)


FOUND = says(e="songs", songs=[{"id": "1", "title": "Tune", "artist": "Ann"},
                               {"id": "2", "title": "Tune", "artist": "Bob"},
                               {"id": "3", "title": "Lost", "artist": "Cat"}])


def live_state(app):
    live = app.live.snapshot()
    return {s["id"]: s["state"] for s in live["songs"]}, [f["count"] for f in live["folders"]]


@check("Live sort: songs, folders and problems match what really happened")
def _(root):
    moments = []
    def spotdl(song, app):
        song(FOUND)
        moments.append(live_state(app))
        song(says(e="step", id="1", p=0.5))
        moments.append(live_state(app)[0]["1"])
        for n, who in (("1", "Ann"), ("2", "Bob")):      # two songs with the same title
            path = "%s/12/Album/01 - Tune.mp3" % who
            song(says(e="file", id=n, path=path), who, title="Tune")
        song(says(e="error", id="3", text="LookupError: No results found for song: Cat - Lost"))
    app, item, music = run_app(root, spotdl)
    app.live.finish()
    expect(moments, [({"1": "found", "2": "found", "3": "found"}, []), "busy"], "along the way")
    expect(live_state(app), ({"1": "filed", "2": "filed", "3": "look"}, [1, 1]), "at the end")
    expect(app.live.snapshot()["line"], "2 songs filed into 2 folders. 1 failed.", "the last line")
    expect(any(md.LIVE_MARK in text for _, text in app.lines), False, "extra lines in Details")


@check("Live sort: a song that couldn't be moved never flies, and no folder appears")
def _(root):
    real, ls.Library._move = ls.Library._move, lambda *a: (_ for _ in ()).throw(PermissionError(13, "busy"))
    def spotdl(song, app):
        song(FOUND)
        song(says(e="file", id="1", path="Ann/12/Album/01 - Tune.mp3"), "Ann", title="Tune")
    try:
        app, _, _ = run_app(root, spotdl)
    finally:
        ls.Library._move = real
    expect(live_state(app)[0]["1"], "look", "the song")
    expect(live_state(app)[1], [], "the folders")


@check("Live sort: a song you already own goes to \"Already in your library\"")
def _(root):
    put(Path(root) / "Music/Ann/Albums/Album/01 - Tune.mp3", "MINE")
    def spotdl(song, app):
        song(FOUND)
        song(says(e="file", id="1", path="Ann/12/Album/01 - Tune.mp3"), "Ann", title="Tune")
    app, _, music = run_app(root, spotdl)
    expect(live_state(app)[0]["1"], "owned", "the song")
    expect((music / "Ann/Albums/Album/01 - Tune.mp3").read_text(), "MINE", "your copy")


@check("Live sort: garbled reports never upset a download")
def _(root):
    def spotdl(song, app):
        for junk in ("{", "[]", '{"e": "songs", "songs": 5}', '{"e": "file"}', '{"e": "step", "id": "x", "p": "y"}'):
            song(md.LIVE_MARK + junk)
        song("Ann - Tune: Searching for song")
        song("Ann - Tune: Done", "Ann", title="Tune")
    _, item, music = run_app(root, spotdl, link="track")
    expect((item["status"], len(tree(music))), ("done", 1), "the download")


@check("Problems are explained in plain English")
def _(root):
    for words, reason in (
            ("LookupError: No results found for song: Ann - Tune", "couldn't be found on YouTube"),
            ("ERROR: Sign in to confirm you're not a bot", "not a robot"),
            ("HTTP Error 429: Too Many Requests", "asked too often"),
            ("HTTP Error 503: Service Unavailable", "having trouble right now"),
            ("ConnectionError: getaddrinfo failed", "couldn't be reached"),
            ("AudioProviderError: YT-DLP download error - https://x", "click Update"),
            ("OSError: [Errno 28] No space left on device", "disk is full"),
            ("KeyError: 'uri'", "private or deleted"),
            ("Something nobody expected", "Click Try again")):
        got = md.live_sort.explain(["│ except ConnectionError: │", words])
        expect(reason in got, True, "the words for %r: %r" % (words, got))


@contextlib.contextmanager
def internet(there):
    """While this lasts, the app's look at the internet says `there`: True (it's there), False (it's gone), None (can't tell)."""
    before, md.live_sort.online = md.live_sort.online, there if callable(there) else lambda: there
    try:
        yield
    finally:
        md.live_sort.online = before


def lock_is_free(lock):
    """Could another part of the app take this lock right now?"""
    said = []

    def take():
        said.append(lock.acquire(False))
        if said[0]:
            lock.release()
    other = threading.Thread(target=take)
    other.start()
    other.join()
    return said[0]


# what the download helper really said to made-up sites on this PC that refuse, hang up, don't exist or go quiet
NO_ANSWER = (
    "DownloadError: ERROR: [generic] song: Unable to download webpage: <urllib3.connection.HTTPConnection object at 0x000001DE7AC0D010>: "
    "Failed to establish a new connection: [WinError 10061] No connection could be made because the target machine actively refused it",
    "DownloadError: ERROR: [generic] song: Unable to download webpage: ('Connection aborted.', ConnectionResetError(10054, "
    "'An existing connection was forcibly closed by the remote host', None, 10054, None))",
    "DownloadError: ERROR: [generic] song: Unable to download webpage: <urllib3.connection.HTTPConnection object at 0x0000026B43E09010>: "
    "Failed to resolve 'no-such-music-site.invalid' ([Errno 11001] getaddrinfo failed)",
    "Read timed out. (read timeout=20.0)",
    "Read timed out.. Giving up after 5 retries")
IN_TROUBLE = ("HTTP Error 500: Internal Server Error", "HTTP Error 502: Bad Gateway", "HTTP Error 503: Service Unavailable",
              "HTTP Error 504: Gateway Timeout")
SITES_DOING = "The site didn't answer, but your internet connection was working when I checked. Try again in a while."
YOURS_DOWN = "Your internet connection seemed to be down. Check it, then try again."
NOBODYS = "The site couldn't be reached. If other sites won't open either, check your internet connection."
IF_THE_INTERNET_IS = {True: "there", False: "gone", None: "anyone's guess"}


@check("A site that doesn't answer: your connection is only named when it really was down")
def _(root):
    import failed_songs
    explain, looks = md.live_sort.explain, []
    for there, wanted in ((True, SITES_DOING), (False, YOURS_DOWN), (None, NOBODYS)):
        with internet(lambda: looks.append(there) or there):
            expect({explain(words) for words in NO_ANSWER}, {wanted}, "the words when the internet is " + IF_THE_INTERNET_IS[there])
            expect(len(looks), len(NO_ANSWER), "how often the internet was looked at")
            del looks[:]
            expect({explain("AudioProviderError: " + words) for words in IN_TROUBLE},
                   {"The site is having trouble right now. Try again in a while."}, "a site that says it's in trouble")
            expect(["asked too often" in explain("HTTP Error 429: Too Many Requests"), "doesn't lead anywhere" in explain("HTTP Error 404: Not Found"),
                    "refused the download" in explain("HTTP Error 403: Forbidden"), "not a robot" in explain(ROBOT)], [True] * 4,
                   "the answers that stay as they were")
            expect(looks, [], "no look at the internet when the site did answer")
        expect(bool(failed_songs.HOPELESS.search(wanted)), False, "set aside for a week")

    def broken():
        raise OSError("no way to look")
    with internet(broken):
        expect(explain(NO_ANSWER[0]), NOBODYS, "the words when the look itself fails")


@check("Is the internet there? Two well-known sites are asked, briefly, and the answer is kept for half a minute")
def _(root):
    import http.server
    lv, asked, sent = md.live_sort, [], []

    def answers(*said):
        said = list(said)

        def probe(url, right, timeout=0):
            asked.append(url)
            return said.pop(0)
        lv._probe, lv._last[0] = probe, 0.0
        del asked[:]

    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            sent.append(sorted(k.lower() for k in self.headers.keys()) + [self.headers.get("User-Agent")])
            text = {"ms": b"Microsoft Connect Test", "wifi": b"Sign in to this Wi-Fi first"}.get(self.path[5:], b"")
            self.send_response(int(self.path[1:4]))
            self.send_header("Content-Length", str(len(text)))
            self.end_headers()
            self.wfile.write(text)

        def log_message(self, *a):
            pass

    try:
        answers(True, True)
        expect((REAL_ONLINE(), REAL_ONLINE(), REAL_ONLINE(), len(asked)), (True, True, True, 1), "it's there: asked once, however many songs failed")
        lv._last[0] -= lv._BELIEVED + 1
        expect((REAL_ONLINE(), len(asked)), (True, 2), "asked again half a minute later")
        answers(False, True)
        expect((REAL_ONLINE(), len(asked)), (True, 2), "the first is away, the second answers")
        answers(False, False)
        expect((REAL_ONLINE(), len(asked)), (False, 2), "neither can be reached")
        answers(None, False)
        expect((REAL_ONLINE(), len(asked)), (None, 2), "something else answered, like a hotel's sign-in page")
        answers(False, None)
        expect((REAL_ONLINE(), len(asked)), (None, 2), "the same, the other way round")
        expect([url.split("/")[2] for url in asked], ["www.gstatic.com", "www.msftconnecttest.com"], "who is asked")
        expect([("?" in url or "@" in url) for url, _ in lv._PROBES], [False, False], "nothing is added to the addresses")
        expect(lv._within(0.05, time.sleep, 0.4), False, "a look that takes too long")
        site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        here, (google, microsoft) = "http://127.0.0.1:%d/" % site.server_address[1], [right for _, right in lv._PROBES]
        try:
            expect([REAL_PROBE(here + "204", google, 3), REAL_PROBE(here + "200/wifi", google, 3), REAL_PROBE(here + "503", google, 3)],
                   [True, None, None], "Google's address: the right answer, a sign-in page, an error")
            expect([REAL_PROBE(here + "200/ms", microsoft, 3), REAL_PROBE(here + "200/wifi", microsoft, 3)], [True, None],
                   "Microsoft's address: the right answer, a sign-in page")
        finally:
            site.shutdown()
            site.server_close()
        expect(REAL_PROBE(here + "204", google, 3), False, "nobody there")
        expect((len(sent), [s for s in sent if s != ["accept-encoding", "connection", "host", "user-agent", "MusicLibraryHelper/1.0"]]), (5, []),
               "what is sent: nothing about you")
    finally:
        lv._probe, lv._last[0] = NOBODY, 0.0


@check("spotDL's harmless \"Falling back to default secret\" line isn't called a problem")
def _(root):
    def spotdl(song, app):
        song("[00:25:26] Failed to fetch secrets: Failed to fetch secrets: 404. Falling back to default secret.")
        song("Ann - Tune: Searching for song")
        song("Ann - Tune: Done", "Ann", title="Tune")
    _, item, _ = run_app(root, spotdl, link="track")
    expect((item["status"], item["message"]), ("done", "Filed in Ann > Albums > Album"), "the row")


# ---- comparing with Spotify -------------------------------------------------

def spot(title, *artists, seconds=200, where="Mix"):
    ident = re.sub(r"\W", "", title + "".join(artists)) + "x" * 22
    return {"id": ident[:22], "title": title, "artists": list(artists), "seconds": seconds, "list": where}


def sorted_out(songs, files, **answers):
    """Where each made-up song ended up: {"both": [titles], ...}"""
    files = [org.local_song(f) if isinstance(f, str) else f for f in files]
    out = org.compare(org.without_repeats(songs), files, **answers)
    return {k: [r["title"] for r in v] for k, v in out.items() if v}


@check("Compare: the same song is matched, however it's written")
def _(root):
    for title, artists, path in (
            ("Tune", ["Ann"], "Ann/Albums/Best/01 - Tune.mp3"),
            ("Don't Stop (feat. Bob)", ["Ann", "Bob"], "Ann/Singles/Dont Stop/01 - Don’t Stop.flac"),
            ("Tune - 2011 Remaster", ["The Anns"], "Anns/Albums/Best/1-03 Tune.m4a"),
            ("Beyond (Deluxe)", ["Beyoncé"], "Beyonce/Albums/Four/02 - Beyond (Deluxe).mp3"),
            ("Both", ["Cat", "Dan"], "Dan/Singles/Both/01 - Both.mp3"),
            ("Loose", ["Tyler, The Creator"], "Tyler, The Creator - Loose.mp3"),
            ("What?", ["Ann"], "Ann/Albums/Odd/04 - What_.mp3"),
            ("今日", ["Ann"], "Ann/Albums/Odd/05 - 今日.mp3")):
        expect(list(sorted_out([spot(title, *artists)], [path])), ["both"], "%s and %s" % (title, path))


@check("Compare: songs only on this PC are fine, missing ones are listed")
def _(root):
    got = sorted_out([spot("Tune", "Ann"), spot("New One", "Ann")],
                     ["Ann/Albums/Best/01 - Tune.mp3", "Zed/Unreleased/Demos/Demo.mp3"])
    expect(got, {"both": ["Tune"], "missing": ["New One"], "only": ["Demo"]}, "the comparison")


@check("Compare: another artist's song with the same name doesn't count")
def _(root):
    expect(sorted_out([spot("Hello", "Ann")], ["Bob/Albums/X/01 - Hello.mp3"]),
           {"missing": ["Hello"], "only": ["Hello"]}, "the comparison")


@check("Compare: a live version or another length is asked about, not guessed")
def _(root):
    live = "Ann/Albums/Live/01 - Tune (Live).mp3"
    expect(sorted_out([spot("Tune", "Ann")], [live]), {"ask": ["Tune"]}, "a live version")
    long = org.local_song("Ann/Albums/X/01 - Tune.mp3", "Tune", ["Ann"], 400)
    expect(sorted_out([spot("Tune", "Ann")], [long]), {"ask": ["Tune"]}, "twice as long")
    expect(sorted_out([spot("Tunes of Summer", "Ann")], ["Ann/Albums/X/01 - Tunes of Sumer.mp3"]),
           {"ask": ["Tunes of Summer"]}, "a spelling mistake")
    expect(sorted_out([spot("Interlude 1", "Ann")], ["Ann/Albums/X/01 - Interlude 2.mp3"]),
           {"missing": ["Interlude 1"], "only": ["Interlude 2"]}, "numbered songs")
    s = spot("Tune", "Ann")
    expect(sorted_out([s], [live], same={s["id"]: live}), {"both": ["Tune"]}, "after Same song")
    expect(sorted_out([s], [live], different={s["id"] + "|" + live}),
           {"missing": ["Tune"], "only": ["Tune (Live)"]}, "after Not the same")


@check("Compare: spotDL's own label on a file beats any spelling; repeats count once")
def _(root):
    s = spot("Tune", "Ann")
    mine = org.local_song("Odd/whatever.mp3", "Something Else", ["Nobody"], 200, s["id"])
    expect(sorted_out([s, dict(s, list="Other list"), dict(s, id="z" * 22)], [mine]),
           {"both": ["Tune"]}, "the comparison")


@check("Compare: reading the library changes nothing and skips Review and _ folders")
def _(root):
    for name in ("Ann/Albums/Best/01 - Tune.mp3", "Review/01 - A.mp3", "_Incoming/B.mp3",
                 "Duplicate Review Files/C.mp3", "Ann/Unreleased/D.mp3", "Ann/cover.jpg"):
        put(Path(root) / name)
    before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in Path(root).rglob("*") if p.is_file()}
    songs, cache, unread = org.scan(root, {})
    expect([s["file"] for s in songs], ["Ann/Albums/Best/01 - Tune.mp3", "Ann/Unreleased/D.mp3"], "the songs")
    again, _, _ = org.scan(root, cache)
    expect(again, songs, "a second look")
    expect({p: (p.stat().st_mtime_ns, p.read_bytes()) for p in Path(root).rglob("*") if p.is_file()},
           before, "the files")


@check("Compare: Spotify's data file is understood, and a wrong file says so")
def _(root):
    ids = ["a" * 22, "b" * 22]
    library_json = {"tracks": [{"artist": "Ann", "album": "X", "track": "Tune", "uri": "spotify:track:" + ids[0]}]}
    playlist_json = {"playlists": [{"name": "Mix", "items": [
        {"track": {"trackName": "Song", "artistName": "Bob", "trackUri": "spotify:track:" + ids[1]}},
        {"track": None, "episode": {}}, {"track": {"trackName": "Own file", "trackUri": "spotify:local:x"}}]}]}
    path = Path(root) / "my_spotify_data.zip"
    with md.organizer.zipfile.ZipFile(path, "w") as z:
        z.writestr("Spotify Account Data/YourLibrary.json", md.json.dumps(library_json))
        z.writestr("Spotify Account Data/Playlist1.json", md.json.dumps(playlist_json))
        z.writestr("Spotify Account Data/Userdata.json", '{"email": "never read"}')
    expect([(s["title"], s["list"]) for s in org.read_data_file(path)],
           [("Tune", "Liked Songs"), ("Song", "Mix")], "the songs")
    for bad in (put(Path(root) / "x.zip", "not a zip"), put(Path(root) / "x.json", "{}"), put(Path(root) / "y.json", "[1]")):
        try:
            org.read_data_file(bad)
            raise AssertionError("%s was accepted" % bad)
        except ValueError as exc:
            expect("zip file Spotify emailed you" in str(exc), True, "the words")


def wait_for(organizer):
    for _ in range(200):
        if not organizer.busy:
            return organizer.snapshot()
        time.sleep(0.02)
    raise AssertionError("it never finished")


@check("Compare: start to finish, then downloading what's missing")
def _(root):
    put(Path(root) / "Music/Ann/Albums/Best/01 - Tune.mp3")
    app, _, music = run_app(root, lambda song, app: 0)
    links = []
    def reader(wanted, on_event):
        links.extend(wanted)
        on_event({"list": 0, "name": "Mix", "songs": [spot("Tune", "Ann"), spot("New", "Tyler, The Creator")]})
        on_event({"list": 0, "name": "Mix", "end": True, "lost": 1})
        on_event({"list": 1, "error": "KeyError: 'playlistV2'"})
    app.organizer.reader = reader
    good, private = "https://open.spotify.com/playlist/" + "p" * 22, "https://open.spotify.com/album/" + "q" * 22
    answer = app.compare_start(good + "?si=1\n" + private + "\nhttps://open.spotify.com/artist/" + "r" * 22 + "\nnonsense")
    expect((answer["ok"], len(answer["rejected"])), (True, 2), "the links")
    snap = wait_for(app.organizer)
    expect(links, [good, private], "the links read")
    expect(snap["counts"], {"both": 1, "ask": 0, "missing": 1, "only": 0, "ignored": 0, "spotify": 2}, "the counts")
    expect(["no longer" in snap["problems"][0]["reason"], "private" in snap["problems"][1]["reason"]], [True, True],
           "the problems")
    md.json.dumps(app.snapshot())
    expect(app.add_missing(), (True, "1 song added to the queue."), "adding")
    expect(app.add_missing()[0], False, "adding twice")
    item = app.queue[0]
    def fake(args, on_line, cwd, **_):
        wanted = md.json.loads(Path(args[args.index("download") + 1]).read_text(encoding="utf-8"))
        expect([(s["name"], s["artists"]) for s in wanted], [("New", ["Tyler, The Creator"])], "what spotDL is given")
        put(Path(cwd) / "Tyler, The Creator/12/Album/01 - New.mp3")
        on_line("Tyler, The Creator - New: Searching for song")
        on_line("Tyler, The Creator - New: Done")
        return 0
    real, md.run_streamed = md.run_streamed, fake
    try:
        app._download(item, music)
    finally:
        md.run_streamed = real
    expect(item["status"], "done", "the download")
    app.organizer.recheck()
    expect(wait_for(app.organizer)["counts"], {"both": 2, "ask": 0, "missing": 0, "only": 0, "ignored": 0, "spotify": 2}, "afterwards")
    expect(md.App().organizer.links, [good, private], "the links remembered")


@check("Compare: a music folder that isn't there (an unplugged drive) is explained")
def _(root):
    app, _, _ = run_app(root, lambda song, app: 0)
    app.organizer.library = lambda: Path(root) / "gone"
    app.organizer.reader = lambda links, on_event: None
    app.compare_start("https://open.spotify.com/playlist/" + "p" * 22)
    snap = wait_for(app.organizer)
    expect((snap["status"], "Plug in its drive" in snap["error"], snap["counts"]), ("error", True, None), "the words")


@check("Compare: when Spotify doesn't answer, your connection is only named when it really was down")
def _(root):
    said = "ConnectionError: HTTPSConnectionPool(host='api-partner.spotify.com', port=443): Read timed out. (read timeout=10)"
    down = "Your internet connection seemed to be down. When it's back, click Compare again."
    for there, wanted in ((True, "Spotify didn't answer, but your internet connection was working when I checked. Click Compare again in a while."),
                          (False, down),
                          (None, "Spotify couldn't be reached. If other sites won't open either, check your internet connection. Then click Compare again.")):
        with internet(there):
            expect(org.plain_problem(said), wanted, "the words when the internet is " + IF_THE_INTERNET_IS[there])
    looks = []
    with internet(lambda: looks.append(1)):
        expect(["private" in org.plain_problem("KeyError: 'playlistV2'"), "usable answer" in org.plain_problem("JSONDecodeError: Expecting value"), looks],
               [True, True, []], "other trouble: no look at the internet")
    app, _, _ = run_app(root, lambda song, app: 0)
    free = []
    app.organizer.reader = lambda links, on_event: on_event({"list": 0, "error": said})
    with internet(lambda: free.append(lock_is_free(app.lock)) or False):
        app.compare_start("https://open.spotify.com/playlist/" + "p" * 22)
        snap = wait_for(app.organizer)
    expect(([p["reason"] for p in snap["problems"]], free), ([down], [True]), "in a Compare, and the app wasn't held up while it looked")
    app.catalog.reader = lambda who, kinds, on_event: on_event({"error": said})
    with internet(True):
        app.catalog.start("Ann", ["Albums"])
        snap = wait_for(app.catalog)
    expect(snap["error"], "Spotify didn't answer, but your internet connection was working when I checked. Click Check again in a while.",
           "in the check of one artist")


# ---- no duplicates, failed songs, the meter, names and clean up -----------------

THREE = says(e="songs", songs=[
    {"id": "https://open.spotify.com/track/" + c * 22, "title": t, "artist": "Ann", "artists": ["Ann"], "seconds": 200}
    for c, t in (("a", "One"), ("b", "Two"), ("c", "Three"))])


def track(c):
    return "https://open.spotify.com/track/" + c * 22


def three_songs(tries, fails):
    """Pretends to be spotDL: `fails[try]` are the songs that fail on that try."""
    def script(song, app):
        tries.append((list(app.args), None if "songs.spotdl" not in app.args[app.args.index("download") + 1] else
                      [s["name"] for s in md.json.loads(Path(app.args[app.args.index("download") + 1]).read_text(encoding="utf-8"))]))
        wanted = tries[-1][1] or ["One", "Two", "Three"]
        song(THREE)
        song(says(e="get", n=len(wanted)))
        for n, (c, title) in enumerate((("a", "One"), ("b", "Two"), ("c", "Three")), 1):
            if title not in wanted:
                continue
            song("Ann - %s: Searching for song" % title)
            song(says(e="step", id=track(c), p=0.5, doing="Downloading", got=500, size=1000, speed=100, left=5))
            if title in fails[len(tries) - 1]:
                song(says(e="error", id=track(c), text="AudioProviderError: HTTP Error 403: Forbidden"))
            else:
                song("Ann - %s: Done" % title, "Ann", n=n, title=title)
                song(says(e="file", id=track(c), path="Ann/12/Album/%02d - %s.mp3" % (n, title)))
    return script


@check("Smart retry: only the songs that failed are tried again, then other places")
def _(root):
    md.RETRY_PAUSE, tries = 0, []
    app, item, music = run_app(root, three_songs(tries, [["Two", "Three"], ["Three"], [], []]), options={"auto_retry": True})
    expect([names for _, names in tries], [None, ["Two", "Three"], ["Three"]], "what was asked for each time")
    expect(["--audio" in a for a, _ in tries], [False, False, True], "other places")
    expect((item["status"], item["message"]), ("done", "Filed in Ann > Albums > Album"), "the row")
    expect(app.failed.snapshot(), [], "the failed list")


ROBOT = "AudioProviderError: ERROR: [youtube] x: Sign in to confirm you\u2019re not a bot."


@check("YouTube wants proof: the song is looked for elsewhere at once, and tried again by itself later")
def _(root):
    md.RETRY_PAUSE, tries = 0, []
    play = three_songs(tries, [["Two", "Three"], ["Three"]])
    app, item, _ = run_app(root, lambda song, app: play(lambda line, *a, **k: song(
        line.replace("AudioProviderError: HTTP Error 403: Forbidden", ROBOT.replace("\u2019", "'")), *a, **k), app), options={"auto_retry": True, "at_once": 12})
    expect([(names, "soundcloud" in args) for args, names in tries], [(None, False), (["Two", "Three"], True)], "what was asked for each time")
    row = app.failed.snapshot()[0]
    expect((row["title"], "not a robot" in row["why"], row["rest"] != ""), ("Three", True, True), "the failed list")
    expect((app.failed.due(), app.gentle.at_once(12), app.snapshot()["youtube_rests"] != ""), ([], 2, True), "while YouTube rests")
    expect([md.App().gentle.resting() > 0, "c" * 22 in md.App().failed.resting()], [True, True], "after a restart")
    app.failed.songs["c" * 22]["rest"] = 1
    expect(app.failed.due(), ["c" * 22], "an hour later")


def robots_say_no(tries, fails):
    """`three_songs`, with every failure in YouTube's words about a robot."""
    play = three_songs(tries, fails)
    return lambda song, app: play(lambda line, *a, **k: song(
        line.replace("AudioProviderError: HTTP Error 403: Forbidden", ROBOT.replace("\u2019", "'")), *a, **k), app)


@check("YouTube wants proof and another site brings the songs: the music videos can still be fetched, with Try again")
def _(root):
    md.RETRY_PAUSE, asked, answer = 0, [], ["robot"]
    play = robots_say_no([], [["Two", "Three"], []])

    def script(song, app):
        if not str(app.args[1]).endswith("videos.py"):
            return play(song, app)
        job = md.json.loads(Path(app.args[2]).read_text(encoding="utf-8"))
        asked.append([s["title"] for s in job["songs"]])
        for s in job["songs"]:
            if answer[0] == "robot":
                song(md.VIDEO_MARK + md.json.dumps({"e": "error", "id": s["id"], "text": ROBOT}))
                continue
            made = put(Path(s["folder"]) / (s["id"] + ".mp4"), "video")
            song(md.VIDEO_MARK + md.json.dumps({"e": "file", "id": s["id"], "path": str(made)}))

    def again():
        app.queue[:] = [app.queue[-1]]
        ok, why = app.item_action("retry", app.queue[0]["id"])
        expect(ok, True, "Try again: " + str(why))
        play_link(app, app.queue[0], music, script)
        return app.queue[0]
    app, item, music = run_app(root, script, options={"auto_retry": True, "videos": True})
    app.queue.append(item)
    expect((item["status"], item["saved"], asked), ("problems", 3, []), "every song is here, the videos aren't")
    expect(item["message"].endswith("Music videos have to wait until YouTube is back. Click Try again then."), True, "the words: " + item["message"])
    row = app.snapshot()["queue"][0]
    expect((row["videos_wait"], row["told"], row["todo"]), (True, False, 0), "what the page gets")
    item = again()
    expect((item["status"], asked, item["message"].endswith("Click Try again then.")), ("problems", [["One", "Two", "Three"]], True), "YouTube still says no: " + item["message"])
    answer[0] = "fine"
    item = again()
    expect((item["status"], len(asked), item["got_videos"], app.snapshot()["queue"][0]["videos_wait"]), ("done", 2, 3, False), "YouTube is back: " + item["message"])
    expect(len([f for f in tree(music) if f.endswith(".mp4")]), 3, "the videos in the library")


@check("Switching 'Try failed songs again' on gives the songs YouTube refused a time at once, not at the next start")
def _(root):
    app, _, _ = run_app(root, robots_say_no([], [["Three"]]))
    ident = "c" * 22
    expect((app.failed.resting(), app.gentle.resting() > 0), (set(), True), "switch off: no time")
    expect(app.choose({"at_once": 2})[0], True, "another choice")
    expect(app.failed.resting(), set(), "another choice changes nothing")
    expect(app.choose({"auto_retry": True})[0], True, "switched on")
    expect((app.failed.resting(), app.failed.songs[ident]["rest"]), ({ident}, app.gentle.resting()), "the time YouTube's break ends")
    app.failed.songs[ident]["rest"] = 12345
    app.choose({"auto_retry": True})
    expect(app.failed.songs[ident]["rest"], 12345, "a song that has a time keeps it")


PASS = [{"name": "VISITOR_INFO1_LIVE", "value": "made-up", "domain": ".youtube.com", "path": "/"}]


def show_pass(t, answer="in"):
    """You did YouTube's check in its window, and YouTube says `answer` to the pass. (Nothing is asked for real.)"""
    import tube
    t.run = lambda script, args, heard: heard(tube.MARK + md.json.dumps({"is": answer}))
    before = set(threading.enumerate())
    t.take(PASS)
    for asking in set(threading.enumerate()) - before:
        asking.join(10)
    return t.status


@check("YouTube's check: a no that never saw your pass doesn't wear it out")
def _(root):
    import gentle
    import tube
    let_in = []
    t = tube.Tube(Path(root) / "tube.json", gentle.Gentle(Path(root) / "y.json"), None, lambda: None, lambda: let_in.append(1))
    try:
        expect((t.ticket(), t.unused({0})), (("", 0), False), "before you showed anything")
        expect((show_pass(t), let_in, t.unused({0}), t.unused({0, 1})), ("in", [1], True, False), "YouTube lets you in")
        file, which = t.ticket()
        expect((which, "made-up" in Path(file).read_text(encoding="utf-8")), (1, True), "what a download gets")
        t.refused({0})
        expect((t.status, t.file() != ""), ("in", True), "a no to a download without the pass")
        t.refused({0, 1})
        expect((t.status, t.ticket(), t.unused({0})), ("old", ("", 0), False), "a no to a download that showed it")
        show_pass(t)
        t.refused({1})
        expect((t.status, t.ticket()[1]), ("in", 2), "an old no, after you did the check again")
        expect((show_pass(t, "no"), t.ticket(), t.unused({0})), ("no", ("", 0), False), "YouTube says no to the pass itself")
    finally:
        t.close()


def check_done_meanwhile(root, second):
    """Two songs are refused while you do YouTube's check. `second`: the songs it refuses on the next try too."""
    tries, passes, refused = [], [], [["Two", "Three"], second]

    def spotdl(song, app):
        asked = app.args[app.args.index("download") + 1]
        wanted = ([s["name"] for s in md.json.loads(Path(asked).read_text(encoding="utf-8"))] if "songs.spotdl" in asked
                  else ["One", "Two", "Three"])
        tries.append((list(app.args), wanted))
        if "--cookie-file" in app.args:
            passes.append(Path(app.args[app.args.index("--cookie-file") + 1]))
            expect("made-up" in passes[-1].read_text(encoding="utf-8"), True, "the pass this try shows")
        if len(tries) == 1:
            show_pass(app.tube)
        mine = [(n, c, t) for n, (c, t) in enumerate((("a", "One"), ("b", "Two"), ("c", "Three")), 1) if t in wanted]
        song(says(e="songs", songs=[{"id": track(c), "title": t, "artist": "Ann", "artists": ["Ann"], "seconds": 200}
                                    for _, c, t in mine]))
        song(says(e="get", n=len(mine)))
        for n, c, title in mine:
            song("Ann - %s: Searching for song" % title)
            song(says(e="step", id=track(c), p=0.5, doing="Downloading", got=500, size=1000, speed=100, left=5))
            if title in refused[len(tries) - 1]:
                song(says(e="error", id=track(c), text=ROBOT))
            else:
                song("Ann - %s: Done" % title, "Ann", n=n, title=title)
                song(says(e="file", id=track(c), path="Ann/12/Album/%02d - %s.mp3" % (n, title)))
    app, item, music = run_app(root, spotdl)
    try:
        expect(("--cookie-file" in tries[0][0], app.tube.status, app.gentle.resting(), app.snapshot()["youtube_rests"]),
               (False, "in", 0, ""), "the first try: no pass shown, so it isn't worn out and YouTube needs no rest")
        expect([(it["status"], it["effort"], sorted(s["title"] for s in it["songs"])) for it in app.queue],
               [("waiting", "again", ["Three", "Two"])], "the refused songs wait for another try")
        again = app.queue[0]
        play_link(app, again, music, spotdl)
        expect((tries[1][1], len(passes), passes[0].exists()), (["Two", "Three"], 1, False), "the second try shows the pass, which goes when it ends")
        return app, again
    except BaseException:
        app.tube.close()
        raise


@check("YouTube's check: songs it refused while you were doing the check are tried again, with your pass")
def _(root):
    app, again = check_done_meanwhile(root, [])
    try:
        expect((again["status"], app.failed.snapshot(), app.tube.status, app.gentle.resting(), len(app.queue)),
               ("done", [], "in", 0, 1), "afterwards")
    finally:
        app.tube.close()


@check("YouTube's check: a no to a download that showed your pass wears it out, and YouTube gets a rest")
def _(root):
    app, again = check_done_meanwhile(root, ["Three"])
    try:
        expect((again["status"], [s["title"] for s in app.failed.snapshot()], app.tube.status, app.tube.ticket()),
               ("problems", ["Three"], "old", ("", 0)), "afterwards")
        expect((app.gentle.resting() > 0, app.snapshot()["youtube_rests"] != "", len(app.queue)), (True, True, 1),
               "YouTube rests, and nothing is queued a third time")
    finally:
        app.tube.close()


@check("YouTube is asked no faster than it likes, and left alone once it keeps saying no")
def _(root):
    import gentle
    now = [1000000.0]
    def sleep(s):
        now[0] += s
    gate = gentle.Gate(starts=[], clock=lambda: now[0], sleep=sleep)
    for _ in range(gentle.FULL_SPEED):
        gate.turn()
    expect(now[0], 1000000.0, "the first ones go at full speed")
    for _ in range(11):
        gate.turn()
    expect(round(now[0] - 1000000), round(10 * gentle.PACE), "then one by one")
    for said in (True, True, False, True, True, True):
        gate.answer(said)
    expect(gate.turn(), True, "three refusals in a row")
    gate.answer(True)
    expect(gate.turn(), False, "four")
    g = gentle.Gentle(Path(root) / "y.json", clock=lambda: now[0])
    waits = []
    for _ in range(5):
        waits.append(round((g.refused() - now[0]) / 3600))
        g.refused()                                   # trying in between doesn't make it longer
        now[0] = g.until + 1
    expect(waits, [1, 3, 6, 24, 24], "hours")
    expect((g.resting(), g.at_once(12), g.at_once(1)), (0, 2, 1), "careful for a day")
    g.worked()
    now[0] += 90000
    expect((g.at_once(12), gentle.Gentle(Path(root) / "y.json", clock=lambda: now[0]).times), (12, 0), "back to normal")


@check("Failed songs stay listed with the reason until they're fixed or cleared")
def _(root):
    app, item, _ = run_app(root, three_songs([], [["Two"]]))
    expect((item["status"], app.snapshot()["queue"], len(app._unfinished(item))), ("problems", [], 1), "the row")
    again = md.App().failed.snapshot()
    expect([(s["title"], "refused" in s["why"], "403" in s["said"], s["tries"]) for s in again], [("Two", True, True, 1)],
           "the list after a restart")
    ok, _ = app.fix_failed(link="https://youtu.be/dQw4w9WgXcQ&t=1")
    expect(ok, False, "a wrong link")
    expect(app.fix_failed({"b" * 22}, link="https://music.youtube.com/watch?v=dQw4w9WgXcQ&list=x")[0], True, "a link you picked")
    item = app.queue[-1]
    expect((item["songs"][0]["link"], app._passes(item)), ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", ((), ())), "the download")
    expect((item["name"], item["by"]), ("Two", "Ann"), "what the new try is called")
    expect(app.snapshot()["failed"][0]["busy"], True, "shown as busy")
    app.failed.update([], {"b" * 22})
    expect(md.App().failed.snapshot(), [], "the list once it's fixed")


@check("A download whose site doesn't answer: fair words on the row and in the failed list, and the app isn't held up meanwhile")
def _(root):
    apps, free, play = [], [], three_songs([], [["Two"]])

    def script(song, app):
        apps.append(app)
        return play(lambda line, *a, **k: song(line.replace("HTTP Error 403: Forbidden", NO_ANSWER[0]), *a, **k), app)
    with internet(lambda: free.append(lock_is_free(apps[0].lock)) or False):
        app, item, _ = run_app(root, script)
    expect((item["status"], item["message"].endswith(". " + YOURS_DOWN)), ("problems", True), "the row: " + item["message"])
    expect([(s["title"], s["why"], "10061" in s["said"]) for s in app.failed.snapshot()], [("Two", YOURS_DOWN, True)], "the failed list")
    expect((len(free) > 0, all(free)), (True, True), "the app's lock was free while it looked")
    free[:], play = [], three_songs([], [[]])
    with internet(lambda: free.append(1)):
        app, item, _ = run_app(root, lambda song, app: play(song, app))
    expect((item["status"], free), ("done", []), "a download that works: no look at the internet")


@check("Fix them all: songs that wait for a time of their own are left to it, and the words say so")
def _(root):
    app, _, _ = run_app(root, lambda song, app: 0)
    song = lambda c: {"id": c * 22, "title": c.upper(), "artists": ["Ann"]}

    def failed(waiting, free):
        app.failed.clear()
        del app.queue[:]
        app.failed.update([(song(c), md.live_sort.explain(ROBOT), ROBOT) for c in waiting], (), later=time.time() + 3600)
        app.failed.update([(song(c), "The disk is full. Free some space, then click Try again.", "OSError: [Errno 28] No space left on device")
                           for c in free], ())
        expect(app.failed.resting(), {c * 22 for c in waiting}, "the songs that wait")
    queued = lambda: [(i["name"], i["by"], sorted(s["title"] for s in i["songs"])) for i in app.queue]
    failed("abc", "")
    expect((app.fix_failed(), queued()), ((False, "These are waiting for the time shown on them. To try one now, click Try now beside it."), []),
           "every song waits, switch off")
    expect((app.fix_failed({"b" * 22})[0], queued()), (True, [("B", "Ann", ["B"])]), "Try now on one of them still tries it now")
    failed("ab", "c")
    expect((app.fix_failed(), queued()), ((True, "1 song added to the queue. The other 2 are waiting for the time shown on them."), [("C", "Ann", ["C"])]),
           "one song doesn't wait, switch off")
    failed("a", "bc")
    expect((app.fix_failed(effort="again"), queued()),
           ((True, "2 songs added to the queue. The other one is waiting for the time shown on it."), [("Songs that failed before", "", ["B", "C"])]),
           "two songs don't wait, switch off")
    failed("", "abc")
    expect((app.fix_failed(), queued()), ((True, "3 songs added to the queue."), [("Songs that failed before", "", ["A", "B", "C"])]), "none waits")
    app.settings["auto_retry"] = True
    failed("abc", "")
    expect((app.fix_failed(), queued()), ((False, "I'll try each of these again at the time shown on it. To try one now, click Try now beside it."), []),
           "every song waits, switch on")
    failed("ab", "c")
    expect((app.fix_failed(), queued()), ((True, "1 song added to the queue. I'll try the other 2 at the time shown on them."), [("C", "Ann", ["C"])]),
           "one song doesn't wait, switch on")


@check("Idle jobs leave failed songs that wait alone when 'Try failed songs again' is off")
def _(root):
    import latest
    app, _, _ = run_app(root, lambda song, app: 0)
    ident = "z" * 22
    app.failed.update([({"id": ident, "title": "Z", "artists": ["Ann"]}, md.live_sort.explain(ROBOT), ROBOT)], ())
    app.failed.songs[ident]["rest"] = 1                     # its time has come
    tried = []
    app.fix_failed = lambda ids, effort: tried.append((set(ids), effort))
    more = latest.Latest.__new__(latest.Latest)
    more.app, more.night, more.untidy, more.tidied = app, type("N", (), {"busy": False})(), False, time.strftime("%Y-%m-%d")
    for name in ("phone", "selflists", "backup"):
        setattr(more, name, type("S", (), {"check": lambda self: None, "by_itself": lambda self: None})())
    more.assistant = type("A", (), {"look_after": lambda self: None})()
    more._make_types, more.sweep_empty = lambda: None, lambda asked=False: 0
    more.look_after()
    expect(tried, [], "switch off: the app does not try the waiting song itself")
    app.settings["auto_retry"] = True
    more.look_after()
    expect(tried, [({ident}, "fix")], "switch on: the app tries it when its time has come")


@check("Songs that failed with the old words about your connection get the fair ones when the app starts")
def _(root):
    app, _, _ = run_app(root, lambda song, app: 0)
    song = lambda c: {"id": c * 22, "title": c.upper(), "artists": ["Ann"]}
    app.failed.update([(song("a"), "The internet connection dropped. Check it, then click Try again.", "ReadTimeout: timed out"),
                       (song("b"), "The disk is full. Free some space, then click Try again.", "OSError: [Errno 28] No space left on device")], ())
    looks = []
    with internet(lambda: looks.append(1)):
        again = {s["title"]: s["why"] for s in md.App().failed.snapshot()}
    expect((again, looks), ({"A": NOBODYS, "B": "The disk is full. Free some space, then click Try again."}, []), "after a restart")


@check("Play on a finished download: the list's own order, not the order the songs landed in")
def _(root):
    app, item, _ = run_app(root, three_songs([], [[]]))
    files = ["Ann/Albums/Album/%02d - %s.mp3" % (n, t) for n, t in ((1, "One"), (2, "Two"), (3, "Three"))]
    expect((item["status"], sorted(item["landed"]), list(item["known"])), ("done", files, ["a" * 22, "b" * 22, "c" * 22]), "the download")
    ids = dict(zip(files, item["known"]))                 # (the made-up files have no tags: say which Spotify song each one is)
    app.book.get = lambda wanted: [{"file": f, "spotify": ids.get(f, "")} for f in wanted if f != "gone.mp3"]
    app.queue.append(item)
    item["landed"] = [files[1], "Ann/own.mp3", files[2], "gone.mp3", files[0]]        # the first song landed last
    play = lambda: app.more.getting.files(item["id"])["files"]
    expect(play(), [files[0], files[1], files[2], "Ann/own.mp3"], "once it's over")
    item["status"] = "downloading"
    expect(play(), [files[1], "Ann/own.mp3", files[2], files[0]], "while more are still coming")
    app.more.scdl.mine = {"landed": [files[2], files[0]]}
    expect(app.more.getting.files(0)["files"], [files[2], files[0]], "what came from SoundCloud")


@check("No duplicates: songs already in the library are found, whatever folder they're in")
def _(root):
    put(Path(root) / "Music/Ann/Albums/Best/01 - Tune.mp3")
    app, item, music = run_app(root, lambda song, app: 0)
    song = {"id": "a" * 22, "title": "Tune", "artists": ["Ann"], "seconds": 200, "album": "Other"}
    find = lambda **note: org.Owned.load(dict(app.library_note(), **note)).find(song)
    expect(find(), "Ann/Albums/Best/01 - Tune.mp3", "anywhere in the library")
    expect(find(rule="release"), "", "only in the same release")
    expect(find(different=["%s|Ann/Albums/Best/01 - Tune.mp3" % ("a" * 22)]), "", "after you said it isn't the same")


@check("No duplicates: a song you have isn't fetched, and the row says so")
def _(root):
    def spotdl(song, app):
        song(THREE)
        for c in "abc":
            song(says(e="owned", id=track(c), file="x.mp3", why="Already in your library"))
        song(says(e="get", n=0))
    app, item, _ = run_app(root, spotdl)
    expect((item["status"], app._unfinished(item)), ("done", []), "the row")
    expect("lready in your library" in item["message"], True, item["message"])


@check("Ask me first: songs wait in _Incoming, then go where you say")
def _(root):
    app, item, music = run_app(root, three_songs([], [[]]), options={"ask_first": True})
    groups = app.held_groups()
    expect([(g["artist"], g["type"], g["release"], len(g["paths"])) for g in groups], [("Ann", "Albums", "Album", 3)], "waiting")
    expect(all(p.startswith("_Incoming") for p in tree(music)), True, "where they wait")
    expect(len(md.App().held_groups()), 1, "after a restart")
    expect(app.file_held({p: "EPs" for p in groups[0]["paths"]})[0], True, "filing")
    expect((tree(music), app.held_groups()), (["Ann/EPs/Album/01 - One.mp3", "Ann/EPs/Album/02 - Two.mp3",
                                               "Ann/EPs/Album/03 - Three.mp3"], []), "where the songs are")


@check("Progress meter: share, time left and speed come from what really happened")
def _(root):
    now = [0.0]
    m = md.meter.Meter(clock=lambda: now[0])
    m.link()
    expect((m.snapshot()["share"], m.snapshot(uncounted=1)["uncounted"]), (None, 1), "before the list is known")
    m.songs(4)
    for n in range(2):
        for i in range(11):
            m.step(n, {"title": "Song"}, {"p": i / 10, "doing": "Downloading", "got": i * 1e6, "size": 1e7, "speed": 1e6, "left": 10 - i})
            now[0] += 1
        m.settle(n, True)
    s = m.snapshot()
    expect((s["done"], s["share"], s["bytes"], 18 <= s["left"] <= 26), (2, 0.5, 2e7, True), "half way")
    m.again(1)
    expect((m.snapshot()["done"], m.snapshot()["retrying"]), (1, 1), "trying one again")
    m.link_over(2)
    m.end()
    expect((m.snapshot()["ended"], m.snapshot()["total"]), (True, 2), "at the end")


@check("File names: every ready-made style, your own, and tidy titles")
def _(root):
    import namer
    stem = lambda style, **more: namer.file_stem(style, **dict(dict(track=3, title="Sky", artist="Ann", album="Blue"), **more))
    expect([stem(s) for _, s in namer.STYLES], ["03 - Sky", "03. Sky", "Sky", "Ann - Sky", "03 - Ann - Sky", "Ann - Blue - 03 - Sky"], "the styles")
    expect(stem("{track} - {title}", track=0), "Sky", "without a number")
    expect([bool(namer.check_style(s)) for s in ("{title}", "{artist}", "{title}/{album}", "{nope} {title}")], [False, True, True, True], "which work")
    expect([namer.tidy_title(t) for t in ("Sky (Official Video)", "my_song", "Sky  [HD]", "(Audio)")], ["Sky", "my song", "Sky", "(Audio)"], "titles")
    expect(namer.tidy_title("sky (feat. Bob)", feat=True, caps="words"), "Sky", "more tidying")


def finished(cleanup):
    for _ in range(300):
        if not cleanup.busy:
            return cleanup.snapshot()
        time.sleep(0.02)
    raise AssertionError("it never finished")


@check("Clean up: scanning changes nothing, only ticked songs change, and Undo puts them back")
def _(root):
    for name in ("Ann/Albums/Best/01 - my_song (Official Video).mp3", "Ann/Albums/Best/02. Two.mp3",
                 "Ann/Albums/Best/03 - Three.mp3", "Review/04. Four.mp3", "Ann/Albums/Best/02 - Two.mp3"):
        put(Path(root) / "Music" / name, name)
    app, _, music = run_app(root, lambda song, app: 0)
    before = {p: (music / p).read_text(encoding="utf-8") for p in tree(music)}
    app.cleanup.scan()
    snap = finished(app.cleanup)
    expect({p: (music / p).read_text(encoding="utf-8") for p in tree(music)}, before, "the files after a scan")
    rows = app.cleanup.rows("name")["rows"]
    expect([r["to"] for r in rows], ["Ann/Albums/Best/01 - my song.mp3"], "better names")
    expect(snap["counts"]["clash"], 1, "a name that's taken")
    expect(app.cleanup.apply("name", set())[0], False, "nothing ticked")
    expect(app.cleanup.apply("name", {rows[0]["id"]})[0], True, "one ticked")
    finished(app.cleanup)
    after = {p: (music / p).read_text(encoding="utf-8") for p in tree(music)}
    expect((sorted(after.values()), "Ann/Albums/Best/01 - my song.mp3" in after), (sorted(before.values()), True), "the files")
    again = md.App()
    expect(again.cleanup.snapshot()["undo"], 1, "what can be undone after a restart")
    again.cleanup.undo()
    finished(again.cleanup)
    expect({p: (music / p).read_text(encoding="utf-8") for p in tree(music)}, before, "the files after Undo")


@check("Incomplete releases: counts what's missing, and looking changes nothing")
def _(root):
    for n in (1, 2, 5):
        put(Path(root) / ("Music/Ann/Albums/Best/%02d - Song %d.mp3" % (n, n)))
    app, _, music = run_app(root, lambda song, app: 0)
    songs = [dict(spot("Song %d" % n, "Ann"), album="Best") for n in range(1, 6)]
    def reader(who, kinds, on_event):
        on_event({"artist": {"id": "x", "name": "Ann"}, "others": []})
        on_event({"releases": [{"id": "r1", "name": "Best", "type": "ALBUM", "total": 5, "year": 2020, "kind": "Albums"},
                               {"id": "r2", "name": "Lost", "type": "EP", "total": 1, "year": 2021, "kind": "EPs"}], "listed": 2, "total": 3})
        on_event({"release": "r1", "songs": songs})
        on_event({"release": "r2", "songs": [spot("Gone", "Ann")]})
    app.catalog.reader = reader
    before = tree(music)
    expect(app.catalog.start("", ["Albums"])[0], False, "no artist")
    app.catalog.start("Ann", ["Albums", "EPs"])
    snap = wait_for(app.catalog)
    expect(snap["counts"], {"partial": 1, "none": 1, "complete": 0}, "the counts")
    expect([(r["have"], r["total"], r["missing"]) for r in app.catalog.rows("partial")], [(3, 5, ["Song 3", "Song 4"])], "the album")
    expect("cut short" in snap["note"], True, "the warning")
    expect((app.add_release_songs({"r1"})[0], [s["title"] for s in app.queue[-1]["songs"]]), (True, ["Song 3", "Song 4"]), "the download")
    expect([(g["artist"], g["missing"]) for g in md.catalog.gaps(music)], [("Ann", 2)], "gaps")
    expect(tree(music), before, "the files")


@check("Controls: the presets and choices are saved, and wrong ones are refused")
def _(root):
    app, _, _ = run_app(root, lambda song, app: 0)
    for name, preset in md.PRESETS.items():
        expect(app.choose(preset), (True, ""), name)
        expect({k: md.App().option(k) for k in preset}, preset, "after a restart")
    for wrong in ({"nope": 1}, {"single_max": 99}, {"videos": "yes"}, {"name_style": "{artist}"}, {"already": ["library"]}):
        expect(app.choose(wrong)[0], False, repr(wrong))
    expect(md.name_example("{track}. {title}"), {"ok": True, "message": "", "example": "03. Paper Skies.mp3"}, "an example")


@check("Music videos: filed under the artist, never replacing one you have")
def _(root):
    mine = put(Path(root) / "Music/Ann/Videos/One.mp4", "mine")
    calls = []
    def spotdl(song, app):
        if str(md.VIDEO_FILE) not in app.args:
            return three_songs([], [[]])(song, app)
        calls.append(md.json.loads(Path(app.args[-1]).read_text(encoding="utf-8"))["songs"])
        for s in calls[0]:
            if s["title"] == "Two":
                path = put(Path(s["folder"]) / "abc.mp4", "new")
                song(md.VIDEO_MARK + md.json.dumps({"e": "file", "id": s["id"], "path": str(path)}))
            else:
                song(md.VIDEO_MARK + md.json.dumps({"e": "none", "id": s["id"]}))
    app, item, music = run_app(root, spotdl, options={"videos": True})
    expect([s["title"] for s in calls[0]], ["Two", "Three"], "the videos looked for")
    expect((mine.read_text(encoding="utf-8"), (music / "Ann/Videos/Two.mp4").read_text(encoding="utf-8")), ("mine", "new"), "the videos")
    expect((item["status"], item["got_videos"]), ("done", 1), "the row")
    expect("1 music video saved" in item["message"], True, item["message"])


# ---- Audio and Video folders, and the Library page ------------------------------------------

def halves(root, **more):
    return ls.Library(root, release_type=lambda a, r: None, tries=2, pause=0.05, options=dict({"split_av": True}, **more))


@check("Songs and music videos go in Album (Audio) and Album (Video)")
def _(root):
    lib = halves(root)
    r = lib.file_song(download(root, "Ann", 12, "Sky", 1, "One"))
    expect((r.kind, r.release), ("filed", "Sky"), "what it says")
    expect(tree(root), ["Ann/Albums/Sky/Sky (Audio)/01 - One.mp3"], "the song")
    place, mine = lib.video_place("Ann", "One", "Sky")
    expect((place.relative_to(root).as_posix(), mine), ("Ann/Albums/Sky/Sky (Video)/One.mp4", None), "the video")
    put(place)
    expect(lib.video_place("Ann", "One", "Sky")[1], place, "the video you have")
    expect(lib.video_place("Ann", "Two", "Other name", Path(root) / "Ann/Albums/Sky/Sky (Audio)/02 - Two.mp3")[0],
           place.with_name("Two.mp4"), "the video of a song that's there")
    os.remove(place)
    expect(lib.file_song(download(root, "Ann", 12, "Sky", 1, "One")).kind, "owned", "the same song again")
    lib.file_song(download(root, "Ann", 1, "Moon", 1, "Moon"))
    lib.file_song(download(root, "Ann", 5, "Sea EP", 2, "Two"))
    expect([f for f in tree(root) if "Moon" in f or "Sea" in f],
           ["Ann/EPs/Sea EP/Sea EP (Audio)/02 - Two.mp3", "Ann/Singles/Moon/Moon (Audio)/01 - Moon.mp3"], "a single and an EP")


@check("A release from before there were halves stays together")
def _(root):
    put(Path(root) / "Ann/Albums/Sky/01 - One.mp3")
    halves(root).file_song(download(root, "Ann", 12, "Sky", 2, "Two"))
    expect(tree(root), ["Ann/Albums/Sky/01 - One.mp3", "Ann/Albums/Sky/02 - Two.mp3"], "the album")


@check("Names too long for two folders get one")
def _(root):
    name = "Sky " * 22 + "end"
    r = halves(root).file_song(download(root, "Ann", 12, name, 1, "One"))
    expect((r.kind, "(Audio)" in r.dest), ("filed", len(str(Path(root) / "Ann/Albums" / name / (name + " (Audio)"))) < ls.MAX_PATH - 70), "where it went")


@check("Before and after: everything moves into the halves, and back")
def _(root):
    import cleanup
    song = lambda file, title, album: {"file": file, "title": title, "artist": "Ann", "seconds": 100, "tags":
            [title, ["Ann"], 100, "", album, "Ann", 1, 12, "", True, ""]}
    files = ["Ann/Albums/Sky/01 - One.mp3", "Ann/Singles/Moon/01 - Moon.mp3", "Ann/Unreleased/Demo/x.mp3"]
    songs = [song(files[0], "One", "Sky"), song(files[1], "Moon", "Moon"), song(files[2], "x", "Demo")]
    videos = ["Ann/Videos/One.mp4", "Ann/Videos/Other.mp4"]
    for f in files + videos:
        put(Path(root) / f)
    look = lambda av: cleanup.Cleanup(Path(root) / "log.json", threading.Lock(), lambda: None, lambda: root,
                                      lambda n: {"split_av": av} if n == "library" else None, lambda: "", lambda m: None)
    rows, clash, stay, unsure = look(True).arranged(songs, ls.FOLDERS[0][1], videos)
    expect([(r["file"], r["to"]) for r in rows],
           [(files[0], "Ann/Albums/Sky/Sky (Audio)/01 - One.mp3"), (files[1], "Ann/Singles/Moon/Moon (Audio)/01 - Moon.mp3"),
            (videos[0], "Ann/Albums/Sky/Sky (Video)/One.mp4")], "what moves")
    for s, r in zip(songs[:2], rows):
        s["file"] = r["to"]
    again = look(True).arranged(songs, ls.FOLDERS[0][1], [rows[2]["to"]])
    expect((again[0], again[2]), ([], 2), "a second look")
    back = look(False).arranged(songs, ls.FOLDERS[0][1], [rows[2]["to"]])[0]
    expect([r["to"] for r in back], [files[0], files[1], videos[0]], "back again")


@check("The Library page finds each song's music video")
def _(root):
    import songbook
    for f in ("Ann/Videos/One.mp4", "Ann/Albums/Sky/Sky (Video)/Two.mp4", "Bob/Videos/Three.mp4", "_Incoming/Four.mp4"):
        put(Path(root) / f)
    book = songbook.Songbook(root, threading.Lock(), lambda: None, lambda: root, None, lambda n: None)
    book._find_videos(Path(root))
    found = [book.video_of({"title": t, "home": "Ann", "artist": "Ann", "file": "Ann/Albums/Sky/01 - %s.mp3" % t})
             for t in ("One", "Two (feat. Bob)", "Three", "Four")]
    expect(found, ["Ann/Videos/One.mp4", "Ann/Albums/Sky/Sky (Video)/Two.mp4", "", ""], "the videos")
    expect((book.path("../x.mp3"), book.path("Ann/Videos/One.mp4"), bool(book.path("Ann/Videos/One.mp4", video=True))),
           (None, None, True), "what may be played")


@check("The player gets a song piece by piece")
def _(root):
    file = put(Path(root) / "a.mp3", "0123456789")
    def ask(wanted):
        class Got:
            headers, sent, code = {"Range": wanted} if wanted else {}, {}, 0
            wfile = __import__("io").BytesIO()
            def send_response(self, code): self.code = code
            def send_header(self, k, v): self.sent[k] = v
            def end_headers(self): pass
            send_error = send_response
        g = Got()
        md.Handler._send_media(g, file)
        return g.code, g.sent.get("Content-Range"), g.wfile.getvalue().decode()
    old, md.PIECE = md.PIECE, 4
    try:
        expect(ask("bytes=0-"), (206, "bytes 0-3/10", "0123"), "the start")
        expect(ask("bytes=8-"), (206, "bytes 8-9/10", "89"), "the end")
        expect(ask("bytes=-3"), (206, "bytes 7-9/10", "789"), "the last three")
        expect(ask("bytes=20-")[0], 416, "past the end")
    finally:
        md.PIECE = old


@check("Unreleased songs: what's out, what you have and other people's songs are left out")
def _(root):
    import unreleased
    found = lambda title, by, seconds=150, n=[0]: n.append(1) or {"title": title, "by": by, "seconds": seconds, "views": 1, "source": "YouTube", "link": "https://x/%d" % len(n)}
    rows = unreleased.sift([
        found("Nova Hale - Paper Skies (Unreleased)", "a fan"), found("Nova Hale - Out Already (unreleased)", "a fan"),
        found("Nova Hale - Yours Already (leaked)", "a fan"), found("Ten Guitar Pedals Nova Hale would love (demo)", "a shop"),
        found("Nova Hale - Paper Skies [snippet]", "another fan", 40), found("Quiet Hours", "Nova Hale")],
        "Nova Hale", {org.title_key("Out Already")}, {org.title_key("Yours Already")})
    expect(sorted(r["title"] for r in rows), ["Paper Skies", "Quiet Hours"], "the songs")
    expect(next(len(r["copies"]) for r in rows if r["title"] == "Paper Skies"), 2, "copies of Paper Skies")
    expect(unreleased.clean("nova hale - paper skies (unreleased) [prod. x]", "Nova Hale"), "paper skies", "the name")


@check("File names lose the 320 and other litter")
def _(root):
    import smart
    for name, wanted in (("late night drive mix - 320.mp3", "late night drive mix"), ("Paper Skies (320 kbps).mp3", "Paper Skies"), ("Paper Skies.mp3", "Paper Skies")):
        expect(smart.clean(smart.stem_of(name)), wanted, name)


@check("A song keeps its track number when its details are put right")
def _(root):
    import smart
    put(Path(root) / "Nova Hale/Albums/Blue/03 - paper skies.mp3")
    mind = smart.Smart.__new__(smart.Smart)
    mind.library = lambda: root
    mind.option = lambda what: {} if what == "library" else "{track} - {title}"
    song = {"file": "Nova Hale/Albums/Blue/03 - paper skies.mp3", "track": 0, "review": False, "home": "Nova Hale", "genre": ""}
    expect(mind.place(song, {"artist": "Nova Hale", "title": "Paper Skies (feat. Ada)", "album": "Blue"}), "Nova Hale/Albums/Blue/03 - Paper Skies (feat. Ada).mp3", "the new name")


@check("The same song twice is found, and the copies you keep apart are left alone")
def _(root):
    import twins
    song = lambda file, seconds: {"file": file, "title": "Paper Skies", "artist": "Nova Hale", "album": "", "seconds": seconds, "art": False, "year": "", "review": False, "locked": False, "version": ""}
    songs = [song("Nova Hale/Albums/Blue/03 - Paper Skies.mp3", 200), song("Paper Skies.mp3", 201), song("Paper Skies long.mp3", 420)]
    expect([[s["file"] for s in g] for g in twins.groups(songs)], [[songs[0]["file"], "Paper Skies.mp3"]], "the copies")
    expect(twins.groups(songs, [twins.apart(songs[0], songs[1])]), [], "kept apart")
    expect(twins.look(root, songs)[0]["keep"], songs[0]["file"], "the one to keep")


@check("What a clean-up really did is kept for the page to show")
def _(root):
    import cleanup
    c = cleanup.Cleanup.__new__(cleanup.Cleanup)
    c.lock = threading.Lock()
    work = [{"from": "a/x.mp3", "to": "a/y.mp3"}, {"from": "a/x.mp3", "to": "b/x.mp3"}, {"file": "z.mp3", "tags_was": {"title": ""}, "tags_now": {"title": "Z"}}]
    c.show_did(work, stuck=[("q.mp3", "It's in use.")])
    expect([r["kind"] for r in c.did["rows"]], ["name", "move", "tags", "stuck"], "what happened")
    c.show_did(work[:1], back=True)
    expect((c.did["n"], c.did["back"], c.did["rows"][0]["now"]), (2, True, "a/x.mp3"), "putting it back")


@check("Genres: looked up, tidied, remembered, and left blank when nobody knows")
def _(root):
    import json
    import genres
    asked = []

    def fetch(url):
        asked.append(url)
        if "deezer.com/search" in url:
            hit = {"title": "Paper Skies", "artist": {"name": "Nova Hale"}, "duration": 201, "album": {"id": 7}}
            return json.dumps({"data": [hit] if "Paper" in url else []}).encode()
        if "deezer.com/album" in url:
            return json.dumps({"genres": {"data": [{"name": "Rap/Hip Hop"}]}}).encode()
        return json.dumps({"results": [{"trackName": "Other song", "artistName": "Someone", "primaryGenreName": "Pop"}]}).encode()

    finder = genres.Finder(fetch)
    finder.PACE = {}
    finder._ask = lambda url: json.loads(fetch(url))
    expect(finder.find("Paper Skies", "Nova Hale", 200), ("Hip-Hop/Rap", "Deezer"), "a song that's known")
    n = len(asked)
    expect((finder.find("Paper Skies", "Nova Hale", 200)[0], len(asked)), ("Hip-Hop/Rap", n), "asked only once")
    expect(finder.find("Nobody knows this", "Nova Hale", 200), ("", ""), "a song nobody knows")
    expect([genres.tidy(x) for x in ("Music", "electro", "Jazz")], ["", "Electronic", "Jazz"], "names")


@check("Copies of a song that failed come with a warning when they look wrong")
def _(root):
    import hints
    w = lambda **f: hints.warning("Paper Skies", "Nova Hale", 200, dict({"title": "Nova Hale - Paper Skies", "by": "Nova Hale", "seconds": 201}, **f))
    expect(w(), "", "the right song")
    expect(w(other="Live"), "This one is marked “Live”.", "a live one")
    expect(w(title="Paper Skies (cover)"), "Might be a cover by somebody else.", "a cover")
    expect(w(seconds=240), "40 seconds longer than it should be.", "a long one")
    expect(w(title="Paper Skies", by="Some Uploader"), "It doesn't mention Nova Hale.", "nobody says who it's by")


@check("SoundCloud links are tidied up, and titles there are read")
def _(root):
    import cloud
    expect(cloud.check_link("soundcloud.com/nova-hale?utm=1")[0], "https://soundcloud.com/nova-hale/likes", "a profile")
    expect(cloud.check_link("https://soundcloud.com/nova-hale/sets/blue?si=x")[0], "https://soundcloud.com/nova-hale/sets/blue", "a playlist")
    expect([bool(cloud.check_link(x)[0]) for x in ("https://soundcloud.com/you/likes", "https://example.com/a", "")], [False] * 3, "links that can't work")
    expect(cloud.names_of({"title": "Nova Hale - Paper Skies", "by": "Blue Records"})[0], "Paper Skies", "the title")
    expect(cloud.names_of({"title": "Nova Hale - Paper Skies", "by": "Blue Records"})[1][0], "Nova Hale", "the artist")


@check("Finding music everywhere: the same song from several sites is one row, best first")
def _(root):
    import finder
    song = lambda source, title, **f: dict({"source": source, "title": title, "artists": ["Nova Hale"], "seconds": 200, "link": "https://example.com/" + source}, **f)
    rows = finder.merge([song("Deezer", "Paper Skies", seconds=202), song("Spotify", "Paper Skies", spotify="https://open.spotify.com/track/x"),
                         song("YouTube Music", "Paper Skies", by="Nova Hale"), song("Deezer", "Paper Skies (Live)")])
    expect([(r["title"], len(r["places"]), bool(r["spotify"])) for r in rows], [("Paper Skies", 3, True), ("Paper Skies (Live)", 1, False)], "the rows")
    expect(finder.score("paper skies nova hale", rows[0]) > finder.score("paper skies nova hale", rows[1]) > 0, True, "the plain one is first")
    expect(finder.score("something else entirely", rows[0]), 0, "nothing like it")
    expect([bool(finder.check_link(x)[0]) for x in ("https://www.deezer.com/track/1", "https://open.spotify.com/track/1", "https://example.com/x", "file:///c:/x")],
           [True, False, False, False], "links")
    expect([finder.is_link(x) for x in ("https://soundcloud.com/a/b", "paper skies")], [True, False], "a link or a name")


@check("Other sites: the note about the last try goes when a new try starts")
def _(root):
    app, _, _ = run_app(root, lambda song, app: 0)
    f = app.more.finder
    f.rows["f1"] = {"id": "f1", "title": "Gone", "artists": ["Nobody"], "seconds": 0, "spotify": "", "places": [{"link": "http://127.0.0.1:9/gone.mp3"}]}
    f._work = lambda: None                      # the try itself isn't what's looked at here
    f.told, f.trouble, f.done, f.total = "Couldn't get “Gone”: " + NOBODYS, ["“Gone”: " + NOBODYS], 1, 1
    expect(f.snapshot()["told"] != "", True, "after a try that failed")
    expect(f.get(["f1"]), (True, "1 song on the way from other sites."), "a new try")
    expect([f.snapshot()[k] for k in ("status", "told", "done", "total")], ["running", "", 0, 1], "while it runs")


NO_BUTTON = [("The site is having trouble right now. Try again in a while.", "The site is having trouble right now. Search for it again in a while."),
             (YOURS_DOWN, "Your internet connection seemed to be down. Check it, then search for it again."),
             ("The disk is full. Free some space, then click Try again.", "The disk is full. Free some space, then search for it again."),
             ("Something broke. Click Try again.", "Something broke. Search for it again."),
             ("no good copy turned up.", "no good copy turned up.")]


@check("Other sites: a try that brought nothing isn't ticked as done, and its words name no button that isn't there")
def _(root):
    import activity
    app, _, _ = run_app(root, lambda song, app: 0)
    f = app.more.finder
    for n, (why, wanted) in enumerate(NO_BUTTON):
        f.rows["f1"] = {"id": "f1", "title": "Gone", "artists": ["Nobody"], "seconds": 0, "spotify": "", "places": [{"link": "http://127.0.0.1:9/gone.mp3"}]}
        f._one = lambda r, why=why: (_ for _ in ()).throw(ValueError(why))
        f.get(["f1"])
        for _ in range(200):
            if f.n > n:
                break
            time.sleep(0.02)
        told = f.snapshot()["told"]
        expect(told, "Couldn't get “Gone”: " + wanted, "the words")
        expect(activity.result("find", app.snapshot()), (False, told), "in Activity")
    state = app.snapshot()
    state["more"]["find"].update(landed=1, told="1 song added to your library.")
    expect(activity.result("find", state)[0], True, "a try that brought its song")


@check("New releases you don't want stay away, and old ones are forgotten")
def _(root):
    import releases
    r = releases.Releases(root, threading.RLock(), lambda: None, None, None, None, None, lambda: True, lambda: True)
    row = lambda i, ago: {"id": i, "artist": "Nova Hale", "name": i, "kind": "Singles", "date": releases.day(ago), "found": 5,
                          "songs": [{"title": "A"}, {"title": "B"}], "missing": [{"title": "B"}]}
    r.list = [row("new", 3), row("unwanted", 4), row("ancient", 4000)]
    r.dismiss(["unwanted"])
    expect([x["id"] for x in r.rows()["rows"]], ["new"], "what's listed")
    expect((r.snapshot()["count"], r.snapshot()["fresh"]), (1, 1), "how many are fresh")
    r.looked()
    expect(r.snapshot()["fresh"], 0, "once you've looked")


@check("Health remembers each day, for each music folder, and adds up what was tidied")
def _(root):
    import history
    folder = ["one"]
    h = history.History(root, lambda: folder[0])
    report = {"overall": 60, "songs": 10, "rows": [{"id": "genre", "percent": 50}]}
    h.note(report)
    h.days["2020-01-01"] = {"overall": 40, "songs": 5, "rows": {}}
    h.note(dict(report, overall=70))
    expect([d["overall"] for d in h.past()], [40, 70], "one line a day")
    expect((h.then()["overall"], h.then()["day"]), (40, "2020-01-01"), "what today is compared with")
    expect(history.History(root, lambda: "one").past()[-1]["overall"], 70, "after a restart")
    folder[0] = "another"
    expect(h.past(), [], "another music folder")
    expect(history.tidied([{"changes": [{"from": "a/x.mp3", "to": "a/y.mp3"}, {"from": "a/y.mp3", "to": "b/y.mp3"}, {"file": "z", "tags_was": {}}]}]),
           {"moved": 1, "named": 1, "details": 1, "covers": 0}, "what was tidied")


@check("Duplicates: a closer look finds more and says why it isn't sure; you choose which copy stays")
def _(root):
    import twins
    song = lambda file, title, seconds, version="": {"file": file, "title": title, "artist": "Nova Hale", "album": "", "seconds": seconds, "art": False, "year": "",
                                                     "review": False, "locked": False, "version": version}
    for name, size in (("a.mp3", 900), ("b.mp3", 400), ("c.mp3", 400)):
        (Path(root) / name).write_bytes(b"x" * size)
    songs = [song("a.mp3", "Paper Skies", 200), song("b.mp3", "Paper Skies", 208), song("c.mp3", "Paper Skies (Live)", 206, "Live")]
    expect(len(twins.look(root, songs)), 0, "an ordinary look")
    close = twins.look(root, songs, loose=True)
    expect((len(close), bool(close[0]["why"])), (1, True), "a closer look")
    expect([twins.look(root, songs[:2], keep=k, loose=True)[0]["keep"] for k in ("big", "small")], ["a.mp3", "b.mp3"], "which one stays")
    expect(twins.exact(root, [twins.facts(root, s) for s in songs[1:]]), True, "the very same file")
    expect(twins.exact(root, [twins.facts(root, s) for s in songs[:2]]), False, "not the same file")


@check("Clean up: a preview changes nothing, a few songs can be tried first, and past changes can be undone")
def _(root):
    for n in range(1, 8):
        put(Path(root) / "Music" / ("Ann/Albums/Best/%02d - my_song_%d (Official Video).mp3" % (n, n)), str(n))
    app, _, music = run_app(root, lambda song, app: 0)
    look = lambda: {p: (music / p).read_text(encoding="utf-8") for p in tree(music)}
    before = look()
    app.cleanup.scan()
    finished(app.cleanup)
    p = app.cleanup.preview_of({"name": None})
    expect((p["songs"], p["counts"], look() == before), (7, {"name": 7}, True), "the preview")
    expect(app.cleanup.apply_many({"name": None}, 5)[0], True, "trying it on five")
    finished(app.cleanup)
    expect(len(set(look()) - set(before)), 5, "songs changed")
    app.cleanup.apply_many({"name": None})
    finished(app.cleanup)
    expect(len(set(look()) - set(before)), 7, "then the rest")
    expect(app.cleanup.undo_many(2)[0], True, "undoing both")
    finished(app.cleanup)
    expect(look(), before, "the files after undoing")


@check("How many songs download at once goes to the download engine, and only sensible numbers are kept")
def _(root):
    app, _, music = run_app(root, lambda song, app: 0)
    expect(app.option("at_once"), 0, "to begin with (0: it finds the best number by itself)")
    app.choose({"at_once": 8})
    expect(app.option("at_once"), 8, "your choice")
    app.choose({"at_once": 500})
    expect(app.option("at_once"), 8, "a silly number")


@check("Folders: empty ones go, Unreleased and every file stay, and artists get Albums, EPs and Singles")
def _(root):
    import folders
    home = Path(root)
    for d in ("Ann/Albums", "Ann/Albums/Old", "Ann/Unreleased", "Bo/Unreleased/Later", "Gone/Inside", "_Incoming/Empty"):
        (home / d).mkdir(parents=True)
    put(home / "Ann/Singles/Hi/01 - Hi.mp3")
    before = tree(root)
    lib = ls.Library(root, release_type=lambda a, r: None, options={"folder_style": "types"})
    expect(folders.sweep(home), 3, "how many went")
    expect([(home / d).is_dir() for d in ("Ann/Albums", "Ann/Albums/Old", "Ann/Unreleased", "Bo/Unreleased/Later", "Gone", "_Incoming/Empty")],
           [True, False, True, True, False, True], "what's left")
    expect(tree(root), before, "the files")
    if folders.is_types(lib):
        folders.add_types(lib, ["Ann/Singles/Hi/01 - Hi.mp3"])
        expect(all((home / "Ann" / t).is_dir() for t in ("Albums", "EPs", "Singles")), True, "the artist's folders")


@check("Moving songs out of a Music Videos folder never takes someone else's video along")
def _(root):
    import cleanup
    put(Path(root) / "Music Videos/Videos/Other.mp4")
    put(Path(root) / "Ann/Albums/Best/cover.jpg")
    done = [{"from": "Music Videos/Videos/Ann - Hi.mp4", "to": "Ann/Singles/Hi/Hi (Video)/Hi.mp4"}, {"from": "Ann/Albums/Best/01 - A.mp3", "to": "Ann/EPs/Best/01 - A.mp3"}]
    (Path(root) / "Ann/EPs/Best").mkdir(parents=True)
    cleanup._bring_along(Path(root), done)
    expect(tree(root), ["Ann/EPs/Best/cover.jpg", "Music Videos/Videos/Other.mp4"], "where they are")


@check("Backup: copies what's new, never replaces or deletes, and knows a song that moved")
def _(root):
    import backup
    home, to = Path(root) / "Music", Path(root) / "Safe"
    to.mkdir()
    put(home / "Ann/a.mp3", "aa"), put(home / "Ann/b.mp3", "bb"), put(home / "_Incoming/c.mp3"), put(to / "Ann/b.mp3", "older and longer"), put(to / "extra.mp3")
    b = backup.Backup(root, threading.RLock(), lambda: None, lambda: str(home))
    expect(b.choose(str(home / "Ann")) != "", True, "a folder inside the music")
    expect(b.choose(str(to)), "", "another folder")
    b._copy(home, to)
    expect(tree(to), ["Ann/a.mp3", "Ann/b.mp3", "extra.mp3"], "the backup")
    expect((to / "Ann/b.mp3").read_text(), "older and longer", "what was there")
    (home / "Bo").mkdir()
    os.rename(home / "Ann/a.mp3", home / "Bo/a.mp3")
    expect(len(b.look(home, to)[0]), 0, "a song that moved is copied again")


@check("Your phone: no songs without the passcode, and no guessing it")
def _(root):
    import phone
    p = phone.Phone(root, threading.RLock(), lambda: None, None, None)
    wrong = "%06d" % ((int(p.code) + 1) % 1000000)
    ok = p.let_in("10.0.0.5", p.code)
    for _ in range(8):
        p.let_in("10.0.0.6", wrong)
    blocked = p.let_in("10.0.0.6", p.code)
    good = lambda r: bool(r[0] if isinstance(r, tuple) else r)
    expect((good(ok), good(blocked)), (True, False), "let in")


@check("Music story: what you play is counted once, by month")
def _(root):
    import plays
    p = plays.Plays(root, threading.RLock())
    song = {"file": "a.mp3", "title": "A", "artist": "Ann", "seconds": 200}
    p.playing(song)
    p.now["at"] -= 40
    p.playing(None)
    p.playing(song)
    p.now["at"] -= 40
    p.playing(None)
    p.playing(dict(song, file="b.mp3", title="B"))
    p.finish()
    s = p.story("")
    expect((s["plays"], s["minutes"], s["songs"][0]["title"], s["artists"][0]["name"]), (1, 1, "A", "Ann"), "the story")


@check("Smart sort goes through the whole library, a few hundred at a time")
def _(root):
    import smart
    s = smart.Smart.__new__(smart.Smart)
    s.lock, s.results, s.checked, s.stopping, s.only_new, s.nothing = threading.RLock(), {}, {}, False, False, False
    s.past = s.ahead = s.total = s.done = s.run = 0
    s.status = s.error = s.step = ""
    s.save = s.changed = lambda: None
    songs, seen = [{"file": "%d.mp3" % n} for n in range(7)], []

    def look(files):
        for x in s._open("words", songs, 3):
            seen.append(x["file"])
            s.checked["words"].add(x["file"])
    s._words = look
    s._go("words", None)
    expect((len(seen), len(set(seen)), s.status), (7, 7, "done"), "songs looked at")


@check("MP3 or MPEG-4: the MP3 is the copy that stays")
def _(root):
    import twins
    row = lambda file, kbps: {"file": file, "type": file[-3:].upper(), "kbps": kbps, "album": "x", "art": True, "review": False, "locked": False, "when": 1, "size": 9}
    expect(twins.keeper([row("a/b/c.m4a", 256), row("c.mp3", 128)], "mp3")["file"], "c.mp3", "the one that stays")


@check("Overnight: the artists you like most come first, and songs that failed wait")
def _(root):
    import overnight
    song = lambda i, a: {"id": i, "title": i, "artists": [a]}
    every = [song("1", "Ann"), song("2", "Bo"), song("3", "Bo"), song("4", "Bo")]
    expect([s["id"] for s in overnight.most_wanted(every[:3], every, {"2"}, 2)], ["3", "1"], "the next ones")


@check("Overnight: failed songs that wait for a time of their own aren't tried early")
def _(root):
    app, _, _ = run_app(root, lambda song, app: 0)
    night, song = app.more.night, lambda c: {"id": c * 22, "title": c.upper(), "artists": ["Ann"]}
    expect(night._fix(), (True, "No failed songs."), "nothing failed")
    app.failed.update([(song(c), md.live_sort.explain(ROBOT), ROBOT) for c in "ab"], (), later=time.time() + 3600)
    expect((night._fix(), len(app.queue)), ((True, "Every failed song is waiting for a time of its own."), 0), "both wait")
    app.failed.update([(song("c"), "The disk is full. Free some space, then click Try again.", "OSError: [Errno 28] No space left on device")], ())
    expect((night._fix(), [[s["title"] for s in i["songs"]] for i in app.queue]),
           ((True, "1 song added to the queue. The other 2 are waiting for the time shown on them."), [["C"]]), "one doesn't")


@check("Songs nobody has are set aside for a week, then tried again")
def _(root):
    import failed_songs
    app, _, music = run_app(root, lambda song, app: 0)
    f = app.failed
    f.update([({"id": "x", "title": "X", "artists": ["A"]}, "It couldn't be found on YouTube.", "")], (), True)
    expect(("x" in f.resting(), f.due()), (True, []), "set aside")
    f.songs["x"]["rest"] = 1
    expect(("x" in f.resting(), f.due()), (False, ["x"]), "a week later")


@check("The square for your phone works once, and one button signs every phone out")
def _(root):
    import phone
    p = phone.Phone(root, threading.RLock(), lambda: None, None, None)
    one = p.ticket().partition("#k=")[2]
    key, _ = p.let_in("10.0.0.5", one)
    again, _ = p.let_in("10.0.0.6", one)
    old = p.ticket().partition("#k=")[2]
    p.tickets = {k: 1 for k in p.tickets}
    late, _ = p.let_in("10.0.0.7", old)
    was, code = p.knows(key), p.code
    waiting = p.ticket().partition("#k=")[2]
    p.new_code()
    expect((was, again, late, p.knows(key), p.let_in("10.0.0.8", waiting)[0], p.code == code), (True, "", "", False, "", False), "who gets in")
    expect(p._hash(key) in p.store.read_text(), False, "a phone that's signed out is still written down")


@check("Your phone gets nothing before it signs in, and can't do what's for the PC")
def _(root):
    import http.client
    import http.server
    import json
    import phone

    class Page(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send_json(self, data, status=200):
            body = json.dumps(data).encode()
            self.send_response(status), self.send_header("Content-Length", str(len(body))), self.end_headers(), self.wfile.write(body)
        def _read_json(self): return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        def _token_ok(self): return self.headers.get("X-MD-Token") == self._token()
        def do_GET(self): self._send_json({"ok": True, "mine": "songs"})
        def do_POST(self): self._read_json(), self._send_json({"ok": True, "mine": "got through"})

    p = phone.Phone(root, threading.RLock(), lambda: None, None, None)
    p.port, p.handler = 0, type("Both", (phone.Door, Page), {})
    expect(p.start("127.0.0.1")[0], True, "it starts")
    host = "127.0.0.1:%d" % p.port

    def ask(how, path, data=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", p.port, timeout=10)
        c.request(how, path, json.dumps(data or {}) if how == "POST" else None, dict({"Host": host}, **{k.replace("_", "-"): v for k, v in headers.items()}))
        r = c.getresponse()
        out = r.status, r.read().decode(), r.getheader("Set-Cookie") or ""
        c.close()
        return out
    try:
        expect([ask("GET", "/api/state")[0], ask("POST", "/api/add")[0], ask("GET", "/api/state", Host="evil.example")[0]], [401, 401, 403], "before it signs in")
        status, _, cookie = ask("POST", "/in", {"code": p.ticket().partition("#k=")[2]})
        me = {"Cookie": cookie.partition(";")[0]}
        me_too = dict(me, X_MD_Token=phone.hashlib.sha256(("page:" + me["Cookie"][6:]).encode()).hexdigest())
        expect((status, "HttpOnly" in cookie, ask("GET", "/api/state", **me)[0]), (200, True, 200), "once it's in")
        says = lambda path, data=None: "got through" in ask("POST", path, data, **me_too)[1]
        for path, data in (("/api/add", None), ("/api/songs", None), ("/api/more/lists/save", None), ("/api/more/assist/schedule", {"on": True}),
                           ("/api/option", {"changes": {"videos": True}}), ("/api/option", {"preset": "auto"})):
            expect(says(path, data), True, "%s %s" % (path, data or ""))
        for path, data in (("/api/quit", None), ("/api/setup", None), ("/api/more/ai/key", None), ("/api/more/phone/off", None), ("/api/more/update/now", None),
                           ("/api/more/carry/choose", None), ("/api/more/scdl/install", None), ("/api/more/sync/setup", None), ("/api/more/tube/take", None),
                           ("/api/more/brand/new", None), ("/api/brand-new", None), ("/api/more/assist/schedule", {"wake": True}),
                           ("/api/option", {"changes": {"phone": False}}), ("/api/option", {"changes": {"videos": True, "ai_address": "x"}}), ("/api/option", {"changes": ["phone"]})):
            expect(says(path, data), False, "%s %s" % (path, data or ""))
        expect([ask("POST", "/api/add", **me)[0], ask("POST", "/api/add", Origin="http://evil.example", **me_too)[0]], [403, 403], "another website asking")
    finally:
        p.stop()


@check("Your phone: on a network that isn't yours the page stays shut until you say so, and comes back by itself at home")
def _(root):
    import phone
    here = {"ip": "127.0.0.1", "net": "home"}
    real = phone.home_address, phone.home_network
    phone.home_address, phone.home_network = lambda: here["ip"], lambda: here["net"]
    make = lambda: phone.Phone(root, threading.RLock(), lambda: None, None, None)
    p = make()
    p.port, p.handler = 0, __import__("http.server").server.BaseHTTPRequestHandler
    try:
        expect((p.start(by_hand=True)[0], p.on), (True, True), "switched on by hand at home")
        here["net"] = "cafe"
        p.check()
        said = p.snapshot()
        expect((p.on, said["away"], "another network" in said["error"]), (False, True, True), "in a cafe")
        expect((p.start()[0], p.on), (False, False), "by itself in the cafe")
        here["net"] = ""                            # the router doesn't answer: that isn't home either
        p.check()
        expect(p.on, False, "a network nobody knows")
        here["net"] = "home"
        p.check()
        expect((p.on, p.snapshot()["away"], p.snapshot()["error"]), (True, False, ""), "back home")
        p.stop()
        q = make()                                  # the app was closed, and opens in the cafe
        q.port, q.handler, here["net"] = 0, p.handler, "cafe"
        expect((q.start()[0], q.on), (False, False), "the app opens in the cafe")
        expect((q.start(by_hand=True)[0], q.on), (True, True), "you say yes there")
        q.new_code()
        q.stop()
        expect(make().homes, ["home", "cafe"], "the networks it knows")
        q.forget_network()
        expect(make().homes, ["home"], "switched off by hand there")
        phone.organizer.Organizer._write(p.store, {"code": "123456", "keys": []})       # written by an older version
        old = make()
        old.port, old.handler, here["net"] = 0, p.handler, "home"
        expect((old.start()[0], make().homes), (True, ["home"]), "after an update")
        old.stop()
    finally:
        p.stop()
        phone.home_address, phone.home_network = real


# What the page doesn't offer on a phone, and what a phone may not do.
AT_THE_PC = set("""show setup check open_folder pick_folder quit match_file song_show more_ai_key more_backup_choose more_carry_choose more_phone_code
more_phone_here more_phone_off more_phone_on more_phone_qr more_scdl_install more_launch_covers more_shortcut more_song_folder more_wrapped more_wrapped_choices more_wrapped_bring more_wrapped_forget more_sync_setup more_update_check more_update_now""".split())
OPTIONS_AT_THE_PC = {"phone", "welcome", "start_button", "ai_address", "auto_tempo", "auto_update", "launch", "discord", "discord_id"}


@check("Your phone may ask only for what its page needs: every button is on one list or the other")
def _(root):
    import phone
    here = Path(md.__file__).parent
    parts = [f for f in here.glob("*.js") if not re.search(r"if \([^\n]*window\.ON_PHONE[^\n]*\) return;", f.read_text(encoding="utf-8")[:900])]
    page = "\n".join(f.read_text(encoding="utf-8") for f in parts + [here / "index.html"])
    expect(len(parts) > 15 and not {"casting.js", "quick.js"} & {f.name for f in parts}, True, "the parts a phone uses")
    doers = {n[3:] for n in dir(__import__("extras").Extras) if n.startswith("do_")}
    flat = lambda s: re.sub(r"\W", "_", s)
    used = {"more_" + flat(s) for s in re.findall(r"""["'`]([a-z_]+/[a-z_/-]+)["'`]""", page) + re.findall(r"\b(?:go|call|send|quiet)\(\"([a-z_]+)\"", page)
            + re.findall(r"/api/more/([a-z_/-]+)\"", page) if flat(s) in doers}
    server = Path(md.__file__).read_text(encoding="utf-8").partition("def do_POST")[2]
    posts = {flat(s) for s in re.findall(r"\"/api/([a-z-]+(?:/[a-z-]+)*)\"", server)} | {"song_" + s for s in re.findall(r"what == \"(\w+)\"", server)}
    used |= {flat(s) for s in re.findall(r"/api/([a-z-]+(?:/[a-z-]+)*)\"", page) if flat(s) in posts}
    expect(len(used) > 150, True, "that many buttons were found")
    expect(sorted(used - phone.ALLOWED - AT_THE_PC), [], "buttons on neither list")
    expect(sorted(phone.ALLOWED & AT_THE_PC), [], "on both lists")
    known = posts | {"more_" + d for d in doers}
    expect(sorted(phone.ALLOWED - known), [], "allowed, but there's no such thing")
    switches = {n for n in md.OPTIONS if re.search(r"""\bchanges: \{ %s:|(?:switchRow|choiceRow)\("%s"|\b%s: (?:true|false)""" % (n, n, n), page)}
    expect(sorted(switches - phone.OPTIONS - OPTIONS_AT_THE_PC), [], "switches on neither list")
    expect((sorted(phone.OPTIONS - set(md.OPTIONS)), sorted(phone.OPTIONS & OPTIONS_AT_THE_PC)), ([], []), "the switches a phone may change")

@check("Your phone isn't offered what has to be done on the PC, and its big player keeps its buttons")
def _(root):
    import phone
    here = Path(md.__file__).parent
    read = lambda name: (here / name).read_text(encoding="utf-8")
    at_pc = re.compile(r"pc-only|pcOnly\(|PHONE")
    page = read("index.html")
    expect([b for b in ("changeBtn", "openBtn", "engBtn", "dataFileBtn") if not re.search(r'<(?:div|button) class="[^"]*pc-only[^"]*"[^>]*(?:>(?:(?!</div>).)*)?id="%s"' % b, page, re.S)], [], "buttons in Settings")
    for call in ("scdl/install", "more/sync/setup"):
        expect(phone.ALLOWED & {"more_scdl_install", "more_sync_setup"}, set(), "a phone may not do these")
        for name in ("scdl.js", "get.js", "more.js", "lyrics.js", "doctor.js"):
            lines = read(name).split("\n")
            bare = [i + 1 for i, x in enumerate(lines) if call in x and not at_pc.search("\n".join(lines[max(0, i - 3):i + 4]))]
            expect(bare, [], "%s asks for %s on a phone too, at line" % (name, call))
    for words in ("Choose a picture from this PC", "ress Space"):
        expect([x.strip()[:60] for x in read("more.js").split("\n") if words in x and not at_pc.search(x)], [], "said on a phone too")
    expect(bool(re.search(r"ON_PHONE.*it\.icon === \"folder\"", read("library.js"))), True, "a menu leaves out what would open a folder on the PC")
    for f in sorted(here.glob("*.css")):           # the PC's big view has its own buttons; a phone's has only the player's
        css = re.sub(r"/\*.*?\*/", "", f.read_text(encoding="utf-8"), flags=re.S)
        for picks, does in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if re.search(r"display: none|visibility: hidden", does):
                bare = [x.strip() for x in re.split(r",(?![^()]*\))", picks) if re.search(r"(?:#|\.)player\b.* \.(?:keys|seek)$", x.strip()) and not re.search(r":not\(\.phone\)|:not\(\.song-big\)", x)]
                expect(bare, [], f.name + " hides the player's buttons on a phone")


@check("A phone held sideways keeps the big song's buttons and words clear of the player")
def _(root):
    css = (Path(md.__file__).parent / "phone.css").read_text(encoding="utf-8")
    side = re.search(r"@media \(orientation: landscape\) and \(min-width: 560px\) and \(max-height: 500px\) \{(.*?)\n\}", css, re.S)
    expect(bool(side), True, "a layout of its own")
    side = side.group(1)
    kept = int(re.search(r"\.stage\.big \{[^}]*calc\((\d+)px \+ var\(--safe\)\)", side).group(1))
    player = side[side.index(".song-big .player {"):]
    size = lambda pick, what: int(re.search(re.escape(pick) + r" \{[^}]*\b" + what + r": (\d+)px", player).group(1))
    gap, (top, bottom) = int(re.search(r"gap: (\d+)px", player).group(1)), re.search(r"padding: (\d+)px .*?\)\) (\d+)px", player).groups()
    expect(kept >= size(".seek input", "height") + gap + size(".keys .main", "height") + int(top) + int(bottom), True, "the song ends above the player")
    expect(kept <= 120, True, "and has the rest of the height")
    expect(bool(re.search(r"\.word-side \{ grid-area: 1 / 2;", side)), True, "the words sit beside the song, not under it")


@check("In a narrow window the menu's pictures say their names, and a note leaves the card in the corner free")
def _(root):
    here = Path(md.__file__).parent
    read = lambda name: (here / name).read_text(encoding="utf-8")
    strip = "(min-width: 621px) and (max-width: 1040px)"
    expect("@media " + strip in read("musicapp.css") and 'matchMedia("' + strip + '")' in read("sonora.js"), True, "the same widths")
    expect("--offer-h" in read("offers.js") and bool(re.search(r"#toast \{[^}]*--offer-h", read("offers.css"))), True, "the note sits above the card")
    expect([x for x in read("offers.css").split("\n") if x.startswith(".offer ") or x.startswith(".offer[")], [], "the big player has an .offer of its own (library.js): the card's looks stay on the card")


@check("Guessing the passcode from many devices pauses it for a while, and signs nobody out")
def _(root):
    import phone
    p = phone.Phone(root, threading.RLock(), lambda: None, None, None)
    key, code, wrong = p.let_in("10.0.0.5", p.code)[0], p.code, "%06d" % ((int(p.code) + 1) % 1000000)
    real, now = phone.time.time, [time.time()]
    phone.time = type("Clock", (), {"time": staticmethod(lambda: now[0]), "localtime": staticmethod(time.localtime), "strftime": staticmethod(time.strftime)})
    try:
        tried = 0
        for day in range(8 * 24 * 60):                                # somebody tries for eight days, from 200 devices
            for who in range(200):
                if p.let_in("10.0.1.%d" % who, wrong)[1].startswith("That isn't"):
                    tried += 1
            now[0] += 60
        expect((tried < 2000, p.knows(key), p.code == code), (True, True, True), "tries that counted (%d), the phone that was in, the passcode" % tried)
        in_, why = p.let_in("10.0.0.9", code)
        expect((in_, "square" in why), ("", True), "the right passcode meanwhile")
        expect(bool(p.let_in("10.0.0.9", p.ticket().partition("#k=")[2])[0]), True, "the square still works")
        now[0] += 2 * 86400
        expect(bool(p.let_in("10.0.0.10", code)[0]), True, "the passcode later on")
    finally:
        phone.time = time


@check("No other website can put the app's page inside its own")
def _(root):
    import http.client
    import http.server
    import phone
    app, _, _ = run_app(root, lambda song, app: 0)
    real, md.APP = md.APP, app
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), md.Handler)
    app.port = server.server_address[1]
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .05}, daemon=True).start()
    p = app.more.phone
    p.port, p.handler = 0, type("Both", (phone.Door, md.Handler), {})
    p.start("127.0.0.1")

    def heads(port, path, **more):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("GET", path, headers=dict({"Host": "127.0.0.1:%d" % port}, **more))
        r = c.getresponse()
        r.read()
        c.close()
        return r.status, r.headers.get_all("X-Frame-Options"), any("frame-ancestors 'none'" in x for x in r.headers.get_all("Content-Security-Policy") or [])
    try:
        for path, status in (("/", 200), ("/get.js", 200), ("/nothing", 404)):
            expect(heads(app.port, path), (status, ["DENY"], True), "the PC's page, " + path)
        expect(heads(p.port, "/"), (200, ["DENY"], True), "the phone's way in")
        key = p.let_in("10.0.0.5", p.code)[0]
        expect(heads(p.port, "/", Cookie="music=" + key), (200, ["DENY"], True), "the phone's page")
    finally:
        p.stop()
        server.shutdown()
        server.server_close()
        md.APP = real


@check("A song's name can't send the app to another computer or drive")
def _(root):
    import cleanup
    app, _, music = run_app(root, lambda song, app: 0)
    song = put(music / "Ann/Singles/Hi/Hi.mp3")
    away = ["//other-pc/share/x.mp3", "\\\\other-pc\\share\\x.mp3", "\\x.mp3", "/x.mp3", "C:/x.mp3", "C:x.mp3", "//?/UNC/other-pc/share/x.mp3", "Ann/a.mp3:more"]
    looked, real = [], {n: getattr(Path, n) for n in ("resolve", "is_file", "is_dir", "exists", "stat")}

    def watch(name):                                        # nothing outside is looked at for real: that would call the other computer
        def look(self, *a, **k):
            if "other-pc" in str(self) or not str(self).startswith(str(Path(root))[:2]) or ":" in str(self)[2:] or len(self.parts) < 3:
                looked.append(str(self))
                raise OSError("looked")
            return real[name](self, *a, **k)
        return look
    for n in real:
        setattr(Path, n, watch(n))
    try:
        for file in away:
            expect(app.book.path(file), None, "a song at " + file)
            expect(app.book.show(file)[0], False, "shown: " + file)
            expect(app.more.post("song/folder", {"file": file})[1]["ok"], False, "a folder at " + file)
            app.more._bin([file])
            for what, do in (("changing", lambda: cleanup._allowed(music, file)), ("moving to", lambda: cleanup._rename(music, "Ann/Singles/Hi/Hi.mp3", file)),
                             ("moving from", lambda: cleanup._rename(music, file, "Ann/Singles/Hi/Ho.mp3"))):
                try:
                    do()
                    raise AssertionError("%s %s went through" % (what, file))
                except ValueError as exc:
                    expect("outside your library" in str(exc), True, "%s %s: %s" % (what, file, exc))
        expect(looked, [], "places outside that were looked at")
        expect((app.book.path("Ann/Singles/Hi/Hi.mp3"), cleanup._allowed(music, "Ann/Singles/Hi/Hi.mp3")), (song.resolve(), None), "a song of yours")
    finally:
        for n, f in real.items():
            setattr(Path, n, f)


@check("Your pass for YouTube is gone from the temp folder as soon as the program that got it ends")
def _(root):
    import tube
    left = lambda: [p for f in Path(tempfile.gettempdir()).glob(tube.FOLDER + "*") for p in f.iterdir()]
    app, _, _ = run_app(root, lambda song, app: 0)
    real, md.APP = md.APP, app
    show_pass(app.tube)
    try:
        prog = put(Path(root) / "videos.py", "import os, sys\nprint('got', os.path.isfile(os.environ.get('NIGHTSUNG_VISIT', '')))\nsys.exit(3)\n")
        heard = []
        expect((md.run_streamed([sys.executable, str(prog)], heard.append, root), heard, left()), (3, ["got True"], []), "a program of ours")
        try:
            md.run_streamed([str(Path(root) / "missing.exe"), str(prog)], heard.append, root)
        except OSError:
            pass
        expect(left(), [], "one that couldn't start")

        def breaks(song, app):
            shown = app.args[app.args.index("--cookie-file") + 1]
            expect(Path(shown).is_file(), True, "the download has it")
            raise OSError("spotDL broke")
        try:
            play_link(app, app._new_item("playlist", "https://open.spotify.com/playlist/0000000000", "mp3"), Path(root) / "Music", breaks)
        except OSError as exc:
            expect(str(exc), "spotDL broke", "why it ended")
        expect((bool(app.args), left()), (True, []), "a download that broke")
    finally:
        app.tube.close()
        md.APP = real


@check("The square holds its corners and its size, whatever the address")
def _(root):
    import qr
    for n in (20, 60, 110, 180):
        m = qr.matrix("http://192.168.0.10:47616/#k=" + "x" * n)
        eye = lambda x, y: "".join(str(int(m[y + j][x + i])) for j in (0, 1, 2, 3) for i in range(7))
        side = len(m)
        want = "1111111" "1000001" "1011101" "1011101"
        expect((side % 4, all(len(r) == side for r in m), eye(0, 0), eye(side - 7, 0), eye(0, side - 7)), (1, True, want, want, want), "the square")


def _rule_song(file, **more):
    parts = file.split("/")
    return dict({"file": file, "title": "Song", "artist": parts[0], "home": parts[0], "album": "", "year": "2020", "genre": "Pop", "version": "", "review": False, "locked": False}, **more)


@check("My rules: a song goes where you said, its genre is set, and what you protect is left alone")
def _(root):
    import rules
    r = rules.Rules([], lambda: None)
    lib = library(root)
    r.add({"kind": "place", "version": "Slowed", "to": "Singles"})
    r.add({"kind": "genre", "artist": "Ann", "genre": "Rock"})
    r.add({"kind": "protect", "artist": "Bo"})
    songs = [_rule_song("Ann/Albums/Best/01 - Song.mp3", title="Song (Slowed)", version="Slowed", album="Best", genre="Rock"),
             _rule_song("Ann/Singles/Two/Two.mp3", title="Two", genre="Pop"),
             _rule_song("Bo/Albums/Best/01 - Song.mp3", title="Song (Slowed)", version="Slowed", album="Best"),
             _rule_song("Cy/Unreleased/Old (Slowed).mp3", title="Old (Slowed)", version="Slowed"),
             _rule_song("Cy/Albums/Z/Low.mp3", title="Low", album="Z")]
    work = [w for _, w in r.work(songs, lib, lambda f: True)]
    expect([(w["file"].split("/")[0], "/Singles/" in w.get("to", ""), w.get("tags")) for w in work], [("Ann", True, None), ("Ann", False, {"genre": "Rock"})], "what has to change")
    moved = dict(songs[0], file=work[0]["to"])
    expect((r.work([moved], lib, lambda f: True), r.placed([moved])), ([], {moved["file"]}), "once it's there it stays")


@check("My rules: the same wish twice is one rule, and one that says too little is only remembered")
def _(root):
    import rules
    saved = []
    r = rules.Rules([], lambda: saved.append(1))
    r.add({"kind": "genre", "artist": "Ann", "genre": "Rock"}), r.add({"kind": "genre", "artist": "ann", "genre": "Rock", "text": "Ann is rock"})
    r.add({"kind": "place", "to": "Singles", "text": "Tidy things up"})
    first, _ = r.add({"kind": "no_new", "artist": "Dee"})
    expect((r.add({})[0], r.skips("Dee"), r.skips("Deep")), (None, True, False), "no new music")
    expect([x["kind"] for x in r.list() if x["kind"] != "genre"], ["note", "no_new"], "the rules")
    r.remove(first["id"])
    expect((r.skips("Dee"), len(rules.Rules(r.rows, lambda: None).rows) == len(r.rows)), (False, True), "after one is removed")


@check("The schedule: runs once when its time has come, also when the PC was off then")
def _(root):
    import datetime
    import schedule
    at = lambda d, h, m=0: datetime.datetime(2026, 3, d, h, m).timestamp()             # the 1st is a Sunday
    s = schedule.clean({"on": True, "days": [6], "time": "21:00"}, ["a", "b"], ["a"])
    expect((s["jobs"], s["wake"]), (["a"], False), "what it starts with")
    s["last"] = at(1, 21, 1)
    expect([schedule.due(s, at(8, 20, 59)), schedule.due(s, at(8, 21)), schedule.due(s, at(10, 9))], [False, True, True], "due")
    expect((schedule.upcoming(s, at(8, 20)), schedule.upcoming(s, at(8, 21))), (at(8, 21), at(15, 21)), "the next time")
    s["last"] = at(10, 9)
    expect((schedule.due(s, at(10, 10)), schedule.due(dict(s, on=False), at(20, 10))), (False, False), "not again, and not when it's off")
    odd = schedule.clean({"on": 1, "days": ["x", 9], "time": "25:99", "jobs": ["zzz"]}, ["a"], ["a"])
    expect((odd["on"], odd["days"], odd["time"], odd["jobs"]), (False, list(range(7)), "03:00", []), "a spoiled file")


@check("One song alone: Smart sort keeps what it found for the rest of the library")
def _(root):
    import smart
    s = smart.Smart.__new__(smart.Smart)
    s.lock, s.stopping, s.only_new, s.nothing, s.alone = threading.RLock(), False, False, False, None
    s.past = s.ahead = s.total = s.done = s.run = s.ids = 0
    s.status = s.error = s.step = s.tool = ""
    s.proc = None
    s.save = s.changed = lambda: None
    s.results = {"check": {"rows": [{"id": 1, "file": "a.mp3", "sure": 90}, {"id": 2, "file": "b.mp3", "sure": 70}], "told": "Checked 3 songs.", "left": 5}}
    s.checked = {"check": {"a.mp3", "b.mp3", "c.mp3"}}

    def look(files):
        for x in s._open("check", [{"file": f} for f in files]):
            s._add("check", {"file": x["file"], "sure": 95})
            s.checked["check"].add(x["file"])
        s._told("check", "Checked 1 song.")
    s._check = look
    threads = []
    real = smart.threading.Thread
    smart.threading.Thread = lambda target, args, daemon: threads.append((target, args)) or type("T", (), {"start": lambda self: None})()
    try:
        expect(s.start("check", True, {"b.mp3"}, alone=True)[0], True, "started")
    finally:
        smart.threading.Thread = real
    threads[0][0](*threads[0][1])
    rows = s.results["check"]["rows"]
    expect(sorted(r["file"] for r in rows), ["a.mp3", "b.mp3"], "rows for the rest are kept")
    expect(next(r["sure"] for r in rows if r["file"] == "b.mp3"), 95, "the song's new row")
    expect((s.results["check"]["told"], s.results["check"]["left"]), ("Checked 3 songs.", 5), "what the tool said before")
    expect(s.checked["check"], {"a.mp3", "b.mp3", "c.mp3"}, "the songs looked at before")
    expect((s.alone["tool"], s.alone["files"], s.alone["told"]), ("check", ["b.mp3"], "Checked 1 song."), "what this run found")


@check("Play counts: how often each song was played")
def _(root):
    import plays
    p = plays.Plays(root, threading.RLock())
    p.add(1, "a.mp3", "A", "Ann", 200)
    p.add(2, "a.mp3", "A", "Ann", 200)
    p.add(3, "b.mp3", "B", "Ann", 200)
    expect(p.counts(), {"a.mp3": 2, "b.mp3": 1}, "all")
    expect(p.counts(["b.mp3", "c.mp3"]), {"b.mp3": 1}, "only these")


# ---- the newest parts: Home, liked songs, followed playlists, copying, words, space, quality ------------------
class _Book:
    def __init__(self, root, files):
        self.root, self.run, self.lists = Path(root), 1, []
        self.songs = [{"file": f, "title": Path(f).stem, "artist": f.split("/")[0], "home": f.split("/")[0], "art": False,
                       "review": False, "seconds": 200} for f in files]

    def library(self):
        return str(self.root)

    def find(self, f):
        return next((s for s in self.songs if s["file"] == f), None)

    def path(self, f):
        p = self.root / f
        return p if p.is_file() else None


class _Owned:
    def __init__(self, have):
        self.have = have

    def find(self, s):
        return "x" if s["title"] in self.have else ""


def _newest(root, files=(), **app):
    import newest
    import extras

    class Fake(newest.Newest):
        plain = extras.Plain
        _files = staticmethod(extras.Extras._files)

    music = Path(root) / "Music"
    for f in files:
        put(music / f, "song " + f)
    x = Fake()
    x.folder, x.lock, x.closing = Path(root), threading.RLock(), False
    x.changed = lambda: None
    x.book = _Book(music, files)
    x.queued = []
    x.copied = type("C", (), {"synced": lambda self, link, songs: None})()
    x.plays = type("P", (), {"rows": []})()
    x.rules = type("R", (), {"skips": staticmethod(lambda who: False)})()
    x.new = type("N", (), {"list": [], "_rows": lambda self: list(self.list), "rows": lambda self: {"rows": []},
                           "wanted": lambda self, ids: [s for r in self.list if r["id"] in ids for s in r["missing"]]})()
    x.app = type("A", (), {
        "option": staticmethod(lambda name: app.get(name, True)),
        "add_songs": staticmethod(lambda songs, name, none="": x.queued.append((name, [s["title"] for s in songs]))),
        "_read_spotify": staticmethod(lambda links, on_event: [on_event(e) for e in app["read"](links)]),
        "_owned": staticmethod(lambda where: _Owned(app.get("have", set()))),
        "choose": staticmethod(lambda changes: None)})()
    x.start_newest()
    return x


@check("Newest: picture sizes, and words without their timings")
def _(root):
    import newest
    png = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (300).to_bytes(4, "big") + (200).to_bytes(4, "big") + b"\0" * 8
    expect(newest.picture_size(png), (300, 200), "PNG")
    jpg = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08" + (480).to_bytes(2, "big") + (640).to_bytes(2, "big") + b"\0" * 12
    expect(newest.picture_size(jpg), (640, 480), "JPEG")
    expect(newest.picture_size(b"nothing"), None, "not a picture")
    expect(newest.plain_words("[ar:Ann]\n[00:01.20]Hello there\n[00:03.00] <00:03.10>World\n\n"), "Hello there\nWorld", "words")


@check("Liked songs: added, taken out, and they follow a song that's renamed")
def _(root):
    x = _newest(root, ["Ann/a.mp3", "Ann/b.mp3"])
    run = x.newest_snapshot()["likes"]
    x.do_likes_set({"files": ["Ann/a.mp3", "Ann/b.mp3"], "on": True})
    x.do_likes_set({"file": "Ann/a.mp3", "on": False})
    expect(x.do_likes({})["files"], ["Ann/b.mp3"], "liked")
    x.newest_follow({"Ann/b.mp3": "Ann/Singles/b.mp3"})
    expect(x.likes, ["Ann/Singles/b.mp3"], "after a rename")
    expect(x.newest_snapshot()["likes"] > run, True, "the page hears about it")
    expect(_newest(root).likes, ["Ann/Singles/b.mp3"], "kept for next time")


@check("Home: recently played, top artists, on this day, new this week and liked songs")
def _(root):
    x = _newest(root, ["Ann/a.mp3", "Ann/b.mp3", "Bo/c.mp3"])
    now = time.time()
    x.plays.rows = [[now - 365 * 86400, "Bo/c.mp3", "c", "Bo", 100], [now - 50, "Ann/a.mp3", "a", "Ann", 100],
                    [now - 40, "Bo/c.mp3", "c", "Bo", 100], [now - 30, "Ann/a.mp3", "a", "Ann", 100], [now - 20, "gone.mp3", "g", "G", 100]]
    x.likes = ["Ann/b.mp3", "gone.mp3"]
    h = x.do_home({})
    expect(h["recent"], ["Ann/a.mp3", "Bo/c.mp3"], "recently played, newest first, only songs that are there")
    expect([a["name"] for a in h["artists"]][:2], ["Ann", "Bo"], "top artists")
    expect(h["artists"][0]["plays"], 2, "plays")
    expect(h["then"], ["Bo/c.mp3"], "on this day")
    expect(sorted(h["week"]), ["Ann/a.mp3", "Ann/b.mp3", "Bo/c.mp3"], "new this week")
    expect((h["liked"], h["liked_n"]), (["Ann/b.mp3"], 1), "liked songs")


def _copying(root, titles):
    """Copied playlists on a real song book; `titles` are the songs that are here."""
    import copylists
    import songbook
    music = Path(root) / "Music"
    music.mkdir(exist_ok=True)
    x = type("X", (), {})()
    x.folder, x.gone, x.follows = Path(root) / "kept", [], []
    x.folder.mkdir(exist_ok=True)
    x.changed = lambda: None
    x.do_follow_remove = lambda data: x.gone.append(data["link"])
    x.follow_copy = lambda link, name, known: x.follows.append((link, known))
    app = type("App", (), {})()
    app.lock, app.queued = threading.RLock(), []
    book = songbook.Songbook.__new__(songbook.Songbook)
    book.lock, book.lists, book.lists_file, book.run = app.lock, [], x.folder / "lists.json", 1
    book.library, book.changed = lambda: str(music), lambda: None
    book.songs = [{"file": t + ".mp3"} for t in titles]
    app.book = book
    app._owned = lambda where: type("O", (), {"find": staticmethod(lambda s: next((r["file"] for r in book.songs if r["file"] == s["title"] + ".mp3"), ""))})()
    app.add_songs = lambda songs, name, none="", **more: app.queued.append((name, [s["title"] for s in songs]))
    c = copylists.Copied(app, x)
    return c, book, app, x


def _spot(*titles):
    return [{"id": (t + "0" * 22)[:22], "title": t, "artists": ["Ann"], "seconds": 100} for t in titles]


@check("SoundCloud in the Live sort: songs come in waves, move, land in their folder or fail, next to a Spotify download")
def _(root):
    import scdl_get
    root, sent = Path(root), []
    music = root / "Music"
    music.mkdir()
    with_app = types.SimpleNamespace(lock=threading.RLock(), changed=lambda: None, live=None, library_options=lambda: {}, _library_gone=lambda: "gone",
                                     book=types.SimpleNamespace(folder=str(root), library=lambda: str(music), look=lambda again: None))
    def also(name):
        live = md.live_sort.LiveSort(name + "1", with_app.lock, lambda everything: sent.append(everything))
        with_app.live = md.live_sort.shown(with_app.live, live)
        return live
    with_app.live_also = also
    spotify = with_app.live = md.live_sort.LiveSort(7, with_app.lock, lambda everything: None)
    spotify.found([{"id": "x", "title": "Other", "artist": "Bo"}])
    seen = []
    def run(script, args, on_line, started):
        stage = Path(args[args.index("--path") + 1])
        tell = lambda **e: on_line("@@SCDL@@" + json.dumps(e))
        tell(e="list", n=3, had=2)
        tell(e="songs", songs=[{"id": "1", "title": "Ann - One", "by": "label", "artist": "", "cover": "https://i1.sndcdn.com/a-t300x300.jpg"}, {"id": "2", "title": "Two", "by": "Ann", "artist": "", "cover": ""}])
        seen.append(with_app.live.snapshot())
        tell(e="step", id="1", p=.5)
        seen.append(with_app.live.progress())
        (stage / "one.mp3").write_bytes(b"1")
        tell(e="file", id="1", path=str(stage / "one.mp3"))
        on_line("@@SCDL@@{broken")
        tell(e="failed", id="2", text="[soundcloud] 2: This video is DRM protected")
        on_line("ERROR: [soundcloud] 2: This video is DRM protected")
        return 1
    more = types.SimpleNamespace(run=run, fill_genre=lambda p: None, downloaded=lambda: None, getting=types.SimpleNamespace(landed=lambda mine, place: mine["landed"].append(place)),
                                 checkup=types.SimpleNamespace(_place=lambda lib, s, taken: Path("Ann/Singles/One/Ann - One.mp3")))
    s = scdl_get.Scdl(with_app, more)
    s._get("https://soundcloud.com/ann", "profile", "uploads", False, True, False)
    first, now = seen[0], with_app.live.snapshot()
    expect((first["run"], first["more"], first["had"], [(x["id"], x["title"], x["artist"]) for x in first["songs"]]), (7, 1, 2, [("x", "Other", "Bo"), ("sc1", "One", "Ann, label"), ("sc2", "Two", "Ann")]), "the first wave, beside Spotify's")
    expect(seen[1], {"sc1": .5}, "how far it is")
    expect({x["id"]: x["state"] for x in now["songs"]}, {"x": "found", "sc1": "filed", "sc2": "look"}, "what became of them")
    expect([(f["name"], f["under"], f["new"], f["count"]) for f in now["folders"]], [("One", "Ann, Singles", True, 1)], "its folder")
    expect(("keeps that music locked" in now["songs"][2]["why"], now["done"], (music / "Ann/Singles/One/Ann - One.mp3").is_file()), (True, False, True), "why, and Spotify's isn't over")
    spotify.finish()
    expect((with_app.live.snapshot()["done"], "1 song filed into 1 folder. 1 failed. 2 songs got before." in with_app.live.snapshot()["line"]), (True, True), with_app.live.snapshot()["line"])
    expect(md.live_sort.shown(with_app.live, spotify) is spotify, True, "the next one starts afresh")


@check("Artists: a slash between names becomes a comma, and a slash that belongs to a name stays")
def _(root):
    import organizer
    for was, now in (("Kanye West/Ye", "Kanye West, Ye"), ("AC/DC", "AC/DC"), ("AC/DC/Someone", "AC/DC, Someone"), ("Axwell /\\ Ingrosso/Axwell", "Axwell /\\ Ingrosso, Axwell"),
                     ("Odetari w/ 6arelyhuman", "Odetari w/ 6arelyhuman"), ("Whirr / Nothing", "Whirr / Nothing"), ("Tyler, The Creator", "Tyler, The Creator"), ("", "")):
        expect(organizer.with_commas(was), now, was)
    expect(organizer.artist_keys(["Kanye West, Ye"]) >= organizer.artist_keys(["Kanye West"]), True, "they still count as each of them")


@check("New releases of one artist: only that one is asked about, and their page gets only theirs")
def _(root):
    import releases
    asked = []
    def read(args, on_event):
        job = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        asked.extend(a["name"] for a in job["artists"])
        for a in job["artists"]:
            on_event({"new": a["name"], "id": "i" + a["name"], "releases": [{"id": "r" + a["name"], "name": "Fresh", "kind": "Singles", "date": releases.day(2), "cover": "c", "songs": [{"title": "New"}]}]})
    song = lambda who, n: {"home": who, "review": False, "locked": False, "album": "", "title": "T%d" % n, "file": "%s/%d.mp3" % (who, n)}
    book = types.SimpleNamespace(songs=[song(w, n) for w in ("Ann", "Bo", "Cy") for n in range(4)], read=lambda: [])
    r = releases.Releases(root, threading.RLock(), lambda: None, book, read, lambda: types.SimpleNamespace(find=lambda s: ""), lambda: {}, lambda: False, lambda: True)
    done = lambda: [time.sleep(.01) for _ in range(300) if r.status == "running"]
    r.by_itself()
    expect((r.status, asked), ("idle", []), "nobody is checked when that's switched off")
    expect(r.start(only="Bo")[0], True, "started")
    done()
    expect((asked, sorted(r.artists)), (["Bo"], ["Bo"]), "who was asked about")
    expect(([x["name"] for x in r.of("Bo")["rows"]], r.of("Bo")["known"], r.of("Ann")["rows"], r.of("Ann")["at"]), (["Fresh"], True, [], 0), "their page")
    expect((r.snapshot()["only"], r.news["n"]), ("", 0), "and it's over")


@check("While songs come in, the folder the next one is saved in stays; afterwards no empty folder is left")
def _(root):
    seen = []
    def script(song, app):
        song(THREE)
        song(says(e="get", n=3))
        for n, (c, title) in enumerate((("a", "One"), ("b", "Two")), 1):
            song("Ann - %s: Done" % title, "Ann", n=n, title=title)
            song(says(e="file", id=track(c), path="Ann/12/Album/%02d - %s.mp3" % (n, title)))
            end = time.time() + 5
            while (app.cwd / "Ann/12/Album" / ("%02d - %s.mp3" % (n, title))).exists() and time.time() < end:
                time.sleep(.01)
            time.sleep(.05)
            seen.append((app.cwd / "Ann/12/Album").is_dir())
    app, item, music = run_app(root, script)
    expect(seen, [True, True], "the folder after each song was filed")
    expect([p for p in (music / "_Incoming").rglob("*") if p.is_dir()] if (music / "_Incoming").exists() else [], [], "empty folders at the end")


@check("Wrapped: both kinds of Spotify file are read, nothing counts twice, and only songs, times and seconds are kept")
def _(root):
    import zipfile
    import wrapped
    root, lock = Path(root), threading.RLock()
    full = lambda ts, title, artist, ms=200000, **more: dict({"ts": ts, "ms_played": ms, "master_metadata_track_name": title, "master_metadata_album_artist_name": artist, "master_metadata_album_album_name": "Set",
                                                         "spotify_track_uri": "spotify:track:" + "a" * 22, "ip_addr": "10.9.8.7", "platform": "a phone", "conn_country": "XX"}, **more)
    with zipfile.ZipFile(root / "long.zip", "w") as z:
        z.writestr("Spotify Extended Streaming History/Streaming_History_Audio_2025-2026_0.json", json.dumps([full("2025-06-01T10:00:00Z", "One", "Ann"), full("2026-06-01T10:00:00Z", "Two", "Bo"), full("2026-06-01T10:01:00Z", "Two", "Bo", 9000), full("2026-06-02T10:00:00Z", None, None)]))
        z.writestr("Spotify Extended Streaming History/ReadMe.pdf", "x")
    (root / "StreamingHistory_music_0.json").write_text(json.dumps([{"endTime": "2026-06-01 10:00", "artistName": "Bo", "trackName": "Two", "msPlayed": 200000}, {"endTime": "2026-06-03 11:00", "artistName": "Cy", "trackName": "Three", "msPlayed": 61000}, "junk", {"endTime": "?"}]), encoding="utf-8")
    h = wrapped.History(root, lock)
    expect((h.add(wrapped.read_file(root / "long.zip")), h.add(wrapped.read_file(root / "StreamingHistory_music_0.json")), h.add(wrapped.read_file(root / "long.zip"))), (2, 1, 0), "new ones each time")
    kept = (root / "spotify_history.json").read_text(encoding="utf-8")
    expect([w for w in ("10.9.8.7", "a phone", "XX") if w in kept], [], "where you were isn't kept")
    again = wrapped.History(root, lock)
    expect(again.about()["plays"], 3, "after a restart")
    expect([s[0] for s in again.songs], ["One", "Two", "Three"], "the songs")
    for name, text in (("bad.zip", "no zip"), ("Playlist1.json", '{"playlists": []}')):
        (root / name).write_text(text, encoding="utf-8")
        try:
            wrapped.read_file(root / name)
            raise AssertionError(name)
        except md.organizer._Plain:
            pass


@check("Wrapped: the numbers of a week, a month, a year and all along, with plays from here and from Spotify together")
def _(root):
    import datetime
    import wrapped
    at = lambda *a: int(datetime.datetime(*a).timestamp())
    library = [{"file": "Ann/One.mp3", "title": "One", "artist": "Ann, Bo", "home": "Ann", "album": "Set", "genre": "pop; Rock", "spotify": "x1"}]
    own = types.SimpleNamespace(rows=[[at(2026, 12, 30, 23), "Ann/One.mp3", "One", "Ann, Bo", 180], [at(2026, 12, 31, 23), "Ann/One.mp3", "One", "Ann, Bo", 180]])
    w = wrapped.Wrapped(root, threading.RLock(), own, lambda: library, None)
    w.spotify.add([(at(2025, 12, 31, 9), 120, "Old", "Zed", "", ""), (at(2026, 12, 29, 9), 240, "ONE", "Ann", "Set", "x1"), (at(2026, 1, 5, 9), 600, "Two", "Bo", "Other", "")])
    y = w.make("2026")
    expect((y["plays"], y["minutes"], y["songs_n"], y["artists_n"]), (4, 20, 2, 2), "the year")
    expect([(s["title"], s["artist"], s["n"], s["file"]) for s in y["songs"]], [("One", "Ann", 3, "Ann/One.mp3"), ("Two", "Bo", 1, "")], "the same song from both places is one song")
    expect((y["first"]["title"], y["big"]["day"], y["run"], y["new_songs"], y["was"]["minutes"], y["earlier"]), ("Two", "2026-01-05", {"from": "2026-12-29", "days": 3}, 2, 2, True), "days")
    expect(sorted(g["name"] for g in y["genres"]), ["Pop", "Rock"], "genres")
    expect((w.make("2026-12")["plays"], w.make("2026-12-28")["plays"], w.make("2026-12-21")["plays"], w.make("all")["plays"], w.make("2024")["plays"]), (3, 3, 0, 5, 0), "other periods")
    expect([wrapped.before(x) for x in ("2026", "2026-01", "2026-01-05", "all")], ["2025", "2025-12", "2025-12-29", ""], "what came before")
    expect(([x["id"] for x in w.choices()["years"]], w.choices()["spotify"]["plays"]), (["2026", "2025"], 3), "what can be chosen")
    for bad in ("", "x", "2026-13", "../x"):
        try:
            w.make(bad)
            raise AssertionError(bad)
        except md.organizer._Plain:
            pass
    w.spotify.forget()
    expect((w.make("2026")["plays"], w.make("all")["earlier"]), (2, False), "and out again")
    base = {"top_artist": .1, "artist": "A", "artists": 9, "night": 0, "morning": 0, "again": 3, "songs": 50, "weekend": 0, "a_day": 20, "peak": 17}
    kinds = [wrapped.kind_of_listener(dict(base, **m))["name"] for m in ({}, {"top_artist": .4}, {"night": .5}, {"morning": .5}, {"again": 9}, {"again": 1.2}, {"weekend": .6}, {"a_day": 300})]
    expect(kinds, ["The Regular", "The Devotee", "The Night Owl", "The Early Bird", "The Repeater", "The Explorer", "The Weekender", "The Marathoner"], "kinds of listeners")


@check("Every public version: the list from GitHub, going back to one, and staying there")
def _(root):
    import io
    with update_sandbox(root, "1.4.0") as (updater, app):
        me = make_updater(updater, now="1.4.0")
        made = [{"tag_name": t, "name": "N " + t, "body": "- x", "published_at": "2026-12-31T00:00:00Z", "draft": d, "prerelease": False} for t, d in (("v1.3.0", False), ("v1.5.0", False), ("v1.6.0", True), ("v1.0.0", False), ("junk", False), ("v1.4.0", False))]
        was = updater.urllib.request.urlopen
        updater.urllib.request.urlopen = lambda *a, **k: io.BytesIO(json.dumps(made).encode())
        try:
            expect([v["tag"] for v in me.versions()], ["v1.5.0", "v1.4.0", "v1.3.0"], "no drafts, nothing older than can come back")
        finally:
            updater.urllib.request.urlopen = was
        for tag in ("v1.0.0", "v9.9.9", "v1.4.0", "--upload-pack=x"):
            try:
                me.go_to(tag)
                raise AssertionError("went to " + tag)
            except updater.Trouble:
                pass
        me.app.current, me.app.queue = None, []
        did = []
        me.keep = lambda version: did.append(("kept", version))
        me._fetch = lambda tag: did.append(("fetched", tag))
        me.app.choose = lambda changes: (did.append(("chose", changes)), (True, ""))[1]
        me.app.quit = lambda: (did.append(("quit",)), (True, ""))[1]
        me.go_to("v1.3.0")
        [time.sleep(.01) for _ in range(300) if ("quit",) not in did]
        expect((did, me.restart, me.staged), ([("fetched", "v1.3.0"), ("kept", "1.4.0"), ("chose", {"auto_update": False}), ("quit",)], True, "v1.3.0"), "fetched and checked first, your files copied, and it stays there")
        did.clear()
        me.go_to("v1.5.0")
        [time.sleep(.01) for _ in range(300) if ("quit",) not in did]
        expect(did, [("fetched", "v1.5.0"), ("quit",)], "a newer one: updating by itself stays as it was")


@check("More music folders: their songs are found, played, renamed in place and known as yours; nothing goes from one to another; all of it is remembered")
def _(root):
    import organizer
    import places
    import cleanup
    import songbook
    import twins
    root = Path(root)
    main, usb, old = root / "Main", root / "USB" / "My Music", root / "Old" / "My Music"
    for f in (main / "Ann/Albums/Set/One.mp3", usb / "Set Two/Two.mp3", usb / "_hidden/x.mp3", old / "Three.mp3"):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(f.stem.encode())
    real, was = organizer.read_tags, places.rows()
    organizer.read_tags = lambda p: ("T" + Path(p).stem, ["Ann"], 100, "", "Set", "Ann", 1, 2, "", False, "")
    try:
        for bad, why in ((main, "main music folder already"), (main / "Ann", "inside your main"), (root, "Your main music folder is inside"), (root / "none", "can't be found")):
            try:
                places.check(bad, main, [])
                raise AssertionError(str(bad))
            except places.CantAdd as exc:
                expect(why in str(exc), True, str(exc))
        a = {"name": places.name_for(usb, [], {}), "path": str(usb)}
        b = {"name": places.name_for(old, [a], {}), "path": str(old)}
        expect((a["name"], b["name"]), ("My Music", "My Music 2"), "names")
        expect(places.name_for(old, [], {str(usb): "My Music", str(old): "My Music 2"}), "My Music 2", "the name it had before")
        places.use([a, b])
        expect((places.at(main, "*My Music/Set Two/Two.mp3").read_bytes(), places.at(main, "Ann/Albums/Set/One.mp3").read_bytes(), places.key(main, usb / "Set Two/Two.mp3")), (b"Two", b"One", "*My Music/Set Two/Two.mp3"), "where songs are")
        lock = threading.RLock()
        clean = cleanup.Cleanup(root / "log.json", lock, lambda: None, lambda: str(main), lambda n: {} if n == "library" else False, lambda: "", lambda *a, **k: None)
        book = songbook.Songbook(root, lock, lambda: None, lambda: str(main), clean, lambda n: {} if n == "library" else False)
        clean.after = book.follow
        book.songs = book.read()
        names = lambda: sorted(s["file"] for s in book.songs)
        expect(names(), ["*My Music 2/Three.mp3", "*My Music/Set Two/Two.mp3", "Ann/Albums/Set/One.mp3"], "all of them")
        expect(next(s for s in book.songs if "Two" in s["file"])["title"], "TTwo", "its details")
        expect((book.path("*My Music/Set Two/Two.mp3"), book.path("*My Music/../../Main/Ann/Albums/Set/One.mp3"), book.path("*Nope/x.mp3")), ((usb / "Set Two/Two.mp3").resolve(), None, None), "only what's inside")
        done = lambda: [time.sleep(0.02) for _ in range(200) if clean.busy]
        expect(book.rename("*My Music/Set Two/Two.mp3", "New")[0], True, "renamed")
        done()
        expect(((usb / "Set Two/New.mp3").is_file(), "*My Music/Set Two/New.mp3" in names()), (True, True), "in its own folder")
        clean.undo()
        done()
        expect((usb / "Set Two/Two.mp3").is_file(), True, "undone")
        expect(clean.make([{"file": "*My Music/Set Two/Two.mp3", "to": "Ann/Two.mp3"}])[0], False, "never into the main folder")
        owned = organizer.Owned.load({"root": str(main), "cache": str(root / "none.json"), "places": places.rows(), "places_cache": str(root / "places_cache.json")})
        expect(owned.find({"id": "-", "title": "TTwo", "artists": ["Ann"], "seconds": 100}), "*My Music/Set Two/Two.mp3", "you have this already")
        usb.rename(root / "unplugged")
        book.songs = book.read()
        expect(names(), ["*My Music 2/Three.mp3", "Ann/Albums/Set/One.mp3"], "not connected")
        expect("My Music" in json.loads((root / "places_cache.json").read_text(encoding="utf-8")), True, "but remembered")
        (root / "unplugged").rename(usb)
        book.songs = book.read()
        expect(len(names()), 3, "back again")
        p, _ = book.save_list("Both", ["Ann/Albums/Set/One.mp3", "*My Music/Set Two/Two.mp3"])
        text = (main / "_Playlists" / p["file"]).read_text(encoding="utf-8")
        expect(("../Ann/Albums/Set/One.mp3" in text, str(usb / "Set Two" / "Two.mp3") in text), (True, True), "a playlist other players can open")
    finally:
        organizer.read_tags = real
        places.use(was)


@check("More music folders: added, taken off, and made the main one, with likes and playlists along; kept for the next start")
def _(root):
    import places
    root, note, was = Path(root), Path(root) / "settings.json", places.rows()
    file, md.SETTINGS_FILE = md.SETTINGS_FILE, note
    kept = {}
    real = md.load_settings, md.save_settings
    main, usb = root / "Main", root / "USB"
    for f in (main / "Ann/One.mp3", usb / "Two.mp3"):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x" * 9)
    try:
        md.save_settings = lambda s: kept.update(json.loads(json.dumps(s)))
        md.load_settings = lambda: json.loads(json.dumps(kept)) or {"save_folder": str(main)}
        app = md.App()
        wait = lambda: [time.sleep(0.02) for _ in range(300) if app.book.busy or not app.book.when]
        app.book.look()
        wait()
        expect(app.add_place(str(usb)), "USB", "added")
        wait()
        expect(sorted(s["file"] for s in app.book.songs), ["*USB/Two.mp3", "Ann/One.mp3"], "both")
        expect([(r["name"], r["there"], r["songs"]) for r in app.place_rows()], [("USB", True, 1)], "what the page shows")
        app.more.likes = ["*USB/Two.mp3", "Ann/One.mp3"]
        app.book.save_list("L", ["Ann/One.mp3", "*USB/Two.mp3"])
        places.use([])
        expect(([r["name"] for r in kept["places"]], md.App() and [r["name"] for r in places.rows()]), (["USB"], ["USB"]), "the next start")
        ok, why = app.swap_main("USB")
        expect((ok, kept["save_folder"], [r["name"] for r in kept["places"]]), (True, str(usb), ["Main"]), "the other way around " + why)
        wait()
        expect((sorted(app.more.likes), app.book.lists[0]["files"], sorted(s["file"] for s in app.book.songs)), (["*Main/Ann/One.mp3", "Two.mp3"], ["*Main/Ann/One.mp3", "Two.mp3"], ["*Main/Ann/One.mp3", "Two.mp3"]), "likes, playlist and songs")
        expect(app.remove_place("Main")[0], True, "off the list")
        wait()
        expect(([s["file"] for s in app.book.songs], (main / "Ann/One.mp3").is_file(), app.book.lists[0]["files"]), (["Two.mp3"], True, ["*Main/Ann/One.mp3", "Two.mp3"]), "its files and your playlist stay")
        expect(app.add_place(str(main)), "Main", "the same name again")
        wait()
        app.set_folder(str(main))
        expect(kept["places"], [], "one of the others chosen as the main folder isn't in the list twice")
    finally:
        md.load_settings, md.save_settings = real
        md.SETTINGS_FILE = file
        places.use(was)


@check("Songs dragged in: new ones are filed, ones you have can be swapped or kept, the rest leaves no trace, and Undo works")
def _(root):
    import io
    import dropped
    import organizer
    music, tags = Path(root) / "Music", {}
    mine = music / "Ann" / "Singles" / "Old" / "Old.mp3"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(b"mine")
    blank = organizer.NO_TAGS
    known = {b"mine": ("Old", ["Ann"], 100), b"better": ("Old", ["Ann"], 101), b"new1": ("One", ["Bo"], 90), b"twin": ("One", ["Bo"], 90), b"noname": ("", [], 50)}
    read = lambda p: (lambda k: (k[0], k[1], k[2], "", "Set" if k[0] == "One" else "", "", 1 if k[0] == "One" else 0, 0, "", False, "") if k else blank)(known.get(Path(p).read_bytes()))
    real = organizer.read_tags, dropped.quality, dropped.swapper.put_away
    gone = []
    class Clean:
        busy, status, stopping = False, "idle", False
        busy_why = staticmethod(lambda: "")
        leave = staticmethod(lambda files: (set(), set()))
        moved = staticmethod(lambda m: None)
        def make(self, work, doing):
            for w in work:
                (music / w["to"]).parent.mkdir(parents=True, exist_ok=True)
                os.rename(music / w["file"], music / w["to"])
            return True, ""
    app, x = type("A", (), {})(), type("X", (), {"cleanup": Clean(), "changed": staticmethod(lambda: None)})()
    app.lock = threading.RLock()
    app.library_options = lambda: {}
    book = app.book = type("B", (), {})()
    book.library, book.lists, book.added, book.followed = lambda: str(music), [], [], []
    book.path = lambda f: music / f if (music / f).is_file() else None
    book.find = lambda f: {"title": "Old", "artist": "Ann", "seconds": 100}
    book._editable = lambda f: True
    book.add, book.follow = book.added.extend, lambda m, f: book.followed.append((m, f))
    book.save_list = lambda name, files, ident="": ({"name": name, "files": files}, "")
    app._owned = lambda r: type("O", (), {"find": staticmethod(lambda s: "Ann/Singles/Old/Old.mp3" if s["title"] == "Old" else "")})()
    try:
        organizer.read_tags = read
        dropped.quality = lambda p: ("FLAC", 2000) if Path(p).suffix == ".flac" else ("MP3 128", 128)
        dropped.swapper.put_away = lambda r, p: (gone.append(p.name), p.unlink(), "the Recycle Bin")[-1]
        d = dropped.Dropped(app, x)
        ident = d.open(10)
        for n, (name, data) in enumerate((("In/a.mp3", b"new1"), ("In/b.flac", b"better"), ("In/c.mp3", b"twin"), ("In/d.mp3", b"noname"), ("../../x/e.mp3", b"mine"))):
            d.take(ident, n, name, io.BytesIO(data).read, len(data))
        for name, size in (("a.exe", 3), ("b.mp3", 0), ("c.mp3", dropped.BIGGEST + 1)):
            try:
                d.take(ident, 9, name, io.BytesIO(b"abc").read, size)
                raise AssertionError("took " + name)
            except organizer._Plain:
                pass
        try:
            d.take(ident, 8, "cut.mp3", io.BytesIO(b"ab").read, 10)
            raise AssertionError("half a song")
        except organizer._Plain:
            pass
        rows = {r["n"]: r for r in d.rows(ident)}
        expect([rows[n]["state"] for n in range(5)], ["new", "have", "twice", "name", "have"], "what each one is")
        expect((rows[1]["better"], rows[4]["better"], rows[1]["mine"]["file"]), (True, False, "Ann/Singles/Old/Old.mp3"), "a better copy")
        expect((d.rows(ident, {"3": {"title": "Named", "artist": "Cy"}})[3]["state"], d.rows(ident, keep=True)[0]["to"]), ("new", "In/a.mp3"), "with a name; in your own folders")
        expect(sorted(p.name for p in music.iterdir()), ["Ann", "_Dropped"], "nothing outside its folder")
        ok, why = d.start(ident, {"0": "add", "1": "swap", "2": ""}, {}, False, "Party")
        expect((ok, why), (True, ""), "filed")
        for _ in range(200):
            if d.state["status"] == "idle":
                break
            time.sleep(0.02)
        expect(d.state["told"], "1 song added to your library. 1 song swapped for the better one. The old copy is in the Recycle Bin. They're in “Party”.", "what it says")
        expect((len(book.added), (music / book.added[0]).read_bytes(), gone, (music / "Ann/Singles/Old/Old.flac").read_bytes()), (1, b"new1", ["Old.mp3"], b"better"), "the files")
        expect(((music / "_Dropped").exists(), d.file(ident, 0)), (False, None), "no copies left")
        ident = d.open(10)
        d.take(ident, 0, "a.mp3", io.BytesIO(b"new1").read, 4)
        d.close(ident)
        expect((music / "_Dropped").exists(), False, "closed without filing")
    finally:
        organizer.read_tags, dropped.quality, dropped.swapper.put_away = real


@check("The first start: only somebody new gets the setup screens; music in Windows' own folder is found, and can be used")
def _(root):
    import extras
    real, kept = md.load_settings, md.save_settings
    note, x = Path(root) / "settings.json", type("X", (), {})()
    file, md.SETTINGS_FILE = md.SETTINGS_FILE, note
    try:
        md.save_settings = lambda s: None
        for settings, there, want in (({}, "", 1), ({"theme": "dark", "save_folder": str(root)}, "", 0), ({}, "likes.json", 0), ({"welcome": 3, "save_folder": str(root)}, "", 3)):
            for f in Path(root).glob("*.json"):
                f.unlink()
            if there:
                (Path(root) / there).write_text("{}")
            md.load_settings = lambda s=settings: dict(s)
            expect(md.App().option("welcome"), want, "%s %s" % (settings, there))
    finally:
        md.load_settings, md.save_settings, md.SETTINGS_FILE = real, kept, file
    music, used = Path(root) / "Music", []
    (music / "Album").mkdir(parents=True)
    for n in ("a.mp3", "b.flac", "c.txt"):
        (music / "Album" / n).write_bytes(b"x")
    x.app = type("A", (), {"music_folder": staticmethod(lambda: music), "set_folder": staticmethod(used.append)})
    x.book = type("B", (), {"library": staticmethod(lambda: Path(root))})
    expect(extras.Extras.do_welcome_music(x, {}), {"folder": str(music), "songs": 2, "more": False, "now": False}, "songs, not other files")
    extras.Extras.do_welcome_use(x, {"folder": "C:/other"})
    expect(used, [str(music)], "only that folder, whatever is asked")


@check("A library first looked at before Set up: albums and covers show once it's done, also when an older version remembered nothing")
def _(root):
    import organizer
    music = Path(root) / "My Music" / "An Album"
    music.mkdir(parents=True)
    for n in ("A", "B"):
        (music / (n + ".mp3")).write_bytes(b"x")
    real, opened = organizer.read_tags, []
    def tagged(path):
        opened.append(path.name)
        return ("T " + path.stem, ["Ann"], 100, "", "An Album", "Ann", 1, 2, "", True, "2020")
    try:
        organizer.read_tags = lambda path: organizer.NO_TAGS
        songs, cache, _ = organizer.scan(root, {}, full=True)
        expect((len(songs), cache), (2, {}), "an empty answer isn't remembered")
        stuck = {s["file"]: [[1, int((Path(root) / s["file"]).stat().st_mtime)], list(organizer.NO_TAGS)] for s in songs}
        organizer.read_tags = tagged
        songs, cache, _ = organizer.scan(root, json.loads(json.dumps(stuck)), full=True)
        expect([(s["tags"][4], s["tags"][9]) for s in songs], [("An Album", True)] * 2, "what an older version got stuck on is read again")
        organizer.scan(root, json.loads(json.dumps(cache)), full=True)
        expect(sorted(opened), ["A.mp3", "B.mp3"], "songs that could be read aren't opened twice")
    finally:
        organizer.read_tags = real


@check("Copying a playlist from Spotify: same songs, same order; missing ones take their place later; your own changes stay")
def _(root):
    c, book, app, x = _copying(root, ["B", "D", "Mine"])
    got = {"name": "Road trip", "link": "https://open.spotify.com/playlist/" + "A" * 22, "by": "Me", "cover": "", "songs": _spot("A", "B", "C", "D", "B")}
    p, missing = c.make(got, c._finder())
    expect((p["files"], [s["title"] for s in missing], c.about(p["id"])["missing"]), (["B.mp3", "D.mp3"], ["A", "C"], 2), "what's here, in order")
    book.save_list(p["name"], ["B.mp3", "Mine.mp3", "D.mp3"], ident=p["id"])
    book.songs += [{"file": "A.mp3"}, {"file": "C.mp3"}]
    c.settle()
    for _ in range(100):
        if not c.filling and not c.about(p["id"])["missing"]:
            break
        time.sleep(0.02)
    expect(p["files"], ["A.mp3", "B.mp3", "C.mp3", "Mine.mp3", "D.mp3"], "each behind the one before it on Spotify; yours stays")
    book.save_list(p["name"], ["A.mp3", "C.mp3", "Mine.mp3", "D.mp3"], ident=p["id"])
    c.lists[p["id"]]["keep"] = True
    c.synced(got["link"], _spot("A", "B", "C"))
    expect(p["files"], ["A.mp3", "C.mp3", "Mine.mp3"], "gone on Spotify goes here; what you took out doesn't come back")
    expect(c.make(got, c._finder())[0] is p, True, "copied again: the same one, not a second")
    c.follow({"A.mp3": "Ann/A.mp3"})
    expect(c.lists[p["id"]]["placed"][_spot("A")[0]["id"]], "Ann/A.mp3", "a renamed song is still known")
    expect((c.set_cover(p["id"], b"\xff\xd8\xff1"), c.set_cover(p["id"], b"<svg>"), c.set_cover("../x", b"\xff\xd8\xff1")), (True, False, False), "only pictures, only for playlists")
    expect((c.about(p["id"])["cover"] > 0, c.cover(p["id"])), (True, b"\xff\xd8\xff1"), "its picture")
    import copylists
    expect(copylists.Copied(app, x).about(p["id"])["spotify"], True, "still known the next time")
    book.rename_list(p, "Trip")
    expect(sorted(f.name for f in (Path(root) / "Music" / "_Playlists").iterdir()), ["Trip.m3u8"], "renamed, its file too")
    c.forget(p["id"])
    expect((x.gone, c.cover(p["id"]), c.lists), ([got["link"]], None, {}), "removed: not followed any more")


@check("Copying playlists: several at once, from links and from Spotify's data file, each with its own number")
def _(root):
    import zipfile

    import copylists
    c, book, app, x = _copying(root, ["B"])
    data = {"playlists": [{"name": n, "items": [{"track": {"trackName": t["title"], "artistName": "Ann", "trackUri": "spotify:track:" + t["id"]}} for t in _spot("A", "B")] + [{"track": None, "episode": {}}]} for n in ("One", "Two")] + [{"name": "Empty", "items": []}]}
    pack = Path(root) / "my_spotify_data.zip"
    with zipfile.ZipFile(pack, "w") as z:
        z.writestr("Spotify Account Data/Playlist1.json", json.dumps(data))
        z.writestr("Spotify Account Data/YourLibrary.json", json.dumps({"tracks": [{"artist": "Ann", "track": "B", "uri": "spotify:track:" + _spot("B")[0]["id"]}]}))
        z.writestr("Spotify Account Data/Userdata.json", "{}")
    r = c.open_file(pack)
    expect([(p["name"], p["count"], p["have"]) for p in r["lists"]], [("Liked Songs", 1, 1), ("One", 2, 1), ("Two", 2, 1)], "what's in it")
    x.getting = type("G", (), {"looked": {}, "_read": lambda self, link, kind: {"name": "Linked", "link": link, "by": "Me", "cover": "", "songs": _spot("B", "C"), "when": time.time()}})()
    expect(c.start(["nonsense"], False, False), "Tick a playlist first.", "nothing ticked")
    link = "https://open.spotify.com/playlist/" + "Z" * 22
    c.start([p["key"] for p in r["lists"]] + [link, "file:99"], True, True)
    for _ in range(200):
        if c.state["status"] == "idle":
            break
        time.sleep(0.02)
    expect([p["name"] for p in book.lists], ["Liked Songs", "One", "Two", "Linked"], "all made")
    expect(len({p["id"] for p in book.lists}), 4, "each has its own number")
    expect(app.queued, [("One", ["A"]), ("Two", ["A"]), ("Linked", ["C"])], "the missing songs are on their way")
    expect(x.follows, [(link, [s["id"] for s in _spot("B", "C")])], "only a link can be kept the same")
    expect("Copied 4 playlists." in c.state["told"] and "One couldn't be read." in c.state["told"], True, c.state["told"])
    bad = Path(root) / "bad.zip"
    bad.write_bytes(b"no")
    try:
        copylists.lists_in_file(bad)
        raise AssertionError("took it")
    except copylists.organizer._Plain:
        pass


@check("Following a playlist: songs added to it later are queued, once; ones you have are skipped")
def _(root):
    songs = [{"id": "1" * 22, "title": "One", "artists": ["Ann"], "seconds": 100}]
    reads = []

    def read(links):
        reads.append(links)
        return [{"list": 0, "name": "Road trip", "songs": list(songs)}, {"list": 0, "end": True}]

    x = _newest(root, read=read, have={"Have"})
    for bad, why in (("https://www.youtube.com/playlist?list=PL123", "YouTube"), ("hello", "Spotify playlist")):
        try:
            x.do_follow_add({"link": bad})
            raise AssertionError("took " + bad)
        except x.plain as exc:
            expect(why in str(exc), True, "why not")
    link = "https://open.spotify.com/playlist/" + "A" * 22 + "?si=abc"
    x.do_follow_add({"link": link})
    time.sleep(0.3)
    x._check_follows()             # in case the first one was still going
    expect(x.queued, [], "the songs it had when you followed it aren't downloaded")
    expect(x.do_follow({})["lists"][0]["name"], "Road trip", "its name")
    songs += [{"id": "2" * 22, "title": "Two", "artists": ["Ann"], "seconds": 100}, {"id": "3" * 22, "title": "Have", "artists": ["Ann"], "seconds": 100}]
    x._check_follows()
    x._check_follows()
    expect(x.queued, [("New in “Road trip”", ["Two"])], "only the new song, once")
    try:
        x.do_follow_add({"link": link})
        raise AssertionError("followed twice")
    except x.plain:
        pass
    x.do_follow_remove({"link": "https://open.spotify.com/playlist/" + "A" * 22})
    expect(x.follows, [], "unfollowed")


@check("New releases by themselves: from when it's switched on, each one once")
def _(root):
    x = _newest(root)
    x.new.list = [{"id": "old", "missing": [{"id": "s1", "title": "Old song"}]}]
    x.do_auto_new({"on": True})
    expect(x._auto_new(), 0, "what was listed already stays for you to pick")
    x.new.list.append({"id": "new", "missing": [{"id": "s2", "title": "New song"}]})
    x._auto_new()
    x._auto_new()
    expect(x.queued, [("New music from your artists", ["New song"])], "queued once")


@check("Copying to a USB stick: keeps the folders, skips and never replaces what's there, takes the playlists")
def _(root):
    x = _newest(root, ["Ann/Singles/a.mp3", "Ann/Singles/b.mp3", "Bo/c.mp3"])
    stick = Path(root) / "Stick"
    put(stick / "Ann/Singles/b.mp3", "mine already")
    x.carry["to"] = str(stick)
    x.book.lists = [{"id": "p1", "name": "Drive", "files": ["Bo/c.mp3", "Ann/Singles/a.mp3"]}]
    expect(x.do_carry_plan({"what": "lists", "lists": ["p1"]})["n"], 2, "songs in the playlist")
    x.do_carry_start({"what": "all"})
    for _ in range(100):
        if x.carry["status"] != "running":
            break
        time.sleep(0.05)
    expect((stick / "Ann/Singles/a.mp3").read_text(), "song Ann/Singles/a.mp3", "copied")
    expect((stick / "Ann/Singles/b.mp3").read_text(), "mine already", "not replaced")
    expect((x.carry["copied"], x.carry["there"]), (2, 1), "counts")
    expect((stick / "Playlists/Drive.m3u").read_text(encoding="utf-8"), "#EXTM3U\n../Bo/c.mp3\n../Ann/Singles/a.mp3\n", "playlist file")
    expect([p.name for p in stick.rglob("*.part")], [], "no half copies left")


@check("Finding a song by its words, and the space each artist takes")
def _(root):
    x = _newest(root, ["Ann/a.mp3", "Bo/c.mp3"])
    put(Path(root) / "Music/Ann/a.lrc", "[00:01.00]Under the silver moon\n[00:04.00]we dance again")
    x._words_go()
    r = x.do_wordsearch({"q": "silver MOON"})
    expect([(s["file"], s["line"]) for s in r["songs"]], [("Ann/a.mp3", "Under the silver moon")], "found by its words")
    expect(x.do_wordsearch({"q": "nothing like it"})["songs"], [], "no match")
    put(Path(root) / "Music/Bo/big.mp4", "x" * 5000)
    sp = x.do_space({})
    expect(sp["artists"][0]["name"], "Bo", "the biggest artist")
    expect(any(k["name"] == "Music videos" for k in sp["kinds"]), True, "videos counted apart")


@check("Quality check: only files that claim more than they have are listed")
def _(root):
    x = _newest(root, ["Ann/a.mp3", "Ann/b.mp3", "Ann/c.mp3", "Ann/d.flac"])
    x.quality = {"Ann/a.mp3": [1, 1, 320, 16000], "Ann/b.mp3": [1, 1, 320, 20000], "Ann/c.mp3": [1, 1, 128, 16000], "Ann/d.flac": [1, 1, 900, 16000]}
    expect(sorted(r["file"] for r in x.do_quality({})["rows"]), ["Ann/a.mp3", "Ann/d.flac"], "fakes")


def _state(**more):
    """The app's state with nothing running, for Activity."""
    idle = {"status": "idle", "step": "", "at": 0, "total": 0, "done": 0, "error": ""}
    m = {k: dict(idle) for k in ("find", "scdl", "cloud", "elsewhere", "sweep", "new", "checkup", "smart", "lost", "allwords", "sync", "sound",
                                 "loud", "quality", "wordsearch", "follow", "carry", "backup")}
    m["find"]["now"] = ""
    m["smart"].update(tool="", tools={})
    m["sweep"]["count"] = m["new"]["count"] = m["quality"]["found"] = 0
    m["sync"].update(waiting=0, p=0)
    m.update(tempo={"on": False, "done": 0}, night={"busy": False, "kind": "night", "name": "", "stopping": False}, assist={"busy": False}, update={"status": "idle", "told": ""})
    s = {"queue": [], "setup_running": False, "setup": {}, "library": {"getting": {}}, "match": dict(idle, counts={}), "cleanup": dict(idle),
         "catalog": dict(idle, artist=None, gaps={"status": "idle"}), "failed": [], "more": m}
    s.update(more)
    return s


def _link(n, status, **more):
    return dict({"id": n, "status": status, "name": "Road trip", "kind": "playlist", "kind_word": "Playlist", "progress": .5, "done": 5, "total": 10,
                 "todo": 10, "latest": "Song", "message": ""}, **more)


class _Pretend:
    """Just enough of the app for Activity."""
    def __init__(self):
        import threading
        self.lock, self.asked, self.more = threading.RLock(), [], self

    def changed(self):
        pass

    def item_action(self, what, n):
        self.asked.append((what, n))
        return True, ""

    def __getattr__(self, name):
        if name.startswith("do_"):
            return lambda data: self.asked.append(name)
        raise AttributeError(name)


@check("Activity: what runs, what's next, and how it ended")
def _(root):
    import activity
    a = activity.Activity(_Pretend(), Path(root) / "activity.json")
    s = _state(queue=[_link(1, "downloading"), _link(2, "waiting")], failed=[{"title": "Moon", "rest": "in 3 hours"}])
    s["more"]["smart"].update(status="running", tool="genres", step="Song 2", done=2, total=8)
    out = a.snapshot(s)
    expect([(j["id"], j["p"]) for j in out["now"]], [("get-1", .5), ("smart-genres", .25)], "running")
    expect([j["title"] for j in out["next"]], ["Road trip", "“Moon”"], "next")
    expect(out["next"][1]["step"], "I'll try again in 3 hours", "a song with a time, switch on")
    for rest, wanted in (("tomorrow at 8:53 AM", "Waiting until tomorrow at 8:53 AM"), ("on Dec 23", "Waiting until Dec 23"), ("at 3:13 PM", "Waiting until 3:13 PM")):
        off = dict(_state(failed=[{"title": "Moon", "rest": rest}]), options={"auto_retry": False})
        expect(activity.waiting(off)[0]["step"], wanted, "a song with a time, switch off")
    expect(out["recent"], [], "nothing ended")
    out = a.snapshot(_state(queue=[_link(1, "attention", message="2 songs failed."), _link(2, "waiting")]))
    expect([(r["title"], r["ok"], r["told"]) for r in out["recent"]], [("Looking up genres", True, "Done."), ("Road trip", False, "2 songs failed.")], "ended")
    expect(len(activity.Activity(_Pretend(), Path(root) / "activity.json").recent), 2, "remembered")


@check("Activity: stopping a job, taking a link out, clearing the list")
def _(root):
    import activity
    app = _Pretend()
    a = activity.Activity(app, Path(root) / "activity.json")
    s = _state(queue=[_link(1, "downloading"), _link(2, "waiting")])
    s["more"]["smart"].update(status="running", tool="genres")
    a.snapshot(s)
    expect((a.stop("get-1")[0], a.stop("smart-genres")[0], a.stop("get-9")[0]), (True, True, False), "stopped")
    expect(app.asked, [("cancel", 1), "do_smart_stop"], "asked")
    expect([(j["step"], j["stop"]) for j in a.snapshot(s)["now"]], [("Stopping…", False)] * 2, "while it stops")
    expect((a.drop("get-2")[0], a.drop("later-x")[0]), (True, False), "taken out")
    out = a.snapshot(_state())
    expect([r["stopped"] for r in out["recent"]], [True, True], "listed as stopped")
    a.clear()
    expect(a.snapshot(_state())["recent"], [], "cleared")


@check("Opening with an empty music folder: thousands of songs aren't downloaded without a click")
def _(root):
    import music_downloader as md
    expect([md.far_too_many(4563, 0), md.far_too_many(4563, 12), md.far_too_many(40, 0), md.far_too_many(300, 16748)],
           [True, True, False, False], "too many")


class _Words:
    """Lyrics for everything on made-up songs. `online`: {file: what the websites have}; `heard`: {file: what's sung,
    None for a song the listening answers with an error, "broken" for one it says can't be read, or "dies" for one
    that takes the listening program down with it}."""
    SUNG = [["boats", 1.0, 1.4, 0], ["on", 1.5, 1.6, 0], ["the", 1.7, 1.8, 0], ["water", 1.9, 2.4, 0],
            ["lights", 5.0, 5.4, 1], ["along", 5.5, 5.8, 1], ["the", 5.9, 6.0, 1], ["shore", 6.1, 6.6, 1]]
    LINES = "Boats on the water\nLights along the shore"
    TIMED = "[00:01.00]Boats on the water\n[00:05.00]Lights along the shore"

    def __init__(self, root, names, online=None, heard=None):
        import threading
        import all_words
        import extras
        me = self
        self.root, self.online, self.heard = Path(root) / "Music", online or {}, heard or {}
        all_words._free_memory = lambda: 1 << 40          # plenty, unless a check says otherwise
        self.looked, self.listened, self.at_listen = [], [], None
        for n in names:
            (self.root / n).parent.mkdir(parents=True, exist_ok=True)
            (self.root / n).write_bytes(b"")
        songs = [{"file": n, "title": Path(n).stem, "artist": "Someone", "album": "", "seconds": 100, "review": False} for n in names]

        class Book:
            def library(self):
                return str(me.root)

            def path(self, file):
                p = me.root / file
                return p if p.is_file() else None

            def find(self, file):
                return next((s for s in songs if s["file"] == file), None)
        Book.songs = songs

        class App:
            lock = threading.RLock()

            def look_up_words(self, song):
                me.looked.append(song["file"])
                got = me.online.get(song["file"])
                if isinstance(got, Exception):
                    raise got
                return got or {}

        class X:
            folder, engines = Path(root), Path(root)
            book, sync_ready, closing, sync = Book(), True, False, {"status": "idle"}
            lock, words_state, words_have, words_none, words_shift, words_waiting, playing, played = App.lock, {}, set(), {}, {}, {}, "", {}
            rules = type("Rules", (), {"protected": lambda self: lambda file: False})()
            ai = type("Ai", (), {"on": False})()
            keep_words = extras.Extras.keep_words

            def changed(self):
                pass

            def _write_words(self):
                pass

            def _save_words_list(self):
                pass

            def kill(self, proc):
                me.killed = True

            def run(self, script, args, on_line, started):
                started(object())
                for path in json.loads(Path(args[0]).read_text(encoding="utf-8"))["files"]:
                    file = Path(path).relative_to(me.root).as_posix()
                    me.listened.append(file)
                    if me.at_listen:
                        me.at_listen(file)
                    if me.words.stopping:
                        return 1
                    got = me.heard.get(file, me.SUNG)
                    if got == "dies":
                        return 1
                    said = {"error": "bad"} if got is None else {"error": "RuntimeError: " + all_words.lyric_sync.UNREADABLE} if got == "broken" else {"heard": got}
                    on_line(all_words.lyric_sync.MARK + json.dumps(dict({"file": path}, **said)))
                return 0
        self.x, self.app = X(), App()
        self.fresh()

    def fresh(self):
        """The app was closed and opened again."""
        import all_words
        self.words = all_words.AllWords(self.app, self.x)
        return self.words

    def go(self):
        """One press of Start, until it's over."""
        w = self.words
        w.wanted, w.stopping = True, False
        w.state.update(status="running", at=0, told="", total=len(w._todo()))
        w._work()
        return w.state["told"]

    def text(self, file, ext):
        p = (self.root / file).with_suffix(ext)
        return p.read_text(encoding="utf-8").strip() if p.is_file() else None


@check("Lyrics for everything: every song ends with timed words or a plain reason, and words that are there stay as they are")
def _(root):
    w = _Words(root, ["had.mp3", "plain.mp3", "online.mp3", "ear.mp3", "tune.mp3", "broken.mp3", "Unreleased/demo.mp3"],
               online={"online.mp3": {"synced": _Words.TIMED, "plain": _Words.LINES}}, heard={"tune.mp3": [], "broken.mp3": None})
    (w.root / "had.lrc").write_text("[00:09.00]My own words", encoding="utf-8")
    (w.root / "plain.txt").write_text("BOATS on the water!\nLights along the shore", encoding="utf-8")
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect(w.words.done, {"had.mp3": "had", "plain.mp3": "words", "online.mp3": "online", "ear.mp3": "ear", "tune.mp3": "none",
                          "broken.mp3": "failed", "Unreleased/demo.mp3": "skip"}, "how each one went")
    expect((w.text("had.mp3", ".lrc"), w.text("had.mp3", ".txt")), ("[00:09.00]My own words", None), "timed words that were there")
    expect(w.text("plain.mp3", ".txt"), "BOATS on the water!\nLights along the shore", "plain words that were there")
    expect(w.text("plain.mp3", ".lrc"), "[00:01.00]BOATS on the water!\n[00:05.00]Lights along the shore", "their times")
    expect([bool(w.text(f, ".lrc")) for f in ("online.mp3", "ear.mp3", "tune.mp3", "broken.mp3")], [True, True, False, False], "saved")
    expect(("had.mp3" in w.looked, "had.mp3" in w.listened, "online.mp3" in w.listened), (False, False, False), "no work for nothing")
    expect(list(w.words.unsure), ["ear.mp3"], "worth a look")


@check("Lyrics for everything: Stop, close the app, Start again: it carries on and looks at no song twice")
def _(root):
    names = ["%02d.mp3" % n for n in range(14)]
    w = _Words(root, names)
    w.at_listen = lambda file: w.words.stop() if file == "08.mp3" else None
    expect(w.go(), "Stopped. It carries on from here next time you start it.", "stopped")
    before = dict(w.words.done)
    expect(sorted(before), names[:8], "done before the stop")
    w.at_listen, w.listened = None, []
    w.fresh()
    expect((w.words.done, w.words.wanted), (before, False), "remembered")
    expect(w.go(), "Done. Every song has been looked at.", "carried on")
    expect((w.listened, len(w.words.done)), (names[8:], 14), "only the rest")


@check("Lyrics for everything: 'Look at every song again' forgets what was looked at and what it said, and saved words stay as they are")
def _(root):
    import all_words
    w = _Words(root, ["ear.mp3", "tune.mp3"], heard={"tune.mp3": []})
    expect(w.go(), "Done. Every song has been looked at.", "the first time")
    expect((w.words.done, list(w.words.unsure)), ({"ear.mp3": "ear", "tune.mp3": "none"}, ["ear.mp3"]), "how each one went")
    lrc = w.root / "ear.lrc"
    was = (lrc.read_bytes(), lrc.stat().st_mtime_ns)
    expect(w.words.over(), True, "it starts over")
    s = w.words.snapshot()
    expect((s["done"], s["unsure"], s["told"]), (0, 0, ""), "nothing is looked at, and it doesn't say it's done any more")
    w.listened.clear()
    expect(w.go(), "Done. Every song has been looked at.", "the second time")
    expect((w.words.done, w.listened), ({"ear.mp3": "had", "tune.mp3": "none"}, ["tune.mp3"]), "the words saved the first time count as had")
    expect((lrc.read_bytes(), lrc.stat().st_mtime_ns), was, "and their file isn't written again")
    w.words.wanted, w.words.state["told"] = True, all_words.GONE
    expect((w.words.over(), w.words.snapshot()["told"]), (True, all_words.GONE), "a run that's waiting for the drive keeps saying so")


@check("Lyrics for everything: a song that goes wrong is passed over, and the others still get their words")
def _(root):
    w = _Words(root, ["a.mp3", "b.mp3", "c.mp3"], heard={"b.mp3": [[word, "nonsense"] for word in "these are not times".split()]})
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect(w.words.done, {"a.mp3": "ear", "b.mp3": "failed", "c.mp3": "ear"}, "how each one went")


@check("Lyrics for everything: when the listening only makes noises out of a song, nothing is saved as its words")
def _(root):
    # what it really wrote down for a song without clear singing, on real files
    noise = [["\u0281", n * .3, n * .3 + .2, n // 11] for n in range(74)]
    noise += [["\u02bb", 71.7, 71.9, 7], ["phosphorus", 72.0, 72.5, 7], ["\u02bb", 72.6, 72.7, 7], ["\u2707", 95.3, 95.5, 8]]
    w = _Words(root, ["noise.mp3", "own.mp3", "few.mp3", "sung.mp3"],
               heard={"noise.mp3": noise, "own.mp3": noise, "few.mp3": [["Thank", 1.0, 1.2, 0], ["you.", 1.3, 1.5, 0]]})
    (w.root / "own.txt").write_text(_Words.LINES, encoding="utf-8")
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect(w.words.done, {"noise.mp3": "none", "own.mp3": "none", "few.mp3": "none", "sung.mp3": "ear"}, "how each one went")
    expect([w.text(f, e) for f in ("noise.mp3", "few.mp3") for e in (".lrc", ".txt")], [None] * 4, "nothing saved")
    expect((w.text("own.mp3", ".txt"), w.text("own.mp3", ".lrc")), (_Words.LINES, None), "words that were there")
    expect(list(w.words.unsure), ["sung.mp3"], "worth a look")


@check("Lyrics for everything: a song the listening could only guess at counts as no singing, and nothing is saved as its words")
def _(root):
    # what it really wrote down for a song without clear singing, on real files: other words every time, none at its first go
    guess = [["\u02bb\u02bbon", 47.5, 48.0, 1, 1], ["f\u0101si", 48.1, 48.6, 1, 1], ["lef", 48.7, 49.0, 1, 1], ["\u02bbr\u0101\u02bbim", 49.1, 49.8, 1, 1],
             ["Passages", 102.6, 103.4, 2, 1], ["come", 103.5, 104.0, 2, 1], ["too", 104.1, 105.6, 2, 1]]
    sung = [h + [0] for h in _Words.SUNG]
    w = _Words(root, ["guess.mp3", "own.mp3", "sung.mp3", "part.mp3", "untold.mp3"],
               heard={"guess.mp3": guess, "own.mp3": guess, "sung.mp3": sung, "part.mp3": sung + [["oh", 9.0, 9.4, 2, 1], ["yeah", 9.5, 9.9, 2, 1]]})
    (w.root / "own.txt").write_text(_Words.LINES, encoding="utf-8")
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect(w.words.done, {"guess.mp3": "none", "own.mp3": "none", "sung.mp3": "ear", "part.mp3": "ear", "untold.mp3": "ear"}, "how each one went")
    expect([w.text("guess.mp3", e) for e in (".lrc", ".txt")], [None, None], "nothing saved")
    expect((w.text("own.mp3", ".txt"), w.text("own.mp3", ".lrc")), (_Words.LINES, None), "words that were there")
    expect(w.text("sung.mp3", ".lrc"), "[00:01.00]boats on the water\n[00:05.00]lights along the shore", "what was understood")
    expect(w.text("part.mp3", ".lrc"), "[00:01.00]boats on the water\n[00:05.00]lights along the shore\n[00:09.00]oh yeah", "a guess among words that were understood stays")
    expect(w.text("untold.mp3", ".lrc"), "[00:01.00]boats on the water\n[00:05.00]lights along the shore", "a helper that doesn't say")


@check("Lyrics for everything: the listening says which sentences it only guessed at, song by song")
def _(root):
    import lyric_sync
    import tempo
    said = []

    def listen(singing, folder, tell, guesses=None):
        if singing == "b.mp3":
            guesses.add(1)
        return [("boats", 1.004, 1.4, 0), ("\u02bbon", 5.0, 5.396, 1)]

    kept = lyric_sync.load, lyric_sync.voice, lyric_sync.listen, lyric_sync.report, tempo.gentle
    lyric_sync.load, lyric_sync.voice, lyric_sync.listen = (lambda file, *more: file), (lambda mix, *more: mix), listen
    lyric_sync.report, tempo.gentle = (lambda **event: said.append(event)), (lambda: None)
    try:
        lyric_sync.ears({"models": str(root), "files": ["a.mp3", "b.mp3"]})
    finally:
        lyric_sync.load, lyric_sync.voice, lyric_sync.listen, lyric_sync.report, tempo.gentle = kept
    expect(said, [{"file": "a.mp3", "heard": [["boats", 1.0, 1.4, 0, 0], ["\u02bbon", 5.0, 5.4, 1, 0]]},
                  {"file": "b.mp3", "heard": [["boats", 1.0, 1.4, 0, 0], ["\u02bbon", 5.0, 5.4, 1, 1]]}], "what it reports")


@check("Lyrics for everything: one song that brings the listening down doesn't take the others with it")
def _(root):
    names = ["%d.mp3" % n for n in range(8)]
    w = _Words(root, names, heard={"2.mp3": "dies"})
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect([f for f, how in w.words.done.items() if how == "failed"], ["2.mp3"], "couldn't be read")
    expect(len(w.words.done), 8, "all looked at")


@check("Lyrics for everything: when the listening can't start at all it stops and says so, and no song is written off")
def _(root):
    names = ["%02d.mp3" % n for n in range(30)]
    w = _Words(root, names, heard={n: "dies" for n in names})
    said = w.go()
    expect("memory" in said and "Start" in said, True, "what it says: " + said)
    expect((w.words.done, w.words.wanted), ({}, False), "nothing written off, and it doesn't start by itself")
    expect(len(w.listened) <= 3, True, "tries")


@check("Lyrics for everything: songs the listening dies on, with nothing else left, are marked at the second time and the run says Done")
def _(root):
    for how, bad in (("dies", "dies"), ("none", None)):
        w = _Words(Path(root) / how, ["a.mp3"], heard={"a.mp3": bad})
        expect(w.go(), "Done. Every song has been looked at.", "alone, " + how)
        expect(w.words.done, {"a.mp3": "failed"}, "marked, " + how)
        expect(w.listened.count("a.mp3"), 2, "two listenings, not three, " + how)
    names = ["bad.mp3"] + ["on%d.mp3" % n for n in range(7)]
    w = _Words(Path(root) / "online", names, heard={"bad.mp3": "dies"},
               online={n: {"synced": _Words.TIMED, "plain": _Words.LINES} for n in names[1:]})
    expect(w.go(), "Done. Every song has been looked at.", "the rest has timed words online")
    expect(w.words.done["bad.mp3"], "failed", "marked")
    expect(w.words.done.get("on3.mp3"), "online", "and the others")
    w.words.save(True)
    expect(w.fresh().fails, {}, "nothing is held against a song that's marked")


@check("Lyrics for everything: a song the listening went wrong at is blamed only at its second time, and that is remembered")
def _(root):
    names = ["ok.mp3"] + ["x%d.mp3" % n for n in range(5)]
    w = _Words(root, names, heard={n: None for n in names[1:]})
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect([w.listened.count(n) for n in names], [1] + [2] * 5, "each one is listened to again before it's written off")
    expect({n: w.words.done[n] for n in names[1:]}, {n: "failed" for n in names[1:]}, "then marked")
    w2 = _Words(Path(root) / "kept", ["a.mp3"])
    w2.words.fails["a.mp3"] = 1
    w2.words.save(True)
    expect(w2.fresh().fails, {"a.mp3": 1}, "kept with the rest")


@check("Lyrics for everything: lyrics found online are saved when the listening only guessed or heard nothing")
def _(root):
    guessed = [h + [1] for h in _Words.SUNG]
    w = _Words(Path(root) / "fit", ["a.mp3"], online={"a.mp3": {"plain": _Words.LINES}}, heard={"a.mp3": guessed})
    w.go()
    expect(w.words.done, {"a.mp3": "online"}, "words that fit what was heard")
    expect(w.text("a.mp3", ".lrc"), "[00:01.00]Boats on the water\n[00:05.00]Lights along the shore", "with times")
    other = [["\u0281", n * .3, n * .3 + .2, 0, 1] for n in range(30)]
    w = _Words(Path(root) / "nofit", ["a.mp3", "b.mp3"], online={n: {"plain": "Quite other words\nNothing alike"} for n in ("a.mp3", "b.mp3")},
               heard={"a.mp3": other, "b.mp3": []})
    w.go()
    expect(w.words.done, {"a.mp3": "online", "b.mp3": "online"}, "words that don't fit, or nothing heard")
    expect([w.text(f, e) for f in ("a.mp3", "b.mp3") for e in (".txt", ".lrc")], ["Quite other words\nNothing alike", None] * 2, "saved as plain words")
    w = _Words(Path(root) / "timed", ["a.mp3"], online={"a.mp3": {"synced": _Words.TIMED, "plain": _Words.LINES}}, heard={"a.mp3": []})
    w.words.thorough = True
    w.go()
    expect((w.words.done, w.text("a.mp3", ".lrc")), ({"a.mp3": "online"}, _Words.TIMED), "timed words with 'check everything' on")
    w = _Words(Path(root) / "none", ["a.mp3"], heard={"a.mp3": []})
    w.go()
    expect((w.words.done, w.text("a.mp3", ".txt")), ({"a.mp3": "none"}, None), "no words anywhere: still no singing")


@check("Lyrics for everything: with too little free memory it says so before listening, and no song is written off")
def _(root):
    import all_words
    names = ["a.mp3", "b.mp3", "c.mp3"]
    w = _Words(root, names, online={"c.mp3": {"synced": _Words.TIMED, "plain": ""}})
    all_words._free_memory = lambda: 200 << 20
    said = w.go()
    expect(said, all_words.LOW, "what it says")
    expect((w.listened, w.words.wanted, w.words.done), ([], False, {"c.mp3": "online"}), "nothing listened to or written off")
    all_words._free_memory = lambda: None            # can't be told: it goes on
    expect(w.go(), "Done. Every song has been looked at.", "when memory can't be read")

@check("Lyrics for everything: several songs that bring the listening down, with nothing else to listen to, end with Done within three Starts")
def _(root):
    names = ["%d.mp3" % n for n in range(4)]
    w = _Words(root, names, heard={n: "dies" for n in names})
    said = [w.go() for _ in range(3)]
    expect(said[-1], "Done. Every song has been looked at.", "what the third Start says: " + repr(said))
    expect(set(w.words.done.values()), {"failed"}, "all marked")
    expect(w.words.snapshot()["todo"], 0, "nothing left, so the button says Start")


@check("Lyrics for everything: a problem that stopped it is kept with its message across a restart, and a new Start clears it; time words are let go")
def _(root):
    import all_words
    names = ["a.mp3", "b.mp3"]
    w = _Words(root, names, online={"a.mp3": {"synced": _Words.TIMED, "plain": _Words.LINES}}, heard={"b.mp3": "dies"})
    w.words.thorough = True
    all_words._free_memory = lambda: 200 << 20
    w.go()
    expect((w.words.snapshot()["told"], w.words.snapshot()["problem"]), (all_words.LOW, True), "a problem")
    expect(w.fresh().snapshot()["problem"], True, "still there after the app was closed")
    expect(w.words.snapshot()["told"], all_words.LOW, "with its words")
    all_words._free_memory = lambda: None
    w.go()
    expect((w.words.snapshot()["problem"], w.words.state["told"]), (False, "Done. Every song has been looked at."), "Done is not a problem")
    expect(w.words.timed, {}, "nothing held for songs that are marked")
    expect(w.fresh().snapshot()["told"], "Done. Every song has been looked at.", "kept")


@check("Lyrics for everything: the two failure chips have a warning colour that beats the quiet grey chip")
def _(root):
    css = (Path(__file__).parent / "more.css").read_text(encoding="utf-8")
    rule = re.search(r"\.chips-in \.chip\.warn-text\s*\{([^}]*)\}", css)
    expect(bool(rule and "color: var(--warn-text)" in rule.group(1)), True, "a rule with more weight than .chip.quiet (two classes)")
    expect("warn-text" in (Path(__file__).parent / "lyrics.js").read_text(encoding="utf-8"), True, "the page puts the class on the chips")


@check("Lyrics for everything: the drive with the music is unplugged: no song is ticked off, and it carries on once it's back")
def _(root):
    names = ["%02d.mp3" % n for n in range(12)]
    w = _Words(root, names)
    away = Path(root) / "away"
    w.at_listen = lambda file: w.root.rename(away) if file == "03.mp3" else None
    w.heard = {n: None for n in names[3:6]}
    said = w.go()
    expect("plugged in" in said, True, "what it says: " + said)
    expect(sorted(w.words.done), [], "ticked off while the drive was away")
    expect(w.words.wanted, True, "carries on by itself")
    away.rename(w.root)
    w.at_listen, w.heard = None, {}
    expect(w.go(), "Done. Every song has been looked at.", "afterwards")
    expect(set(w.words.done.values()), {"ear"}, "how they went")


@check("Lyrics for everything: words that couldn't be saved aren't counted as saved")
def _(root):
    w = _Words(root, ["a.mp3", "b.mp3"], online={"a.mp3": {"synced": _Words.TIMED, "plain": ""}})
    (w.root / "a.lrc").mkdir()          # something is in the way
    (w.root / "b.lrc").mkdir()
    w.go()
    expect(w.words.done, {"a.mp3": "unsaved", "b.mp3": "unsaved"}, "how they went")


@check("Lyrics for everything: the listening answers with an error for every song: it's not the songs, so it stops and none is written off")
def _(root):
    names = ["%02d.mp3" % n for n in range(30)]
    w = _Words(root, names, heard={n: None for n in names})
    said = w.go()
    expect("memory" in said and "Start" in said, True, "what it says: " + said)
    expect((w.words.done, w.words.wanted), ({}, False), "nothing written off, and it doesn't start by itself")
    expect(len(w.listened), 18, "songs tried in three goes")


@check("Lyrics for everything: songs that really can't be read are marked as such, however many, and the run goes on")
def _(root):
    names = ["%02d.mp3" % n for n in range(20)]
    w = _Words(root, names, heard={n: "broken" for n in names[:14]})
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect([w.words.done.get(n) for n in names], ["failed"] * 14 + ["ear"] * 6, "how each one went")


@check("Lyrics for everything: a song that brings the listening down right at the start waits, and is marked once the others worked")
def _(root):
    names = ["%d.mp3" % n for n in range(8)]
    w = _Words(root, names, heard={"0.mp3": "dies"})
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect([w.words.done.get(n) for n in names], ["failed"] + ["ear"] * 7, "how each one went")
    expect(w.listened.count("0.mp3"), 2, "tries for that song")


@check("Lyrics for everything: started while the drive with the music is unplugged, it waits and ticks nothing off")
def _(root):
    w = _Words(root, ["a.mp3", "b.mp3"])
    away = Path(root) / "away"
    w.root.rename(away)
    said = w.go()
    expect("plugged in" in said, True, "what it says: " + said)
    expect((w.words.done, w.words.wanted, w.looked, w.listened), ({}, True, [], []), "nothing done, and it carries on by itself")
    away.rename(w.root)
    expect(w.go(), "Done. Every song has been looked at.", "afterwards")
    expect(w.words.done, {"a.mp3": "ear", "b.mp3": "ear"}, "how they went")


@check("Lyrics for everything: the drive with the music is full: it stops and says so, with no half-written file in the way")
def _(root):
    import all_words
    import extras
    w = _Words(root, ["a.mp3", "b.mp3"])

    class NoRoom:                           # a file that opens, with no room for what's written into it
        def __init__(self, fh):
            self.fh = fh

        def __enter__(self):
            return self

        def __exit__(self, *gone):
            self.fh.close()

        def write(self, text):
            raise OSError(28, "No space left on device")
    real = all_words._full
    extras.open, all_words._full = (lambda *a, **k: NoRoom(open(*a, **k))), lambda folder: True
    try:
        said = w.go()
    finally:
        del extras.open
        all_words._full = real
    expect("full" in said and "Start" in said, True, "what it says: " + said)
    expect((w.words.done, w.words.wanted), ({}, False), "nothing ticked off, and it doesn't start by itself")
    expect(sorted(p.name for p in w.root.iterdir()), ["a.mp3", "b.mp3"], "what's in the folder")
    expect(w.go(), "Done. Every song has been looked at.", "with room again")
    expect((w.words.done, bool(w.text("a.mp3", ".lrc"))), ({"a.mp3": "ear", "b.mp3": "ear"}, True), "saved then")
    expect((real(root), real(Path(root) / "nowhere")), (False, False), "room on a drive that has some")


@check("Lyrics for everything: words inside a song's own file are seen, and stay as they are")
def _(root):
    import struct
    import extras
    import tagger
    kinds = {".m4a": b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00M4A mp42\x00\x00\x00\x08moov",       # the smallest files the tag
             ".flac": b"fLaC\x80\x00\x00\x22" + struct.pack(">HH", 4096, 4096) + b"\x00" * 6        # reader takes for a song:
                      + struct.pack(">Q", (44100 << 44) | (1 << 41) | (15 << 36)) + b"\x00" * 16}   # no music, room for words
    other, timed = "Nothing like what's sung\nNot at all", "[00:09.00]My own words"
    name = lambda n, k: "%s/%s%s" % (k[1:], n, k)              # a folder for each kind: the word files beside them go by name
    w = _Words(root, [name(n, k) for k in kinds for n in ("own", "other", "timed", "empty")])
    type(w.x)._write_words = extras.Extras._write_words        # this time what's kept inside the files is really written
    for k, data in kinds.items():
        for n, synced, plain in (("own", "", _Words.LINES), ("other", "", other), ("timed", timed, ""), ("empty", "", "")):
            (w.root / name(n, k)).write_bytes(data)
            if synced or plain:
                tagger.set_words(w.root / name(n, k), synced, plain)
    written = lambda: [(w.root / name(n, k)).stat().st_mtime_ns for k in kinds for n in ("own", "other", "timed")]
    before = written()
    time.sleep(.05)
    expect(w.go(), "Done. Every song has been looked at.", "what it says")
    expect(written() == before, True, "the files that had words weren't written to")
    for k in kinds:
        inside = lambda n: (tagger.lyrics(w.root / name(n, k)), w.words.done.get(name(n, k)))
        expect(inside("own"), (_Words.LINES, "words"), "the words in the %s file that fit the singing" % k)
        expect(w.text(name("own", k), ".lrc"), _Words.TIMED, "their times, beside the %s file" % k)
        expect(inside("other"), (other, "ear"), "the words in the %s file that don't fit the singing" % k)
        expect(inside("timed"), (timed, "had"), "the timed words in the %s file" % k)
        expect((w.text(name("timed", k), ".lrc"), name("timed", k) in w.listened), (None, False), "no work for the %s file with timed words" % k)
        expect((tagger.timed_words(w.root / name("empty", k)) != "", w.words.done.get(name("empty", k))), (True, "ear"), "the %s file without words" % k)


@check("Lyrics for everything: every way a song can end has its plain words on the page")
def _(root):
    import all_words
    names = re.search(r"const NAMES = \{(.*?)\};", (Path(md.__file__).parent / "lyrics.js").read_text(encoding="utf-8"), re.S).group(1)
    expect([how for how in all_words.HOW if not re.search(r"\b%s: \"" % how, names)], [], "ways without words for them")


# ---- Phase 9: the update and the setup file -----------------------------------------------------------------------------------------
@contextlib.contextmanager
def update_sandbox(root, version="1.0.0"):
    """updater.py pointed at made-up folders, so no check can touch a real app folder, update key or .update folder."""
    import updater
    app = Path(root) / "installed"
    app.mkdir()
    (app / "version.txt").write_text(version, encoding="utf-8")
    names = ("APP_DIR", "VERSION_FILE", "STAGE", "HOME", "KEY", "TEST_FROM", "FAILED")
    saved = {n: getattr(updater, n) for n in names if hasattr(updater, n)}
    updater.APP_DIR, updater.VERSION_FILE, updater.STAGE = app, app / "version.txt", app / ".update"
    updater.HOME, updater.KEY, updater.TEST_FROM = Path(root) / "appdata", Path(root) / "appdata" / "update_key", app / "update_test_from.txt"
    updater.FAILED = app / "update_failed.json"
    try:
        yield updater, app
    finally:
        for n, v in saved.items():
            setattr(updater, n, v)


@check("Phase 9: 'Update now' starts the app again without MD_SHELL, so its window opens")
def _(root):
    import subprocess
    import updater
    seen, real = {}, subprocess.Popen
    subprocess.Popen = lambda cmd, **kw: seen.update(cmd=cmd, env=kw.get("env"))
    before = {k: os.environ.get(k) for k in ("MD_SHELL", "MD_NO_WINDOW")}
    os.environ["MD_SHELL"], os.environ["MD_NO_WINDOW"] = "1", "1"
    try:
        updater.Updater._start_again()
        still_set = os.environ.get("MD_SHELL")
    finally:
        subprocess.Popen = real
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    expect(seen.get("env") is not None and "MD_SHELL" not in seen["env"], True, "the helper's environment without MD_SHELL")
    expect(seen["env"].get("MD_NO_WINDOW"), "1", "the rest of the environment is kept (windowless test runs stay windowless)")
    expect(len(seen["env"]) >= len(os.environ) - 1, True, "the rest of the environment is still there")
    expect(still_set, "1", "the running engine's own environment is left alone")
    expect("-I" in seen["cmd"], True, "the helper runs isolated (no PYTHON* variable, no file from the app folder)")


@check("Phase 9: the setup's desktop icon is not ticked by itself, and the Start menu icon stays")
def _(root):
    script = (Path(md.__file__).parent / "installer" / "nightsung.iss").read_text(encoding="utf-8-sig")
    task = [l for l in script.splitlines() if l.startswith('Name: "desktopicon"')]
    expect(len(task), 1, "lines that define the desktop icon task")
    expect(re.search(r"Flags:[^;]*\bunchecked\b", task[0]) is not None, True, "the desktop icon task is unchecked (it could replace the person's own icon)")
    icons = script.split("[Icons]", 1)[1].split("[", 1)[0]
    expect(re.search(r"autoprograms.*\n", icons).group(0).count("Tasks:"), 0, "the Start menu icon has no task (it is always made)")


def zip_download(updater, app, names, tag="v9.9.8"):
    """What _fetch does with a downloaded zip (no git on the PC) that holds these entry names: ("refused", message) or ("taken", None)."""
    import io
    import zipfile
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("repo-%s/music_downloader.py" % tag, "print(1)\n")
        z.writestr("repo-%s/version.txt" % tag, tag.lstrip("v"))
        for name in names:
            z.writestr(name if name.startswith("repo-") else "repo-%s/%s" % (tag, name), "evil = 1\n")

    class Reply(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    which, urlopen = updater.shutil.which, updater.urllib.request.urlopen
    updater.shutil.which, updater.urllib.request.urlopen = (lambda n: None), (lambda *a, **k: Reply(raw.getvalue()))
    me = object.__new__(updater.Updater)
    me.now, me.log, me.staged, me.lock, me.changed = "1.0.0", (lambda *a: None), "", threading.RLock(), (lambda: None)
    try:
        me._fetch(tag)
        return "taken", None
    except updater.Trouble as exc:
        return "refused", str(exc)
    finally:
        updater.shutil.which, updater.urllib.request.urlopen = which, urlopen


@check("Phase 9: a download with a name that leads out of the update folder is refused and nothing is written")
def _(root):
    with update_sandbox(root) as (updater, app):
        out = Path(root) / "elsewhere"
        out.mkdir()
        bad = {"a drive path": str(out / "evil.py").replace("\\", "/"), "a drive path in the middle": "x/" + str(out / "evil.py").replace("\\", "/"),
               "..": "../../elsewhere/evil.py", ".. inside": "ok/../../../elsewhere/evil.py", "a slash first": "/evil.py",
               "backslashes": "..\\..\\elsewhere\\evil.py", "a data stream": "version.txt:evil", "an empty part": "a//b.py"}
        for what, name in bad.items():
            what_happened = zip_download(updater, app, [name])
            expect(what_happened[0], "refused", "a zip with " + what)
            expect(what_happened[1].startswith("That update didn't pass the app's own check"), True, "the plain sentence for " + what)
            expect(sorted(p.name for p in out.iterdir()), [], "files written outside the update folder for " + what)
            expect(sorted(p.name for p in (updater.STAGE / "v9.9.8").glob("*")) if (updater.STAGE / "v9.9.8").exists() else [], [], "files written at all for " + what)
        expect(zip_download(updater, app, ["sub/folder/ok.py", "page.js"])[0], "taken", "a zip with plain names")
        expect(sorted(p.name for p in (updater.STAGE / "v9.9.8").glob("*")), [".ready", "music_downloader.py", "page.js", "sub", "version.txt"], "what a plain zip puts in")


@check("Phase 9: a zip entry that is a link is refused")
def _(root):
    import io
    import zipfile
    with update_sandbox(root) as (updater, app):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as z:
            z.writestr("repo-v9.9.8/music_downloader.py", "print(1)\n")
            z.writestr("repo-v9.9.8/version.txt", "9.9.8")
            link = zipfile.ZipInfo("repo-v9.9.8/link.py")
            link.external_attr = 0o120777 << 16
            z.writestr(link, "x = 1\n")
        which, urlopen = updater.shutil.which, updater.urllib.request.urlopen

        class Reply(io.BytesIO):
            __enter__ = lambda self: self
            __exit__ = lambda self, *a: False
        updater.shutil.which, updater.urllib.request.urlopen = (lambda n: None), (lambda *a, **k: Reply(raw.getvalue()))
        me = object.__new__(updater.Updater)
        me.now, me.log, me.staged, me.lock, me.changed = "1.0.0", (lambda *a: None), "", threading.RLock(), (lambda: None)
        try:
            try:
                me._fetch("v9.9.8")
                got = "taken"
            except updater.Trouble:
                got = "refused"
        finally:
            updater.shutil.which, updater.urllib.request.urlopen = which, urlopen
        expect(got, "refused", "a zip that holds a link")


@check("Phase 9: a fetched folder with a link in it is not used")
def _(root):
    with update_sandbox(root) as (updater, app):
        v = Path(root) / "fetched"
        put(v / "music_downloader.py", "x = 1\n")
        put(v / "version.txt", "9.9.8")
        updater.Updater._check(v, "v9.9.8")             # a plain folder passes
        target = put(Path(root) / "outside" / "secret.txt", "private")
        try:
            os.symlink(target, v / "link.txt")
        except OSError:
            try:
                import subprocess
                subprocess.run(["cmd", "/c", "mklink", "/J", str(v / "junction"), str(target.parent)], check=True, capture_output=True)
            except Exception:
                raise AssertionError("neither a symlink nor a junction could be made here, so this check could not run")
        try:
            updater.Updater._check(v, "v9.9.8")
            got = "used"
        except updater.Trouble:
            got = "refused"
        expect(got, "refused", "a folder with a link in it")


@check("Phase 9: the test address works only through update_test_from.txt, only for a folder that exists, never from the environment")
def _(root):
    with update_sandbox(root) as (updater, app):
        github = updater.Updater._source()
        expect(github.startswith("https://github.com/") or github.startswith("git@github.com:"), True, "the normal source")
        folder = Path(root) / "a repo"
        folder.mkdir()
        old = os.environ.get("MD_UPDATE_FROM")
        os.environ["MD_UPDATE_FROM"] = str(folder)                      # what the old switch was: an existing folder, an address, an option
        try:
            expect(updater.Updater._source(), github, "the source with MD_UPDATE_FROM set to an existing folder")
            os.environ["MD_UPDATE_FROM"] = "http://203.0.113.9/x.git"
            expect(updater.Updater._source(), github, "the source with MD_UPDATE_FROM set to an address")
        finally:
            os.environ.pop("MD_UPDATE_FROM", None) if old is None else os.environ.__setitem__("MD_UPDATE_FROM", old)
        for what, text in (("an existing folder", str(folder)), ("an existing folder in quotes", '"%s"\n' % folder)):
            updater.TEST_FROM.write_text(text, encoding="utf-8")
            expect(updater.Updater._source(), str(folder.resolve()), "the source with the file holding " + what)
        for what, text in (("an address", "http://203.0.113.9/x.git"), ("an ssh address", "git@github.com:someone/else.git"), ("an option", "--upload-pack=calc"),
                           ("a folder that isn't there", str(folder / "missing")), ("nothing", "  \n")):
            updater.TEST_FROM.write_text(text, encoding="utf-8")
            expect(updater.Updater._source(), github, "the source with the file holding " + what)
        ignored = (Path(md.__file__).parent / ".gitignore").read_text(encoding="utf-8").splitlines()
        expect("update_test_from.txt" in ignored, True, "the test switch can't be saved in git by mistake (so no setup ships it)")
        expect(re.search(r"MD_UPDATE_FROM", (Path(md.__file__).parent / "updater.py").read_text(encoding="utf-8").split("class Updater")[1]), None, "the old switch left in the code")


def make_updater(updater, auto=False, dev=False, now="1.0.0"):
    """An Updater with a made-up app around it and no background thread."""
    me = object.__new__(updater.Updater)
    lock = threading.RLock()
    me.app = types.SimpleNamespace(lock=lock, changed=lambda: None, option=lambda name: auto if name == "auto_update" else None)
    me.lock, me.changed, me.log, me.dev, me.now = lock, (lambda: None), (lambda *a: None), dev, now
    me.status, me.latest, me.told, me.checked, me.staged, me.restart, me.closing = "idle", "", "", 0, "", False, True
    me._busy, me.public, me.asked, me.keep = threading.Lock(), [], 0, None
    return me


@check("Settings: each button that leads there names something that's in it, and goes through the one way that shows its part")
def _(root):
    here = Path(md.__file__).parent
    page = "".join((here / n).read_text(encoding="utf-8") for n in ["index.html"] + sorted(p.name for p in here.glob("*.js")))
    named = set(re.findall(r'\bsettings\("(\w+)"\)', page))
    expect(sorted(named), ["aiPart", "changeBtn", "engBtn"], "what buttons lead to")
    expect([n for n in named if 'id="%s"' % n not in page and '.id = "%s"' % n not in page], [], "names of things that aren't there")
    expect(len(re.findall(r'goTo\("controls"\); const \w+ = \$\(', page)), 0, "buttons that open Settings by themselves, on whatever part was open last")


@check("Phase 9: nothing a person reads names the project it came from; setup users are told to open Nightsung from its icon")
def _(root):
    here = Path(md.__file__).parent
    shipped = [p for p in list(here.glob("*.py")) + list(here.glob("*.js")) + list(here.glob("*.html")) + list(here.glob("*.css")) + [here / "README.md"] if p.name != "test_auto_sort.py"]
    expect([p.name for p in shipped if "Craft " + "Anything" in p.read_text(encoding="utf-8")], [], "files that still name it")
    page = (here / "index.html").read_text(encoding="utf-8")
    expect(page.count("Open Nightsung from its desktop icon or the Start menu."), 2, "places that tell setup users what to do when the Start button does nothing")
    expect("After that, this button works" in page, False, "a promise the setup can't keep: it doesn't hold the starter (src/main.rs) that makes the button work")
    expect("Press <b>Play</b>" in page, False, "the old Play sentence")
    readme = (here / "README.md").read_text(encoding="utf-8")
    expect("desktop icon or the Start menu" in readme, True, "the README says where to open Nightsung")


@check("Phase 9: the version line says 'You have' once, and says before the press what Update now does")
def _(root):
    with update_sandbox(root, "1.1.0") as (updater, app):
        me = make_updater(updater, now="1.1.0")
        me._newest_tag = lambda: "v1.1.0"
        me.check()
        expect(me.told, "That's the newest.", "the line when nothing newer is out")
        me._newest_tag = lambda: "v1.1.1"
        me.check()
        expect(me.told, "Version 1.1.1 is out. Update now closes Nightsung and opens it again in a few seconds. Your music and settings stay.", "the line when a newer version is out")
        expect("You have" in me.told, False, "a second 'You have'")
        copy = make_updater(updater, dev=True, now="1.1.0")
        copy._newest_tag = lambda: "v1.1.1"
        copy.check()
        expect(copy.told, "Version 1.1.1 is out.", "the line in the copy the app is built from (it never updates itself)")
        page = (Path(md.__file__).parent / "about.js").read_text(encoding="utf-8")
        expect(page.count('"Nightsung " + u.now'), 1, "the only place that says which version you have")
        expect("go in the next time you close Nightsung" in page, True, "the 'Update by itself' help text")
        expect(make_updater(updater, auto=True)._ready_words("v1.1.1"), "Version 1.1.1 is ready. Press Restart to update, or it goes in when you close Nightsung.", "ready, update by itself on")
        expect(make_updater(updater, auto=False)._ready_words("v1.1.1"), "Version 1.1.1 is ready. Press Restart to update.", "ready, update by itself off (nothing goes in at close)")


@check("Phase 9: an update that can't be put in still opens the app again, and the next start says so")
def _(root):
    with update_sandbox(root, "1.0.0") as (updater, app):
        put(app / "music_downloader.py", "old = 1\n")
        stage = updater.STAGE / "v1.0.1"
        put(stage / "music_downloader.py", "new = 1\n")
        put(stage / "version.txt", "1.0.1")
        put(stage / ".ready", "v1.0.1")
        started = []
        real = updater.Updater._start_again
        updater.Updater._start_again = staticmethod(lambda: started.append(1))
        try:
            me = make_updater(updater)
            me.staged, me.restart = "v1.0.1", True
            real_apply = updater.Updater.apply
            updater.Updater.apply = staticmethod(lambda where: (_ for _ in ()).throw(OSError("the disk said no")))
            try:
                me.at_exit()
            finally:
                updater.Updater.apply = staticmethod(real_apply)
            expect(started, [1], "times the app was started again after a failed update")
            expect(updater.FAILED.is_file(), True, "the note the next start reads")
            expect((app / "music_downloader.py").read_text(), "old = 1\n", "the app's file after a failed update")
            expect(updater.Updater._failure(), "The last update couldn't be put in. Press the button to try again.", "what the next start tells")
            expect((updater.FAILED.is_file(), updater.Updater._failure()), (False, ""), "the note is said once")
            started.clear()                                              # and the good way still works, and says nothing
            me2 = make_updater(updater)
            me2.staged, me2.restart = "v1.0.1", True
            me2.at_exit()
            expect((started, updater.FAILED.is_file(), (app / "music_downloader.py").read_text(), updater.current()), ([1], False, "new = 1\n", "1.0.1"), "a good update")
        finally:
            updater.Updater._start_again = real


@check("Phase 9: an update leaves out the build-only files, the same ones the setup leaves out")
def _(root):
    import subprocess
    import updater
    here = Path(md.__file__).parent
    script = (here / "installer" / "build.ps1").read_text(encoding="utf-8")
    listed = re.search(r"\$devOnly = (.*?)\n\s*foreach", script, re.S).group(1)
    dev = [p.replace("\\", "/") for p in re.findall(r'"([^"]+)"', listed)]
    expect(len(dev) >= 12, True, "entries read from build.ps1")
    for entry in dev:                                                   # each entry, as a file or as something inside a folder
        expect(bool(updater.DEV_ONLY.search(entry) or updater.DEV_ONLY.search(entry + "/x")), True, "build.ps1 leaves out %s, the update does not" % entry)
    expect([n for n in ("music_downloader.py", "index.html", "version.txt", "icon.ico", "README.md", "LICENSE", "CREDITS.md", "THIRD-PARTY-NOTICES.md", "Nightsung.exe",
                        "desktop/README.md", "desktop/icons/128x128.png") if updater.DEV_ONLY.search(n)], [], "files the app needs that the update would skip")
    git = shutil_which("git")
    if git and (here / ".git").exists():                                # the very files: removed by build.ps1 == skipped by the update
        files = subprocess.run([git, "ls-files"], cwd=here, capture_output=True, text=True).stdout.split("\n")
        files = [f for f in files if f]
        removed = {f for f in files if any(f == p or f.startswith(p + "/") for p in dev)}
        expect(sorted(f for f in files if updater.DEV_ONLY.search(f)), sorted(removed), "files the update skips, against files the setup leaves out")
    with update_sandbox(root, "1.0.0") as (u, app):
        v = Path(root) / "v"
        for name in ("music_downloader.py", "version.txt", "page.js", "installer/build.ps1", "src/main.rs", "Cargo.toml", "desktop/src/main.rs", "desktop/tauri.conf.json", "test_auto_sort.py"):
            put(v / name, "x\n")
        u.Updater.apply(v)
        expect(sorted(str(p.relative_to(app)).replace("\\", "/") for p in app.rglob("*") if p.is_file()), ["music_downloader.py", "page.js", "version.txt"], "what an update puts in")


def shutil_which(name):
    import shutil
    return shutil.which(name)


@check("Phase 9: an update that can't be copied changes nothing live, and version.txt goes in last")
def _(root):
    import updater
    with update_sandbox(root, "1.0.0") as (u, app):
        put(app / "a.py", "old a\n")
        put(app / "b.py", "old b\n")
        v = Path(root) / "v"
        for name in ("a.py", "b.py", "c.py", "version.txt"):
            put(v / name, "new " + name + "\n")
        copyfile, replace = u.shutil.copyfile, u.os.replace
        calls = []

        def cut(src, dst, *a, **k):
            calls.append(Path(dst).name)
            if len(calls) == 3:
                raise OSError("power cut")
            return copyfile(src, dst, *a, **k)
        u.shutil.copyfile = cut
        try:
            try:
                u.Updater.apply(v)
                got = "done"
            except OSError:
                got = "cut"
        finally:
            u.shutil.copyfile = copyfile
        expect(got, "cut", "the copy that was cut")
        expect(sorted(p.name for p in app.iterdir()), ["a.py", "b.py", "version.txt"], "what is in the app folder after the cut (no half files left)")
        expect((app / "a.py").read_text(), "old a\n", "a live file after the cut")
        expect(u.current(), "1.0.0", "the version after the cut")
        order = []
        u.os.replace = lambda s, d: (order.append(Path(d).name), replace(s, d))[1]
        try:
            n = u.Updater.apply(v)
        finally:
            u.os.replace = replace
        expect((n, order), (4, ["a.py", "b.py", "c.py", "version.txt"]), "files put in, and the order (version.txt last)")
        expect(u.current(), "new version.txt", "the version after the update")


@check("Phase 9: a waiting update is checked again when the app closes, and a bad one is thrown away")
def _(root):
    with update_sandbox(root, "1.0.0") as (u, app):
        put(app / "music_downloader.py", "old = 1\n")
        stage = u.STAGE / "v9.9.9"
        put(stage / "music_downloader.py", "this is not python (\n")          # what a damaged or planted folder can look like
        put(stage / "version.txt", "0.0.1")
        put(stage / ".ready", "v9.9.9")
        started, real = [], u.Updater._start_again
        u.Updater._start_again = staticmethod(lambda: started.append(1))
        try:
            me = make_updater(u)
            me.staged, me.restart = "v9.9.9", True
            me.at_exit()
        finally:
            u.Updater._start_again = real
        expect((app / "music_downloader.py").read_text(), "old = 1\n", "the app's file after a bad waiting update")
        expect((u.STAGE.exists(), u.FAILED.is_file(), started), (False, True, [1]), "the bad folder is gone, the person is told, the app opens again")


@check("Phase 9: a new fetch forgets the version that was waiting, so 'Update now' can't point at a wiped folder")
def _(root):
    with update_sandbox(root, "1.0.0") as (u, app):
        me = make_updater(u)
        me.staged = "v1.0.1"
        me._git = lambda *a, **k: (_ for _ in ()).throw(u.Trouble("Couldn't reach GitHub. Check the internet and try again."))
        try:
            me._fetch("v1.0.2")
        except u.Trouble:
            pass
        expect(me.staged, "", "the version thought to be waiting after a failed fetch")


@check("Phase 9: a refused version gets one plain sentence and says which version you're still on")
def _(root):
    with update_sandbox(root, "1.0.0") as (u, app):
        logged = []
        me = make_updater(u)
        me.log = logged.append
        me._git = lambda *a, **k: put(Path(a[-1]) / "music_downloader.py", "x = 1\n") and ""   # a clone that holds a version.txt-less folder
        try:
            me._fetch("v1.0.1")
            got = "taken"
        except u.Trouble as exc:
            got = str(exc)
        expect(got, "That update didn't pass the app's own check, so it wasn't used. You're still on version 1.0.0.", "the sentence")
        expect(any("number doesn't match" in line for line in logged), True, "the detail stays in the log")


@check("Phase 9: the setup's own start-up check asks only a Python it has the full path of, and the build script checks the window program and the tree")
def _(root):
    here = Path(md.__file__).parent
    script = (here / "installer" / "nightsung.iss").read_text(encoding="utf-8-sig")
    expect("{cmd}" in script, False, "the setup still starts a command shell")
    expect(re.findall(r"Exec\((.+?), ", script), ["Folder + 'pythonw.exe'", "Folder + 'pyw.exe'"], "what the setup starts by itself")
    expect("if Copy(Folder, 2, 2) = ':\\' then\n      Result := (Exec(" in script, True, "only from a folder with its full path")
    build = (here / "installer" / "build.ps1").read_text(encoding="utf-8")
    for what in ("status --porcelain", "VersionInfo.FileVersion", "update_test_from.txt"):
        expect(what in build, True, "build.ps1 has the check for " + what)


def powershell(command, cwd, env=None):
    import subprocess
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", command], cwd=cwd, env=env,
                          capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=120, creationflags=0x08000000)
    return done.returncode, done.stdout, done.stderr


@check("Clean setup: the look inside the window program refuses this PC's user name, a user folder, a test name and the test switch")
def _(root):
    if os.name != "nt":
        return
    script = Path(md.__file__).parent / "installer" / "check-window.ps1"
    me = "Qwortle"                                                      # made up, so this goes the same way whoever runs it
    real, wide = b"\x00\x01local.musicdownloader.desktopsplash\x00", lambda s: s.encode("utf-16-le")
    name, folder = "holds the Windows user name", "holds a folder of this PC"
    cases = {
        "clean": (real, "ok"),
        "clean-inside-a-word": (real + ("ab%scd" % me).encode(), "ok"),  # a library's word list may hold a word with the name in it
        "clean-latest": (real + b"local.host is the latest", "ok"),
        "name": (real + (" %s " % me).encode(), name),
        "name-other-case": (real + (";%s;" % me.swapcase()).encode(), name),
        "name-wide": (real + b"\x00" * (len(real) % 2) + wide("/%s/" % me), name),
        "name-wide-odd": (real + b"\x00" * (1 - len(real) % 2) + wide("/%s/" % me), name),
        "folder": (real + b"C:\\Users\\Somebody\\.cargo\\x.rs", folder),
        "folder-doubled": (real + b"c:\\\\uSERS\\\\Somebody", folder),
        "folder-forward": (real + b"C:/Users/Somebody/x", folder),
        "folder-wide": (real + b"\x00" * (len(real) % 2) + wide("D:\\users\\Somebody"), folder),
        "folder-wide-odd": (real + b"\x00" * (1 - len(real) % 2) + wide("D:/users/Somebody"), folder),
        "folder-built-from": (real + b"x:\\my work\\nightsung\\main.rs", folder),
        "test-name": (b"local.nightsung.test.phase-04\x00", "has a test name"),
        "test-name-too": (real + b"local.nightsung.test\x00", "has a test name"),
        "test-name-behind": (b"\x00local.musicdownloader.desktop.test\x00", "has a test name"),
        "no-name": (b"\x00local.something.desktop\x00", "doesn't have its real name"),
        "switch": (real + b"update_test_from.txt", "test switch"),
    }
    for case, (data, _wanted) in cases.items():
        (Path(root) / (case + ".exe")).write_bytes(b"MZ" + data)
    look = ("foreach ($f in Get-ChildItem *.exe) { try { & '%s' -File $f.FullName -Folders 'X:\\My Work\\Nightsung' -Names '%s'; $said = 'ok' } "
            "catch { $said = $_.Exception.Message }; $f.BaseName + '|' + $said }" % (str(script).replace("'", "''"), me))
    _code, out, err = powershell(look, root)
    said = dict(line.split("|", 1) for line in out.splitlines() if "|" in line)
    expect(sorted(said), sorted(cases), "the files it looked at (%s)" % err[:200])
    for case, (_data, wanted) in cases.items():
        expect(wanted in said[case], True, "%s: %r holds %r" % (case, said[case], wanted))
        expect(me.lower() in re.findall(r"[a-z0-9]+", said[case].lower()), False, "%s: the sentence itself tells the name" % case)


@check("Clean setup: the same look at any other packed file names that file, and an ordinary word that is also a user name doesn't stop it")
def _(root):
    if os.name != "nt":
        return
    script = str(Path(md.__file__).parent / "installer" / "check-window.ps1").replace("'", "''")
    cases = {                                                           # what is in it, the user names, what it says
        "clean.py": ("local.nightsung.test and update_test_from.txt", "Qwortle", "ok"),       # those two only count in the window program
        "empty.py": ("", "Qwortle", "ok"),
        "name.js": ("// made by qwortle", "Qwortle", "The file pages\\name.js holds the Windows user name"),
        "accent.js": ("// made by Jos\u00e9", "Jos\u00e9", "The file pages\\accent.js holds the Windows user name"),
        "qwortle.txt": ("", "Qwortle", "holds the Windows user name"),   # the file's own name
        "folder.md": ("Look in C:/Users/Somebody/Music", "Qwortle", "The file pages\\folder.md holds a folder of this PC"),
        "word.md": ("Every user has a home.", "User", "ok"),
        "word-folder.md": ("C:\\Users\\User\\x", "User", "holds a folder of this PC"),
    }
    look = ["function Say($file, $name) { try { & '%s' -File $file -PackedAs ('pages\\' + $file) -Names $name; $said = 'ok' } catch { $said = $_.Exception.Message }; $file + '|' + $said }" % script]
    for case, (text, name, _wanted) in cases.items():
        put(Path(root) / case, text)
        look.append("Say '%s' ('%s')" % (case, name.replace("\u00e9", "' + [char]0xe9 + '")))
    _code, out, err = powershell("\n".join(look), root)
    said = dict(line.split("|", 1) for line in out.splitlines() if "|" in line)
    expect(sorted(said), sorted(cases), "the files it looked at (%s)" % err[:200])
    for case, (_text, _name, wanted) in cases.items():
        expect(wanted in said[case], True, "%s: %r holds %r" % (case, said[case], wanted))


@check("Clean setup: when the build script stops, no earlier setup is left that looks like a new one")
def _(root):
    if os.name != "nt":
        return
    import shutil
    app = Path(root) / "app"
    (app / "installer").mkdir(parents=True)
    shutil.copy(Path(md.__file__).parent / "installer" / "build.ps1", app / "installer")
    put(app / "update_test_from.txt", "x")                              # stops it right after its first step, long before a build
    put(app / "installer" / "out" / "Nightsung-Setup-1.1.0.exe", "an earlier one")
    code, _out, err = powershell("& .\\installer\\build.ps1", app)
    expect((code != 0, "test switch" in " ".join(err.split())), (True, True), "stopped by the test switch (%s)" % err[:200])
    left = sorted(str(p.relative_to(app / "installer" / "out")) for p in (app / "installer" / "out").rglob("*") if p.is_file())
    expect((len(left), left[0].startswith("old\\Nightsung-Setup-1.1.0 (old, made ")), (1, True), "the earlier setup is kept, as an old one: %s" % left)


class BuildSandbox:
    """The real build script in a made-up app folder. Its cargo and Inno Setup are stand-ins: nothing is compiled or installed.
    The stand-in for cargo writes a made-up window program that ends in NEW, and does what "tricks" says (Python lines).
    The stand-in for Inno Setup makes a "setup" that is just a copy of the window program it was given."""
    MADE = """
using System; using System.IO; using System.Reflection;
[assembly: AssemblyFileVersion("1.1.0")]
class Made {
    const string Name = "local.musicdownloader.desktop";
    static int Main(string[] a) {
        if (a.Length < 2) { Console.Write(Name); return 0; }
        string here = Path.GetDirectoryName(a[1]);
        Directory.CreateDirectory(Path.Combine(here, "out"));
        File.Copy(Path.Combine(here, @"stage\\Nightsung.exe"), Path.Combine(here, @"out\\Nightsung-Setup-" + a[0].Split('=')[1] + ".exe"), true);
        return 0;
    }
}"""
    CARGO = """
import json, os, shutil, subprocess, sys
from pathlib import Path
top, app = Path(sys.argv[1]), Path(sys.argv[1]) / "app"
target = Path(sys.argv[sys.argv.index("--target-dir") + 1])
git = lambda *a: subprocess.run(["git", "-C", str(app), "-c", "user.name=x", "-c", "user.email=x@localhost"] + list(a), check=True, capture_output=True)
(top / "cargo-saw.json").write_text(json.dumps({"left": sorted(p.name for p in target.iterdir()) if target.is_dir() else [], "env": dict(os.environ)}))
place = target / "release"
exec((top / "tricks.txt").read_text())
place.mkdir(parents=True, exist_ok=True)
(place / "Nightsung.exe").write_bytes((top / "made.exe").read_bytes() + b"NEW")
"""

    def __init__(self, root, installer=None):
        import shutil
        import subprocess
        self.top, here = Path(root), Path(md.__file__).parent
        self.app, self.local, self.away = self.top / "app", self.top / "local", self.top / "away"
        self.build = self.local / "nightsung-build"
        inno = self.top / "programs" / "Inno Setup 6"
        for folder in (self.app / "installer", self.app / "desktop" / "splash", self.local, self.away, inno, self.top / "bin"):
            folder.mkdir(parents=True)
        for name in ("build.ps1", "check-window.ps1", "nightsung.iss"):
            shutil.copy((installer or here / "installer") / name, self.app / "installer")
        shutil.copy(here / ".gitignore", self.app)                      # the real one: it hides more than one thinks
        put(self.app / "version.txt", "1.1.0")
        put(self.app / "README.md", "Nightsung")
        put(self.app / "desktop" / "splash" / "index.html", "<p>One moment</p>")
        put(self.top / "cargo.py", self.CARGO)
        put(self.top / "bin" / "cargo.cmd", '@"%s" -I "%s" "%s" %%*\r\n' % (sys.executable, self.top / "cargo.py", self.top))
        put(self.top / "gitconfig", "")
        self.env = dict(os.environ, PATH=str(self.top / "bin") + os.pathsep + os.environ["PATH"], LOCALAPPDATA=str(self.local),
                        GIT_CONFIG_GLOBAL=str(self.top / "gitconfig"), GIT_CONFIG_NOSYSTEM="1", CARGO_BUILD_TARGET="another-pc")
        self.env["ProgramFiles(x86)"] = str(self.top / "programs")
        _code, _out, err = powershell("Add-Type -OutputAssembly made.exe -OutputType ConsoleApplication -TypeDefinition @'\n%s\n'@" % self.MADE.strip(), self.top)
        self.made = (self.top / "made.exe").read_bytes() if (self.top / "made.exe").exists() else expect(err[:300], "", "the made-up program")
        shutil.copy(self.top / "made.exe", inno / "ISCC.exe")
        self.git = lambda *a: subprocess.run(["git", "-C", str(self.app), "-c", "user.name=x", "-c", "user.email=x@localhost"] + list(a),
                                             env=self.env, check=True, capture_output=True, text=True, creationflags=0x08000000).stdout
        self.git("init", "-q")
        self.save()

    def save(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    def run(self, tricks="", names="Qwortle"):
        """What the script says when it stops ("" when it goes well), and what is in the setup it made (None without one)."""
        put(self.top / "tricks.txt", tricks)
        (self.top / "cargo-saw.json").unlink(missing_ok=True)
        _code, out, _err = powershell("try { & .\\installer\\build.ps1 -Names '%s' | Out-Null; 'SAID|' } catch { 'SAID|' + $_.Exception.Message }" % names, self.app, self.env)
        setup = self.app / "installer" / "out" / "Nightsung-Setup-1.1.0.exe"
        said = out.split("SAID|", 1)[1].strip() if "SAID|" in out else "no answer: " + out[:300]
        return said, setup.read_bytes().replace(self.made, b"") if setup.exists() else None

    def cargo_saw(self):
        import json
        return json.loads((self.top / "cargo-saw.json").read_text()) if (self.top / "cargo-saw.json").exists() else None


@check("Clean setup: the build script starts with an empty folder of its own, packs only the window program it just built, and never goes through a link")
def _(root):
    if os.name != "nt" or not shutil_which("git"):
        return
    box = BuildSandbox(root)
    old = box.app / "desktop" / "target" / "release" / "Nightsung.exe"
    put(old, "")
    old.write_bytes(box.made + b"OLD")                                  # an earlier build in the app folder, and one in the build folder
    put(box.build / "release" / "Nightsung.exe", "x")
    put(box.build / "planted.txt", "x")
    put(box.away / "keep.txt", "x")
    expect(powershell("New-Item -ItemType Junction -Path '%s' -Value '%s' | Out-Null" % (box.build / "link", box.away), root)[0], 0, "a link in the build folder")
    expect(box.run(), ("", b"NEW"), "a good build: what it said, and what is in the setup")
    import zipfile
    with zipfile.ZipFile(box.app / "installer" / "out" / "Nightsung-1.1.0.zip") as z:
        inside = {n: z.read(n) for n in z.namelist()}
        born = time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(box.git("log", "-1", "--format=%ct"))))
        expect({"%d-%02d-%02d %02d:%02d" % i.date_time[:5] for i in z.infolist()}, {born}, "the times in the zip: the commit's, in UTC")
    expect(sorted(inside), ["Nightsung/Nightsung.exe", "Nightsung/README.md", "Nightsung/Start here.txt", "Nightsung/version.txt"], "what's in the zip")
    expect((inside["Nightsung/Nightsung.exe"][-3:], b"Double-click Nightsung" in inside["Nightsung/Start here.txt"]), (b"NEW", True), "the same window program, and how to start")
    saw = box.cargo_saw()
    expect((saw["left"], "CARGO_BUILD_TARGET" in saw["env"], saw["env"]["CARGO_BUILD_BUILD_DIR"]), ([], False, str(box.build)), "what cargo found")
    flags = saw["env"]["CARGO_ENCODED_RUSTFLAGS"].split("\x1f")
    expect([f for f in flags if f == "--remap-path-prefix=%s=/zzbuild" % box.build], flags[-2:-1], "the build folder's own neutral name, as one of the last")
    expect([f.rsplit("=", 1)[1] for f in flags[::2]], ["/zzhome", "/zzcargo", "/zzapp", "/zzbuild"], "the neutral names")
    expect(((box.away / "keep.txt").exists(), box.build.exists()), (True, False), "what the link points to is kept, and the build folder is gone afterwards")
    said, setup = box.run("subprocess.Popen([sys.executable, '-c', 'import os, time\\nfor _ in range(600): os.path.exists(%r) or time.sleep(0.1)' % str(top / 'stop')], cwd=target, creationflags=0x08000000)")
    expect((said, setup, box.build.exists()), ("", b"NEW", True), "a good setup, and a build folder that another program keeps busy")
    put(box.top / "stop", "")
    for _ in range(100):                                                # until that program is done
        powershell("Remove-Item -Recurse -Force -ErrorAction SilentlyContinue '%s'" % box.build, root)
        if not box.build.exists():
            break
        time.sleep(0.3)
    said, setup = box.run("place = target / 'another-pc' / 'release'")
    expect(("isn't in the usual place" in said, setup), (True, None), "a program that isn't where it should be: %r" % said)
    expect(old.read_bytes()[-3:], b"OLD", "the earlier program in the app folder is left alone")
    powershell("Remove-Item -Recurse -Force '%s'; New-Item -ItemType Junction -Path '%s' -Value '%s'" % (box.build, box.build, box.away), root)
    said, setup = box.run()
    expect(("is a link to another place" in said, setup, (box.away / "keep.txt").exists()), (True, None, True), "the build folder itself is a link: %r" % said)


@check("Clean setup: the build script stops for a file git hides, a change or a commit during the build, and a private word in any packed file")
def _(root):
    if os.name != "nt" or not shutil_which("git"):
        return
    box = BuildSandbox(root)
    hidden = box.app / "desktop" / "splash" / "notes.json"
    merged = box.app / "desktop" / "tauri.windows.conf.json"
    for file in (hidden, merged):                                       # there before the build: cargo isn't even started
        put(file, "{}")
        said, setup = box.run()
        expect((file.name in said, setup, box.cargo_saw()), (True, None, None), "%s before the build: %r" % (file.name, said))
        file.unlink()
        said, setup = box.run("(app / 'desktop' / %r).write_text('{}')" % str(file.relative_to(box.app / "desktop")))
        expect((file.name in said, setup), (True, None), "%s during the build: %r" % (file.name, said))
        file.unlink()
    said, setup = box.run("(app / 'README.md').write_text('changed')")
    expect(("aren't committed" in said, setup), (True, None), "a change during the build: %r" % said)
    box.git("checkout", "--", ".")
    said, setup = box.run("(app / 'README.md').write_text('changed'); git('commit', '-q', '-a', '-m', 'y')")
    expect(("There is a new commit" in said, setup), (True, None), "a commit during the build: %r" % said)
    put(box.top / "gitconfig", "[status]\n\tshowUntrackedFiles = no\n")   # a setting some people have
    put(box.app / "desktop" / "splash" / "new.txt", "x")
    said, setup = box.run()
    expect(("aren't committed" in said and "new.txt" in said, setup), (True, None), "a file git doesn't know, with that setting: %r" % said)
    (box.app / "desktop" / "splash" / "new.txt").unlink()
    for text, wanted in (("Thanks to qwortle!", "The file README.md holds the Windows user name"), ("See D:\\Users\\Somebody\\x", "The file README.md holds a folder of this PC")):
        put(box.app / "README.md", text)
        box.save()
        said, setup = box.run()
        expect((wanted in said, setup), (True, None), "%r in a packed file: %r" % (text, said))
    expect(box.run(names="Somebody Else")[1], None, "a user folder stops it, whatever the name")
    put(box.app / "README.md", "Nightsung")
    box.save()
    expect(box.run(), ("", b"NEW"), "with all of that gone, it works")


@check("Clean setup: the build script builds the window program itself, with neutral folder names, and looks inside the file it packs")
def _(root):
    installer = Path(md.__file__).parent / "installer"
    build = (installer / "build.ps1").read_text(encoding="utf-8")
    for what in ("--remap-path-prefix=", "CARGO_ENCODED_RUSTFLAGS", "--locked", "tauri/custom-protocol", "TAURI_CONFIG"):
        expect(what in build, True, "build.ps1 has " + what)
    steps = [build.index(s) for s in ("Move-Item", "cargo build --release", "Copy-Item $window $dest", "& $look -File (Join-Path $dest", "& $look -File $file.FullName", "& $iscc")]
    expect(steps, sorted(steps), "the order: old setups away, build, copy, look inside the copy and the other files, make the setup")
    expect("\nTimeStampsInUTC=yes\n" in (installer / "nightsung.iss").read_text(encoding="utf-8-sig"), True, "the setup's file times don't tell the time zone")


@check("What the pages say is so: the starting choices, what the AI helper gets, and the phone's connection")
def _(root):
    import json
    here = Path(md.__file__).parent
    page = {n: (here / n).read_text(encoding="utf-8") for n in ("index.html", "more.js", "latest.js", "library.js", "sonora.js", "README.md")}
    normal = json.loads(re.sub(r"(\w+):", r'"\1":', re.search(r"const NORMAL = (\{.*?\});", page["index.html"], re.S).group(1)))
    expect(normal, {name: md.OPTIONS[name][0] for name in normal}, "the page's starting values are the app's own")
    start = {name: md.OPTIONS[name][0] for name in ("auto_sort", "ask_first", "auto_retry", "auto_compare", "auto_get")}
    expect(start, {"auto_sort": True, "ask_first": False, "auto_retry": True, "auto_compare": False, "auto_get": False}, "what the sentence for the starting choices says")
    expect([n for n in page if "song names and lyrics are sent" in page[n]], [], "the helper gets more than names and lyrics")
    expect(md.OPTIONS["watch_videos"][0], False, "stills from a video go along only when that's switched on")
    expect([n for n in ("latest.js", "README.md") if "Use this only on Wi-Fi you trust. The connection isn't encrypted." not in page[n]], [], "the phone page's warning")


# ---- what the whole-app check found ----------------------------------------

def made_up_mp3(path, frames=300):
    """A made-up song: a title and nothing to spare behind it, so writing more into it has to move all of its sound. Returns the sound."""
    from mutagen.id3 import ID3, TIT2
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sound = b"".join(b"\xff\xfb\x90\x00" + i.to_bytes(4, "big") + bytes([i % 251]) * 409 for i in range(frames))
    path.write_bytes(sound)
    tag = ID3()
    tag.add(TIT2(encoding=3, text=["Song"]))
    tag.save(str(path), padding=lambda info: 0)
    expect(sound_of(path) == sound, True, "the made-up song")
    return sound


def sound_of(path):
    """What's in an mp3 behind its details."""
    raw = Path(path).read_bytes()
    size = 0
    if raw[:3] == b"ID3":
        for b in raw[6:10]:
            size = size << 7 | b
        size += 10
    return raw[size:]


def word_keeper(root):
    """The part of the app that keeps words inside songs, on its own."""
    import extras

    class Keeper:
        keep_words, _write_words = extras.Extras.keep_words, extras.Extras._write_words

        def __init__(self):
            self.lock = threading.RLock()
            self.words_waiting, self.words_state, self.played, self.words_have, self.words_none, self.words_shift, self.playing = {}, {}, {}, set(), {}, {}, ""
            self.book = types.SimpleNamespace(path=lambda f: Path(root) / f if (Path(root) / f).is_file() else None)
            self.rules = types.SimpleNamespace(protected=lambda: lambda f: False)

        def _save_words_list(self):
            pass
    return Keeper()


@check("One writer at a time: two threads that keep a song's words at the same moment leave its sound as it was")
def _(root):
    keeper = word_keeper(root)
    plain = "\n".join("line %d of made-up words" % i for i in range(60))
    synced = "\n".join("[%02d:%02d.00]line %d of made-up words" % (i // 20, i * 3 % 60, i) for i in range(60))
    hurt = []
    for n in range(25):
        song = Path(root) / ("s%d.mp3" % n)
        sound = made_up_mp3(song, 2500)
        go = threading.Barrier(3)

        def write(what, *args):
            go.wait()
            for _ in range(3):
                what(*args)
        both = [threading.Thread(target=write, args=(keeper.keep_words, song.name, synced, plain, None)),
                threading.Thread(target=write, args=(keeper._write_words,)), threading.Thread(target=write, args=(keeper._write_words,))]
        [t.start() for t in both]
        [t.join(30) for t in both]
        if sound_of(song) != sound:
            hurt.append(n)
        expect(keeper.words_waiting, {}, "words still waiting")
    expect(hurt, [], "songs whose sound changed")


@check("One writer at a time: words that arrive while a song is being written to aren't lost")
def _(root):
    import tagger
    keeper = word_keeper(root)
    made_up_mp3(Path(root) / "a.mp3")
    real, wrote = tagger.set_words, []

    def slow(path, synced, plain, replace=False):
        wrote.append(plain)
        if len(wrote) == 1:                      # just then, better words come in
            keeper.words_waiting["a.mp3"] = ("", "second", True)
    tagger.set_words = slow
    try:
        keeper.keep_words("a.mp3", "", "first", True)
        keeper._write_words()
    finally:
        tagger.set_words = real
    expect((wrote, keeper.words_waiting), (["first", "second"], {}), "what was written, and what still waits")


@check("One writer at a time: words, details, covers and titles all wait for each other")
def _(root):
    import cleanup
    import mutagen
    import tagger
    song = Path(root) / "a.mp3"
    made_up_mp3(song)
    inside, most, count = [0], [0], threading.Lock()
    real = mutagen.File

    def counted(*a, **k):                        # how many are at work in a song at once
        with count:
            inside[0] += 1
            most[0] = max(most[0], inside[0])
        time.sleep(0.03)
        try:
            return real(*a, **k)
        finally:
            with count:
                inside[0] -= 1
    jobs = [lambda: tagger.write(song, {"genre": "Pop"}), lambda: tagger.set_words(song, "", "words"),
            lambda: tagger.set_cover(song, b"\x89PNG made up"), lambda: cleanup._set_title(song, "Song", "Better")]
    mutagen.File = counted
    try:
        both = [threading.Thread(target=j) for j in jobs]
        [t.start() for t in both]
        [t.join(30) for t in both]
    finally:
        mutagen.File = real
    expect(most[0], 1, "the most writers in one song at once")
    got = tagger.read(song)
    expect((got["title"], got["genre"], tagger.lyrics(song), tagger.cover(song)[1]), ("Better", "Pop", "words", b"\x89PNG made up"), "all four are in the song")


def app_files(root):
    """An app on made-up files of its own: a fresh start each time it's called, like closing the app and opening it again."""
    md.SETTINGS_FILE = Path(root) / "settings.json"
    return md.App()


@contextlib.contextmanager
def own_settings():
    """The app's own settings file is put back afterwards, whatever a check did."""
    import keep
    was = md.SETTINGS_FILE
    keep.news()
    try:
        yield
    finally:
        md.SETTINGS_FILE = was
        keep.news()


@check("Kept safe: playlists, settings and the undo list come back from the last good copy, the bad file stays, and the person hears it once")
def _(root):
    import keep
    with own_settings():
        app = app_files(root)
        expect((keep.news(), app.settings["format"]), ("", "mp3"), "a first start, with no files at all, says nothing")
        app.set_format("m4a")
        app.book.lists = [{"id": "p1", "name": "Mine", "files": ["a.mp3"]}]
        app.book.save_lists()
        app.failed.update([({"id": "x1", "title": "Gone"}, "no copy", "")], [])
        app.cleanup._remember([{"when": "now", "root": str(root), "changes": [{"file": "a.mp3", "was": "A", "now": "B"}]}])
        names = ("playlists.json", "settings.json", "failed_songs.json", "cleanup_log.json")
        for name in names:                           # what a power cut leaves: the right size, and nothing but zeros
            file = Path(root) / name
            file.write_bytes(bytes(file.stat().st_size))
        app = app_files(root)
        expect([p["name"] for p in app.book.lists], ["Mine"], "the playlists")
        expect((app.settings["format"], [s["title"] for s in app.failed.songs.values()], app.cleanup.undo_count()), ("m4a", ["Gone"], 1), "the settings, the failed songs and what can be undone")
        for name in names:
            expect(set((Path(root) / (name + ".bad")).read_bytes()), {0}, "the bad " + name + " is kept")
            expect(keep.read(Path(root) / name, (dict, list)) is not None, True, name + " is a good file again")
        said = keep.news()
        expect(said, "Nightsung couldn't read your settings, the songs that failed, your playlists and the changes you can undo, so it used the last good copy.", "what the person hears")
        expect(keep.news(), "", "...once")
        app_files(root)
        expect(keep.news(), "", "the next start is a normal one")


@check("Kept safe: files from version 1.0.0 have no copy yet, so they get one; damaged ones are kept and never taken for empty")
def _(root):
    import keep
    with own_settings():
        put(Path(root) / "playlists.json", json.dumps({"lists": [{"id": "p1", "name": "Old", "files": []}]}))
        put(Path(root) / "settings.json", json.dumps({"format": "m4a", "save_folder": str(Path(root) / "Music")}))
        put(Path(root) / "likes.json", "{\"files\": [\"a.mp")             # cut off halfway, and no copy
        app = app_files(root)
        expect(([p["name"] for p in app.book.lists], app.settings["format"]), (["Old"], "m4a"), "what 1.0.0 saved")
        expect(json.loads((Path(root) / "playlists.json.bak").read_text(encoding="utf-8"))["lists"][0]["name"], "Old", "the copy, made at the first start")
        expect((Path(root) / "likes.json.bad").read_text(encoding="utf-8"), "{\"files\": [\"a.mp", "the damaged file without a copy is kept")
        expect(keep.news(), "Nightsung couldn't read your liked songs and there was no good copy, so that starts empty; what was there is kept in the app "
                            "folder, with a name that ends in .bad.", "what the person hears")
        for end in ("", ".bak"):                                          # both of them damaged
            put(Path(root) / ("playlists.json" + end), "not json " + end)
        app = app_files(root)
        expect(app.book.lists, [], "nothing good was left")
        app.book.lists = [{"id": "p2", "name": "New", "files": []}]
        app.book.save_lists()
        expect([(Path(root) / n).read_text(encoding="utf-8") for n in ("playlists.json.bad", "playlists.json.bak.bad")], ["not json ", "not json .bak"], "both are kept")
        expect([p["name"] for p in app_files(root).book.lists], ["New"], "saving goes on as always")


@check("Kept safe: a file that's there but locked isn't taken for an empty one and isn't written over")
def _(root):
    import keep
    file = put(Path(root) / "playlists.json", json.dumps({"lists": ["mine"]}))
    was, keep.WAITS = keep.WAITS, (0.01, 0.01)
    real = Path.read_bytes

    def locked(path):
        if path == file:
            raise PermissionError(13, "in use")
        return real(path)
    Path.read_bytes = locked
    try:
        with own_settings():
            expect(org.Organizer._load(file), {}, "what can be read")
            expect("your playlists" in keep.news(), True, "the person hears it")
            rename, os.rename = os.rename, lambda *a: (_ for _ in ()).throw(PermissionError(13, "in use"))
            try:
                org.Organizer._write(file, {"lists": []})
            finally:
                os.rename = rename
            expect(json.loads(real(file)), {"lists": ["mine"]}, "still locked: nothing is written over it")
            org.Organizer._write(file, {"lists": ["new"]})
            expect((json.loads(real(file)), json.loads(real(file.with_name("playlists.json.bad")))), ({"lists": ["new"]}, {"lists": ["mine"]}), "free again: set aside, then saved")
    finally:
        Path.read_bytes, keep.WAITS = real, was


@check("Kept safe: many threads that save the same file at once leave a whole file, and nothing is swapped in before it's on the disk")
def _(root):
    import keep
    file, order, bad = Path(root) / "settings.json", [], []
    sync, swap = os.fsync, os.replace
    os.fsync = lambda fd: (order.append("sync"), sync(fd))[1]
    os.replace = lambda a, b: (order.append("swap"), swap(a, b))[1]
    try:
        keep.write(file, {"n": 0})
    finally:
        os.fsync, os.replace = sync, swap
    expect(order, ["sync", "swap", "sync", "swap"], "first on the disk, then in place: the file, then its copy")

    def save(n):
        for i in range(8):
            try:
                keep.write(file, {"n": n, "text": "x" * (n * 9000)})
                if keep.read(file)["n"] not in range(6):
                    bad.append("strange")
            except Exception as exc:
                bad.append(repr(exc))
    both = [threading.Thread(target=save, args=(n,)) for n in range(6)]
    [t.start() for t in both]
    [t.join(60) for t in both]
    expect((bad, sorted(p.name for p in Path(root).iterdir())), ([], ["settings.json", "settings.json.bak"]), "what went wrong, and what's in the folder")


@check("A drive that's gone: making a folder on it stops at once, and everything that files a song says so")
def _(root):
    import cleanup
    import swapper
    letter = next(c for c in "QRTUVWXY" if not os.path.exists(c + ":\\"))      # one that doesn't exist on this PC
    gone, looked, real = Path(letter + ":\\Music\\Nova\\One Night"), [0], Path.exists

    def counted(self, **k):
        looked[0] += 1
        if looked[0] > 500:
            raise AssertionError("it keeps looking for a drive that isn't there")
        return real(self, **k)
    Path.exists = counted
    try:
        try:
            ls.Library._make_folder(gone)
            raise AssertionError("no error")
        except OSError as exc:
            expect(ls.plain_reason(exc), "the drive it goes to can't be found", "the reason")
        expect(looked[0] <= 4, True, "how often it looked")
        song = put(Path(root) / "a.mp3")
        lib = ls.Library(gone.parent.parent, release_type=lambda a, r: None, tries=1, pause=0)
        got = lib.file_song(lib.incoming / "Nova" / "1" / "One Night" / "01 - Song.mp3")
        expect((got.kind, got.reason), ("stuck", "the drive it goes to can't be found"), "filing a song")
        expect(ls.Library(gone).set_aside(song), False, "putting a half-finished one aside")
        for what, args, kind in ((cleanup._rename, (gone, "a.mp3", "Nova/a.mp3"), OSError), (swapper.put_away, (gone, gone / "a.mp3"), swapper.CantSwap)):
            has, swapper.songbook._has_bin = swapper.songbook._has_bin, lambda p: False
            try:
                what(*args)
                raise AssertionError("no error from " + what.__name__)
            except kind:
                pass
            finally:
                swapper.songbook._has_bin = has
    finally:
        Path.exists = real


def two_versions(root):
    """A made-up app in its version 1, and version 2 fetched and waiting. Each file only fits the others of its own version."""
    app, new, real = Path(root) / "app", Path(root) / "app" / ".update" / "v2.0.0", Path(md.__file__).parent / "_finish_update.py"
    hook = "import _finish_update\n_finish_update.at_start()\n" if real.is_file() else ""
    main = ("if __name__ == '__main__':\n    " + hook.replace("\n_", "\n    _") if hook else "") + """
import activity, zeta, sys
from pathlib import Path
here = Path(__file__).parent
if {activity.V, zeta.V} != {V}: sys.exit("a mix: it can't start")
(here / "ran.txt").open("a").write("%s %s|" % (V, " ".join(sys.argv[1:])))
"""
    for folder, v in ((app, 1), (new, 2)):
        files = {"activity.css": "", "activity.py": hook, "music_downloader.py": main.replace("{V}", "{%d}" % v), "page.js": "", "sub/deep.txt": "", "zeta.py": ""}
        if v == 2:
            files.update({"brand_new.py": "", "activity.py": hook + "import brand_new\n"})
        if hook:
            files["_finish_update.py"] = real.read_text(encoding="utf-8")
        for name, text in files.items():
            put(folder / name, ("V = %d\n" % v if name.endswith(".py") else "%d" % v) + text)
        put(folder / "version.txt", "%d.%d.0" % (v, v == 1))
    put(new / ".ready", "v2.0.0")
    for name in ("settings.json", "playlists.json"):
        put(app / name, "mine")
    return app, new


def which_version(app):
    """1 or 2 when every file of the made-up app is of that version, else what it's a mix of."""
    found = {}
    for path in sorted(app.rglob("*")):
        rel = path.relative_to(app).as_posix()
        if path.is_file() and not rel.startswith((".update", "__pycache__")) and rel not in ("ran.txt", "music_downloader.log", "update_failed.json"):
            text = path.read_text(encoding="utf-8")
            found[rel] = "mine" if text == "mine" else "left over" if rel.endswith(".tmp") else int(re.search(r"\d", text).group())
    mine = [found.pop(n, None) for n in ("settings.json", "playlists.json")]
    one = set(found.values())
    return one.pop() if len(one) == 1 and mine == ["mine"] * 2 and ("brand_new.py" in found) == (found["version.txt"] == 2) else (found, mine)


OLD_APPLY = """
def put_in(app, stage, where):                       # how version 1.0.0 did it: one after the other, version.txt just where its name puts it
    for path in sorted(where.rglob("*")):
        if path.is_file() and path.name != ".ready":
            dest = app / path.relative_to(where)
            if not dest.is_file() or dest.read_bytes() != path.read_bytes():
                dest.parent.mkdir(exist_ok=True)
                shutil.copyfile(path, dest.with_name(dest.name + ".tmp"))
                os.replace(dest.with_name(dest.name + ".tmp"), dest)
"""


def cut_off(apps, how):
    """In each app the update goes in, and the program is killed at its n-th swap, as in a power cut."""
    import subprocess
    code = """
import os, shutil, sys
from pathlib import Path
real, left = os.replace, [int(sys.argv[2])]
def replace(a, b):
    if not left[0]: os._exit(7)
    left[0] -= 1; real(a, b)
app = Path(sys.argv[1])
%s
os.replace = replace
put_in(app, app / ".update", app / ".update" / "v2.0.0")
""" % how
    jobs = [subprocess.Popen([sys.executable, "-B", "-c", code, str(app), str(n)], cwd=str(app.parent)) for n, app in enumerate(apps)]
    return [j.wait() for j in jobs]


def open_all(apps, *words):
    import subprocess
    jobs = [subprocess.Popen([sys.executable, "-B", str(app / "music_downloader.py"), *words], cwd=str(app), stderr=subprocess.DEVNULL) for app in apps]
    return [j.wait() for j in jobs]


@check("All or nothing: with one file locked, an update leaves the app as it was; when the lock goes in time, all of it goes in")
def _(root):
    import _winapi
    import updater
    app, new = two_versions(root)
    saved = {n: getattr(updater, n) for n in ("APP_DIR", "STAGE", "VERSION_FILE")}
    updater.APP_DIR, updater.STAGE, updater.VERSION_FILE = app, app / ".update", app / "version.txt"
    ways = getattr(updater, "_finish_update", updater)
    patience = getattr(ways, "PATIENCE", 0)
    lock = lambda name: _winapi.CreateFile(str(app / name), 0x80000000, 1, 0, 3, 0, 0)       # read by another program, which lets no one swap it
    try:
        ways.PATIENCE = 0.5
        for name in ("page.js", "zeta.py", "version.txt", "activity.css"):
            held = lock(name)
            try:
                updater.Updater.apply(new)
                raise AssertionError("no error with %s locked" % name)
            except OSError:
                pass
            finally:
                _winapi.CloseHandle(held)
            expect(which_version(app), 1, "the app after an update with %s locked" % name)
            expect(((new / "zeta.py").is_file(), (app / ".update" / "going.json").exists()), (True, False), "the new version still waits, and nothing is left to finish")
        ways.PATIENCE = 8
        held = lock("page.js")
        threading.Timer(0.6, _winapi.CloseHandle, (held,)).start()
        expect((updater.Updater.apply(new) > 5, which_version(app), (app / ".update").exists()), (True, 2, False), "with a lock that goes after a moment")
    finally:
        ways.PATIENCE = patience
        for n, v in saved.items():
            setattr(updater, n, v)


@check("All or nothing: after a power cut at any moment of an update, the next start finishes it before it loads anything else")
def _(root):
    here = Path(md.__file__).parent / "_finish_update.py"
    how = "import importlib.util as u; s = u.spec_from_file_location('f', %r); f = u.module_from_spec(s); s.loader.exec_module(f); put_in = f.put_in" % str(here)
    apps = [two_versions(Path(root) / str(n))[0] for n in range(11)]
    ends = cut_off(apps, how if here.is_file() else OLD_APPLY)
    expect((ends[0], ends[-1], ends.count(7) >= 8), (7, 0, True), "cut off at each file, and the last one not at all")
    mixes = [which_version(a) for a in apps]
    expect(sum(1 for m in mixes if m not in (1, 2)) >= 7, True, "most of them are a mix now")
    expect(open_all(apps, "--quiet"), [0] * len(apps), "how each app ended at the next start")
    expect([which_version(a) for a in apps], [2] * len(apps), "the version of every file")
    expect({(a / "ran.txt").read_text() for a in apps}, {"2 --quiet|"}, "it ran once, as the new version, and as it was asked to")
    expect([p.name for a in apps for p in (a / ".update").glob("*") if p.name in ("going.json", ".old")], [], "nothing left to finish")
    open_all(apps[:2])
    expect((apps[0] / "ran.txt").read_text(), "2 --quiet|2 |", "the start after that is a normal one")


@check("All or nothing: an update that version 1.0.0 couldn't finish is finished at the next start")
def _(root):
    apps = [two_versions(Path(root) / str(n))[0] for n in range(11)]
    for app in apps:                                 # 1.0.0 knows nothing of this
        (app / "_finish_update.py").unlink(missing_ok=True)
        put(app / "version.txt", "1.0.0")
        for name in ("activity.py", "music_downloader.py"):
            text = (app / name).read_text()
            put(app / name, text.replace("if __name__ == '__main__':", "if 0:").replace("import _finish_update\n", "").replace("_finish_update.at_start()", "pass"))
    ends = cut_off(apps, OLD_APPLY)
    expect((ends[0], ends[-1], ends.count(7) >= 8), (7, 0, True), "cut off at each file, and the last one not at all")
    put(apps[6] / "zeta.py.tmp", "\0" * 40)          # not yet on the disk when the power went
    expect(open_all(apps), [0] * len(apps), "how each app ended at the next start")
    got = [(a / "version.txt").read_text()[0] for a in apps]
    expect(got, ["1", "1", "1"] + ["2"] * (len(apps) - 3), "the version: as it was while nothing that runs was swapped yet, else the new one")
    expect([which_version(a) for a in apps[3:]], [2] * len(apps[3:]), "the version of every file")
    app, new = two_versions(Path(root) / "waiting")  # nothing was cut off here: the new version waits until it's asked for
    expect((open_all([app]), which_version(app), (new / ".ready").exists()), ([0], 1, True), "a start while a new version waits")


@check("All or nothing: a start that can't finish an update puts it back, and never touches what the setup has put in since")
def _(root):
    import subprocess
    import _finish_update as f
    here = str(Path(f.__file__))
    how = "import importlib.util as u; s = u.spec_from_file_location('f', %r); f = u.module_from_spec(s); s.loader.exec_module(f); put_in = f.put_in" % here
    apps = [two_versions(Path(root) / str(n))[0] for n in range(6)]
    code = [a / ".update" / "v2.0.0" / "zeta.py" for a in apps]
    cut_off(apps, how)
    gone, setup, both = apps[3], apps[4], apps[5]
    code[3].write_text("damaged")                    # the new version isn't whole any more, nor its copy beside the old file: back to the old one
    for app in (gone, both):
        (app / "zeta.py.tmp").unlink()
    for path in two_versions(Path(root) / "x")[1].rglob("*"):        # the setup of a version 3 was run over it
        if path.is_file() and path.name != ".ready":
            put(setup / path.relative_to(Path(root) / "x" / "app" / ".update" / "v2.0.0"), path.read_text(encoding="utf-8").replace("V = 2", "V = 3").replace("{2}", "{3}"))
    put(setup / "version.txt", "3.0.0")
    code[5].write_text("damaged")                    # neither the new nor the old one is whole
    (both / ".update" / ".old" / "activity.css").unlink()
    expect(open_all([gone, setup])[:2], [0, 0], "how they ended")
    expect((which_version(gone), (gone / "ran.txt").read_text()), (1, "1 |"), "put back, and it runs as the old version")
    expect((gone / "update_failed.json").exists(), True, "the app will tell the person that the update isn't in")
    expect(((setup / "ran.txt").read_text(), (setup / "zeta.py").read_text()[:5]), ("3 |", "V = 3"), "the setup's version stays as it is")
    was = {p: p.read_bytes() for p in both.glob("*.*") if p.is_file() and p.suffix not in (".tmp", ".log")}
    open_all([both])
    expect({p: p.read_bytes() for p in was}, was, "a hopeless one is left as it is")
    expect([(a / ".update" / "going.json").exists() for a in (gone, setup, both)], [False] * 3, "none is tried for ever")

    order, wait = [], threading.Event()              # a second start waits while the first one is still putting it in

    def first():
        with f._Alone(gone):
            wait.set()
            time.sleep(0.5)
            order.append("first")
    t = threading.Thread(target=first)
    t.start()
    wait.wait(5)
    with f._Alone(gone) as ok:
        order.append("second")
    t.join()
    expect((ok, order), (True, ["first", "second"]), "one after the other")


@check("Whole or as it was: a cut while a song is being written to never leaves half a song")
def _(root):
    import subprocess
    import tagger
    cut = ("import builtins, io, os, sys\n"
           "sys.path.insert(0, sys.argv[1])\n"
           "import tagger\n"
           "left, real = [int(sys.argv[3])], builtins.open\n"
           "class Cut(io.BufferedRandom):\n"
           "    def write(self, data):\n"
           "        left[0] -= 1\n"
           "        if left[0] == 0:\n"
           "            self.flush()\n"
           "            os._exit(7)\n"
           "        return super().write(data)\n"
           "def cutting(path, mode='r', *a, **k):\n"
           "    return Cut(io.FileIO(path, 'rb+')) if mode == 'rb+' else real(path, mode, *a, **k)\n"
           "builtins.open = cutting\n"
           "tagger.set_words(sys.argv[2], '', 'a line of made-up words\\n' * 900)\n")
    sounds, jobs = {}, []
    for n in (1, 2, 3, 999999):
        song = Path(root) / ("s%d.mp3" % n)
        sounds[song] = made_up_mp3(song, 6000)
        jobs.append(subprocess.Popen([sys.executable, "-B", "-c", cut, str(Path(md.__file__).parent), str(song), str(n)], creationflags=0x08000000))
    expect([j.wait(60) for j in jobs], [7, 7, 7, 0], "three were cut, one wasn't")
    expect([p.name for p in sounds if sound_of(p) != sounds[p]], [], "songs whose sound changed")
    expect([tagger.read(p)["title"] for p in sounds], ["Song"] * 4, "their titles")
    for song in sounds:                          # the next change goes as always, and clears up what the cut left
        tagger.set_words(song, "", "words", True)
        expect((tagger.lyrics(song), sound_of(song) == sounds[song]), ("words", True), song.name + " afterwards")
    expect(sorted(p.name for p in Path(root).iterdir()), sorted(p.name for p in sounds), "what's in the folder")


@check("Whole or as it was: a changed song keeps the date it came in, its rights and what else Windows knows of it")
def _(root):
    import cleanup
    import tagger
    song, other = Path(root) / "a.mp3", Path(root) / "b.mp3"
    sound = made_up_mp3(song)
    made_up_mp3(other)
    ask = "$f = Get-Item -Force a.mp3; $f.CreationTimeUtc.ToString('s'); [string]$f.Attributes; (Get-Acl a.mp3).Sddl"
    put(str(song) + ":note", "made up")
    powershell("$f = Get-Item a.mp3; $f.CreationTimeUtc = '2001-02-03T04:05:06Z'; $f.Attributes = 'Hidden, Archive'; "
               "icacls a.mp3 /grant '*S-1-5-32-546:(R)' | Out-Null", root)
    before = powershell(ask, root)[1]
    expect((before.startswith("2001-02-03T"), "Hidden" in before, ";BG)" in before), (True, True, True), "the made-up song's date, mark and right")
    tagger.write(song, {"genre": "Pop"})
    tagger.set_cover(song, b"\x89PNG made up")
    tagger.set_words(song, "", "words")
    cleanup._set_title(song, "Song", "Better")
    expect(powershell(ask, root)[1], before, "the date, the marks and the rights")
    expect(((Path(root) / "a.mp3:note").read_text().strip(), sound_of(song) == sound), ("made up", True), "the note Windows keeps with it, and the sound")
    expect(time.time() - song.stat().st_mtime < 60, True, "it says it was changed just now, as before")


@check("Whole or as it was: a full drive or a program that holds the song leaves it alone and says why; a short hold is waited for")
def _(root):
    import collections
    import library_sorter
    import shutil
    import tagger
    song = Path(root) / "a.mp3"
    made_up_mp3(song)
    was = song.read_bytes()

    def why():
        try:
            tagger.write(song, {"genre": "Pop"})
        except OSError as exc:
            return library_sorter.plain_reason(exc)
        return ""
    real, patience = shutil.disk_usage, getattr(tagger, "PATIENCE", 0)
    shutil.disk_usage = lambda folder: collections.namedtuple("Room", "total used free")(10, 9, 1000)
    try:
        expect((why(), song.read_bytes() == was), ("the disk is full", True), "with a full drive")
    finally:
        shutil.disk_usage = real
    tagger.PATIENCE = 0.4
    try:
        with open(song, "rb"):                   # a program that reads it and lets nobody take its place
            expect((why(), song.read_bytes() == was), ("the file is being used by another program", True), "while a program has it")
        expect([p.name for p in Path(root).iterdir()], ["a.mp3"], "nothing is left beside it")
        tagger.PATIENCE = 20
        held = open(song, "rb")
        threading.Timer(0.5, held.close).start()
        expect((why(), tagger.read(song)["genre"]), ("", "Pop"), "when it lets go soon")
    finally:
        tagger.PATIENCE = patience


@check("Whole or as it was: when Windows can't swap the files itself, the song still ends up whole, with its date")
def _(root):
    import ctypes
    import tagger
    song = Path(root) / "a.mp3"
    real = ctypes.WinDLL
    takes = []

    class Windows:                               # a drive that can't, or that stops halfway
        def __init__(self, *a, **k):
            self.SetFileTime = real("kernel32").SetFileTime

        def ReplaceFileW(self, old, new, *rest):
            if code == 1176:
                os.unlink(old)
                if len(takes) < 1:
                    takes.append(open(new, "rb"))
                    threading.Timer(0.3, takes[0].close).start()
            ctypes.set_last_error(code)
            return 0
    for code in (50, 1176):
        sound = made_up_mp3(song)
        powershell("(Get-Item a.mp3).CreationTimeUtc = '2001-02-03T04:05:06Z'", root)
        ctypes.WinDLL = Windows
        try:
            tagger.write(song, {"genre": "Pop"})
        finally:
            ctypes.WinDLL = real
        expect((tagger.read(song)["genre"], sound_of(song) == sound, [p.name for p in Path(root).iterdir()]), ("Pop", True, ["a.mp3"]), "after %d" % code)
        if code == 50:
            expect(time.strftime("%Y-%m-%d", time.gmtime(song.stat().st_birthtime)), "2001-02-03", "its date")


@check("Whole or as it was: Quit waits for songs that are being changed and keeps their undo, but not without end")
def _(root):
    import tagger
    with own_settings():
        app = app_files(root)
        songs = Path(root) / "Songs"
        for n in range(30):
            made_up_mp3(songs / ("%d.mp3" % n), 5)
        app.cleanup.library = lambda: str(songs)
        real, busy = tagger.write, threading.Event()

        def slow(*a):
            busy.set()
            time.sleep(0.15)
            return real(*a)
        tagger.write = slow
        try:
            app.cleanup._begin("Changing…", app.cleanup._change, songs, [{"file": "%d.mp3" % n, "tags": {"genre": "Pop"}} for n in range(30)])
            busy.wait(10)
            app.cleanup.stopping = True              # as Quit does
            app._quit_worker()
        finally:
            tagger.write = real
        done = sum(tagger.read(p)["genre"] == "Pop" for p in songs.iterdir())
        expect((app.stopping, app.cleanup.busy, 0 < done < 30, len((app.cleanup._rounds() or [{"changes": []}])[-1]["changes"])), (True, False, True, done), "closed after the song it was at, with every change in the undo list")
        app, limit = app_files(root), md.SONG_WAIT
        md.SONG_WAIT = 0.5
        held, let_go = threading.Event(), threading.Event()

        def hold():
            with tagger.WRITING:
                held.set()
                let_go.wait(30)
        threading.Thread(target=hold, daemon=True).start()
        held.wait(10)
        app.cleanup.status = "running"               # a change that never ends
        start = time.time()
        closing = threading.Thread(target=app._quit_worker, daemon=True)
        closing.start()
        closing.join(12)
        took = time.time() - start
        md.SONG_WAIT = limit
        let_go.set()
        expect((app.stopping, took < 8), (True, True), "a stuck one doesn't keep it open")


def song_app(root, names):
    """An app with a made-up library of these songs. Returns (the app, its library)."""
    songs = Path(root) / "Songs"
    for name in names:
        if not (songs / name).exists():
            made_up_mp3(songs / name, 3)
    app = app_files(root)
    app.cleanup.library = app.book.library = lambda: str(songs)
    return app, songs


@check("Undo and playlists: a drive that goes away halfway through Undo keeps every step that's left, and says so")
def _(root):
    import cleanup
    with own_settings():
        app, songs = song_app(root, ["%d.mp3" % n for n in range(4)])
        app.cleanup._change(songs, [{"file": "%d.mp3" % n, "to": "New/%d.mp3" % n} for n in range(4)])
        expect(app.cleanup.undo_count(), 4, "what can be undone")
        real, away, calls = cleanup._rename, Path(root) / "Unplugged", []

        def rename(*a):
            calls.append(a)
            if len(calls) == 3:
                songs.rename(away)
            if len(calls) > 2:
                raise FileNotFoundError("the drive is gone")
            return real(*a)
        cleanup._rename = rename
        try:
            app.cleanup._undo_last()
        finally:
            cleanup._rename = real
        expect(app_files(root).cleanup.undo_count(), 2, "what can still be undone, also after a restart")
        expect(app.cleanup.told, "2 songs put back. 2 couldn't be, because your music folder can't be found any more. Plug in its drive and undo again.", "what the page says")
        away.rename(songs)
        app.cleanup._undo_last()
        expect((tree(songs), app.cleanup.undo_count()), (["0.mp3", "1.mp3", "2.mp3", "3.mp3"], 0), "with the drive back, the rest is put back too")


@check("Undo and playlists: a big rename or its undo that's cut off has saved both for the songs already done")
def _(root):
    import cleanup
    with own_settings():
        names = ["%02d.mp3" % n for n in range(60)]
        app, songs = song_app(root, names)
        app.book.lists = [{"id": "p1", "name": "Mine", "files": list(names)}]
        app.book.save_lists()
        real, calls, seen = cleanup._rename, [], []

        def rename(*a):
            calls.append(a)
            if len(calls) == 30:                 # what a power cut would find on the disk just then
                rounds = json.loads((Path(root) / "cleanup_log.json").read_text(encoding="utf-8"))
                files = json.loads((Path(root) / "playlists.json").read_text(encoding="utf-8"))["lists"][0]["files"]
                seen.append((len(rounds[-1]["changes"]), sum(f.startswith("New/") for f in files)))
            return real(*a)
        cleanup._rename = rename
        looked = []
        app.organizer.recheck = lambda: looked.append(len(calls))
        try:
            app.cleanup._change(songs, [{"file": f, "to": "New/" + f} for f in names])
            expect(app.book.lists[0]["files"], ["New/" + f for f in names], "the playlist afterwards")
            calls.clear()
            app.cleanup._undo_last()
        finally:
            cleanup._rename = real
        expect(seen, [(25, 25), (36, 36)], "(steps in the undo list, songs under their new name in the playlist) at the thirtieth rename, there and back")
        expect((app.book.lists[0]["files"], app.cleanup.undo_count()), (names, 0), "everything is back")
        expect(looked, [60, 60], "the library is compared again only when all of it is done")


@check("Undo and playlists: songs sent to the Recycle Bin don't come back into playlists after a restart")
def _(root):
    import songbook
    with own_settings():
        app, songs = song_app(root, ["a.mp3", "b.mp3"])
        app.book.lists = [{"id": "p1", "name": "Mine", "files": ["a.mp3", "b.mp3"]}]
        app.book.save_lists()
        real, songbook.recycle = songbook.recycle, lambda path: os.unlink(path) or ""
        try:
            expect(app.book.bin(["a.mp3"])[0], True, "it went")
        finally:
            songbook.recycle = real
        expect(app_files(root).book.lists[0]["files"], ["b.mp3"], "the playlist after a restart")


@check("Cancel before spotDL has started: nothing is downloaded, and a program that starts just then is stopped")
def _(root):
    import subprocess
    with own_settings():
        app, item, music = run_app(root, lambda song, app: 0)
        app.args, item["cancel"] = None, True
        play_link(app, item, music, lambda song, app: 0)
        expect((app.args, item["status"]), (None, "cancelled"), "spotDL isn't started")
        app.current = item
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], creationflags=0x08000000)
        try:
            app._set_proc(proc)
            for _ in range(40):
                if proc.poll() is not None:
                    break
                time.sleep(0.1)
            expect(proc.poll() is not None, True, "a program that had just started is stopped")
            item["cancel"] = False
            app._set_proc(None)
        finally:
            if proc.poll() is None:
                proc.kill()


@check("Old Python: the app opens with a newer one on the same PC, or says plainly that it needs Python 3.11 or newer")
def _(root):
    import subprocess
    app = Path(root) / "app"
    put(app / "music_downloader.py", Path(md.__file__).read_text(encoding="utf-8"))
    put(app / "_finish_update.py", "import pathlib, sys\npathlib.Path(__file__).with_name('opened.txt').write_text(repr((sys.version_info >= (3, 11), sys.argv[1:])))\nsys.exit(5)\n")
    start = ("import ctypes, runpy, subprocess, sys\n"
             "real = subprocess.call\n"
             "subprocess.call = lambda command: 1 if command[0] == 'pyw' else real(command)\n"      # this PC's own launcher stays out of it
             "sys.version_info = (3, 10, 4, 'final', 0)\n"          # as if this were an old one
             "ctypes.windll.user32.MessageBoxW = lambda window, text, title, kind: print(title + ': ' + text, flush=True) or 1\n"
             "sys.argv = sys.argv[1:]\n"
             "runpy.run_path(sys.argv[0], run_name='__main__')\n")

    def opened(path, *more):
        done = subprocess.run([sys.executable, "-B", "-c", start, str(app / "music_downloader.py")] + list(more), env=dict(os.environ, PATH=path),
                              capture_output=True, text=True, timeout=60, creationflags=0x08000000)
        return done.returncode, done.stdout.strip()
    said = opened("")
    expect((said[0], said[1].startswith("Nightsung: Nightsung needs Python 3.11 or newer, and the Python on this computer is older.")), (1, True), "with only an old one: " + repr(said))
    expect(opened("", "--quiet"), (1, ""), "nobody's there to read it when Windows woke the PC")
    expect(opened(os.pathsep.join(["not a full path", str(Path(root) / "nothing here"), str(Path(sys.executable).parent)]), "a b"),
           (5, ""), "with a newer one further on")
    expect((app / "opened.txt").read_text(), "(True, ['a b'])", "the newer one opened the app")
    here = Path(md.__file__).parent
    for name in ("Start Nightsung.bat", "installer/nightsung.iss", "src/main.rs", "desktop/src/main.rs", "README.md"):
        if (here / name).exists():                   # an installed app doesn't have them all
            expect("Python 3.11 or newer" in (here / name).read_text(encoding="utf-8"), True, name + " says which Python it needs")


@check("Start button: its switch shows only when the small starter that reads it is there, and the saved choice stays")
def _(root):
    app, _, _ = run_app(root, lambda *_: 0, options={"start_button": False})
    real = getattr(md, "STARTER", None)
    expect(real, Path(md.__file__).resolve().parent / "target" / "release" / "nightsung-starter.exe", "the starter that Start Nightsung.bat looks for")
    try:
        md.STARTER = Path(root) / "nightsung-starter.exe"
        shown = [app.snapshot()["starter"]]
        md.STARTER.write_bytes(b"")
        shown.append(app.snapshot()["starter"])
    finally:
        md.STARTER = real
    expect(shown, [False, True], "without and with the starter")
    expect((app.option("start_button"), md.load_settings()["start_button"]), (False, False), "the saved choice")
    page = (Path(md.__file__).parent / "index.html").read_text(encoding="utf-8")
    expect('part.hidden = !(state && state.starter)' in page, True, "the page hides the switch")


@check("What the AI helper does by itself is what the pages say: the assistant makes a small change at once and asks before a big one, but not for genres, lyrics and new downloads")
def _(root):
    import assistant
    made, asked = [], []
    me = object.__new__(assistant.Assistant)
    me.rules = types.SimpleNamespace(protected=lambda songs: lambda file: False)
    me.tell, me.ask_ok, me._make = (lambda *a, **k: None), (lambda text, words, doing, works, **k: asked.append(len(works))), (lambda works, *a: made.append(len(works)))
    for n in (assistant.AT_ONCE, assistant.AT_ONCE + 1):
        works = {str(i): {"file": "%d.mp3" % i} for i in range(n)}
        me.x = types.SimpleNamespace(do_plan=lambda data: {"say": ""}, plans={"works": works, "kind": "change"}, songs=list)
        me._change("make them all Pop")
    expect((made, asked), ([20], [21]), "changed at once, asked first")
    import overnight
    import smart
    many, done = ["%d.mp3" % i for i in range(assistant.AT_ONCE + 1)], []
    night, nothing = object.__new__(overnight.Night), lambda *a, **k: None
    night.kind, night.stopping, night.counts = "routine", False, collections.Counter()
    night.x = types.SimpleNamespace(
        closing=False, songs=list, rules=me.rules, cleanup=types.SimpleNamespace(busy=False), _idle=lambda: False,
        smart=types.SimpleNamespace(rows=lambda tool: {"rows": [{"id": f, "file": f, "sure": 100} for f in many]}, apply=lambda tool, ids: (done.append(len(ids)), (True, ""))[1]),
        app=types.SimpleNamespace(option=lambda name: False, held_groups=lambda: [{"check": False, "paths": many}], file_held=lambda wanted: (done.append(len(wanted)), (True, ""))[1]))
    night._fill()
    night._file()
    words, saved = object.__new__(smart.Smart), []
    words.lock, words.sums, words.checked, words.results = threading.RLock(), {}, {}, {}
    words._songs = lambda: [{"file": f, "tagged": True, "artist": "Nova", "title": f, "album": "", "seconds": 60} for f in many]
    words.has_words, words._open, words._say, words._told = (lambda file: False), (lambda tool, songs: songs), nothing, nothing
    words.save_words = lambda file, synced, plain: saved.append(file)
    words._find = lambda job, on_row: [on_row({"id": i, "plain": "la la"}) for i in range(len(job["songs"]))]
    words._words(None)
    expect(done + [len(saved)], [21, 21, 21], "genres, new downloads and lyrics: all of them at once, as the pages say")
    here = Path(md.__file__).parent
    says = "It suggests, and you say yes first. Only the assistant works by itself: it does the jobs you ask for or schedule, and follows your rules. It asks before changing more than 20 songs in one go, except when it fills in empty genres, adds missing lyrics or files new downloads. It never sends songs to the Recycle Bin."
    for name in ("README.md", "more.js"):
        text = (here / name).read_text(encoding="utf-8")
        expect((says in text, "you always say yes first" in text, '"It only suggests." + GETS' in text), (True, False, False), "the sentence in " + name)


@check("All or nothing: a start that waited for an update runs the new version, all of it, and starts again only once")
def _(root):
    import subprocess
    import _finish_update as f
    apps = [two_versions(Path(root) / str(n))[0] for n in range(2)]
    for app, env, want in ((apps[0], {}, (0, "2 --quiet|")), (apps[1], {"NIGHTSUNG_AGAIN": "1"}, (0, "1 --quiet|"))):
        with f._Alone(app) as mine:                  # an update that is going in just now
            start = subprocess.Popen([sys.executable, "-B", str(app / "music_downloader.py"), "--quiet"], cwd=str(app), stderr=subprocess.DEVNULL, env=dict(os.environ, **env))
            time.sleep(1)                            # by now it has read the old main file, and waits
            expect((mine, start.poll()), (True, None), "the start waits")
            if not env:
                f.put_in(app, app / ".update", app / ".update" / "v2.0.0")
        expect((start.wait(30), (app / "ran.txt").read_text()), want, "how it ended, and what ran" + (" (a second try goes on as it is)" if env else ""))


@check("Undo and playlists: Quit or a song in use during Undo loses no step of a song that was also renamed, and the page says why")
def _(root):
    import cleanup
    import tagger
    picture = b"\x89PNG made up"
    with own_settings():
        for how in ("quit", "held", "taken"):
            app, songs = song_app(Path(root) / how, ["%d.mp3" % n for n in range(4)])
            was = {n: tagger.read(songs / ("%d.mp3" % n)) for n in range(4)}
            app.cleanup._change(songs, [{"file": "%d.mp3" % n, "to": "New/%d.mp3" % n, "tags": {"genre": "Wrong"}, "cover": picture} for n in range(4)])
            steps = app.cleanup._rounds()[-1]["changes"]
            real, other = cleanup._rename, songs / "2.mp3"
            if how == "taken":                               # another song has the old name now
                made_up_mp3(other)
                tagger.write(other, {"genre": "Wrong"})
                tagger.set_cover(other, picture)
                theirs = other.read_bytes()

            def rename(top, old, new):
                if how == "held" and old == "New/2.mp3":
                    raise PermissionError(13, "in use")
                real(top, old, new)
                app.cleanup.stopping = how == "quit"             # after the first step
            cleanup._rename = rename
            try:
                app.cleanup._undo_last()
            finally:
                cleanup._rename, app.cleanup.stopping = real, False
            expect(app_files(Path(root) / how).cleanup._rounds()[-1]["changes"], steps[:11] if how == "quit" else steps[6:9], "the steps that are left, also after a restart: " + how)
            expect(app.cleanup.told.split("put back. ")[1], {"quit": "Nightsung is closing. Undo again the next time to put the rest back.",
                                                              "held": "1 couldn't be, because another program is using them. Close it and undo again.",
                                                              "taken": "1 couldn't be, because they were moved or changed since."}[how], "what the page says")
            if how == "taken":
                expect(other.read_bytes() == theirs, True, "the other song is as it was")
                other.unlink()
            app.cleanup._undo_last()
            expect(({n: tagger.read(songs / ("%d.mp3" % n)) for n in range(4)} == was, tree(songs), app.cleanup.undo_count()), (True, ["%d.mp3" % n for n in range(4)], 0), "all is back after the next Undo: " + how)
            expect([n for n in range(4) if picture in (songs / ("%d.mp3" % n)).read_bytes()], [], "songs that still have the other cover")


@check("Undo and playlists: a rename, a restart and another change leave one playlist file, with the names as they are now")
def _(root):
    import organizer
    import songbook
    with own_settings():
        app, songs = song_app(root, ["a.mp3", "b.mp3"])
        app.book.save_list("Mine", ["a.mp3", "b.mp3"])
        saved, real = [], app.book._write_list
        app.book._write_list = lambda p: saved.append(json.loads((Path(root) / "playlists.json").read_text(encoding="utf-8"))["lists"][0]["files"]) or real(p)
        app.cleanup._change(songs, [{"file": "a.mp3", "to": "a2.mp3"}])
        expect(saved, [["a2.mp3", "b.mp3"]], "what a cut-off would find while the playlist's own file is written")
        app, songs = song_app(root, [])                          # a restart
        app.cleanup._change(songs, [{"file": "a2.mp3", "to": "a3.mp3"}])
        home = songs / songbook.PLAYLISTS
        lines = lambda: {p.name: p.read_text(encoding="utf-8").splitlines()[2:] for p in home.iterdir()}
        expect(lines(), {"Mine.m3u8": ["../a3.mp3", "../b.mp3"]}, "the playlist files")
        app, songs = song_app(root, [])
        bin_, songbook.recycle = songbook.recycle, lambda path: os.unlink(path) or ""
        try:
            app.book.bin(["b.mp3"])
        finally:
            songbook.recycle = bin_
        app, songs = song_app(root, [])
        app.cleanup._change(songs, [{"file": "a3.mp3", "to": "a4.mp3"}])
        expect(lines(), {"Mine.m3u8": ["../a4.mp3"]}, "after one song went to the Recycle Bin too")


@check("Kept safe: a removed key and a signed-out phone stay in no old copy, and when one can't be deleted the person hears it")
def _(root):
    import extras
    import keep
    import phone
    waits, keep.WAITS = keep.WAITS, (.01,)
    swap, unlink, stuck = os.replace, Path.unlink, set()          # stuck: what another program holds: "write" or "delete"

    def held(kind, name):
        if kind in stuck and str(name).endswith(".bak"):
            raise PermissionError("in use")
    os.replace = lambda a, b: (held("write", b), swap(a, b))[1]
    Path.unlink = lambda self, *a, **k: (held("delete", self), unlink(self, *a, **k))[1]
    try:
        for name in ("ai_keys.json", "phone.json"):
            folder = Path(root) / name.partition(".")[0]
            folder.mkdir()
            if name == "ai_keys.json":
                import ai
                me = types.SimpleNamespace(ai=types.SimpleNamespace(keys=ai.Keys(folder / name)), changed=lambda: None)
                fill = lambda: me.ai.keys.set("openai", "made-up-key-1")
                clear = lambda: extras.Extras.do_ai_key(me, {"name": "openai", "key": ""})["message"]
                mark, fine = '"openai"', "The key is gone."
            else:
                p = phone.Phone(folder, threading.RLock(), lambda: None, None, None)
                key = []
                fill = lambda: key.append(p.let_in("10.0.0.5", p.code)[0])
                clear = lambda: p.forget(key[-1]) or ""
                mark, fine = None, ""
            old = lambda: sorted(f.name for f in folder.iterdir() if (mark or p._hash(key[-1])) in f.read_text(encoding="utf-8", errors="replace"))
            for hold in ((), ("write",), ("write", "delete")):
                stuck.clear()
                fill()
                expect(old(), [name, name + ".bak"], name + " before")
                for end in (".bad", ".bad2", ".bak.bad", ".bak.tmp"):           # from damage and a cut-off save, earlier on
                    (folder / (name + end)).write_bytes((folder / name).read_bytes() + b"\0")
                (folder / (name + ".bad-mine")).write_text("made by somebody else")
                stuck.update(hold)
                said = clear()
                if "delete" in hold:
                    expect((old(), name + ".bak in the app folder" in said, "couldn't be deleted" in said), ([name + ".bak"], True, True), name + ": it can't be deleted, so it's said")
                    stuck.clear()
                    said = clear()                                              # what the person is told to do works
                expect((old(), said), ([], fine), "%s, held for %s" % (name, hold))
                expect(sorted(f.name for f in folder.iterdir() if ".ba" in f.name.replace(name + ".bak", "")), [name + ".bad-mine"], name + ": the damaged ones are gone, nothing else is")
        stuck.clear()
        p.new_code()
        p.let_in("10.0.0.5", p.code)
        was = p.code
        stuck.update(("write", "delete"))
        me = types.SimpleNamespace(phone=p)
        said = extras.Extras.do_phone_code(me, {})["message"]
        expect((was in (p.store.with_name("phone.json.bak")).read_text(), "phone.json.bak in the app folder" in said), (True, True), "every phone signed out, one copy held")
        stuck.clear()
        said = extras.Extras.do_phone_code(me, {})["message"]
        expect((was in (p.store.with_name("phone.json.bak")).read_text(), said), (False, "Every phone is signed out. To use one again, point its camera at the square."), "...and again")
    finally:
        os.replace, Path.unlink, keep.WAITS = swap, unlink, waits
    lists = Path(root) / "playlists.json"
    keep.write(lists, {"n": 1})
    lists.with_name("playlists.json.bad").write_text("old")
    keep.write(lists, {"n": 2})
    expect(lists.with_name("playlists.json.bad").exists(), True, "a damaged playlists file is still kept")


# Version 1.0.0's files as its music_downloader.py loads them: each one with what it imports itself, in that order.
LOADED_BY_1_0_0 = """
music_downloader catalog extras cleanup failed_songs library_sorter live_sort meter namer organizer phone songbook tagger
catalog organizer library_sorter; organizer library_sorter tagger; library_sorter namer; namer; tagger; ai; failed_songs; schedule; qr; updater; meter
extras ai asker checkup clips cloud failed_songs finder genres hints history latest newest library_sorter organizer releases rules scdl_get smart songbook swapper sweep tagger twins unreleased updater
asker ai organizer smart; smart ai genres library_sorter namer organizer songbook tagger; genres organizer; songbook library_sorter organizer tagger
checkup library_sorter namer organizer songbook; clips library_sorter live_sort organizer songbook; live_sort library_sorter
cloud library_sorter organizer smart tagger; finder cloud copies hints library_sorter organizer; copies organizer; hints copies organizer swapper
swapper failed_songs library_sorter organizer songbook tagger; history organizer; backup library_sorter organizer; overnight organizer; phone organizer
latest backup folders incoming library_sorter organizer assistant overnight phone qr plays rules smart songbook twins
folders library_sorter namer organizer smart songbook; incoming library_sorter organizer smart songbook; plays organizer; twins library_sorter organizer
assistant ai asker library_sorter organizer overnight schedule; rules library_sorter organizer; newest copies library_sorter organizer smart tagger
releases organizer sweep; sweep catalog organizer library_sorter; scdl_get cloud library_sorter organizer tagger; unreleased library_sorter organizer tagger
cleanup library_sorter namer organizer tagger"""


@check("All or nothing: wherever version 1.0.0's update is cut off, the next start gets to the finishing before it loads any other new file")
def _(root):
    import concurrent.futures
    import shutil
    import subprocess
    here, root = Path(md.__file__).parent, Path(root)
    old = {line.split()[0]: line.split()[1:] for line in LOADED_BY_1_0_0.replace(";", "\n").strip().splitlines()}
    new = [p.name for p in sorted(here.glob("*.py"))]                # by name, as 1.0.0 swaps them
    loads = """
import sys
from pathlib import Path
here = Path(__file__).parent
def new():
    return [n for n, m in sys.modules.items() if n not in ("__main__", "_finish_update") and Path(getattr(m, "__file__", None) or "x").parent == here and not hasattr(m, "OLD")]
"""

    def try_some(first):
        """The real new files go in one by one over stand-ins for the old ones; after each, a start. (This folder does every 6th.)"""
        app, out = root / str(first), {}
        for name, wants in old.items():
            put(app / (name + ".py"), "OLD = 1\ndef __getattr__(name):\n    if name.startswith('__'): raise AttributeError(name)\n" + "".join("import %s\n" % w for w in wants)
                + ("print('runs as the old one')" if name == "music_downloader" else ""))
        for n in range(len(new) + 1):
            if n % 6 == first:
                got = subprocess.run([sys.executable, "-B", str(app / "music_downloader.py")], cwd=str(app), capture_output=True, text=True)
                out[n] = (got.stdout.strip() or got.stderr.strip().rpartition("\n")[2])
            if n < len(new) and new[n] == "_finish_update.py":          # says what was loaded by the time it's called; what it does then has its own checks
                put(app / new[n], loads + "def at_start():\n    print('finishes it, after', sorted(new()))\n    sys.exit()\n")
            elif n < len(new):
                shutil.copyfile(here / new[n], app / new[n])
        return out
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        got = {n: said for some in pool.map(try_some, range(6)) for n, said in some.items()}
    ai, catalog, main = (new.index(n) + 1 for n in ("ai.py", "catalog.py", "music_downloader.py"))
    expect(sorted(got) == list(range(len(new) + 1)) and ai < catalog < main, True, "every cut was tried")
    expect({n: s for n, s in got.items() if s != ("runs as the old one" if n < ai else "finishes it, after %s" % (["ai"] if n < catalog else ["catalog"] if n < main else []))}, {},
           "the starts that went another way (the number of new files, what it said)")


@check("Kept safe: removing one key while another program holds both key files loses none of the others, and the person hears it")
def _(root):
    import _winapi
    import ai
    import extras
    import keep
    store, waits, keep.WAITS = Path(root) / "ai_keys.json", keep.WAITS, (.01,)
    me = types.SimpleNamespace(ai=types.SimpleNamespace(keys=ai.Keys(store)), changed=lambda: None)
    remove = lambda: extras.Extras.do_ai_key(me, {"name": "openai", "key": ""})["message"]
    held, read = [], me.ai.keys._read

    def let_go():                                    # they are free again right after the look at them, just before the save
        try:
            return read()
        finally:
            while held:
                _winapi.CloseHandle(held.pop())
    try:
        for name in ("openai", "gemini", "openrouter"):
            me.ai.keys.set(name, "made-up-" + name)
        held += [_winapi.CreateFile(str(f), 0x80000000, 0, 0, 3, 0, 0) for f in (store, store.with_name(store.name + ".bak"))]
        me.ai.keys._read = let_go
        try:
            said = remove()
        except extras.Plain as exc:
            said = str(exc)
        expect([me.ai.keys.get(n) for n in ("openai", "gemini", "openrouter")], ["made-up-openai", "made-up-gemini", "made-up-openrouter"], "the keys after it (it said: %s)" % said)
        expect("couldn't be" in said, True, "the person hears it: " + said)
        expect((remove(), me.ai.keys.names()), ("The key is gone.", ["gemini", "openrouter"]), "the next try")
    finally:
        keep.WAITS = waits
        while held:
            _winapi.CloseHandle(held.pop())


@check("Undo and playlists: Undo leaves another song alone that has the old name of a renamed song which isn't there any more")
def _(root):
    import cleanup
    import tagger
    picture, theirs = b"\x89PNG made up", b"\x89PNG of the other song"
    with own_settings():
        for how in ("at once", "quit first"):
            app, songs = song_app(Path(root) / how, ["a.mp3", "b.mp3"])
            was = tagger.read(songs / "b.mp3")
            app.cleanup._change(songs, [{"file": n + ".mp3", "to": "New/%s.mp3" % n, "tags": {"genre": "Wrong"}, "cover": picture} for n in "ab"])
            (songs / "New/a.mp3").unlink()                   # outside the app, and then another song gets its old name
            other = songs / "a.mp3"
            made_up_mp3(other)
            tagger.write(other, {"genre": "Wrong"})
            tagger.set_cover(other, theirs)
            before = other.read_bytes()
            if how == "quit first":
                app.cleanup.stopping = True
                app.cleanup._undo_last()                     # the app closes before the first step
                app.cleanup.stopping = False
            app.cleanup._undo_last()
            expect(other.read_bytes() == before, True, "the other song is as it was: " + how)
            expect((tagger.read(songs / "b.mp3") == was, picture in (songs / "b.mp3").read_bytes(), app.cleanup.undo_count()), (True, False, 0), "the song that is there is put back, and nothing is left to undo: " + how)
            if how == "at once":
                expect(app.cleanup.told.split("put back. ")[1], "1 couldn't be, because they were moved or changed since.", "what the page says")


# ---- the launch animation ------------------------------------------------------------------------------

@check("Launch animation: the choices are the same everywhere, a phone gets none, and only a real picture is kept for the covers")
def _(root):
    import base64, extras, phone
    here = Path(md.__file__).resolve().parent
    names = re.findall(r'\bid: "([a-z]+)"', (here / "launch.js").read_text(encoding="utf-8").partition("STYLES")[2].partition("];")[0])
    first, all_of_them = md.OPTIONS["launch"]
    expect((sorted(names), first in names, "off" in names), (sorted(all_of_them), True, True), "the choices")
    page, start = (here / "index.html").read_text(encoding="utf-8"), here / "desktop" / "splash" / "index.html"
    expect((page.count("__MD_LAUNCH__"), "#launch=" in start.read_text(encoding="utf-8"), "launch" in phone.OPTIONS), (1, True, False), "the page, the starting screen and the phone")
    root = Path(root)
    kept, real = root / "launch_covers.jpg", extras.__file__
    extras.__file__ = str(root / "extras.py")
    try:
        for bad in ("", "not base64!", base64.b64encode(b"<html>").decode(), base64.b64encode(b"\xff\xd8\xff" + b"0" * 1_600_000 + b"\xff\xd9").decode()):
            try:
                extras.Extras.do_launch_covers(None, {"jpg": bad})
                expect(True, False, "that isn't a picture")
            except extras.Plain:
                pass
        expect(kept.exists(), False, "nothing kept")
        good = b"\xff\xd8\xff" + b"picture" + b"\xff\xd9"
        extras.Extras.do_launch_covers(None, {"jpg": base64.b64encode(good).decode()})
        expect((kept.read_bytes(), sorted(p.name for p in root.glob("launch_*"))), (good, ["launch_covers.jpg"]), "kept whole")
    finally:
        extras.__file__ = real


@check("Library pages reach the bottom of the window: the list is measured again when anything around it changes")
def _(root):
    code = (Path(md.__file__).resolve().parent / "library.js").read_text(encoding="utf-8")
    expect(("new ResizeObserver(" in code, code.count("roomFor(") >= 2), (True, True), "it measures again")


# ---- the words, in time with the singing ------------------------------------------------------------

@check("Every script and stylesheet the page asks for is there, and the words' timing comes before the player that needs it")
def _(root):
    here = Path(__file__).resolve().parent
    page = (here / "index.html").read_text(encoding="utf-8")
    names = ["/" + (a or b) for a, b in re.findall(r'<(?:script|img) src="([^":]+)"|<link rel="(?:stylesheet|icon)" href="([^":]+)"', page)]
    expect([n for n in names if n not in md.PAGE_PARTS], [], "asked for, and not given")
    expect([n for n in md.PAGE_PARTS if not (here / n[1:]).is_file() or n not in names and "phone" not in n], [], "given, and not there or not asked for")
    expect(names.index("/insync.js") < names.index("/library.js"), True, "the timing comes first")


@check("Words in time: a line is split into the parts that light up, and Japanese goes by the letter")
def _(root):
    import lyric_sync
    expect(lyric_sync.parts(" Let it  go, porch-light"), [("Let", False), ("it", True), ("go,", True), ("porch-light", True)], "words")
    expect(lyric_sync.parts("\u541b\u306e\u540d\u306f\u3002 OK"), [("\u541b", False), ("\u306e", False), ("\u540d", False), ("\u306f\u3002", False), ("OK", True)], "letters, with what belongs to them")
    expect(lyric_sync.parts("  "), [], "nothing")
    expect([round(lyric_sync.long_for(w), 1) for w in ("time", "remember", "\u541b", "\u043b\u044e\u0431\u043e\u0432\u044c", "...")], [1.3, 3.3, 1.3, 2.3, 1.3], "how long each takes, in syllables")


def placed_words(lines, late=0.0, pause=1.5, sure=.9, unsure=()):
    """What the model would say of these lines: each word .3 s, and every pause counted to the word after it."""
    import lyric_sync
    found, was = {}, 0.0
    for i, (t, text) in enumerate(lines):
        t += late
        for k, _ in enumerate(lyric_sync.parts(text)):
            start = t + .3 * k
            found[(i, k)] = (max(was, start - pause) if k == 0 else start, start + .3, .05 if i in unsure else sure)
            was = start + .3
    return found


@check("Words in time: a word after a pause lights up when it's sung and not a second before, and a line that doesn't fit keeps its own time")
def _(root):
    import lyric_sync
    lines = [(10.0, "I tied a kite"), (14.0, "hold on, hold on"), (18.0, "nobody sings this one"), (22.0, "of all this blue"), (26.0, "speak softly"), (30.0, "to the moon")]
    out, late, sure = lyric_sync.settle(lines, placed_words(lines, unsure=(2,)))
    expect((len(out), abs(late) <= .15, sure), (6, True, .83), "lines, how late the song is, how much could be placed")
    expect([abs(row[0] - t) < .16 for (t, _), row in zip(lines, out)], [True] * 6, "each line starts when it's sung: %r" % [r[0] for r in out])
    expect([len(r) for r in out], [3, 3, 1, 3, 3, 3], "a line that doesn't fit has only a start")
    expect([len(r[2]) for r in out if len(r) > 1], [4, 4, 4, 2, 3], "a time for each word")
    expect(all(a < b for r in out if len(r) > 1 for a, b in zip(r[2], r[2][1:] + [r[1]])), True, "in order, and the end comes last")
    expect(out[4][1] - out[4][2][-1] < 1.5, True, "a last word isn't stretched over the pause after it")
    muddle = placed_words(lines)
    muddle.update({(2, k): (40.0 + k, 41.0 + k, .01) for k in range(4)})
    out = lyric_sync.settle(lines, muddle)[0]
    expect(sorted(r[0] for r in out), [r[0] for r in out], "time only goes forward")


@check("Words in time: when the words were made for another cut of the song, it looks again in the right places")
def _(root):
    import lyric_sync
    lines = [(20.0 + 4 * n, "these are the words of line") for n in range(8)] + [(60.0, "")]
    looked, kept = [], (lyric_sync.place, lyric_sync.language)

    def place(model, sound, own, tongue, by, tell):
        looked.append(round(by, 1))
        return placed_words(own, late=-3.5, sure=.9 if by else .5)

    lyric_sync.place, lyric_sync.language = place, lambda *a: "<|en|>"
    try:
        out, late, sure = lyric_sync.timing(None, None, lines, lambda p: None)
    finally:
        lyric_sync.place, lyric_sync.language = kept
    expect((len(looked), looked[0], abs(looked[1] + 3.5) < .2), (2, 0.0, True), "looked at the times written, and then 3.5 s before them")
    expect((abs(out[0][0] - 16.5) < .2, out[-1], sure), (True, None, 1.0), "the first line, a line without words, how sure")


@check("Words in time: listening to a song says so when the words don't fit, and takes the voice out of the music only when you asked for it")
def _(root):
    import lyric_sync
    import tempo
    said, did, fits = [], [], [1.0]
    names = ("load", "voice", "fewer", "whisper", "timing", "report")
    kept = {n: getattr(lyric_sync, n) for n in names}, tempo.gentle
    lyric_sync.load = lambda file, rate, channels, at=0, long=0, through=(): did.append(("load", rate)) or [[0.0] * 8]
    lyric_sync.voice, lyric_sync.fewer = (lambda mix, *a: did.append("voice") or mix), (lambda s: s[0])
    lyric_sync.whisper, tempo.gentle = (lambda *a: "model"), (lambda: None)
    lyric_sync.timing = lambda model, sound, lines, tell: ([[t, t + 1, [t]] for t, _ in lines], .1, fits[0])
    lyric_sync.report = lambda **event: said.append(event) if "step" not in event else None
    job = {"models": str(root), "file": "a.mp3", "lines": [[1, "oh"], [5.5, "yeah"]]}
    try:
        lyric_sync.words(job)
        lyric_sync.words(dict(job, hard=True))
        fits[0] = .2
        lyric_sync.words(job)
        lyric_sync.words(dict(job, lines=[]))
    finally:
        for n, was in kept[0].items():
            setattr(lyric_sync, n, was)
        tempo.gentle = kept[1]
    rows = [[1.0, 2.0, [1.0]], [5.5, 6.5, [5.5]]]
    expect(said, [{"words": rows, "late": .1, "sure": 1.0}] * 2 + [{"error": "unsure", "sure": .2}, {"error": "unsure"}], "what it says")
    expect(did, [("load", 16000), ("load", 44100), "voice", ("load", 16000)], "what it did")


class _Times:
    """The part of the app that remembers when each word is sung, with made-up listening."""
    WORDS = "[00:01.00]boats on the water\n[00:05.00]lights along the shore"

    def __init__(self, root, answer):
        import wordtimes
        me, self.jobs, self.synced, self.seconds, self.answer = self, [], self.WORDS, 100, answer
        root = Path(root)
        (root / "a.mp3").write_bytes(b"")
        (root / "b.mp3").write_bytes(b"")

        class X:
            folder = engines = root
            closing = False
            book = types.SimpleNamespace(find=lambda f: {"file": f, "seconds": me.seconds}, path=lambda f: root / f if (root / f).is_file() else None)

            def words(self, file):
                return me.synced, "", ""

            def changed(self):
                pass

            def run(self, script, args, on_line, started):
                me.jobs.append(json.loads(Path(args[0]).read_text(encoding="utf-8")))
                on_line("@@SYNC@@" + json.dumps({"p": .5, "step": "Listening"}))
                if me.answer:
                    on_line("@@SYNC@@" + json.dumps(me.answer))
        self.times = wordtimes.WordTimes(X())

    def ask(self, *files, hard=False):
        self.times.want(list(files), hard)
        until = time.time() + 10
        while self.times.snapshot()["busy"] and time.time() < until:
            time.sleep(.01)
        return self.times.snapshot()


ROWS = [[1.0, 2.4, [1.0, 1.3, 1.5, 1.8]], [5.1]]


@check("Words in time: a song is listened to once, the next one after it, and what's found belongs to those words and that recording")
def _(root):
    import all_words
    all_words._free_memory = lambda: 1 << 40
    t = _Times(root, {"words": ROWS, "late": 0.0, "sure": .9})
    said = t.ask("a.mp3", "b.mp3")
    expect(([Path(j["file"]).name for j in t.jobs], t.jobs[0]["do"], t.jobs[0]["lines"]), (["a.mp3"], "words", [[1.0, "boats on the water"], [5.0, "lights along the shore"]]), "what it was asked")
    expect((said["done"], said["n"], said["told"]), (["a.mp3", "b.mp3"], 2, ""), "both are done: they have the same words and length, so once was enough")
    expect((t.times.of("a.mp3", t.WORDS), list(Path(root).glob("words-*.json"))), ({"words": ROWS, "hard": False}, []), "what's kept, and no leftovers")
    t.ask("a.mp3")
    expect(len(t.jobs), 1, "asked again")
    expect(t.times.of("a.mp3", t.WORDS.replace("boats", "ships")), None, "other words")
    t.seconds = 140
    expect(t.times.of("a.mp3", t.WORDS), None, "another recording")
    t.seconds = 100
    own = "[00:01.00]<00:01.00>boats <00:01.50>on"
    t.synced = own
    t.ask("a.mp3")
    expect((len(t.jobs), t.times.of("a.mp3", own)), (1, None), "words that came with a time for each one need no listening")


@check("Words in time: singing that doesn't fit is remembered, only you can have it tried harder, and a listening that broke off is tried again")
def _(root):
    import all_words
    all_words._free_memory = lambda: 1 << 40
    t = _Times(root, {"error": "unsure"})
    expect(t.ask("a.mp3")["told"], "", "by itself it says nothing")
    expect(t.times.of("a.mp3", t.WORDS), {"words": None, "hard": False}, "kept")
    t.ask("a.mp3")
    expect(len(t.jobs), 1, "not again by itself")
    expect(("too unclear" in t.ask("a.mp3", hard=True)["told"], [j["hard"] for j in t.jobs], t.times.of("a.mp3", t.WORDS)["hard"]), (True, [False, True], True), "asked for")
    t.synced, t.answer = t.WORDS.replace("boats", "ships"), None
    expect((t.ask("a.mp3", hard=True)["told"], t.times.of("a.mp3", t.synced)), ("That didn't work this time.", None), "broken off: nothing is kept, so it can be tried again")
    t.answer = {"words": ROWS[:1]}
    t.ask("a.mp3")
    expect(t.times.of("a.mp3", t.synced), None, "an answer that doesn't fit the lines")
    all_words._free_memory = lambda: 200 << 20
    n = len(t.jobs)
    expect(("memory" in t.ask("a.mp3", hard=True)["told"], t.ask("a.mp3")["told"], len(t.jobs)), (True, "", n), "too little memory: it doesn't start, and only says so when you asked")


@check("Words you moved stay moved: they follow the song, new words start afresh, and times found by listening aren't moved twice")
def _(root):
    import extras
    keeper, saved = word_keeper(root), []
    put(Path(root) / "a.mp3")
    keeper._save_words_list = lambda: saved.append(dict(keeper.words_shift))
    keeper._song = lambda file: {"file": file}
    keeper.wordtimes = types.SimpleNamespace(of=lambda file, synced: known[0])
    known, shift, timing = [None], (lambda **data: extras.Extras.do_words_shift(keeper, dict(data, file="a.mp3"))), lambda: extras.Extras.word_timing(keeper, "a.mp3", "words")
    shift(by=-.5)
    expect((keeper.words_shift, saved[-1], timing()["shift"]), ({"a.mp3": [-.5, False]}, {"a.mp3": [-.5, False]}, -.5), "half a second earlier")
    known[0] = {"words": ROWS, "hard": False}
    expect(timing(), {"words": ROWS, "tried": True, "hard": False, "shift": 0}, "now it's known when each word is sung: what you did to the written times is over")
    shift(by=.2, exact=True)
    expect(timing()["shift"], .2, "moved on top of that")
    shift(by=0, exact=True)
    expect(keeper.words_shift, {}, "back to nothing")
    for wrong in ("1", None, True, 11, -10.5, float("nan")):
        try:
            shift(by=wrong)
            raise AssertionError("%r was taken" % wrong)
        except extras.Plain:
            pass
    shift(by=1)
    keeper.keep_words("a.mp3", _Times.WORDS, "")
    expect(keeper.words_shift, {}, "new words have times of their own")


@check("Lyric sync set up with another version of Python counts as not set up, so it's fetched again instead of failing every time")
def _(root):
    import extras
    me = object.__new__(extras.Extras)
    me.engines, me.sync_made = Path(root), None
    expect(me.sync_ready, False, "nothing there")
    put(Path(root) / "lyrics" / "faster_whisper" / "__init__.py")
    put(Path(root) / "models" / "whisper" / "model.bin")
    me.sync_made = None
    expect(me.sync_ready, True, "a kind that fits any Python")
    mine, other = "_ext.cp%d%d-win_amd64.pyd" % sys.version_info[:2], "_ext.cp39-win_amd64.pyd"
    old = put(Path(root) / "lyrics" / "ctranslate2" / other)
    me.sync_made = None
    expect(me.sync_ready, False, "made for another one")
    old.unlink()
    put(Path(root) / "lyrics" / "ctranslate2" / mine)
    me.sync_made = None
    expect(me.sync_ready, True, "made for this one")


@check("On the beat: a steady beat is found where it is, and a song without one gets none")
def _(root):
    import rhythm
    dice = __import__("random").Random(5)
    chance = [40 + dice.random() * 20 for _ in range(6100)]
    noise = lambda n: chance[n]
    drum = lambda n, every: 2400 * 2.718 ** (-(n % every) / 6) if n % every < 40 else 0
    low, mid, side = [drum(n, 50) + noise(n) for n in range(6000)], [drum(n, 50) * .3 + noise(n) for n in range(6000)], [noise(n) for n in range(6000)]
    when, bpm = rhythm.beats(low, mid, side)
    expect((bpm, 110 <= len(when) <= 121), (120, True), "two a second, for a minute (%d)" % len(when))
    expect(max(min(b % .5, .5 - b % .5) for b in when[2:-2]) <= .03, True, "each one is on the beat")
    expect(rhythm.beats([noise(n) for n in range(6000)], [noise(n + 9) for n in range(6000)], [noise(n + 5) for n in range(6000)])[0], [], "only noise")
    expect(rhythm.beats([0.0] * 6000, [0.0] * 6000, [0.0] * 6000), ([], 0), "silence")
    sings = rhythm.voice([900 if n // 200 % 2 else 30 for n in range(6000)], [60] * 6000)
    expect((min(sings[n] for n in range(500, 5500) if n // 200 % 2 and 30 < n % 200 < 170) > .7, max(sings[n] for n in range(500, 5500) if not n // 200 % 2 and 30 < n % 200 < 170) < .3), (True, True), "loud where there's singing, and only there")


@check("Work in the background really runs below normal, so the PC stays quick")
def _(root):
    import subprocess
    ask = "import sys, os; sys.path.insert(0, sys.argv[1]); import tempo; tempo.gentle()\n"
    ask += ("import ctypes; k = ctypes.WinDLL('kernel32'); k.GetPriorityClass.argtypes = [ctypes.c_void_p]; print(hex(k.GetPriorityClass(-1)))"
            if os.name == "nt" else "print(hex(os.nice(0) - os.getppid() * 0))")
    here = str(Path(__file__).resolve().parent)
    got = subprocess.run([sys.executable, "-B", "-c", ask, here], capture_output=True, text=True, timeout=60).stdout.strip()
    expect(got if os.name == "nt" else int(got or "0", 16) >= 10, "0x4000" if os.name == "nt" else True, "its priority")


@check("The songs of a download come with their album, artist and cover, also those that weren't asked for by name")
def _(root):
    app, item, _ = run_app(root, three_songs([], [[]]))
    app.queue.append(item)
    rows = {r["id"]: r for r in app.more.getting.songs(item["id"])["rows"]}
    expect(sorted(rows), sorted(item["known"]), "every song it knows of")
    expect({r["state"] for r in rows.values()}, {"done"}, "how they went")
    expect(all(set(r) >= {"title", "artists", "album", "by", "cover", "seconds"} for r in rows.values()), True, "what the page needs to draw them")
    pic = "https://i.scdn.co/image/abc"
    app.more.getting.know_covers([{"id": "r1", "cover": pic, "missing": [{"id": "a" * 22}]}, {"id": "r2", "cover": pic, "missing": [{"id": "b" * 22}]}], {"r1"})
    rows = {r["id"][0]: r["cover"] for r in app.more.getting.songs(item["id"])["rows"]}
    expect((rows["a"], rows["b"] != pic), (pic, True), "only the covers of what was added")


# ---- working with a song's sound, and Discord ----------------------------------------------------------

@check("The key of a song: made-up chords in all 24 keys are told apart, and silence has none")
def _(root):
    import array
    import math
    import tempo
    rate, right = tempo.RATE, 0
    def chord(root_, minor):
        notes, n = [48 + root_, 60 + root_, 63 + root_ + (not minor), 67 + root_, 72 + root_], rate
        steps = [2 * math.pi * 440 * 2 ** ((k - 69) / 12) / rate for k in notes]
        return [sum(math.sin(s * i) + .4 * math.sin(2 * s * i) for s in steps) * math.exp(-i / n) * .1 for i in range(n)]
    known = {}
    for root_ in range(12):
        for minor in (0, 1):
            x = []
            for step, m in ([(0, 0), (5, 0), (7, 0), (0, 0)] if not minor else [(0, 1), (5, 1), (7, 0), (0, 1)]) * 2:
                key = ((root_ + step) % 12, m)
                known[key] = known.get(key) or chord(*key)
                x += known[key]
            raw = array.array("f", x)
            if sys.byteorder != "little":
                raw.byteswap()
            right += tempo.key(raw.tobytes()) == root_ + 12 * minor
    expect(right >= 22, True, "keys that were told right: %d of 24" % right)
    expect(tempo.key(bytes(rate * 4 * 20)), -1, "silence")


@check("A song's parts, clips and joins: names are safe, they never land in your library, and odd wishes are turned down")
def _(root):
    import studio
    root = Path(root)
    expect(studio.tidy_name('AC/DC: "Live?" <1>\n. '), "AC DC Live 1", "a name for a folder")
    expect([studio.number(v, 0, 10) for v in (3, "4.5", -1, 11, "x", None, float("nan"), float("inf"))], [3.0, 4.5, None, None, None, None, None, None], "numbers")
    class Book:
        place = root / "Music"
        def library(self): return str(self.place)
    class Extras:
        folder, book, engines = root, Book(), root / "engines"
        changed = staticmethod(lambda: None)
    class App:
        import threading
        lock = threading.RLock()
    real = Path.home
    Path.home = staticmethod(lambda: root)
    try:
        s = studio.Studio(App(), Extras())
        (root / "Music").mkdir()
        expect(s.home("splits"), root / "Nightsung splits", "when your library is the Music folder")
        Book.place = root / "Other" / "Library"
        expect(s.home("splits"), root / "Music" / "Nightsung splits", "when it's somewhere else")
        Book.place = root
        expect(s.home("clips"), root / "Nightsung clips", "when the library holds everything")
    finally:
        Path.home = real
    out = root / "made" / "Song"
    out.mkdir(parents=True)
    (out / "Voice.wav").write_bytes(b"x")
    s.made["a.mp3"] = str(out)
    s.follow({"a.mp3": "b/a.mp3"})
    expect((list(s.parts("b/a.mp3")), s.parts("a.mp3"), studio.Studio(App(), Extras()).made), (["Voice"], {}, {"b/a.mp3": str(out)}), "the parts follow the song")
    (out / "Voice.wav").unlink()
    expect(s.parts("b/a.mp3"), {}, "parts that were thrown away")
    expect(s.missing(True) > s.missing(False) > 60, True, "what has to be fetched")


@check("Discord: only when it's on, only what's playing, and it's cleared when the music stops or the app closes")
def _(root):
    import presence
    sent = []
    class Pipe:
        def __init__(self, app_id):
            if app_id == "0":
                raise ConnectionRefusedError("no")
            sent.append("hello " + app_id)
        def ask(self, code, data): sent.append(data["args"]["activity"])
        def close(self): sent.append("bye")
    class App:
        have = {"discord": False, "discord_id": "123"}
        def option(self, name): return self.have[name]
    now = {"title": "Song", "artist": "Band", "album": "X", "at": 10, "long": 200, "since": 1000.0}
    shown = presence.activity(now)
    expect((shown["type"], shown["details"], shown["state"], shown["timestamps"]), (2, "Song", "Band", {"start": 990000, "end": 1190000}), "what's shown")
    expect(len(presence.activity(dict(now, title="A", album="Z", artist=""))["details"]) >= 2, True, "Discord wants two letters")
    kept = presence.Pipe, presence.REST, presence.APP_ID
    presence.Pipe, presence.REST, presence.APP_ID = Pipe, .01, ""
    def until(what):
        for _ in range(300):
            if what():
                return True
            time.sleep(.01)
        return False
    try:
        p = presence.Presence(App(), lambda: None)
        p.set(now)
        time.sleep(.05)
        expect((sent, p.thread), ([], None), "while it's off, nothing goes out")
        App.have["discord"] = True
        p.set(now)
        expect(until(lambda: len(sent) == 2) and sent[0] == "hello 123" and sent[1]["details"] == "Song", True, "a song starts")
        p.set(None)
        expect(until(lambda: len(sent) == 3) and sent[2] is None, True, "paused")
        p.set(now)
        expect(until(lambda: len(sent) == 4), True, "and on again")
        p.close()
        expect((sent[-2:], p.thread.is_alive()), ([None, "bye"], False), "the app closes")
        App.have["discord_id"] = "0"
        q = presence.Presence(App(), lambda: None)
        q.set(now)
        expect(until(lambda: "application ID" in q.told), True, "a wrong number is said")
    finally:
        presence.Pipe, presence.REST, presence.APP_ID = kept
    if sys.platform != "win32":                      # the real connection, with a stand-in for Discord
        import socket, struct, tempfile, threading
        with tempfile.TemporaryDirectory() as short:
            place, got = os.environ.get("XDG_RUNTIME_DIR"), []
            os.environ["XDG_RUNTIME_DIR"] = short
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(short + "/discord-ipc-0"), server.listen(1)
            def serve():
                c, _ = server.accept()
                for answer in ({"evt": "READY"}, {"evt": None}):
                    code, size = struct.unpack("<II", c.recv(8))
                    got.append((code, json.loads(c.recv(size))))
                    body = json.dumps(answer).encode()
                    c.sendall(struct.pack("<II", 1, len(body)) + body)
                c.close()
            threading.Thread(target=serve, daemon=True).start()
            pipe = presence.Pipe("42")
            pipe.ask(1, {"cmd": "SET_ACTIVITY"})
            pipe.close(), server.close()
            os.environ.pop("XDG_RUNTIME_DIR") if place is None else os.environ.update(XDG_RUNTIME_DIR=place)
            expect(got, [(0, {"v": 1, "client_id": "42"}), (1, {"cmd": "SET_ACTIVITY"})], "what Discord hears")


@check("The mini player and the piece that joins two songs: the page is there, and only your own page may ask for sound")
def _(root):
    here = Path(md.__file__).resolve().parent
    mini, listen = (here / "mini.html").read_text(encoding="utf-8"), (here / "listen.js").read_text(encoding="utf-8")
    rust = (here / "desktop" / "src" / "main.rs")
    asked = set(re.findall(r'app\("(mini[a-z-]*)"\)', mini)) | set(re.findall(r'/nightsung/(mini[a-z-]*)"', listen))
    expect(asked, {"mini", "mini-app", "mini-close", "mini-move"}, "what the page asks the window for")
    if rust.is_file():
        code = rust.read_text(encoding="utf-8")
        expect([a for a in asked if '"%s" =>' % a not in code], [], "asked for, and the window doesn't know it")
    expect(set(re.findall(r'ask\("(\w+)"', mini)) - set(re.findall(r'm\.do === "(\w+)"', listen)) - {"here"}, set(), "what the mini player asks the app for")
    code = Path(md.__file__).read_text(encoding="utf-8")
    expect('path in ("/api/join", "/api/part")' in code and "self._token() != APP.token or not self._is_token" in code, True, "a phone or another page gets no sound there")


@check("YouTube next to the app: every button is known to the window, and nothing but a YouTube link gets to the Download box")
def _(root):
    here = Path(md.__file__).resolve().parent
    frame, page = (here / "yt.html").read_text(encoding="utf-8"), (here / "ytside.js").read_text(encoding="utf-8")
    rust = here / "desktop" / "src" / "side.rs"
    asked = {"side-" + a for a in re.findall(r'\bapp\("(\w+)"', frame)} | set(re.findall(r'/nightsung/(side[a-z-]*)"', page))
    expect(asked, {"side", "side-go", "side-back", "side-close", "side-corner", "side-wide", "side-pause"}, "what the pages ask the window for")
    if rust.is_file():
        code = rust.read_text(encoding="utf-8") + (here / "desktop" / "src" / "main.rs").read_text(encoding="utf-8")
        expect([a for a in asked if '"%s" =>' % a not in code], [], "asked for, and the window doesn't know it")
        expect('u.scheme() == "https" && belongs(u)' in code, True, "only YouTube opens there")
    expect('/^https:\\/\\/www\\.youtube\\.com\\/(watch\\?v=|shorts\\/)[\\w-]+$/' in page and "innerHTML = n." not in frame, True, "what YouTube's page says is only text")


@check("None of these checks asked a real site whether the internet is there")
def _(root):
    expect((ASKED, md.live_sort._probe is NOBODY, md.live_sort._last[0]), ([], True, 0.0), "the looks that got through")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("\n  Auto-sort test (made-up files in a temporary folder, nothing is downloaded)\n")
    failed = 0
    with tempfile.TemporaryDirectory(prefix="NightsungTest-", ignore_cleanup_errors=True) as own:
        tempfile.tempdir = own      # the app sweeps old YouTube passes out of the temp folder when it starts (tube.py):
        try:                        # in here, that can't take the pass of a Nightsung that's running
            for title, fn in CHECKS:
                ls._STYLES.clear()
                with tempfile.TemporaryDirectory(prefix="MusicSortTest-", ignore_cleanup_errors=True) as root:
                    try:
                        fn(root)
                        print("  PASS   " + title)
                    except Exception as exc:
                        failed += 1
                        print("  FAIL   %s\n         %s: %s" % (title, type(exc).__name__, exc))
        finally:
            tempfile.tempdir = None
    print("\n  %d passed, %d failed\n" % (len(CHECKS) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
