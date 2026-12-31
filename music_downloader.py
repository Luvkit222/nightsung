"""Nightsung - a friendly window on top of spotDL.

Standard library only. Runs a tiny web server on 127.0.0.1, opens index.html
in an app-style browser window, and runs spotDL as a separate process
([python, "-m", "spotdl", ...], never through a shell, console hidden).
"""

import collections
import ctypes
import hashlib
import http.server
import itertools
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path


def newer_python():
    """The download engine needs Python 3.11. An older one opens the app with a newer one that's on this PC too, or says what to get."""
    newest = "import sys; sys.exit(sys.version_info < (3, 11))"
    here = [[os.path.join(folder, "pythonw.exe")] for folder in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(folder)]
    for python in here + [["pyw", "-3"]]:
        try:
            if subprocess.call(python + ["-c", newest]) == 0:
                return subprocess.call(python + [os.path.abspath(__file__)] + sys.argv[1:])
        except OSError:                     # not there
            pass
    if "--quiet" not in sys.argv[1:]:
        ctypes.windll.user32.MessageBoxW(None, "Nightsung needs Python 3.11 or newer, and the Python on this computer is older.\n\n"
                                         "How to get it: open the Microsoft Store, search for Python 3.13 and click Get. Or get it from "
                                         "python.org/downloads.\n\nThen open Nightsung again.", "Nightsung", 0x50040)
    return 1


if __name__ == "__main__":                  # before any other file of the app: after a power cut during an update they may not fit together
    if sys.version_info < (3, 11):
        sys.exit(newer_python())
    import _finish_update
    _finish_update.at_start()

import activity
import catalog
import extras
import cleanup
import failed_songs
import gentle
import getting
import keep
import lanes
import places
import library_sorter
import live_sort
import meter
import namer
import organizer
import phone
import songbook
import tagger
import tube

APP_NAME = "Nightsung"
APP_DIR = Path(__file__).resolve().parent
PAGE_FILE = APP_DIR / "index.html"
SETTINGS_FILE = APP_DIR / "settings.json"
RUN_FILE = APP_DIR / ".running.json"
LOG_FILE = APP_DIR / "music_downloader.log"
LIVE_FILE = APP_DIR / "spotdl_live.py"     # runs spotDL and reports each song for the Live sort
SPOTIFY_FILE = APP_DIR / "spotify_songs.py"   # lists the songs in Spotify playlists, to compare

IS_WINDOWS = os.name == "nt"
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0

# How long to wait with no window open before closing down (only when idle).
IDLE_EXIT_SECONDS = 30
# How long to wait for the very first window to connect.
FIRST_WINDOW_GRACE_SECONDS = 180

FORMATS = ("mp3", "m4a")
THEMES = ("light", "dark")
VIDEO_FILE = APP_DIR / "videos.py"             # finds and downloads music videos
LIVE_MARK = "@@LIVE@@"     # lines spotdl_live.py prints for the Live sort, not for people
SPOTIFY_MARK = "@@SPOTIFY@@"   # ...and spotify_songs.py for the Organize page
VIDEO_MARK = "@@VIDEO@@"       # ...and videos.py
VIDEOS_WAIT = "Music videos have to wait until YouTube is back. Click Try again then."
FINDER_FILE = APP_DIR / "songfinder.py"        # looks up a song's words
FIND_MARK = "@@FIND@@"
PAGE_PARTS = {"/launch.js": "text/javascript", "/gapless.js": "text/javascript", "/cards.js": "text/javascript", "/studio.js": "text/javascript", "/visual.js": "text/javascript", "/depth.js": "text/javascript", "/studio.css": "text/css", "/copylists.js": "text/javascript", "/covers.js": "text/javascript", "/titlebar.js": "text/javascript", "/welcome.js": "text/javascript", "/dropin.js": "text/javascript", "/dropin.css": "text/css", "/places.js": "text/javascript", "/fresh.js": "text/javascript", "/about.js": "text/javascript", "/wrapped.js": "text/javascript", "/ytside.js": "text/javascript", "/wrapped.css": "text/css", "/welcome.css": "text/css", "/covers.css": "text/css", "/insync.js": "text/javascript", "/library.js": "text/javascript", "/library.css": "text/css", "/more.js": "text/javascript", "/more.css": "text/css",
              "/newer.js": "text/javascript", "/latest.js": "text/javascript", "/latest.css": "text/css",
              "/assist.js": "text/javascript", "/assist.css": "text/css",
              "/phone.js": "text/javascript", "/phone.css": "text/css",
              "/tasks.js": "text/javascript", "/tasks.css": "text/css", "/glide.js": "text/javascript",
              "/home.js": "text/javascript", "/listen.js": "text/javascript", "/carry.js": "text/javascript", "/lyrics.js": "text/javascript", "/doctor.js": "text/javascript", "/musicmatch.js": "text/javascript","/home.css": "text/css",
              "/musicapp.css": "text/css", "/sonora.css": "text/css", "/sonora.js": "text/javascript",
              "/scdl.js": "text/javascript", "/scdl.css": "text/css",
              "/profile.js": "text/javascript", "/profile.css": "text/css",
              "/activity.js": "text/javascript", "/activity.css": "text/css", "/livesort.js": "text/javascript", "/livesort.css": "text/css",
              "/failed.js": "text/javascript", "/failed.css": "text/css",
              "/offers.js": "text/javascript", "/offers.css": "text/css", "/tubewindow.js": "text/javascript",
              "/get.js": "text/javascript", "/get.css": "text/css", "/joined.js": "text/javascript", "/joined.css": "text/css",
              "/quick.js": "text/javascript", "/quick.css": "text/css", "/colours.js": "text/javascript", "/colours.css": "text/css",
              "/recap.js": "text/javascript", "/recap.css": "text/css",
              "/casting.js": "text/javascript", "/casting.css": "text/css",
              "/nowplaying.js": "text/javascript", "/nowplaying.css": "text/css",
              "/support.js": "text/javascript", "/support.css": "text/css", "/trail.js": "text/javascript", "/icon.svg": "image/svg+xml"}    # files index.html uses
PIECE = 2_000_000              # bytes of a song or video sent at a time, so a file is never held open

# What you can choose on the Controls page: name -> (to start with, the choices). A plain
# True or False is a switch.
OPTIONS = {
    "auto_sort": (True, None), "live_sort": (True, None),
    "ask_first": (False, None),                             # wait for your OK before filing
    "auto_compare": (False, None),                          # compare with Spotify when the app opens
    "auto_get": (False, None),                              # ...and download what's missing
    "start_button": (True, None),                           # src/main.rs lets Start buttons open the app
    "auto_retry": (True, None),                             # try failed songs again by itself
    "already": ("library", ("library", "release", "off")),  # what counts as having a song
    "singles": ("match", ("match", "folders", "loose")),
    "use_types": (True, None),                              # Albums, EPs and Singles folders
    "layout": ("auto", ("auto", "types", "release", "year", "types-year")),   # how folders are arranged
    "split_av": (True, None),                               # "Album (Audio)" and "Album (Video)" folders
    "type_folders": (True, None),                           # every artist gets an Albums, an EPs and a Singles folder
    "empty_folders": (True, None),                          # folders with nothing left in them are removed
    "single_max": (3, (1, 2, 3, 4, 5, 6)),
    "album_min": (10, (7, 8, 9, 10, 11, 12)),
    "versions": (False, None),                              # a live version counts as the same song
    "length": (True, None),                                 # the lengths must match
    "videos": (False, None),                                # get the music videos too
    "video_height": (1080, (480, 720, 1080, 2160)),
    "name_style": (namer.NORMAL, None),
    "fix_junk": (True, None), "fix_feat": (False, None), "fix_spaces": (True, None),
    "fix_caps": ("keep", namer.CAPS), "fix_tags": (False, None), "fix_places": (True, None),
    "show_review": (False, None),                           # the Library page shows the Review folder too
    "auto_words": (True, None),                             # find a song's words when it's played
    "auto_sync": (False, None),                             # ...and work out when each line is sung
    "auto_exact": (True, None),                             # once Lyric sync is set up: listen to a song you play, to know when each word is sung
    "get_words": (False, None), "auto_covers": (False, None),
    "get_genre": (True, None),                              # look up a new song's genre
    "recommend": (True, None),                              # find copies of songs that failed
    "new_music": (True, None),                              # look for your artists' new releases
    "at_once": (0, (0, 1, 2, 3, 4, 5, 6, 8, 10, 12)),          # songs that download at the same time; 0: found out by itself (lanes.py)
    "hear_words": (True, None),                             # write down what's sung, to find out what a song is
    "watch_videos": (False, None),                          # show the AI helper pictures from videos nobody knows
    "phone": (False, None),                                 # use the app on your phone
    "offer_links": (True, None),                            # a link you copied is offered when you open the app
    "tell_ready": (True, None),                             # a Windows message when a download is done
    "cover_colours": (True, None),                          # the page takes on the colours of the cover that's playing
    "launch": ("hole", ("hole", "record", "covers", "city", "stars", "rings", "surprise", "simple", "off")),   # what plays while the app starts (launch.js)
    "welcome": (0, (0, 1, 2, 3, 4, 5)),                     # the screens of the first start (welcome.js): the one you're on, 0 once they're done
    "discord": (False, None),                              # the song you're playing in your Discord status (presence.py)
    "discord_id": ("", None),
    "stay_open": (False, None),                             # keep going when its window is closed
    "auto_tempo": (True, None),                             # work out each song's tempo, in the background (tempo.py)
    "auto_update": (True, None),                            # get new versions by itself (updater.py)
    "ai": ("", None), "ai_model": ("", None), "ai_address": ("", None),    # the AI helper
}
PORT = 47615        # the page looks here to see if the app is open already
PRESETS = {
    "auto": {"auto_sort": True, "ask_first": False, "auto_compare": True, "auto_get": True, "auto_retry": True},
    "manual": {"auto_sort": True, "ask_first": True, "auto_compare": False, "auto_get": False, "auto_retry": False},
}

RETRY_PAUSE = 4     # seconds before the first extra try; longer before each later one
SONG_WAIT = 15      # seconds Quit waits for songs that are being changed right now
# How failed songs are tried again: the same way once more, then other places.
FIX_PASSES = ((), ("youtube",), (), ("soundcloud", "bandcamp"))

# File names (variables confirmed in `spotdl --help`, "--output"):
#   single song              ->  Artist - Title
#   album                    ->  Album \ Artist - Title
#   playlist                 ->  Playlist \ Artist - Title
#   artist                   ->  Artist \ Album \ Artist - Title
# For an artist link spotDL sets {list-name} to the artist's name.
TEMPLATES = {
    "track": "{artists} - {title}.{output-ext}",
    "album": "{album}/{artists} - {title}.{output-ext}",
    "playlist": "{list-name}/{artists} - {title}.{output-ext}",
    "artist": "{list-name}/{album}/{artists} - {title}.{output-ext}",
    "songs": "{artists} - {title}.{output-ext}",      # the missing songs from the Organize page
}
KIND_WORDS = {"track": "Song", "album": "Album", "playlist": "Playlist", "artist": "Artist", "songs": "Songs"}

# The steps spotDL reports for each song (`--simple-tui` lines "Song: Step"), and how
# far along each one is, following spotDL's own progress handler: searching 25%,
# audio info 40%, downloading 40-70%, converting 70-95%, tagging 95%. spotDL doesn't
# print the in-between percentages, so a step counts as its midpoint.
STEP_FRACTION = {
    "Searching for song": 0.25,
    "Getting audio meta": 0.40,
    "Downloading": 0.55,
    "Converting": 0.82,
    "Embedding metadata": 0.95,
}

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
COUNT_RE = re.compile(r"\b(\d+)\s*/\s*(\d+)\s+complete\b", re.I)
FOUND_RE = re.compile(r"Found (\d+) songs? in (.+) \((\w+)\)\s*$")
SONG_RE = re.compile(
    r"^(.+?): (Searching for song|Getting audio meta|Downloading|Converting|"
    r"Embedding metadata|Done|Skipped|Error)\s*$")
SKIPPING_RE = re.compile(r"^Skipping (.+?) \(file already exists\)")
PROBLEM_RE = re.compile(
    r"error|failed|no results found|could not|couldn't|unable to|traceback|exception",
    re.I,
)
# Ordinary progress lines; a word like "Error" in these is just part of a song's title.
# So is "Failed to fetch secrets... Falling back to default secret": spotDL simply carries on.
NORMAL_LINE_RE = re.compile(r'^(?:Downloaded "|Skipping |Processing query: |Found \d+ songs? in )'
                            r'|Falling back to default secret')
SPOTIFY_RE = re.compile(
    r"^https://open\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?"
    r"(track|album|playlist|artist)/([A-Za-z0-9]{10,40})/?(?:[?#].*)?$")
SPOTIFY_OTHER_RE = re.compile(
    r"^https://open\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?(\w+)/", re.I)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def is_problem_line(text):
    """Is this spotDL output line about something going wrong?"""
    m = SONG_RE.match(text)
    if m:
        return m.group(2) == "Error"
    if NORMAL_LINE_RE.search(text) or COUNT_RE.search(text):
        return False
    return bool(PROBLEM_RE.search(text))


def trim_log(limit=200_000):
    """Keep the log from growing forever, without losing the latest history."""
    try:
        if LOG_FILE.stat().st_size > limit:
            tail = LOG_FILE.read_bytes()[-limit // 2:].split(b"\n", 1)[-1]
            LOG_FILE.write_bytes(tail)
    except OSError:
        pass


def log_to_file(text):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text.rstrip() + "\n")
    except OSError:
        pass


def message_box(text, title=APP_NAME, icon=0x40):
    """Plain Windows message box (works without a console)."""
    if IS_WINDOWS:
        try:
            # MB_OK | icon | MB_SETFOREGROUND | MB_TOPMOST
            ctypes.windll.user32.MessageBoxW(None, text, title, icon | 0x10000 | 0x40000)
            return
        except Exception:
            pass
    print(text)


def console_python():
    """The python.exe to run spotDL with (pythonw.exe -> python.exe next to it)."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        candidate = exe.with_name("python.exe")
        if candidate.exists():
            return str(candidate)
    return str(exe)


def child_env(args=()):
    env = os.environ.copy()
    if args and APP:
        env.update(APP.tube.env(args))             # your pass for YouTube, for the programs that talk to it
    env.update(
        PYTHONIOENCODING="utf-8",
        PYTHONUTF8="1",
        PYTHONUNBUFFERED="1",
        NO_COLOR="1",
        TERM="dumb",
        COLUMNS="160",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
    )
    return env


def music_folder():
    """The user's real Music folder."""
    return _known_folder("{4BD8D571-6D19-48D3-BE97-422220080E43}", "Music")


def downloads_folder():
    """The user's real Downloads folder (even if it was moved)."""
    return _known_folder("{374DE290-123F-4565-9164-39C4925E467B}", "Downloads")


def _known_folder(ident, name):
    if IS_WINDOWS:
        try:
            import uuid
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", wintypes.DWORD),
                    ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            u = uuid.UUID(ident)
            guid = GUID(u.fields[0], u.fields[1], u.fields[2],
                        (ctypes.c_ubyte * 8).from_buffer_copy(u.bytes[8:]))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(
                    ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0:
                value = out.value
                ctypes.windll.ole32.CoTaskMemFree(out)
                if value:
                    return Path(value)
        except Exception:
            pass
    return Path.home() / name


def simple_name(text):
    """Lower-case letters and digits only, to compare song names with file names."""
    return re.sub(r"[\W_]+", "", text, flags=re.UNICODE).lower()


def name_limit(folder, kind):
    """Longest file name that keeps the whole path under Windows' 260-character limit.

    Leaves room for the album/playlist (and artist) folder names spotDL adds.
    """
    room_for_folders = {"track": 0, "album": 70, "playlist": 70, "artist": 140, "songs": 0}[kind]
    return max(60, min(180, 250 - len(str(folder)) - room_for_folders))


def _title_key(stem):
    """Simplified 'title' part of 'Artists - Title' (spotDL may shorten the artists)."""
    return simple_name(stem.split(" - ", 1)[1] if " - " in stem else stem)


def name_matches(stem, display_names):
    """Does a file name belong to one of these spotDL song names ('Artists - Title')?"""
    s_full, s_title = simple_name(stem), _title_key(stem)
    for name in display_names:
        n_full, n_title = simple_name(name), _title_key(name)
        if s_full == n_full:
            return True
        if len(s_title) >= 6 and len(n_title) >= 6 and (
                n_title.startswith(s_title) or s_title.startswith(n_title)):
            return True
    return False


def check_link(line):
    """Returns (kind, clean_url, None) or (None, None, reason)."""
    text = line.strip().strip("<>\"'")
    m = SPOTIFY_RE.match(text)
    if m:
        kind, ident = m.group(1), m.group(2)
        return kind, "https://open.spotify.com/%s/%s" % (kind, ident), None
    if text.lower().startswith(("https://spotify.link/", "http://spotify.link/")):
        return None, None, ("This is a short Spotify link. In Spotify, click Share > Copy link "
                            "on a computer, which gives a link starting with "
                            "https://open.spotify.com")
    other = SPOTIFY_OTHER_RE.match(text)
    if other:
        what = {"episode": "a podcast episode", "show": "a podcast", "user": "a user profile",
                "genre": "a genre page", "concert": "a concert", "audiobook": "an audiobook",
                "collection": "your Liked Songs (that needs a Spotify login)"}.get(
                    other.group(1).lower(), "a kind of Spotify page")
        return None, None, ("This is %s. Only song, album, playlist or artist links "
                            "can be downloaded." % what)
    if text.lower().startswith("http://open.spotify.com/"):
        return check_link("https://" + text[len("http://"):])
    return None, None, ("Not a Spotify link. Links must start with https://open.spotify.com "
                        "and point to a song, album, playlist or artist.")


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

def load_settings():
    return keep.read(SETTINGS_FILE) or {}


def save_settings(data):
    keep.write(SETTINGS_FILE, data, indent=2)


# --------------------------------------------------------------------------
# Running processes with live output
# --------------------------------------------------------------------------

def run_streamed(args, on_line, cwd, answer_yes=False, on_start=None):
    """Run a program, hide its console, call on_line for each output line.

    Returns the exit code. Never uses a shell. If answer_yes is set, "y" is
    typed for any yes/no question; otherwise the program gets no input at all.
    """
    env = child_env(args)
    try:
        return _run(args, on_line, cwd, env, answer_yes, on_start)
    finally:
        if env.get(tube.ENV) and APP:
            APP.tube.done(env[tube.ENV])


def _run(args, on_line, cwd, env, answer_yes, on_start):
    proc = subprocess.Popen(
        args,
        cwd=str(cwd),
        stdin=subprocess.PIPE if answer_yes else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        creationflags=CREATE_NO_WINDOW,
    )
    if on_start:
        on_start(proc)
    if answer_yes:
        try:
            proc.stdin.write(b"y\n" * 5)
            proc.stdin.close()
        except OSError:
            pass

    buf = b""
    last = None
    while True:
        chunk = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(4096)
        if not chunk:
            break
        buf += chunk
        parts = re.split(rb"\r\n|\r|\n", buf)
        buf = parts.pop()
        for raw in parts:
            line = ANSI_RE.sub("", raw.decode("utf-8", "replace")).rstrip()
            if line.strip() and line != last:
                last = line
                on_line(line)
    if buf.strip():
        line = ANSI_RE.sub("", buf.decode("utf-8", "replace")).rstrip()
        if line.strip() and line != last:
            on_line(line)
    return proc.wait()


def kill_tree(proc):
    """Stop a process and everything it started (spotDL, yt-dlp, FFmpeg)."""
    if proc is None or proc.poll() is not None:
        return
    if IS_WINDOWS:
        taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        try:
            subprocess.run([taskkill, "/PID", str(proc.pid), "/T", "/F"],
                           stdin=subprocess.DEVNULL, capture_output=True,
                           creationflags=CREATE_NO_WINDOW, timeout=30)
        except Exception as exc:
            log_to_file("taskkill failed: %r" % exc)
    try:
        proc.kill()
    except OSError:
        pass


PROBE_SCRIPT = r"""
import json, shutil
from pathlib import Path
out = {}
try:
    from importlib.metadata import version
    out["version"] = version("spotdl")
except Exception as exc:
    out["version"] = None
for name in ("ffmpeg", "deno"):
    try:
        mod = __import__("spotdl.utils." + name, fromlist=["x"])
        out[name] = bool(getattr(mod, "is_" + name + "_installed")())
    except Exception:
        local = Path.home() / ".spotdl" / (name + ".exe")
        out[name] = bool(shutil.which(name) or local.is_file())
print("@@PROBE@@" + json.dumps(out))
"""


def probe_setup():
    """Ask the Python that runs spotDL what is installed."""
    try:
        res = subprocess.run(
            [console_python(), "-c", PROBE_SCRIPT],
            cwd=str(APP_DIR),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=child_env(),
            creationflags=CREATE_NO_WINDOW,
            timeout=180,
        )
        text = res.stdout.decode("utf-8", "replace")
        for line in text.splitlines():
            if line.startswith("@@PROBE@@"):
                return json.loads(line[len("@@PROBE@@"):])
    except Exception as exc:
        log_to_file("probe failed: %r" % exc)
    return {"version": None, "ffmpeg": False, "deno": False}


# --------------------------------------------------------------------------
# Filing finished songs into the music library
# --------------------------------------------------------------------------

def title_keys(name):
    """Possible titles in "Artist - Title" (either part may contain " - " itself)."""
    parts = name.split(" - ")
    return {library_sorter.simple(" - ".join(parts[i:]))
            for i in range(min(1, len(parts) - 1), len(parts))}


def file_key(path):
    """The title in a file called "01 - Title.mp3"."""
    return library_sorter.simple(path.stem.split(" - ", 1)[-1])


class Filing:
    """Files one queue item's songs into the library while spotDL keeps downloading.

    Runs in its own thread, so a slow disk or a slow MusicBrainz answer never holds
    up a download.
    """

    def __init__(self, app, item, library, live):
        self.app, self.item, self.library, self.live = app, item, library, live
        library.tidy_later()
        self.exact = False        # spotDL is telling us exactly which file is which song
        self.busy = collections.Counter()   # song name -> how many of it spotDL is fetching now
        self.before = set(library.incoming_files())
        with app.lock:             # complete songs an earlier move had to leave behind
            self.left_before = set(app.settings.get("left_in_incoming") or [])
        self.results = []
        self.handled = set()       # files already dealt with
        self.still_here = set()    # ...of which these are still in _Incoming
        self.said_singles = False
        self.ask = app.option("ask_first")
        self.jobs = queue.Queue()
        for path in item["left"]:  # this is a Retry: file these without downloading again
            self.jobs.put((None, Path(path)))
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def song_started(self, name):
        with self.app.lock:
            self.busy[name] += 1

    def song_finished(self, name, skipped=False):
        """spotDL has completely finished this song (or found it already waiting)."""
        with self.app.lock:
            self.busy[name] = max(0, self.busy[name] - 1)
        if skipped or not self.exact:
            self.jobs.put((name, None))

    def file_ready(self, song_id, path):
        """spotDL has completely finished this file."""
        self.jobs.put((song_id, Path(path)))

    def finish(self, seen, finished):
        """Wait for the filing to end, then deal with anything left over."""
        self.jobs.put(None)
        self.thread.join()
        self.library.tidy_now()
        self._sweep(seen - finished, finished)
        self._remember_leftovers()

    def _run(self):
        while True:
            job = self.jobs.get()
            if job is None:
                self.jobs.task_done()
                return
            try:
                song, path = job
                if path is None:
                    self._file_by_name(song)
                elif self.library.incoming in path.parents and path.exists():
                    self._file(path, song)
            except Exception:
                log_to_file(traceback.format_exc())
            finally:
                self.jobs.task_done()

    def before_another_try(self, unfinished, finished):
        """Put half-made files of failed songs aside, so spotDL makes them afresh."""
        self.jobs.join()
        half = {k for name in unfinished for k in title_keys(name)} - {k for name in finished for k in title_keys(name)}
        for path in self.library.incoming_files():
            if path not in self.handled and path not in self.before and file_key(path) in half:
                self.library.set_aside(path)

    def _ours(self, path):
        """Did the app download this? (Anything else in _Incoming is left alone.)"""
        return (path not in self.handled and not self.app.is_held(path)
                and (path not in self.before or str(path) in self.left_before))

    def _file_by_name(self, name):
        keys = title_keys(name)
        files = [p for p in self.library.incoming_files() if self._ours(p) and file_key(p) in keys]
        with self.app.lock:
            busy = any(n and title_keys(other) & keys for other, n in self.busy.items())
        if not busy:   # otherwise a song with the same title isn't finished: sort it out at the end
            for path in files:
                self._file(path, name)

    def _file(self, path, song=None):
        self.app.more.fill_genre(path)      # before it's filed: the folders may go by genre
        plan = self.library.preview(path) if self.ask else None
        if plan:
            self.app.hold(path, plan, song)
            result = library_sorter.Result("held", path.name, plan["artist"], plan["type"], plan["release"],
                                           "", False, False, "")
        else:
            result = self.library.file_song(path)
        self._note(path, result, song)
        if result.kind == "filed":
            self.app.more.getting.landed(self.item, self.library.filed_as)
        if result.type == "Singles" and result.kind == "filed" and not self.said_singles:
            self.said_singles = True
            self.app.add_line("(" + self.library.singles_note() + ")")

    def _leave(self, path, reason):
        self._note(path, library_sorter.Result("stuck", path.name, "", "", "", "", False, False, reason))

    def _note(self, path, result, song=None):
        self.handled.add(path)
        self.live.filed(song, result, path.name)
        place = " > ".join(p for p in (result.artist, result.type, result.release) if p)
        if result.kind == "stuck":
            self.still_here.add(path)
            log_to_file("not filed: %s - %s" % (path, result.reason))
            self.app.add_line("(Not filed: %s - %s)" % (result.name, result.reason))
        else:
            self.app.add_line("(%s: %s -> %s)" % (
                {"filed": "Filed", "held": "Waiting for your OK"}.get(result.kind, "Already in your library"),
                result.name, place))
        with self.app.lock:
            self.results.append(result)
            self.item["filed"] = sum(1 for r in self.results if r.kind == "filed")
            self.item["held"] = sum(1 for r in self.results if r.kind == "held")
            self.item["check_type"] = any(r.check_type for r in self.results)
        self.app.changed()

    def _sweep(self, unfinished, finished):
        """Songs that share a title, half-finished files, and anything unrecognised."""
        done_keys = {k for name in finished for k in title_keys(name)}
        half_keys = {k for name in unfinished for k in title_keys(name)}
        for path in self.library.incoming_files():
            key = file_key(path)
            if self.app.is_held(path):
                continue               # waiting for your OK
            if path in self.handled or (path in self.before and key not in done_keys):
                continue               # dealt with, or nothing to do with this download
            if path in self.before and str(path) not in self.left_before:
                if not any(file_key(p) == key for p in self.handled):
                    self._leave(path, "a file for it was already in there and I can't be sure "
                                      "it's complete")
            elif key in done_keys and key not in half_keys:
                self._file(path)
            elif key in half_keys and key not in done_keys:
                if self.library.set_aside(path):
                    self.app.add_line("(Half-finished file put in _Incoming \\ Unfinished: %s)" % path.name)
            else:
                self._leave(path, "I couldn't tell which artist and release it belongs to")

    def _remember_leftovers(self):
        """Note the complete songs still in _Incoming, so they can be filed later."""
        here = {str(p) for p in self.still_here if p.exists()}
        with self.app.lock:
            self.item["left"] = sorted(here)
            left = sorted(here | {p for p in self.left_before if os.path.exists(p)})
            if left != sorted(self.left_before):
                self.app.settings["left_in_incoming"] = left
                try:
                    save_settings(self.app.settings)
                except OSError:
                    pass


# --------------------------------------------------------------------------
# Application state
def art_key():
    """The key song covers are asked for with. Unlike the token it stays the same from one start to the next,
    so the window keeps the covers it has seen instead of fetching every one again. It opens covers only."""
    store = APP_DIR / "art_key.json"
    try:
        key = json.loads(store.read_text(encoding="utf-8")).get("key")
        if isinstance(key, str) and len(key) >= 24:
            return key
    except (OSError, ValueError, AttributeError):
        pass
    key = secrets.token_urlsafe(24)
    try:
        store.write_text(json.dumps({"key": key}), encoding="utf-8")
    except OSError:
        pass                     # then covers are fetched again next time, as before
    return key


# --------------------------------------------------------------------------

def far_too_many(missing, have):
    """More songs missing than there are in the folder: its drive is unplugged, or it's a new
    folder. The app must not start thousands of downloads by itself then."""
    return missing > max(100, have)


class App:
    check_link = staticmethod(check_link)
    music_folder = staticmethod(music_folder)

    def __init__(self):
        self.lanes = 0                  # songs downloading at once right now, when that's automatic
        self.lock = threading.RLock()
        self.cond = threading.Condition(self.lock)
        self.version = 0          # bumps on every state change
        self.seq = 0              # last output line number
        self.lines = collections.deque(maxlen=3000)
        self.token = secrets.token_urlsafe(24)
        self.art_key = art_key()
        self.port = None
        self.stopping = False

        self.setup = {"state": "checking", "version": None, "missing": [], "step": "",
                      "message": ""}
        self.setup_running = False
        self.queue = []           # list of item dicts, in order
        self.ids = itertools.count(1)
        self.current = None       # the item being downloaded
        self.proc = None

        self.clients = 0
        self.ever_connected = False
        self.no_client_since = time.time()
        self.warned_background = False
        self.quitting = False     # Quit was clicked
        self.updating = False     # the setup that's running is an update
        self.live = None          # the Live sort on the screen: the latest download, or two that run at the same time
        self.landing = None       # the one of the queue
        self.live_version = 0     # bumps when its songs or folders change...
        self.live_moved = 0       # ...and when only a song's progress does

        settings = load_settings()
        if not settings and not any(SETTINGS_FILE.with_name(n).exists() for n in ("likes.json", "songs_cache.json", "playlists.json", "plays.json")):
            settings["welcome"] = 1                         # somebody new
        if not settings.get("save_folder"):
            default = downloads_folder() / "Music Downloads"
            try:
                default.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                log_to_file("could not create default folder: %r" % exc)
            settings["save_folder"] = str(default)
        if settings.get("format") not in FORMATS:
            settings["format"] = "mp3"
        for name, (normal, _) in OPTIONS.items():
            if not self._fits(name, settings.get(name)):
                settings[name] = normal
        try:
            save_settings(settings)
        except OSError as exc:
            log_to_file("could not save settings: %r" % exc)
        self.settings = settings
        places.use(settings.get("places"))      # the music folders besides the main one
        self.readers = set()      # the processes reading Spotify for the Organize page
        self.meter = None         # how far along the queue is, and how long is left
        self.held = {p: v for p, v in (settings.get("held") or {}).items() if os.path.exists(p)}
        library = lambda: self.settings.get("save_folder") or downloads_folder() / "Music Downloads"
        beside = SETTINGS_FILE.with_name
        self.failed = failed_songs.FailedSongs(beside("failed_songs.json"), self.lock, self.changed)
        self.gentle = gentle.Gentle(beside("youtube.json"))
        self.tube = tube.Tube(beside("tube.json"), self.gentle, self._run_part, self.changed, self._let_in)
        self._plan_tries()
        self.organizer = organizer.Organizer(beside("organizer.json"), self.lock, self.changed, library,
                                             self._read_spotify)
        self.organizer.option = self.option
        self.organizer.after = self._compared
        self.opening_compare = False       # the comparison the app starts by itself when it opens
        self.catalog = catalog.Catalog(self.lock, self.changed, library, self._read_artist, self._owned,
                                       self._library_gone)
        self.cleanup = cleanup.Cleanup(
            beside("cleanup_log.json"), self.lock, self.changed, library,
            lambda name: self.library_options() if name == "library" else self.option(name),
            lambda: "Wait until the downloads have finished." if self.current is not None else "", self._renamed)
        self.book = songbook.Songbook(SETTINGS_FILE.parent, self.lock, self.changed, library, self.cleanup,
                                      lambda name: self.library_options() if name == "library" else self.option(name))
        self.cleanup.after = self.book.follow
        self.video_wanted = []
        self.more = extras.Extras(self, SETTINGS_FILE.parent, self._run_part, kill_tree, log_to_file, self._read_sweep)
        self.activity = activity.Activity(self, beside("activity.json"))

    def _plan_tries(self):
        """A time for the songs YouTube refused that have none yet."""
        if self.option("auto_retry"):
            self.failed.try_later(self.gentle.resting() or time.time() + 1800)

    # ---- your choices ------------------------------------------------------
    @staticmethod
    def _fits(name, value):
        normal, choices = OPTIONS[name]
        if name == "name_style":
            return isinstance(value, str) and not namer.check_style(value)
        if name in ("ai", "ai_model", "ai_address"):
            return isinstance(value, str) and len(value) <= 300
        return type(value) is type(normal) and (choices is None or value in choices)

    def option(self, name):
        with self.lock:
            return self.settings.get(name, OPTIONS[name][0])

    def library_options(self):
        with self.lock:
            s = dict(self.settings)
        tidy = lambda title: namer.tidy_title(title, s["fix_junk"], s["fix_feat"], s["fix_spaces"], s["fix_caps"])
        return {k: s[k] for k in ("singles", "use_types", "single_max", "album_min", "name_style", "split_av", "type_folders")} | {
            "tidy": tidy, "folders": dict(library_sorter.FOLDERS).get(s["layout"], "")}

    def choose(self, changes):
        """Change some options. Returns (ok, message)."""
        for name, value in changes.items():
            if name not in OPTIONS:
                return False, "That isn't something that can be changed."
            if not self._fits(name, value):
                return False, (namer.check_style(value) if name == "name_style" and isinstance(value, str) else
                               "That isn't one of the choices.")
        try:
            with self.lock:
                self.settings.update(changes)
                save_settings(self.settings)
        except OSError as exc:
            return False, "Couldn't save that choice: %s" % exc
        if {"versions", "length"} & set(changes):
            threading.Thread(target=self.organizer.sort_again, daemon=True).start()
        if {"already", "versions", "length"} & set(changes):
            self.catalog.recheck()
        if "show_review" in changes:
            self.book.look(again=True)
        if "auto_retry" in changes:
            self._plan_tries()
        self.changed()
        return True, ""

    # ---- what you have already -----------------------------------------------
    def library_note(self):
        """What spotDL's helper needs to know to leave out songs you already have."""
        with self.lock:
            return {"root": str(self.settings.get("save_folder")), "cache": str(self.organizer.cache_file),
                    "rule": self.option("already"), "versions": self.option("versions"),
                    "length": self.option("length"), "same": dict(self.organizer.same),
                    "different": sorted(self.organizer.different),
                    "have": [v["id"] for v in self.held.values() if v.get("id")],
                    "places": places.rows(), "places_cache": str(SETTINGS_FILE.with_name("places_cache.json"))}

    def _owned(self, root):
        note = self.library_note()
        return organizer.Owned.load(dict(note, rule="library" if note["rule"] == "off" else note["rule"]))

    def _library_gone(self):
        return ("Your music library folder (%s) can't be found. Plug in its drive, or pick another folder "
                "with Change folder." % self.settings.get("save_folder"))

    def _renamed(self, moved, more=False):
        """Songs got new names: what's known about them follows. `more`: others are still being renamed."""
        with self.organizer.lock:
            self.organizer.same = {k: moved.get(v, v) for k, v in self.organizer.same.items()}
            self.organizer.different = {"|".join((d.split("|", 1)[0], moved.get(d.split("|", 1)[-1], d.split("|", 1)[-1])))
                                        for d in self.organizer.different}
        self.organizer.save()
        if not more:
            self.organizer.recheck()

    # ---- songs waiting for your OK --------------------------------------------
    def is_held(self, path):
        with self.lock:
            return str(path) in self.held

    def _save_held(self):
        with self.lock:
            self.settings["held"] = dict(self.held)
            try:
                save_settings(self.settings)
            except OSError:
                pass

    def hold(self, path, plan, song):
        with self.lock:
            self.held[str(path)] = dict(plan, id=str(song or "").rsplit("/", 1)[-1])
        self._save_held()
        self.changed()

    def held_groups(self):
        groups = {}
        with self.lock:
            for path, v in self.held.items():
                g = groups.setdefault((v["artist"], v["type"], v["release"]), {
                    "artist": v["artist"], "type": v["type"], "release": v["release"], "check": False,
                    "songs": [], "paths": []})
                g["songs"].append(v["title"])
                g["paths"].append(path)
                g["check"] |= bool(v.get("check"))
        return list(groups.values())

    def file_held(self, wanted):
        """File songs that were waiting: {path: type, or "" for the type they were given}."""
        library = library_sorter.Library(Path(self.settings.get("save_folder")), options=self.library_options())
        results = []
        for path, kind in wanted.items():
            with self.lock:
                plan = self.held.get(path)
            if not plan:
                continue
            if os.path.exists(path):
                result = library.file_song(path, kind or plan["type"] or None)
                results.append(result)
                if result.kind == "stuck":
                    continue
            with self.lock:
                self.held.pop(path, None)
        self._save_held()
        self.changed()
        self.organizer.recheck()
        return bool(results), library_sorter.summary(results) or "Those songs aren't there any more."

    # ---- comparing with Spotify ------------------------------------------
    def _read_spotify(self, links, on_event):
        self.add_line("")
        self.add_line("> reading %d Spotify link%s" % (len(links), "" if len(links) == 1 else "s"))
        self._run_reader(links, on_event)

    def _read_artist(self, who, kinds, on_event):
        self.add_line("")
        self.add_line("> reading an artist's releases on Spotify: %s" % who)
        self._run_reader(["--artist", who, ",".join(kinds), str(self.option("single_max")),
                          str(self.option("album_min"))], on_event)

    def _read_sweep(self, args, on_event):
        self.add_line("")
        self.add_line("> checking your artists on Spotify")
        self._run_reader(args, on_event, lambda: self.more.sweep.stopping)

    def _read_new(self, args, on_event):
        self.add_line("")
        self.add_line("> looking for new music from your artists")
        self._run_reader(args, on_event, lambda: self.more.new.stopping)

    def _run_part(self, script, args, on_line, started=None):
        """Run one of the app's own programs (or "-m", a part of Python). Its exit code."""
        what = [script] if script == "-m" else [str(APP_DIR / script)]

        def begun(proc):
            self.readers.add(proc)
            if started:
                started(proc)

        try:
            return run_streamed([console_python()] + what + list(args), on_line, cwd=APP_DIR, on_start=begun)
        finally:
            self.readers = {p for p in self.readers if p.poll() is None}

    def _run_reader(self, args, on_event, stopped=lambda: False):
        heard = [time.time()]

        def on_line(line):
            heard[0] = time.time()
            if not line.startswith(SPOTIFY_MARK):
                self.add_line(line)
                return
            try:
                on_event(json.loads(line[len(SPOTIFY_MARK):]))
            except Exception:
                log_to_file(traceback.format_exc())

        def started(proc):
            self.readers.add(proc)
            threading.Thread(target=watch, args=(proc,), daemon=True).start()

        def watch(proc):              # no answer for two minutes: give up
            while proc.poll() is None:
                if time.time() - heard[0] > 120 or self.organizer.stopping or stopped():
                    kill_tree(proc)
                    return
                time.sleep(1)

        try:
            run_streamed([console_python(), str(SPOTIFY_FILE)] + args, on_line, cwd=APP_DIR, on_start=started)
        finally:
            self.readers = {p for p in self.readers if p.poll() is None}

    def _compared(self, fetched):
        """A comparison has finished. Automatic: download what's missing."""
        alone, self.opening_compare = self.opening_compare, False
        if fetched and self.option("auto_get") and not self.quitting:
            if alone and far_too_many(len(self.organizer.missing(None)), len(self.organizer.files)):
                return                     # the folder looks empty or new: wait for a click
            self.add_missing(skip_failed=True)

    def compare_start(self, text):
        links, rejected = [], []
        for raw in text.splitlines():
            if not raw.strip():
                continue
            kind, url, reason = check_link(raw)
            if kind == "artist":
                reason = "That's an artist. Use playlist, album or song links here."
            if not kind or kind == "artist":
                rejected.append({"line": raw.strip()[:200], "reason": reason})
            else:
                links.append(url)
        if rejected and not links:
            return {"ok": False, "message": "", "rejected": rejected}
        if len(set(links)) > 300:
            return {"ok": False, "message": "That's more than 300 links. Please use fewer.", "rejected": []}
        ok, msg = self.organizer.start(links)
        return {"ok": ok, "message": msg, "rejected": rejected}

    def add_missing(self, ids=None, skip_failed=False):
        """Put songs that are missing from this PC in the queue, as one download."""
        songs = self.organizer.missing(ids)
        if skip_failed:
            failing = {s["id"] for s in self.failed.pick()}
            songs = [s for s in songs if s["id"] not in failing and not self.more.rules.skips((s.get("artists") or [""])[0])]
        return self.add_songs(songs, "Missing songs from Spotify", "Nothing is missing.")

    def add_songs(self, songs, name, none="", effort="", cover="", by=""):
        with self.cond:
            waiting = {s["id"] for it in self.queue if it["status"] in ("waiting", "downloading")
                       for s in it["songs"]}
            wanted = [s for s in songs if s["id"] not in waiting]
            if not wanted:
                return False, ("They're already in the queue." if songs else none)
            item = self._new_item("songs", library_sorter.songs(len(wanted)), self.settings.get("format", "mp3"))
            item["songs"], item["name"], item["effort"] = wanted, name, effort
            item["cover"], item["by"] = cover, by
            self.queue.append(item)
            self.version += 1
            self.cond.notify_all()
        return True, "%s added to the queue." % library_sorter.songs(len(wanted))

    @staticmethod
    def _another_try(songs):
        """What a new try of failed songs is called in the list: its name, and who it's by when it's one song."""
        if len(songs) == 1:
            return songs[0]["title"], ", ".join(songs[0].get("artists") or [])
        return "Songs that failed before", ""

    def _let_in(self):
        """You passed YouTube's check: get the songs it was holding back."""
        songs = self.failed.pick(self.failed.refused() or {""})
        if songs and not self.quitting:
            name, by = self._another_try(songs)
            self.add_songs(songs, name, effort="again", by=by)

    def add_release_songs(self, ids):
        self.more.getting.know_covers(self.catalog.releases, ids)
        return self.add_songs(self.catalog.wanted(ids), "Missing songs: " + (self.catalog.artist.get("name") or ""),
                              "Nothing is missing from those.")

    def fix_failed(self, ids=None, effort="fix", link=""):
        """Try failed songs again: "again" the same way, "fix" every way, or from `link`."""
        waiting = 0
        if not ids:                        # all of them: not the ones that wait for a time of their own
            every = {s["id"] for s in self.failed.pick()}
            ids = every - self.failed.resting()
            waiting = len(every) - len(ids)
            if waiting and not ids:
                if self.option("auto_retry"):
                    return False, "I'll try each of these again at the time shown on it. To try one now, click Try now beside it."
                return False, "These are waiting for the time shown on them. To try one now, click Try now beside it."
            ids = ids or None
        songs = self.failed.pick(ids)
        if not songs:
            return False, "That song is no longer in the list."
        if link:
            link, why = failed_songs.check_pick(link)
            if not link:
                return False, why
            songs, effort = [dict(songs[0], link=link)], "once"
        name, by = self._another_try(songs)
        ok, said = self.add_songs(songs, name, effort=effort, by=by)
        if ok and waiting:
            if self.option("auto_retry"):
                said += " I'll try the other %s at the time shown on %s." % (("one", "it") if waiting == 1 else (waiting, "them"))
            else:
                if waiting == 1:
                    said += " The other one is waiting for the time shown on it."
                else:
                    said += " The other %d are waiting for the time shown on them." % waiting
        return ok, said

    # ---- change notification -------------------------------------------
    def changed(self):
        with self.cond:
            self.version += 1
            self.cond.notify_all()

    def add_line(self, text):
        with self.cond:
            self.seq += 1
            self.lines.append((self.seq, text))
            self.cond.notify_all()

    def live_also(self, name):
        """A Live sort for songs that don't come through the queue (SoundCloud)."""
        live = live_sort.LiveSort("%s%d" % (name, time.time()), self.lock, self.live_changed)
        with self.lock:
            self.live = live_sort.shown(self.live, live)
        return live

    def live_changed(self, everything):
        with self.cond:
            if everything:
                self.live_version += 1
            else:
                self.live_moved += 1
            self.cond.notify_all()

    def snapshot(self):
        with self.lock:
            items = []
            for it in self.queue:
                items.append({k: it[k] for k in (
                    "id", "url", "kind", "kind_word", "name", "status", "done", "total",
                    "saved", "skipped", "errors", "latest", "message", "format", "folder",
                    "active", "progress", "filed", "check_type", "sorted", "held", "videos", "got_videos", "videos_wait", "cover", "by", "expect")})
                todo = self._unfinished(it)
                items[-1]["todo"], items[-1]["landed"] = len(todo), len(it["landed"])
                # every song of it that's left is in the failed list: the page shows those there
                # (and once they've been there, one that left that list was fixed or dismissed)
                over = it["status"] in ("failed", "problems")
                it["listed"] = over and bool(todo) and (it.get("listed", False) or all(s["id"] in self.failed.songs for s in todo))
                if it["listed"]:
                    items[-1]["todo"] = sum(s["id"] in self.failed.songs for s in todo)
                items[-1]["told"] = it["listed"]
                items[-1]["one"] = next(iter(it["known"] or [s["id"] for s in it["songs"][:1]]), "") if max(len(it["known"]), len(it["songs"])) == 1 else ""
            busy = {s["id"] for it in self.queue if it["status"] in ("waiting", "downloading") for s in it["songs"]}
            state = {
                "setup": dict(self.setup),
                "setup_running": self.setup_running,
                "queue": items,
                "save_folder": self.settings.get("save_folder", ""),
                "places": self.place_rows(),
                "format": self.settings.get("format", "mp3"),
                "auto_sort": self.settings.get("auto_sort", True),
                "live_sort": self.settings.get("live_sort", True),
                "quitting": self.quitting,
                "match": self.organizer.snapshot(),
                "options": {name: self.option(name) for name in OPTIONS},
                "starter": STARTER.is_file(),
                "style_choices": [list(s) for s in namer.STYLES],
                "failed": self.more.with_hints(self.failed.snapshot(busy)),
                "held": self.held_groups(),
                "catalog": self.catalog.snapshot(),
                "cleanup": self.cleanup.snapshot(),
                "library": self.book.snapshot(),
                "more": self.more.snapshot(),
                "pace": self.settings.get("pace") or 0,
                "lanes": self.lanes if self.current and not self.option("at_once") else 0,
                "tube": self.tube.snapshot(),
                "youtube_rests": gentle.words(self.gentle.resting()) if self.gentle.resting() else "",
            }
            state["activity"] = self.activity.snapshot(state)
            return state

    def meter_snapshot(self):
        with self.lock:
            if not self.meter:
                return None
            waiting = [it for it in self.queue if it["status"] == "waiting"]
            counted = sum(len(it["songs"]) or 1 for it in waiting if it["songs"] or it["kind"] == "track")
            return self.meter.snapshot(counted, sum(1 for it in waiting if not it["songs"] and it["kind"] != "track"))

    @staticmethod
    def _unfinished(it):
        return [s for k, s in it["known"].items() if k not in it["got"]]

    def has_work(self):
        """True while something is running or waiting to run."""
        with self.lock:
            if self.setup_running or self.current is not None or self.cleanup.busy or self.book.getting or self.more.latest_busy:
                return True
            ready = self.setup.get("state") == "ready"
            return ready and any(it["status"] == "waiting" for it in self.queue)

    # ---- setup -----------------------------------------------------------
    def check_setup(self, quiet=False):
        with self.lock:
            if not quiet:
                self.setup = dict(self.setup, state="checking", step="")
        self.changed()
        info = probe_setup()
        missing = []
        if not info.get("version"):
            missing.append("spotDL")
        if not info.get("ffmpeg"):
            missing.append("FFmpeg")
        if not info.get("deno"):
            missing.append("Deno")
        with self.cond:
            self.setup = {
                "state": "ready" if not missing else "needs",
                "version": info.get("version"),
                "missing": missing,
                "step": "",
                "message": self.setup.get("message", ""),
            }
            self.version += 1
            self.cond.notify_all()   # the queue may start now

    def start_setup(self):
        with self.lock:
            if self.setup_running:
                return False, "Setup is already running."
            if self.current is not None:
                return False, ("A download is running. Wait for the queue to finish, "
                               "or cancel it, then set up.")
            if self.quitting:
                return False, "The app is closing."
            self.setup_running = True
            self.updating = self.setup.get("state") == "ready"   # it works already: an update
            self.setup = dict(self.setup, state="running", step="Starting…", message="")
        self.changed()
        threading.Thread(target=self._setup_worker, daemon=True).start()
        return True, ""

    def _setup_worker(self):
        py = console_python()
        steps = [
            ("Installing or updating spotDL", [py, "-m", "pip", "install", "--upgrade", "spotdl", "yt-dlp[default]"], None),
            ("Getting FFmpeg (turns downloads into music files)", [py, "-m", "spotdl", "--download-ffmpeg"], "ffmpeg"),
            ("Getting Deno (spotDL needs it to reach YouTube)", [py, "-m", "spotdl", "--download-deno"], "deno"),
        ]
        ok = True
        try:
            for index, (label, args, helper) in enumerate(steps, 1):
                step_text = "Step %d of %d: %s" % (index, len(steps), label)
                with self.lock:
                    self.setup["step"] = step_text
                self.changed()
                self.add_line("")
                self.add_line("== " + step_text + " ==")
                if helper:
                    info = probe_setup()
                    if info.get(helper):
                        nice = {"ffmpeg": "FFmpeg", "deno": "Deno"}[helper]
                        self.add_line("%s is already installed - skipping." % nice)
                        continue
                self.add_line("> python " + " ".join(args[1:]))
                code = run_streamed(args, self.add_line, cwd=APP_DIR, answer_yes=True,
                                    on_start=self._set_proc)
                if code != 0:
                    self.add_line("(finished with exit code %d)" % code)
                    ok = False
                    break
        except Exception as exc:
            ok = False
            self.add_line("Setup stopped because of an error: %s" % exc)
            log_to_file(traceback.format_exc())
        finally:
            with self.lock:
                self.proc = None
        self.check_setup(quiet=True)
        with self.cond:
            ready = self.setup["state"] == "ready"
            if ok and ready:
                message = ("The download engine is up to date." if self.updating else
                           "Setup finished. You're ready to download.")
            elif ready:
                message = ("The update didn't finish, but you can still download. Check your "
                           "internet connection, then click Update again.")
            else:
                message = ("Setup didn't finish. Check your internet connection, then click "
                           "Set up again.")
            self.setup["message"] = message
            self.setup_running = False
            self.version += 1
            self.cond.notify_all()
        self._read_again()

    def _read_again(self):
        """Set up brought what reads the albums and covers: this program can use it right away, and looks at your music again."""
        import importlib
        import site
        try:
            site.addsitedir(site.getusersitepackages())      # a folder made just now isn't known here yet
            importlib.invalidate_caches()
            import mutagen  # noqa: F401
        except Exception:
            return
        self.book.look(True)

    # ---- the queue ------------------------------------------------------
    def add_links(self, text, fmt, videos=None):
        fmt = fmt if fmt in FORMATS else self.settings.get("format", "mp3")
        added, rejected, duplicates, new = 0, [], 0, []
        with self.cond:
            in_queue = {it["url"] for it in self.queue if it["status"] in ("waiting", "downloading")}
            for raw in (text or "").splitlines():
                line = raw.strip()
                if not line:
                    continue
                kind, url, reason = check_link(line)
                if not kind:
                    rejected.append({"line": line[:200], "reason": reason})
                    continue
                if url in in_queue:
                    duplicates += 1
                    continue
                in_queue.add(url)
                self.queue.append(self._new_item(kind, url, fmt))
                new.append(url)
                if videos is not None:
                    self.queue[-1]["videos"] = videos
                added += 1
            if fmt != self.settings.get("format"):
                self.settings["format"] = fmt
                try:
                    save_settings(self.settings)
                except OSError:
                    pass
            self.version += 1
            self.cond.notify_all()
        self.more.getting.dress_later(new)
        return {"ok": True, "added": added, "rejected": rejected, "duplicates": duplicates}

    def _new_item(self, kind, url, fmt):
        return {"id": next(self.ids), "url": url, "kind": kind, "kind_word": KIND_WORDS[kind],
                "name": "", "status": "waiting", "done": None, "total": None, "saved": 0,
                "skipped": 0, "errors": 0, "latest": "", "message": "", "format": fmt,
                "folder": "", "cancel": False, "started": 0.0,
                "active": [], "progress": None,
                "filed": 0, "check_type": False, "sorted": False, "show_folder": "", "left": [], "archive": "",
                "songs": [],                # the exact songs to get; none: whatever is at the link
                "known": {}, "got": set(),  # every song at the link, and the ones that are finished
                "effort": "",               # "", "fix" (try every way) or "once"
                "only_file": False,         # every song is downloaded: only file them
                "held": 0, "videos": self.option("videos"), "got_videos": 0, "video_note": "",
                "videos_wait": False,       # YouTube wanted proof: its music videos are still to come
                "cover": "", "by": "", "expect": 0,       # how the page shows it before it has started
                "landed": []}               # its songs that are in the library now

    def clear_completed(self):
        with self.cond:
            self.queue = [it for it in self.queue
                          if it["status"] not in ("done", "cancelled")]
            self.version += 1
            self.cond.notify_all()

    def open_folder(self, item_id=None):
        """Show the music library (or the folder a finished download went to) in Explorer."""
        folder = Path(self.settings.get("save_folder") or downloads_folder())
        with self.lock:
            it = self._find(item_id) if item_id else None
            if it and it["show_folder"] and Path(it["show_folder"]).is_dir():
                folder = Path(it["show_folder"])
            elif it and it["kind"] != "track" and it["name"] and it["folder"]:
                for candidate in (Path(it["folder"]) / it["name"],
                                  Path(it["folder"]) / re.sub(r'[<>:"/\\|?*]', "", it["name"]).strip()):
                    if candidate.is_dir():
                        folder = candidate
                        break
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if IS_WINDOWS:
                os.startfile(str(folder))  # opens File Explorer
            else:
                webbrowser.open(folder.as_uri())
            return True, ""
        except OSError as exc:
            return False, "Couldn't open the folder: %s" % exc

    def _find(self, item_id):
        for it in self.queue:
            if it["id"] == item_id:
                return it
        return None

    def item_action(self, action, item_id):
        with self.cond:
            it = self._find(item_id)
            if it is None:
                return False, "That item is no longer in the list."
            if action == "cancel":
                if it is not self.current:
                    return False, "Only the download that's running can be cancelled."
                it["cancel"] = True
                it["latest"] = "Cancelling…"
                proc = self.proc
            elif action == "remove":
                if it is self.current:
                    return False, "Cancel it first, then remove it."
                self.queue.remove(it)
                proc = None
            elif action == "retry":
                if it["status"] not in ("failed", "problems", "cancelled"):
                    return False, "Only failed or cancelled downloads can be tried again."
                self.queue.remove(it)
                fresh = self._new_item(it["kind"], it["url"], it["format"])
                fresh["name"] = it["name"]
                fresh["left"], fresh["archive"], fresh["songs"] = it["left"], it["archive"], it["songs"]
                fresh["videos"], fresh["effort"] = it["videos"], it["effort"]
                fresh["cover"], fresh["by"], fresh["landed"] = it["cover"], it["by"], it["landed"]
                if it["known"]:            # only the songs that failed or never finished
                    fresh["known"], fresh["got"] = it["known"], it["got"]
                    fresh["songs"] = self._unfinished(it)
                    fresh["only_file"] = not fresh["songs"]
                self.queue.append(fresh)
                proc = None
            else:
                return False, "Unknown action."
            self.version += 1
            self.cond.notify_all()
        if action == "cancel":
            self.add_line("(cancel requested - stopping spotDL)")
            threading.Thread(target=kill_tree, args=(proc,), daemon=True).start()
        return True, ""

    def queue_worker(self):
        while True:
            with self.cond:
                while True:
                    if self.stopping or self.quitting:
                        return
                    nxt = None
                    if not self.setup_running and self.setup.get("state") == "ready" and not self.more.getting.blocked():
                        nxt = next((it for it in self.queue if it["status"] == "waiting"), None)
                    if nxt is not None:
                        break
                    self.cond.wait(5)
                self.current = nxt
                nxt["status"] = "downloading"
                nxt["latest"] = "Starting spotDL…"
                nxt["started"] = time.time()
                folder = Path(self.settings.get("save_folder")
                              or downloads_folder() / "Music Downloads")
                nxt["folder"] = str(folder)
                if not self.meter or self.meter.ended:
                    self.meter = meter.Meter(self.settings.get("pace") or 0)
                self.meter.link()
                self.version += 1
                self.cond.notify_all()
            try:
                self._download(nxt, folder)
            except Exception as exc:
                log_to_file(traceback.format_exc())
                with self.lock:
                    nxt["status"] = "failed"
                    nxt["message"] = live_sort.explain_crash(exc, folder)
            finally:
                if self.landing:
                    self.landing.finish(nxt["status"] == "cancelled")
                with self.cond:
                    self.current = None
                    self.proc = None
                    if not any(it["status"] == "waiting" for it in self.queue):
                        self._meter_ended()
                    self.version += 1
                    self.cond.notify_all()
                if not self.quitting:   # how many are still missing now?
                    self.organizer.recheck()
                    self.catalog.recheck()
                    self.more.sweep.recheck()
                    self.more.downloaded()
                    if self.book.when:
                        self.book.look(again=True)

    def _meter_ended(self):
        self.meter.end()
        pace = self.meter.new_pace()
        if pace:
            self.settings["pace"] = pace
            try:
                save_settings(self.settings)
            except OSError:
                pass

    def _passes(self, it):
        """Where to look for the songs, one list of places per try; () is the usual ones."""
        if it["effort"] == "again":
            return ((),)
        if it["effort"] == "once":         # a link you picked: nowhere else to look
            return ((), ())
        if it["effort"] == "fix":
            return FIX_PASSES
        return ((),) + (FIX_PASSES if self.option("auto_retry") else ())

    def _download(self, it, folder):
        folder.mkdir(parents=True, exist_ok=True)
        with self.lock:
            auto_sort = it["sorted"] = self.settings.get("auto_sort", True)
            live = self.landing = live_sort.LiveSort(it["id"], self.lock, self.live_changed, "filed" if auto_sort else "saved")
            self.live = live_sort.shown(self.live, live)
            progress = self.meter or meter.Meter()
        self.live_changed(True)
        library = library_sorter.Library(folder, options=self.library_options()) if auto_sort else None
        if library:   # everything lands in _Incoming first, never straight into artist folders
            work_folder = library.incoming
            work_folder.mkdir(exist_ok=True)
            output, longest = library.output_template(), name_limit(work_folder, "artist")
        else:
            work_folder = folder
            output, longest = str(folder / TEMPLATES[it["kind"]]), name_limit(folder, it["kind"])
        temp = tempfile.mkdtemp(prefix="MusicDownloader-")
        args = [console_python()]
        at_once = self.gentle.at_once(self.option("at_once") or lanes.MOST)
        if LIVE_FILE.exists():
            note = os.path.join(temp, "library.json")
            Path(note).write_text(json.dumps(self.library_note()), encoding="utf-8")
            pace = os.path.join(temp, "pace.json")
            Path(pace).write_text(json.dumps(dict(self.gentle.note(), lanes=0 if self.option("at_once") else at_once)), encoding="utf-8")
            args += [str(LIVE_FILE), "--library", note, "--pace", pace]
        else:
            args += ["-m", "spotdl"]
        options = ["--output", output,
                   "--format", it["format"],
                   "--overwrite", "skip",
                   "--detect-formats", "mp3", "m4a",
                   "--max-filename-length", str(longest),
                   "--simple-tui",
                   "--print-errors",
                   "--threads", str(at_once)]
        if library:   # spotDL's own list of finished songs, so a Retry doesn't fetch them twice
            if not it["archive"]:
                it["archive"] = os.path.join(temp, "finished.txt")
            options += ["--archive", it["archive"]]
        seen, finished, saved, skipped, failed = set(), set(), set(), set(), set()
        problems, owned = [], []
        active = {}   # song name -> the step spotDL last reported for it
        said = {}     # song id -> what went wrong with it, in spotDL's own words
        proof = {}    # song id -> the same, when YouTube wanted proof that we're not a robot
        shown, worn = [0], set()       # the pass this try shows YouTube (tube.py; 0: none), and the ones it said no to
        asked = set()                  # the songs YouTube was asked for
        from_youtube = [True]          # is this try looking there, and did it give us anything?
        youtube_fine = [False]
        to_come = 0   # music videos counted in the meter that haven't been looked for yet
        extra_try = [False]
        heard_songs = [False]          # is spotDL telling us about each song?
        filing = Filing(self, it, library, live) if library else None
        with self.lock:
            if it["songs"]:
                it["done"], it["total"] = 0, len(it["songs"])
            elif it["kind"] == "track":
                it["total"] = 1   # a song link is exactly one song

        def refresh_progress():
            """Progress only from what spotDL reported: finished songs plus the
            step each song in progress has reached."""
            total = it["total"]
            it["active"] = [{"name": k, "step": v} for k, v in list(active.items())[-6:]]
            if not total:
                it["progress"] = None
                return
            if heard_songs[0]:
                done = it["done"] or 0
                partial = sum(s["p"] for s in progress.active.values())
            else:
                done = max(it["done"] or 0, len(finished))
                partial = sum(STEP_FRACTION.get(v, 0) for v in active.values())
            it["progress"] = max(0.0, min(1.0, (done + partial) / total))

        def short(ident):
            return str(ident or "").rstrip("/").rsplit("/", 1)[-1]

        def got(ident):
            """This song is finished for good: a Try again won't fetch it."""
            with self.lock:
                it["got"].add(short(ident))
                said.pop(short(ident), None)
                if it["archive"] and str(ident).startswith("http"):
                    try:               # spotDL only writes its list at the very end
                        with open(it["archive"], "a", encoding="utf-8") as fh:
                            fh.write(str(ident) + "\n")
                    except OSError:
                        pass

        def over(ident, fine):
            """One song is over, for now at least."""
            with self.lock:
                progress.settle(short(ident), fine)
                it["done"] = min(it["total"] or 1 << 30, (it["done"] or 0) + 1)
                refresh_progress()
            self.changed()

        def on_live(event):
            """What spotdl_live.py says about one song."""
            nonlocal to_come
            kind, song = event.get("e"), event.get("id")
            if kind == "songs":
                if filing:
                    filing.exact = True
                heard_songs[0] = True
                found = event.get("songs") or []
                with self.lock:
                    for s in found:
                        it["known"].setdefault(short(s["id"]), {
                            "id": short(s["id"]), "title": s.get("title") or "Song", "seconds": s.get("seconds") or 0,
                            "artists": s.get("artists") or [s.get("artist") or ""], "in": s.get("in") or "",
                            "album": s.get("album") or "", "count": s.get("count") or 0, "by": s.get("by") or ""})
                        if s.get("cover"):
                            s["cover"] = self.more.getting.covers[short(s["id"])] = getting.tidy_cover(s["cover"])
                    if it["kind"] == "track" and not it["name"] and found:
                        s = found[0]
                        it["name"] = " - ".join(x for x in (s.get("artist"), s.get("title")) if x)
                live.found(found)
            elif kind == "get":
                with self.lock:
                    if not extra_try[0]:
                        it["done"], it["total"] = 0, event["n"]
                        to_come = event["n"] if it["videos"] else 0
                        progress.songs(event["n"] + to_come)
                    refresh_progress()
                self.changed()
            elif kind == "owned":
                got(song)
                about = it["known"].get(short(song)) or {"title": "Song"}
                owned.append(library_sorter.Result("owned", about["title"], "", "", "", "", False, False, ""))
                live.already_there(song, event.get("why") or "")
                self.add_line("(Not downloaded, you have it already: %s%s)" % (
                    about["title"], " - " + event["file"] if event.get("file") else ""))
            elif kind == "step":
                live.step(song, event.get("p") or 0)
                about = it["known"].get(short(song)) or {}
                if from_youtube[0] and (event.get("p") or 0) >= 0.2 and short(song) not in asked:
                    asked.add(short(song))
                    self.gentle.started()
                with self.lock:
                    progress.step(short(song), {"title": about.get("title"), "seconds": about.get("seconds"),
                                                "artist": ", ".join(about.get("artists") or [])}, event)
                    refresh_progress()
                self.live_changed(False)
            elif kind == "error":
                with self.lock:
                    said[short(song)] = event.get("text") or ""
                    if live_sort.robot_check(said[short(song)]):
                        proof[short(song)] = said[short(song)]
                        worn.add(shown[0])
                live.failed(song, live_sort.explain(event.get("text") or ""))
                over(song, False)
            elif kind == "file":
                got(song)
                youtube_fine[0] = youtube_fine[0] or from_youtube[0]
                if filing:
                    filing.file_ready(song, work_folder / event["path"])
                else:
                    live.saved(song, (work_folder / event["path"]).parent)
                    self.more.genre_later(work_folder / event["path"])
                over(song, True)
            elif kind == "skip":
                got(song)
                if not filing:
                    live.already_there(song)
                over(song, True)
            elif kind == "lanes":
                self.lanes = event.get("n") or 0
                self.changed()
            elif kind == "note":
                self.add_line("(%s)" % event.get("text"))

        def on_line(line):
            if line.startswith(LIVE_MARK):
                try:
                    on_live(json.loads(line[len(LIVE_MARK):]))
                except Exception:          # the Live sort must never upset a download
                    log_to_file(traceback.format_exc())
                return
            self.add_line(line)
            text = line.strip()
            done_now = []
            with self.cond:
                it["latest"] = text
                m = FOUND_RE.search(text)
                if m and not extra_try[0]:
                    it["total"] = int(m.group(1))
                    if it["done"] is None:
                        it["done"] = 0
                    if not it["name"]:
                        it["name"] = m.group(2).strip()
                m = COUNT_RE.search(text)
                if m and not heard_songs[0]:
                    it["done"], it["total"] = int(m.group(1)), int(m.group(2))
                m = SONG_RE.match(text)
                if m:
                    song, status = m.group(1).strip(), m.group(2)
                    key = song
                    seen.add(key)
                    if filing and status == "Searching for song":
                        filing.song_started(key)
                    if filing and not filing.exact:   # no reports: a tile per song as it starts
                        if status == "Searching for song":
                            artist, _, title = key.partition(" - ")
                            live.found([{"id": key, "title": title or key, "artist": artist}])
                        live.step(key, STEP_FRACTION.get(status, 0.1))
                    if it["kind"] == "track" and not it["name"]:
                        it["name"] = song
                    if status == "Done":
                        saved.add(key); finished.add(key); failed.discard(key)
                        done_now.append((key, False))
                    elif status == "Skipped":
                        skipped.add(key); finished.add(key); failed.discard(key)
                        done_now.append((key, True))
                    elif status == "Error":
                        failed.add(key); finished.add(key)
                    if status in STEP_FRACTION and key not in saved | skipped:
                        active[key] = status
                    else:
                        active.pop(key, None)
                m = SKIPPING_RE.match(text)
                if m:
                    key = m.group(1).strip()
                    skipped.add(key); finished.add(key); failed.discard(key)
                    active.pop(key, None)
                if is_problem_line(text):
                    problems.append(text)
                it["saved"], it["skipped"], it["errors"] = len(saved), len(skipped) + len(owned), len(failed)
                refresh_progress()
                self.version += 1
                self.cond.notify_all()
            if filing:
                for song, was_skipped in done_now:
                    filing.song_finished(song, was_skipped)

        def fetch(songs, places):
            """Run spotDL once: for these songs, or for whatever is at the link."""
            query = it["url"]
            if songs:          # spotDL can read a list of songs from a file
                query = os.path.join(temp, "songs.spotdl")
                Path(query).write_text(organizer.song_list_file(songs), encoding="utf-8")
            self.add_line("")
            self.add_line("> spotdl download %s  (%s, %s%s)" % (
                it["url"], it["kind_word"].lower(), it["format"].upper(),
                ", from " + " or ".join(places) if places else ""))
            visit, shown[0] = self.tube.ticket()       # every try asks: you may have shown YouTube it's you meanwhile
            try:
                code = run_streamed(args + ["download", query] + options + (["--cookie-file", visit] if visit else [])
                                    + (["--audio"] + list(places) if places else []),
                                    on_line, cwd=work_folder, on_start=self._set_proc)
            finally:
                self.tube.done(visit)
            self.add_line("(spotDL finished with exit code %d)" % code)
            return code

        lost, again = [], False
        try:
            code = 0
            if it["only_file"]:
                with self.lock:
                    progress.songs(0)
            else:
                for number, places in enumerate(self._passes(it)):
                    songs = it["songs"]
                    if number:         # some songs failed: try those again
                        songs = self._unfinished(it)
                        if "soundcloud" not in places and any(s["id"] in proof for s in songs):
                            songs = [s for s in songs if s["id"] not in proof]      # YouTube won't, so ask elsewhere
                            if not songs:
                                continue
                        if not places:     # looking in the same place again won't find what isn't there
                            songs = [s for s in songs if not re.search(r"no results found", said.get(s["id"], ""), re.I)]
                            if not songs:
                                continue
                        words = [said.get(s["id"], "") for s in songs if s["id"] not in proof] + (problems if not proof else [])
                        if (not songs or it["cancel"] or self.quitting
                                or sum(map(live_sort.no_use_trying_now, words)) * 2 > len(songs)):
                            break
                        with self.lock:
                            extra_try[0] = True
                            it["latest"] = "Trying again"
                            it["done"] = max(0, (it["done"] or 0) - len(songs))
                            progress.again(len(songs))
                            active.clear()
                            failed.clear()
                            problems.clear()
                        self.add_line("")
                        self.add_line("(Trying %s again%s)" % (library_sorter.songs(len(songs)), {
                            (): "", ("youtube",): ", looking for another copy on YouTube"}.get(
                                places, ", looking on SoundCloud and Bandcamp")))
                        live.again(["https://open.spotify.com/track/" + s["id"] for s in songs])
                        self.changed()
                        if filing:
                            filing.before_another_try(seen - saved - skipped, saved | skipped)
                        go_on = time.time() + RETRY_PAUSE * number   # YouTube often refuses only for a moment
                        while time.time() < go_on and not it["cancel"]:
                            time.sleep(0.2)
                        if it["cancel"]:
                            break
                    from_youtube[0] = "soundcloud" not in places
                    if it["cancel"]:
                        break
                    code = fetch(songs, places)
                    if not it["known"]:
                        break                          # spotDL didn't say which songs there are
        finally:
            if filing:   # even if spotDL crashed, file the songs it did finish
                with self.lock:
                    if not it["cancel"]:
                        it["latest"] = "Filing…"
                self.changed()
                filing.finish(seen, saved | skipped)
                filing.results.extend(owned)
                with self.lock:
                    it["show_folder"] = library_sorter.best_folder(filing.results, folder)
            lost = self._unfinished(it)
            with self.lock:
                progress.link_over(len(lost) + to_come if it["cancel"] else 0)
            if it["known"]:
                tried = [] if it["cancel"] else lost
                said.update({k: v for k, v in proof.items() if k in said})      # not what the other websites said
                later = 0
                if proof and self.tube.unused(worn):       # its no came before it saw your pass: nothing to rest for
                    again = True
                    log_to_file("YouTube said no before it saw your pass: no rest, the pass stays")
                elif proof:
                    later = self.gentle.refused()
                    self.tube.refused(worn)
                    log_to_file("YouTube said no (%s): resting" % ("your pass was shown" if worn - {0} else "no pass was shown"))
                elif youtube_fine[0]:
                    self.gentle.worked()
                self.failed.update([(s, live_sort.explain(said.get(s["id"]) or problems), said.get(s["id"]) or "")
                                    for s in tried], set(it["got"]), thorough=len(self._passes(it)) > 3,
                                   later=later if self.option("auto_retry") else 0)

        if it["videos"] and proof and not it["cancel"]:      # they're on YouTube too
            with self.lock:
                progress.songs(-to_come)
                if it["got"]:
                    it["video_note"], it["videos_wait"] = VIDEOS_WAIT, True
        elif it["videos"] and it["known"] and not it["cancel"] and VIDEO_FILE.exists():
            try:
                self._get_videos(it, folder, library, temp, to_come)
            except Exception:
                log_to_file(traceback.format_exc())
        with self.lock:
            cancelled = it["cancel"]
            it["active"] = []
            it["progress"] = None
        if cancelled:
            if not filing:
                self._set_aside_partial_files(folder, it["started"], seen - finished,
                                              finished, it["format"])
            with self.lock:
                it["status"] = "cancelled"
                it["latest"] = ""
                it["message"] = "Cancelled."
                if filing and filing.results:
                    it["message"] += " " + library_sorter.summary(filing.results).rstrip(".") + "."
                elif not filing:
                    it["message"] += " Songs that had already finished were kept."
            return

        if it["known"] and not lost:
            code, problems = 0, []       # every song made it in the end
            it["errors"] = 0
        if code != 0 or problems or it["errors"]:
            log_to_file("spotDL trouble: exit code %d, %s, %s" % (code, it["url"], problems[-3:]))
        why = [said[s["id"]] for s in lost if said.get(s["id"])]
        reason = live_sort.explain("\n".join(why) if why else problems)      # not under the lock: it may look whether the internet is there
        with self.lock:
            good = it["saved"] + it["skipped"]
            stuck = []
            missed = len(lost) if it["known"] else len(seen - (saved | skipped))
            if filing:
                good = max(good, len(filing.results))   # a Retry may only need to file songs
                stuck = [r for r in filing.results if r.kind == "stuck"]
            if code != 0 and good == 0:
                it["status"] = "failed"
                it["message"] = reason
            elif it["errors"] or problems or code != 0 or lost:
                if good == 0:
                    it["status"] = "failed"
                    it["message"] = reason
                else:
                    it["status"] = "problems"
                    if filing:
                        told = library_sorter.summary(filing.results, missed)
                    else:
                        it["errors"] = max(it["errors"], len(lost))
                        told = self._summary(it)
                    it["message"] = told.rstrip(".") + ". " + reason
            elif stuck:
                it["status"] = "problems"
                it["message"] = (library_sorter.summary(filing.results).rstrip(".")
                                 + ". Click Try again to file again.")
            elif good == 0 and not it["only_file"]:
                it["status"] = "failed"
                it["message"] = "There are no songs at this link."
            else:
                it["status"] = "problems" if it["videos_wait"] else "done"       # only those can be tried again
                it["message"] = library_sorter.summary(filing.results) if filing else self._summary(it)
                if not it["message"]:
                    it["message"] = "All of its songs were downloaded already."
            if it["videos"] and it["video_note"]:
                it["message"] = it["message"].rstrip(".") + ". " + it["video_note"]
            it["latest"] = ""
        if again or proof and self.tube.unused(worn):      # ...and those songs go again, with the pass
            self._let_in()                         # (only now: a song isn't added while its own link still downloads)

    def _get_videos(self, it, folder, library, temp, counted):
        """The music videos of this link's songs, into <Artist>\\Videos. Never replaces one."""
        home = library or library_sorter.Library(folder)
        waiting = home.incoming / library_sorter.VIDEOS
        wanted, jobs, have = {}, [], 0
        for s in it["known"].values():
            if s["id"] not in it["got"]:
                continue
            artist = s["artists"][0] or "Unknown"
            place, mine = home.video_place(artist, s["title"], s.get("album") or "", total=s.get("total") or 0)
            if mine:
                have += 1
                continue
            wanted[s["id"]] = place
            jobs.append({"id": s["id"], "title": s["title"], "artists": s["artists"], "seconds": s["seconds"],
                         "folder": str(waiting)})
        saved, none, errors = [], 0, []
        with self.lock:
            progress = self.meter or meter.Meter()
            progress.songs(len(jobs) - counted)       # some don't need one, or have it already
        if jobs:
            note = os.path.join(temp, "videos.json")
            Path(note).write_text(json.dumps({"height": self.option("video_height"), "songs": jobs}), encoding="utf-8")
            with self.lock:
                it["done"], it["total"], it["progress"], it["latest"] = 0, len(jobs), 0, "Music videos"
            self.add_line("")
            self.add_line("> looking for %d music video%s" % (len(jobs), "" if len(jobs) == 1 else "s"))
            self.changed()

            def on_line(line):
                nonlocal none
                if not line.startswith(VIDEO_MARK):
                    self.add_line(line)
                    return
                try:
                    event = json.loads(line[len(VIDEO_MARK):])
                except ValueError:
                    return
                ident, kind = event.get("id"), event.get("e")
                song = it["known"].get(ident)
                if not song:
                    return
                if kind == "step":
                    with self.lock:
                        progress.step(ident, {"title": song["title"] + " (video)", "seconds": song["seconds"],
                                              "artist": ", ".join(song["artists"])}, event)
                        it["progress"] = min(1, (it["done"] + sum(s["p"] for s in progress.active.values())) / len(jobs))
                    self.live_changed(False)
                    return
                if kind == "file":
                    try:
                        place = wanted[ident].with_suffix(Path(event["path"]).suffix)
                        if len(str(place)) > library_sorter.MAX_PATH:
                            raise OSError("its name is too long for Windows")
                        home._make_folder(place.parent)
                        home._move(Path(event["path"]), place)
                        home._start(place.parent)
                        saved.append(place)
                        self.add_line("(Music video saved: %s)" % place.relative_to(home.root))
                    except OSError as exc:
                        errors.append(str(exc))
                        self.add_line("(Music video not filed: %s - %s)" % (
                            song["title"], library_sorter.plain_reason(exc)))
                elif kind == "none":
                    none += 1
                    self.add_line("(No music video found: %s)" % song["title"])
                else:
                    errors.append(event.get("text") or "")
                    self.add_line("(Music video failed: %s - %s)" % (song["title"], event.get("text")))
                with self.lock:
                    progress.settle(ident, kind != "error")
                    it["done"] += 1
                    it["got_videos"] = len(saved)
                self.changed()

            run_streamed([console_python(), str(VIDEO_FILE), note], on_line, cwd=APP_DIR, on_start=self._set_proc)
            with self.lock:
                progress.link_over(0)
        parts = []
        if saved:
            parts.append("%d music video%s saved" % (len(saved), "" if len(saved) == 1 else "s"))
        if have:
            parts.append("%d music video%s already there" % (have, "" if have == 1 else "s"))
        if none:
            parts.append("%d %s no music video I could be sure of" % (none, "song has" if none == 1 else "songs have"))
        if errors:
            parts.append("%d video%s couldn't be downloaded" % (len(errors), "" if len(errors) == 1 else "s"))
        wait = any(map(live_sort.robot_check, errors))
        with self.lock:
            it["videos_wait"] = wait
            it["video_note"] = " ".join(([", ".join(parts) + "."] if parts else []) + ([VIDEOS_WAIT] if wait else []))

    # ---- one song on the Library page ------------------------------------------
    def want_video(self, file):
        """Get one song's music video, to watch on the Library page."""
        song = self.book.find(file)
        if song is None:
            return False, "That song isn't there any more. Click Refresh."
        if not song["artist"] or not song["title"]:
            return False, "I need to know the song's artist and title to look for its video."
        with self.lock:
            if self.quitting or file in self.book.getting:
                return False, "It's already looking." if file in self.book.getting else "The app is closing."
            first = not self.video_wanted
            self.video_wanted.append(file)
            self.book.getting[file] = 0.02
        self.changed()
        if first:
            threading.Thread(target=self._video_worker, daemon=True).start()
        return True, ""

    def _video_worker(self):
        while True:
            with self.lock:
                file = self.video_wanted[0] if self.video_wanted else None
            if file is None or self.quitting:
                return
            says = {"file": file, "ok": False, "message": "Something went wrong getting the music video. Try again."}
            try:
                says.update(self._one_video(file))
            except Exception:
                log_to_file(traceback.format_exc())
            with self.lock:
                self.book.getting.pop(file, None)
                self.video_wanted.pop(0)
                self.book.run += 1
                self.book.video_told = dict(says, n=self.book.run)
            self.changed()

    def _one_video(self, file):
        song, root = self.book.find(file), Path(self.settings.get("save_folder"))
        if song is None:
            return {"message": "That song isn't there any more."}
        home = library_sorter.Library(root, options=self.library_options())
        people = [p for p in re.split(r"\s*[,;/\x00]\s*", song["artist"]) if p] or [song["artist"]]
        place, mine = home.video_place(song["home"] or people[0], song["title"], song["album"],
                                       places.at(root, file))
        got, why = [], [""]

        def on_line(line):
            if not line.startswith(VIDEO_MARK):
                return
            event = json.loads(line[len(VIDEO_MARK):])
            kind = event.get("e")
            if kind == "step":
                with self.lock:
                    self.book.getting[file] = event.get("p") or 0
                self.changed()
            elif kind == "file":
                got.append(Path(event["path"]))
            else:
                why[0] = "none" if kind == "none" else event.get("text") or "error"

        def started(proc):
            self.readers.add(proc)

        if not mine:
            with tempfile.TemporaryDirectory(prefix="MusicDownloader-", ignore_cleanup_errors=True) as temp:
                job = os.path.join(temp, "video.json")
                Path(job).write_text(json.dumps({"height": self.option("video_height"), "songs": [
                    {"id": "v", "title": song["title"], "artists": people, "seconds": song["seconds"],
                     "folder": str(home.incoming / library_sorter.VIDEOS)}]}), encoding="utf-8")
                try:
                    run_streamed([console_python(), str(VIDEO_FILE), job], on_line, cwd=APP_DIR, on_start=started)
                finally:
                    self.readers = {p for p in self.readers if p.poll() is None}
            if not got:
                if why[0] == "none":
                    return {"message": "I couldn't find a music video of “%s” that I'm sure of." % song["title"]}
                return {"message": "The music video couldn't be downloaded. " + live_sort.explain(why[0])}
            place = place.with_suffix(got[0].suffix)
            try:
                if len(str(place)) > library_sorter.MAX_PATH:
                    raise OSError("its name is too long for Windows")
                home._make_folder(place.parent)
                home._move(got[0], place)
            except OSError as exc:
                return {"message": "The music video couldn't be saved: %s." % library_sorter.plain_reason(exc)}
        self.book._find_videos(root)
        return {"ok": True, "message": ""}

    def look_up_words(self, song):
        """Look up a song's words online: {"synced", "plain"}; empty when the websites can't be reached."""
        found = {}

        def on_line(line):
            if line.startswith(FIND_MARK):
                found.update(json.loads(line[len(FIND_MARK):]))

        with tempfile.TemporaryDirectory(prefix="MusicDownloader-", ignore_cleanup_errors=True) as temp:
            job = os.path.join(temp, "words.json")
            Path(job).write_text(json.dumps({"do": "words", "songs": [
                {"id": "w", "title": re.sub(r"\s*[(\[](?:feat|ft|with)\b[^)\]]*[)\]]", "", namer.without_rate(song["title"]), flags=re.I), "artist": re.split(r"[,;/\x00]", song["artist"])[0],
                 "album": song["album"], "seconds": song["seconds"]}]}), encoding="utf-8")
            run_streamed([console_python(), str(FINDER_FILE), job], on_line, cwd=APP_DIR, on_start=self.readers.add)
        self.readers = {p for p in self.readers if p.poll() is None}
        return found

    @staticmethod
    def _summary(it):
        parts = []
        if it["saved"]:
            parts.append("%d saved" % it["saved"])
        if it["skipped"]:
            parts.append("%d already in your folder" % it["skipped"])
        if it["errors"]:
            parts.append("%d couldn't be downloaded" % it["errors"])
        return (", ".join(parts) + ".").capitalize() if parts else ""

    def _set_aside_partial_files(self, folder, started, unfinished, finished, fmt):
        """After a cancel, move files this download had started but not finished into
        _Incoming\\Unfinished, so they can't be mistaken for complete songs.

        A file is moved only if it was created after this download began, belongs
        to a song spotDL had started, and does not belong to a song it finished.
        """
        if not unfinished:
            return
        library = library_sorter.Library(folder)
        ext = "." + fmt
        base_depth = len(folder.parts)
        try:
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if d != library_sorter.INCOMING]
                if len(Path(root).parts) - base_depth >= 2:
                    dirs[:] = []
                for name in files:
                    path = Path(root) / name
                    if path.suffix.lower() != ext:
                        continue
                    if not name_matches(path.stem, unfinished) or name_matches(path.stem, finished):
                        continue
                    try:
                        st = path.stat()
                    except OSError:
                        continue
                    if getattr(st, "st_birthtime", st.st_ctime) < started - 2:
                        continue
                    if library.set_aside(path):
                        self.add_line("Half-finished file put in _Incoming \\ Unfinished: %s" % path)
        except OSError as exc:
            log_to_file("cleanup failed: %r" % exc)

    # ---- shared --------------------------------------------------------
    def _set_proc(self, proc):
        with self.lock:
            self.proc = proc
            cancelled = self.current is not None and self.current["cancel"]
        if cancelled:                      # Cancel was pressed while it was still starting
            kill_tree(proc)

    # ---- more music folders (places.py) -------------------------------------
    def place_rows(self):
        """The other music folders, for the page: how many songs each has, and whether it's there now."""
        rows = places.rows()
        if rows:
            now = time.time()
            when, there = getattr(self, "_places_seen", (0, {}))
            if now - when > 5 or set(there) != {r["name"] for r in rows}:         # (asking a drive that sleeps takes a while)
                there = {r["name"]: os.path.isdir(r["path"]) for r in rows}
                self._places_seen = (now, there)
            count = collections.Counter(places.split(s["file"])[0] for s in self.book.songs)
            rows = [dict(r, there=there[r["name"]], songs=count[r["name"]]) for r in rows]
        return rows

    def places_back(self):
        """A drive with one of the other folders was plugged in or taken out: look again."""
        there = {r["name"]: os.path.isdir(r["path"]) for r in places.rows()}
        was, self._places_there = getattr(self, "_places_there", there), there
        if self.book.when and any(there[n] != was.get(n, there[n]) for n in there):
            self._places_seen = (0, {})
            self.book.look(again=True)

    def _keep_places(self, rows):
        with self.lock:
            self.settings["places"] = rows
            before = self.settings.setdefault("places_before", {})        # a folder that comes back gets the same name, so playlists and likes still fit
            before.update({r["path"]: r["name"] for r in rows})
            save_settings(self.settings)
            places.use(rows)
            self._places_seen = (0, {})

    def add_place(self, folder):
        rows = places.rows()
        try:
            folder = places.check(folder, self.settings["save_folder"], rows)
        except places.CantAdd as exc:
            raise organizer._Plain(str(exc))
        name = places.name_for(folder, rows, self.settings.get("places_before"))
        self._keep_places(rows + [{"name": name, "path": str(folder)}])
        self._places_changed()
        return name

    def remove_place(self, name):
        rows = places.rows()
        if name not in {r["name"] for r in rows}:
            return False, "That folder isn't in the list any more."
        self._keep_places([r for r in rows if r["name"] != name])
        with self.lock:
            self.book.songs = [s for s in self.book.songs if places.known(s["file"])]
            self.book.run += 1
        self._places_changed()
        return True, "“%s” is off the list. Its files are still where they were." % name

    def swap_main(self, name):
        """One of the others becomes the main folder, and the main one joins the others. Playlists, likes and so on go along."""
        rows = places.rows()
        new = next((r for r in rows if r["name"] == name), None)
        if not new or not os.path.isdir(new["path"]):
            return False, "That folder isn't there now. Plug in its drive first."
        if self.current is not None or self.setup_running or self.cleanup.busy or self.book.busy:
            return False, "Wait until the downloads and other work have finished."
        old = str(Path(self.settings["save_folder"]))
        others = [r for r in rows if r is not new]
        was = places.name_for(old, others, self.settings.get("places_before"))
        files = {s["file"] for s in self.book.songs} | {f for p in self.book.lists for f in p["files"]} | set(self.more.likes)
        moved = {}
        for f in files:
            top, rest = places.split(f)
            if top in ("", name):
                moved[f] = rest if top else places.named(was, f)
        with self.lock:
            self.settings["save_folder"] = new["path"]
            self.settings.setdefault("places_before", {})[old] = was
        self._keep_places(others + [{"name": was, "path": old}])
        with self.lock:
            self.book.songs, self.book.root = [dict(s, file=moved.get(s["file"], s["file"])) for s in self.book.songs], new["path"]
        self._renamed(moved)
        self.cleanup.after(moved, set())
        self.organizer.forget_result()
        self.catalog.forget()
        self.cleanup.forget()
        self.more.forget()
        self._places_changed()
        return True, "New music goes to “%s” from now on." % name

    def _places_changed(self):
        self.organizer.forget_result()
        self.book.look(again=True)
        self.changed()

    def set_folder(self, folder):
        rows, new = places.rows(), Path(folder).resolve()
        big = next((r["name"] for r in rows if places._within(new, Path(r["path"]).resolve())), "")
        if big:
            raise organizer._Plain("That folder is inside “%s”, one of your other music folders. Remove that one from the list first." % big)
        stay = [r for r in rows if not places._same(Path(r["path"]).resolve(), new) and not places._within(Path(r["path"]).resolve(), new)]
        if len(stay) < len(rows):         # it was one of the others, or it holds one of them
            self._keep_places(stay)
        with self.lock:
            self.settings["save_folder"] = folder
            save_settings(self.settings)
        self.organizer.forget_result()
        self.catalog.forget()
        self.cleanup.forget()
        self.more.forget()
        if self.book.when:
            self.book.look(again=True)
        self.changed()

    def pick(self, what, start=""):
        """Ask for a folder, in Windows' own window."""
        return pick_folder(start if os.path.isdir(start) else str(Path.home()), what)

    def set_theme(self, theme):
        with self.lock:
            self.settings["theme"] = theme
            save_settings(self.settings)

    def quit(self):
        """Close the app for good. Songs that already finished are kept and filed."""
        with self.cond:
            if self.setup_running:
                return False, "The download engine is being updated. Quit when that's done."
            self.quitting = True           # the next link doesn't start
            self.organizer.stopping = self.catalog.stopping = self.cleanup.stopping = self.book.stopping = True
            self.more.close()
            if self.current is not None:
                self.current["cancel"] = True
                self.current["latest"] = "Cancelling…"
            self.version += 1
            self.cond.notify_all()
        threading.Thread(target=self._quit_worker, daemon=True).start()
        return True, ""

    def _quit_worker(self):
        deadline = time.time() + 30
        while time.time() < deadline:
            with self.lock:
                running, proc = self.current is not None, self.proc
            if not running:
                break
            kill_tree(proc)
            time.sleep(0.2)
        for proc in list(self.readers):
            kill_tree(proc)
        deadline = time.time() + SONG_WAIT        # songs being changed right now: that and its undo list are finished first
        while self.cleanup.busy and time.time() < deadline:
            time.sleep(0.1)
        self.more.finish(max(1, deadline - time.time()))
        self.tube.close()
        with self.cond:
            self.stopping = True           # the watchdog closes everything down
            self.cond.notify_all()

    def set_format(self, fmt):
        if fmt not in FORMATS:
            return
        with self.lock:
            self.settings["format"] = fmt
            save_settings(self.settings)
        self.changed()

    # ---- windows ---------------------------------------------------------
    def client_connected(self):
        with self.lock:
            self.clients += 1
            self.ever_connected = True
            self.warned_background = False

    def client_disconnected(self):
        with self.lock:
            self.clients -= 1
            if self.clients <= 0:
                self.clients = 0
                self.no_client_since = time.time()


APP = None


# --------------------------------------------------------------------------
# Folder picker (normal Windows folder dialog, on top of other windows)
# --------------------------------------------------------------------------

PICKER_SCRIPT = r"""
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk()
root.withdraw()
root.attributes("-topmost", True)
root.update()
root.lift()
root.focus_force()
if sys.argv[2] == "file":
    path = filedialog.askopenfilename(parent=root, initialdir=sys.argv[1], title="Choose your Spotify data file",
                                      filetypes=[("Spotify data", "*.zip *.json"), ("All files", "*.*")])
else:
    path = filedialog.askdirectory(parent=root, initialdir=sys.argv[1],
                                   title={"backup": "Choose where the backup goes", "carry": "Choose the USB stick, SD card or phone folder to copy to",
                                          "lists": "Choose where the playlist files go", "place": "Choose another folder with music"}.get(sys.argv[2], "Choose your music library folder"),
                                   mustexist=sys.argv[2] != "folder")
sys.stdout.write("@@PICKED@@" + (path or ""))
root.destroy()
"""

PICKER_LOCK = threading.Lock()


def pick_folder(start, what="folder"):
    if not PICKER_LOCK.acquire(blocking=False):
        return None, "A window for choosing a file or folder is already open."
    try:
        res = subprocess.run(
            [console_python(), "-c", PICKER_SCRIPT, start, what],
            cwd=str(APP_DIR),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env=child_env(),
            creationflags=CREATE_NO_WINDOW,
        )
        text = res.stdout.decode("utf-8", "replace")
        if "@@PICKED@@" not in text:
            log_to_file("picker output: %r %r" % (text, res.stderr[-2000:]))
            return None, "The window for choosing it couldn't open."
        picked = text.split("@@PICKED@@", 1)[1].strip()
        if not picked:
            return "", ""
        return os.path.normpath(picked), ""
    finally:
        PICKER_LOCK.release()


# --------------------------------------------------------------------------
# Web server
# --------------------------------------------------------------------------

def id_set(data):
    """The ids a page sent, or None when it didn't send any list."""
    ids = data.get("ids")
    return {str(i) for i in ids} if isinstance(ids, list) else None


def name_example(style):
    why = namer.check_style(style)
    example = "" if why else library_sorter.safe_name(
        namer.file_stem(style, 3, "Paper Skies", "Nova Hale", "First Light") + ".mp3")
    return {"ok": not why, "message": why, "example": example}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "MusicDownloader"

    def log_message(self, fmt, *args):  # keep quiet
        pass

    # ---- safety: only our own page on 127.0.0.1 may talk to us ----------
    def _host_ok(self):
        host = (self.headers.get("Host") or "").lower()
        return host in ("127.0.0.1:%d" % APP.port, "localhost:%d" % APP.port)

    def end_headers(self):
        """No website may show our page inside its own, where it could trick you into clicking something."""
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        super().end_headers()

    def _token_ok(self):
        return self._is_token(self.headers.get("X-MD-Token") or "")

    # ---- what's different when the page is on your phone (phone.Door) ----
    def _token(self):
        return APP.token

    def _launch(self):
        return APP.option("launch")

    def _dress(self, html):
        return html

    def _still_in(self):
        return True

    def _is_token(self, given):
        return secrets.compare_digest(given.encode(), self._token().encode())

    def _art(self):
        """The key for song covers (art_key). The phone uses its own token, as before."""
        return APP.art_key

    def _is_art(self, given):
        return self._is_token(given) or secrets.compare_digest(given.encode(), self._art().encode())

    def _send_json(self, obj, status=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 5_000_000:
            return {}
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    def do_GET(self):
        if not self._host_ok():
            self.send_error(403)
            return
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            theme = APP.settings.get("theme")
            html = (PAGE_FILE.read_text(encoding="utf-8").replace("__MD_TOKEN__", self._token())
                    .replace("__MD_ART__", self._art()).replace("__MD_THEME__", theme if theme in THEMES else "").replace("__MD_LAUNCH__", self._launch()))
            body = self._dress(html).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/events":
            query = urllib.parse.parse_qs(self.path.partition("?")[2])
            if not self._is_token((query.get("t") or [""])[0]):
                self.send_error(403)
                return
            self._events()
        elif path in PAGE_PARTS:
            try:
                self._send_bytes((APP_DIR / path[1:]).read_bytes(), PAGE_PARTS[path] + "; charset=utf-8", "no-store")
            except OSError:
                self.send_error(404)
        elif path == "/launch_covers.jpg":               # your own covers, for the animation with the tunnel
            if not self._is_art((urllib.parse.parse_qs(self.path.partition("?")[2]).get("t") or [""])[0]):
                self.send_error(403)
                return
            try:
                self._send_bytes((APP_DIR / "launch_covers.jpg").read_bytes(), "image/jpeg", "no-store")
            except OSError:
                self.send_error(404)
        elif path in ("/api/song/file", "/api/song/art"):
            query = urllib.parse.parse_qs(self.path.partition("?")[2])
            given = (query.get("t") or [""])[0]
            if not (self._is_art(given) if path.endswith("art") else self._is_token(given)):
                self.send_error(403)
                return
            file = APP.book.path((query.get("file") or [""])[0], video=path.endswith("file"))
            if path.endswith("file"):
                APP.more.heard((query.get("file") or [""])[0])
                self._send_media(file)
            else:
                picture = tagger.cover(file) if file else None
                if picture:
                    self._send_bytes(picture[1], picture[0] if picture[0].startswith("image/") else "image/jpeg",
                                     "private, max-age=604800")   # the address changes when the song does (v=)
                else:
                    self.send_error(404)
        elif path == "/api/picture":           # a picture you chose for your profile or an artist
            query = urllib.parse.parse_qs(self.path.partition("?")[2])
            if not self._is_art((query.get("t") or [""])[0]):
                self.send_error(403)
                return
            file = APP.more.profiles.path((query.get("n") or [""])[0])
            if file:
                kind = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[file.suffix[1:]]
                self._send_bytes(file.read_bytes(), kind, "private, max-age=31536000, immutable")   # a new picture gets a new name
            else:
                self.send_error(404)
        elif path == "/api/pic":               # the cover of something that isn't in the library (yet)
            query = urllib.parse.parse_qs(self.path.partition("?")[2])
            if not self._is_art((query.get("t") or [""])[0]):
                self.send_error(403)
                return
            body = APP.more.getting.picture((query.get("u") or [""])[0][:500], (query.get("song") or [""])[0])
            if body:
                self._send_bytes(body, "image/png" if body[:4] == b"\x89PNG" else "image/jpeg", "private, max-age=604800")
            else:
                self.send_error(404)
        elif path == "/api/listcover":         # a playlist's own picture
            query = urllib.parse.parse_qs(self.path.partition("?")[2])
            body = APP.more.copied.cover((query.get("id") or [""])[0]) if self._is_art((query.get("t") or [""])[0]) else None
            if body:
                self._send_bytes(body, "image/png" if body[:4] == b"\x89PNG" else "image/jpeg", "private, max-age=604800")
            else:
                self.send_error(404)
        elif path in ("/api/drop/song", "/api/drop/art"):      # a song that was dragged in, before it's filed
            query = urllib.parse.parse_qs(self.path.partition("?")[2])
            one = lambda name: (query.get(name) or [""])[0]
            if self._token() != APP.token or not self._is_token(one("t")):
                self.send_error(403)
                return
            file = APP.more.dropped.file(one("id"), int(one("n"))) if one("n").isdigit() else None
            picture = tagger.cover(file) if file and path.endswith("art") else None
            if file and path.endswith("song"):
                self._send_media(file)
            elif picture:
                self._send_bytes(picture[1], picture[0] if picture[0].startswith("image/") else "image/jpeg", "private, max-age=3600")
            else:
                self.send_error(404)
        elif path == "/api/copy":              # another version of a song, to listen to first
            query = urllib.parse.parse_qs(self.path.partition("?")[2])
            if not self._is_token((query.get("t") or [""])[0]):
                self.send_error(403)
                return
            file = APP.more.swapper.clip((query.get("id") or [""])[0])
            if file:
                self._send_media(file)
            else:
                self.send_error(404)
        elif path == "/yt.html":                # the buttons around YouTube, in the app's window (desktop/src/side.rs)
            self._send_bytes((APP_DIR / "yt.html").read_bytes(), "text/html; charset=utf-8", "no-store")
        elif path == "/mini.html":              # the small window that stays on top (desktop/src/mini.rs)
            try:
                self._send_bytes((APP_DIR / "mini.html").read_bytes(), "text/html; charset=utf-8", "no-store")
            except OSError:
                self.send_error(404)
        elif path in ("/api/join", "/api/part"):        # two songs without a gap, and a part of a song that was split
            query = urllib.parse.parse_qs(self.path.partition("?")[2])
            one = lambda name: (query.get(name) or [""])[0]
            if self._token() != APP.token or not self._is_token(one("t")):       # not for a phone
                self.send_error(403)
                return
            if path.endswith("part"):
                file = APP.more.studio.parts(one("file")).get(one("n"))
                body, kind, more = file.read_bytes() if file else b"", "audio/wav", {}
            else:
                a, b = APP.book.path(one("a")), APP.book.path(one("b"))
                rate = int(one("rate")) if one("rate").isdigit() else 0
                made = APP.more.studio.join(a, b, rate) if a and b and 8000 <= rate <= 192000 else None
                body, kind, more = (made[0], "audio/wav", {"X-Split": "%.6f" % made[1]}) if made else (b"", "", {})
            if body:
                self._send_bytes(body, kind, "no-store", more)
            else:
                self.send_error(404)
        elif path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self.send_error(404)

    def _send_bytes(self, body, kind, cache, more=None):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (more or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _send_media(self, file):
        """A piece of a song or music video. The file is open only for a moment, so it can still be moved."""
        kind = file and (songbook.SOUND.get(file.suffix.lower()) or songbook.VIDEO.get(file.suffix.lower())
                         or "application/octet-stream")
        try:
            size = file.stat().st_size
            m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "bytes=0-")
            first, last = (m.group(1), m.group(2)) if m else ("0", "")
            if not first:                      # "the last so many bytes"
                first, last = max(0, size - int(last or 0)), size - 1
            first = int(first)
            last = min(int(last) if last != "" else size - 1, size - 1, first + PIECE - 1)
            if first > last:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % size)
                self.end_headers()
                return
            with open(file, "rb") as fh:
                fh.seek(first)
                body = fh.read(last - first + 1)
        except (OSError, AttributeError):
            self.send_error(404)
            return
        self.send_response(206)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Range", "bytes %d-%d/%d" % (first, first + len(body) - 1, size))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:                        # the player has skipped on
            pass

    def do_POST(self):
        if not self._host_ok() or not self._token_ok():
            self.send_error(403)
            return
        path = self.path.split("?", 1)[0]
        if path == "/api/drop":
            self._drop()
            return
        data = self._read_json()
        if path == "/api/show":
            with APP.lock:
                closing = APP.stopping or APP.quitting
                APP.no_client_since = time.time()   # give the new window time to connect
            if closing:   # the caller starts a fresh copy instead
                self._send_json({"ok": False}, 503)
                return
            threading.Thread(target=open_window, daemon=True).start()
            self._send_json({"ok": True})
        elif path == "/api/setup":
            ok, msg = APP.start_setup()
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/check":
            if APP.has_work():
                self._send_json({"ok": False, "message": "Please wait for the current task."})
            else:
                threading.Thread(target=APP.check_setup, daemon=True).start()
                self._send_json({"ok": True})
        elif path == "/api/add":
            videos = data.get("videos")
            self._send_json(APP.add_links(str(data.get("text", "")), str(data.get("format", "")),
                                          videos if isinstance(videos, bool) else None))
        elif path in ("/api/cancel", "/api/remove", "/api/retry"):
            try:
                item_id = int(data.get("id"))
            except (TypeError, ValueError):
                self._send_json({"ok": False, "message": "Unknown item."})
                return
            ok, msg = APP.item_action(path.rsplit("/", 1)[1], item_id)
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/open-folder":
            try:
                item_id = int(data["id"]) if data.get("id") is not None else None
            except (TypeError, ValueError):
                item_id = None
            ok, msg = APP.open_folder(item_id)
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/clear":
            APP.clear_completed()
            self._send_json({"ok": True})
        elif path == "/api/format":
            APP.set_format(str(data.get("format", "")))
            self._send_json({"ok": True})
        elif path == "/api/quit":
            ok, msg = APP.quit()
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/theme":
            try:
                if data.get("theme") in THEMES:
                    APP.set_theme(data["theme"])
                self._send_json({"ok": True})
            except OSError as exc:
                self._send_json({"ok": False, "message": "Couldn't save that choice: %s" % exc})
        elif path in ("/api/auto-sort", "/api/live-sort"):
            ok, msg = APP.choose({path.rsplit("/", 1)[1].replace("-", "_"): data.get("on") is True})
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/option":
            changes = data.get("changes")
            ok, msg = APP.choose(PRESETS[data["preset"]] if data.get("preset") in PRESETS
                                 else changes if isinstance(changes, dict) else {})
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/name-example":
            self._send_json(name_example(str(data.get("style", ""))))
        elif path in ("/api/failed/fix", "/api/failed/pick", "/api/failed/clear"):
            ident = str(data.get("id") or "")
            many = {str(x) for x in data.get("ids") or [] if x}          # the songs you ticked
            if path.endswith("clear"):
                APP.failed.clear(many or ident)
                ok, msg = True, ""
            elif path.endswith("pick"):
                ok, msg = APP.fix_failed({ident}, link=str(data.get("link") or " "))
            else:
                ok, msg = APP.fix_failed(many or ({ident} if ident else None), "again" if data.get("again") else "fix")
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/held/file":
            wanted = data.get("songs")
            ok, msg = APP.file_held({str(k): str(v) for k, v in wanted.items()} if isinstance(wanted, dict) else {})
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/catalog/start":
            kinds = data.get("kinds") if isinstance(data.get("kinds"), list) else []
            ok, msg = APP.catalog.start(str(data.get("who", "")), [str(k) for k in kinds])
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/catalog/list":
            self._send_json({"ok": True, "rows": APP.catalog.rows(str(data.get("which", "")))})
        elif path == "/api/catalog/download":
            ok, msg = APP.add_release_songs(id_set(data) or set())
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/catalog/gaps":
            if data.get("find"):
                APP.catalog.find_gaps()
            self._send_json({"ok": True, "rows": APP.catalog.gap_list[:300]})
        elif path == "/api/catalog/artists":
            root = Path(APP.settings.get("save_folder") or ".")
            self._send_json({"ok": True, "names": [e.name for e in library_sorter._entries(root)
                                                   if e.is_dir() and not library_sorter.skip_top_folder(e.name)]})
        elif path == "/api/songs":
            APP.book.look(again=data.get("again") is True)
            self._send_json(dict(APP.book.rows(), ok=True))
        elif path.startswith("/api/song/"):
            self._song(path[len("/api/song/"):], data)
        elif path.startswith("/api/more/"):
            try:
                known, answer = APP.more.post(path[len("/api/more/"):], data)
            except Exception:
                log_to_file(traceback.format_exc())
                known, answer = True, {"ok": False, "message": "Something unexpected went wrong. Try again."}
            if known:
                self._send_json(answer)
            else:
                self.send_error(404)
        elif path == "/api/clean/scan":
            ok, msg = APP.cleanup.scan()
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/clean/list":
            self._send_json(dict(APP.cleanup.rows(str(data.get("which", "")), str(data.get("find", ""))), ok=True))
        elif path == "/api/clean/apply":
            ok, msg = APP.cleanup.apply(str(data.get("which", "")), id_set(data), str(data.get("find", "")))
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/clean/structure":
            style = library_sorter.Library(".", options=APP.library_options()).style
            ok, msg = APP.cleanup.structure(style)
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/clean/undo":
            ok, msg = APP.cleanup.undo()
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/match/start":
            self._send_json(APP.compare_start(str(data.get("links", ""))))
        elif path == "/api/match/list":
            self._send_json(dict(APP.organizer.rows(str(data.get("which", "")), str(data.get("find", ""))), ok=True))
        elif path == "/api/match/decide":
            APP.organizer.decide(str(data.get("id", "")), str(data.get("file", "")), data.get("same") is True)
            self._send_json({"ok": True})
        elif path == "/api/match/decide-all":
            APP.organizer.decide_all(data.get("same") is True)
            self._send_json({"ok": True})
        elif path == "/api/match/forget":
            APP.organizer.forget_answers()
            self._send_json({"ok": True})
        elif path == "/api/match/ignore":
            APP.organizer.ignore(id_set(data) or set(), data.get("on") is True)
            self._send_json({"ok": True})
        elif path == "/api/match/download":
            ok, msg = APP.add_missing(id_set(data))
            self._send_json({"ok": ok, "message": msg})
        elif path == "/api/match/file":
            picked, msg = pick_folder(str(downloads_folder()), "file")
            if picked:
                try:
                    APP.organizer.use_file(picked)
                except ValueError as exc:
                    picked, msg = None, str(exc)
            self._send_json({"ok": picked is not None, "message": msg})
        elif path == "/api/match/file-remove":
            APP.organizer.forget_file()
            self._send_json({"ok": True})
        elif path == "/api/pick-folder":
            start = APP.settings.get("save_folder") or str(downloads_folder())
            picked, msg = pick_folder(start)
            if picked:
                try:
                    APP.set_folder(picked)
                except organizer._Plain as exc:
                    self._send_json({"ok": False, "message": str(exc)})
                    return
                except OSError as exc:
                    self._send_json({"ok": False, "message": "Couldn't save that choice: %s" % exc})
                    return
            self._send_json({"ok": picked is not None, "folder": APP.settings.get("save_folder"),
                             "message": msg})
        else:
            self.send_error(404)

    def _drop(self):
        """A copy of one song that was dragged into the window (dropin.js). Not from a phone."""
        query = urllib.parse.parse_qs(self.path.partition("?")[2])
        one = lambda name: (query.get(name) or [""])[0]
        size, n = self.headers.get("Content-Length") or "", one("n")
        if self._token() != APP.token or not size.isdigit() or not n.isdigit():
            self.close_connection = True
            self.send_error(403)
            return
        try:
            APP.more.dropped.take(one("id"), int(n), one("name"), self.rfile.read, int(size))
            answer = {"ok": True}
        except Exception as exc:
            self.close_connection = True                 # the rest of the file is still on its way
            answer = {"ok": False, "message": str(exc) if isinstance(exc, organizer._Plain) else library_sorter.plain_reason(exc).capitalize() + "." if isinstance(exc, OSError) else "That one couldn't be copied."}
        self._send_json(answer)

    def _song(self, what, data):
        """The Library page's buttons."""
        file = str(data.get("file", ""))
        files = [str(f) for f in data["files"]] if isinstance(data.get("files"), list) else [file]
        ok, msg, more = True, "", {}
        if what == "words":
            synced, plain, msg = APP.more.words(file, find=data.get("find") is True, auto=data.get("auto") is True)
            more = {"synced": synced, "plain": plain, **APP.more.word_timing(file, synced)}
        elif what == "video":
            ok, msg = APP.want_video(file)
        elif what == "show":
            ok, msg = APP.book.show(file)
        elif what == "edit":
            ok, msg = APP.book.edit(files, data["tags"] if isinstance(data.get("tags"), dict) else {})
        elif what == "bin":
            ok, msg = APP.book.bin(files)
        else:
            self.send_error(404)
            return
        self._send_json(dict(more, ok=ok, message=msg))

    # ---- live updates (Server-Sent Events) ------------------------------
    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        APP.client_connected()
        try:
            sent_version = sent_live = sent_moved = -1
            sent_meter, meter_when = None, 0
            with APP.lock:
                backlog = list(APP.lines)[-600:]
            sent_seq = backlog[0][0] - 1 if backlog else APP.seq
            while not APP.stopping and self._still_in():
                with APP.cond:
                    if (APP.version, APP.seq, APP.live_version, APP.live_moved) == (
                            sent_version, sent_seq, sent_live, sent_moved):
                        APP.cond.wait(1 if APP.meter and not APP.meter.ended else 10)
                    version = APP.version
                    new_lines = [(s, t) for (s, t) in APP.lines if s > sent_seq]
                    snap = APP.snapshot() if version != sent_version else None
                    live = moved = None
                    if APP.live and APP.live_version != sent_live:
                        live = APP.live.snapshot()
                    elif APP.live and APP.live_moved != sent_moved:
                        moved = APP.live.progress()
                    sent_live, sent_moved = APP.live_version, APP.live_moved
                out = []
                if time.time() - meter_when >= 0.5:
                    progress = APP.meter_snapshot()
                    if progress and progress != sent_meter:
                        out.append("event: meter\ndata: %s\n\n" % json.dumps(progress))
                        sent_meter = progress
                    meter_when = time.time()
                if live is not None:
                    out.append("event: live\ndata: %s\n\n" % json.dumps(live))
                if moved:
                    out.append("event: moved\ndata: %s\n\n" % json.dumps(moved))
                if new_lines:
                    out.append("event: lines\ndata: %s\n\n" % json.dumps([t for _, t in new_lines]))
                    sent_seq = new_lines[-1][0]
                if snap is not None:
                    out.append("event: state\ndata: %s\n\n" % json.dumps(snap))
                    sent_version = version
                if not out:
                    out.append(": still here\n\n")
                self.wfile.write("".join(out).encode("utf-8"))
                self.wfile.flush()
                time.sleep(0.15)  # gentle batching of fast output
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            APP.client_disconnected()


class PhoneHandler(phone.Door, Handler):
    """The same page and buttons, for a phone that's signed in."""

    def _art(self):
        return self._token()


phone.Phone.handler = PhoneHandler

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 128   # the page asks for ~35 things at once; the default line of 5 turned some away


# --------------------------------------------------------------------------
# Opening the window
# --------------------------------------------------------------------------

def _browser_candidates():
    found = []
    roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
             os.environ.get("LOCALAPPDATA")]
    rel = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"]
    try:
        import winreg
        for exe in ("msedge.exe", "chrome.exe"):
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\\" + exe) as key:
                        value = winreg.QueryValue(key, None)
                        if value:
                            found.append((exe, value.strip('"')))
                except OSError:
                    pass
    except ImportError:
        pass
    for r in rel:
        for root in roots:
            if root:
                found.append((Path(r).name, str(Path(root) / r)))
    # Edge first (asked for), then Chrome (same app-window feature)
    found.sort(key=lambda item: 0 if item[0] == "msedge.exe" else 1)
    seen, result = set(), []
    for _, path in found:
        if path.lower() not in seen and Path(path).is_file():
            seen.add(path.lower())
            result.append(path)
    return result


# src/main.rs, under the name it has now or the one from when the app was called Music Downloader. The setup doesn't bring it
STARTER = next((p for p in (APP_DIR / "target" / "release" / n for n in ("nightsung-starter.exe", "music-downloader.exe")) if p.is_file()), APP_DIR / "target" / "release" / "nightsung-starter.exe")
DESKTOP_EXE = extras.updater.window_program(APP_DIR)
_shell_shows_first_window = os.environ.get("MD_SHELL") == "1"   # the desktop window started us


def open_window():
    global _shell_shows_first_window
    url = "http://127.0.0.1:%d/" % APP.port
    if os.environ.get("MD_NO_WINDOW") == "1":  # used only for automatic testing
        return
    if _shell_shows_first_window:              # it's already open and connects by itself
        _shell_shows_first_window = False
        log_to_file("started by the desktop window")
        return
    if DESKTOP_EXE:
        try:
            subprocess.Popen([str(DESKTOP_EXE)], cwd=str(APP_DIR), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=CREATE_NO_WINDOW)
            log_to_file("opened the desktop window")
            return
        except OSError as exc:
            log_to_file("couldn't open the desktop window: %r" % (exc,))
    for exe in _browser_candidates():
        try:
            subprocess.Popen([exe, "--app=" + url, "--window-size=1200,920", "--new-window"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            log_to_file("opened the window with " + exe)
            return
        except OSError as exc:
            log_to_file("couldn't open the window with %s: %r" % (exe, exc))
            continue
    log_to_file("opening the window in the default browser")
    webbrowser.open(url)


# --------------------------------------------------------------------------
# Single copy + closing down
# --------------------------------------------------------------------------

def acquire_single_instance():
    """Returns a handle if we're the only copy, or None if one is running."""
    if not IS_WINDOWS:
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    name = "Local\\MusicDownloader-" + hashlib.sha1(str(APP_DIR).lower().encode()).hexdigest()[:16]
    handle = kernel32.CreateMutexW(None, False, name)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)    # or we'd keep the other copy's lock alive
        return None
    return handle


def wake_running_copy():
    """Ask the copy that's already running to show its window."""
    try:
        info = json.loads(RUN_FILE.read_text(encoding="utf-8"))
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/show" % int(info["port"]), data=b"{}",
            headers={"X-MD-Token": info["token"], "Content-Type": "application/json"},
            method="POST")
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False


def start_or_wake():
    """Returns the lock if this copy should run, "woken" if another copy is showing
    its window, or None if another copy is stuck."""
    deadline = time.time() + 20
    while True:
        mutex = acquire_single_instance()
        if mutex is not None:
            return mutex      # also when the other copy has just finished closing
        if wake_running_copy():
            return "woken"
        if time.time() > deadline:
            return None
        time.sleep(0.4)


def watchdog(server):
    """Close down when no window is open and nothing is running or waiting.

    A download that is running is never stopped: we wait for the queue to finish.
    """
    while True:
        time.sleep(2)
        with APP.cond:
            busy = APP.has_work()
            clients = APP.clients
            quiet_for = time.time() - APP.no_client_since
            limit = IDLE_EXIT_SECONDS if APP.ever_connected else FIRST_WINDOW_GRACE_SECONDS
            left = sum(1 for it in APP.queue if it["status"] in ("waiting", "downloading"))
            warn = clients == 0 and busy and quiet_for > 6 and not APP.warned_background \
                and APP.ever_connected
            if warn:
                APP.warned_background = True
            setting_up, other = APP.setup_running, "" if APP.current else APP.more.latest_busy
            if clients == 0 and not busy and quiet_for > limit and not APP.more.stays:
                APP.stopping = True
                APP.cond.notify_all()
        if APP.stopping:
            break
        if warn:
            what = ("setting up" if setting_up else other if other else
                    "downloading (%d item%s left in the queue)" % (left, "" if left == 1 else "s"))
            threading.Thread(target=message_box, daemon=True, args=(
                "Nightsung is still %s.\n\n"
                "It will keep going in the background and close by itself when it's done. "
                "Nothing is lost.\n\n"
                "To watch it again, open Nightsung." % what,)).start()
    APP.organizer.stopping = APP.catalog.stopping = APP.cleanup.stopping = APP.book.stopping = True
    for proc in list(APP.readers):
        kill_tree(proc)
    log_to_file("closing: " + ("Quit was clicked" if APP.quitting else "no window open and nothing to do"))
    server.shutdown()


def main():
    global APP
    quiet = "--quiet" in sys.argv[1:]      # Windows woke the PC for the assistant: nobody's here to look
    mutex = start_or_wake() if not quiet else acquire_single_instance() or "woken"
    if mutex == "woken":
        return
    if mutex is None:
        log_to_file("another copy is running but not answering")
        message_box("Nightsung is already running, but it isn't answering.\n\n"
                    "Wait a minute and try again. If it still doesn't open, sign out of "
                    "Windows and back in, then try once more.")
        return

    trim_log()
    log_to_file("started with Python %s (%s)" % (sys.version.split()[0], sys.executable))
    APP = App()
    news = keep.news()
    if news:
        log_to_file(news)
        threading.Thread(target=message_box, args=(news,), daemon=True).start()
    try:
        server = Server(("127.0.0.1", 0 if os.environ.get("MD_NO_WINDOW") == "1" else PORT), Handler)
    except OSError:                        # something else is using it
        server = Server(("127.0.0.1", 0), Handler)
    APP.port = server.server_address[1]
    RUN_FILE.write_text(json.dumps({"port": APP.port, "token": APP.token, "pid": os.getpid()}),
                        encoding="utf-8")
    threading.Thread(target=APP.check_setup, daemon=True).start()
    threading.Thread(target=APP.queue_worker, daemon=True).start()
    APP.activity.start()
    threading.Thread(target=watchdog, args=(server,), daemon=True).start()
    if APP.option("auto_compare") and (APP.organizer.links or APP.organizer.file):
        APP.opening_compare = True
        APP.organizer.start()
    if not quiet:
        open_window()
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
        try:
            APP.more.updater.at_exit()     # a new version that's waiting goes in now
        except Exception:
            log_to_file(traceback.format_exc())
        try:
            info = json.loads(RUN_FILE.read_text(encoding="utf-8"))
            if info.get("pid") == os.getpid():
                RUN_FILE.unlink()
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log_to_file(traceback.format_exc())
        message_box("Nightsung hit an unexpected problem and had to close.\n\n"
                    "Details were saved in music_downloader.log in the app folder.",
                    icon=0x10)
