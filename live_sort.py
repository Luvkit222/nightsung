"""What the Live sort on the screen shows, and what went wrong in plain English.

The Live sort only ever repeats what has really happened: a song becomes "filed" after its
file has been moved, and a folder is listed only once a song is in it.
"""

import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import library_sorter

WAITING = ("found", "busy")


class LiveSort:
    """One link's songs. Song states: found, busy, filed, owned, held (waiting for your OK),
    look ("needs a look"), gone."""

    def __init__(self, run, lock, changed, verb="filed"):
        self.run, self.lock, self.verb = run, lock, verb
        self._changed = changed       # changed(everything): False when only progress moved
        self.songs, self.folders = {}, {}
        self.done, self.line = False, ""
        self.expect, self.had = 0, 0      # a long list comes in waves: how many songs in all, and how many were got before

    # ---- what happened ----------------------------------------------------
    def found(self, songs):
        with self.lock:
            for s in songs:
                key = str(s.get("id"))
                if key not in self.songs:
                    self.songs[key] = {"id": key, "title": str(s.get("title") or "Song"),
                                       "artist": str(s.get("artist") or ""), "state": "found",
                                       "p": 0, "folder": "", "why": "", "album": str(s.get("album") or ""),
                                       "by": str(s.get("by") or ""), "cover": str(s.get("cover") or ""),
                                       "type": library_sorter.type_of(s.get("count"), s.get("album"))}
        self._changed(True)

    def step(self, key, share):
        with self.lock:
            song = self.songs.get(str(key))
            if not song or song["state"] not in WAITING:
                return
            started, song["state"] = song["state"] == "found", "busy"
            song["p"] = max(song["p"], min(1, float(share)))
        self._changed(started)

    def failed(self, key, why):
        self._settle(key, "look", why)

    def saved(self, key, folder):
        """With sorting off: spotDL saved the song straight into `folder`."""
        self._add_to_folder(key, str(folder), Path(folder).name, "Saved here, not sorted", False)

    def already_there(self, key, why=""):
        """You have the song already, so it isn't downloaded."""
        self._settle(key, "owned", why)

    def again(self, keys):
        """Songs that failed are about to be tried again."""
        with self.lock:
            for key in keys:
                song = self.songs.get(str(key))
                if song and song["state"] == "look":
                    song.update(state="found", p=0, why="")
        self._changed(True)

    def coming(self, more, had=0):
        """A list with so many more songs. They're told one wave after the other; `had`: got before, so left out."""
        with self.lock:
            self.expect += more
            self.had += had
        self._changed(True)

    def landed(self, key, place, root, new):
        """A song from somewhere else than Spotify is in the library, at `place`."""
        folder = Path(place).parent
        try:
            parts = [p for p in folder.relative_to(root).parts if not p.endswith(library_sorter.AUDIO_LABEL)]
        except ValueError:
            parts = []
        self._add_to_folder(key, str(folder), parts[-1] if parts else folder.name, ", ".join(parts[:-1]), new)

    def filed(self, key, result, file_name=""):
        """What the sorter did with a song's file. Called after the move, never before."""
        with self.lock:
            key = self._find(key, file_name or result.name)
        if result.kind == "filed":
            self._add_to_folder(key, result.dest, result.release or result.type,
                                ", ".join(x for x in (result.artist, result.type) if x), result.new_folder)
        elif result.kind == "held":
            self._settle(key, "held", "")
        elif result.kind == "owned":
            self._settle(key, "owned", "")
        else:
            self._settle(key, "look", result.reason[:1].upper() + result.reason[1:])

    def finish(self, cancelled=False):
        with self.lock:
            if self.done:
                return
            for song in self.songs.values():
                if song["state"] in WAITING:
                    song["state"] = "gone" if cancelled else "look"
                    song["why"] = song["why"] or "It couldn't be downloaded"
            count = lambda state: sum(1 for s in self.songs.values() if s["state"] == state)
            parts = []
            if count("filed"):
                parts.append("%s %s into %d folder%s" % (
                    library_sorter.songs(count("filed")), self.verb, len(self.folders),
                    "" if len(self.folders) == 1 else "s"))
            if count("look"):
                parts.append("%d failed" % count("look"))
            if count("held"):
                parts.append("%d waiting for your OK" % count("held"))
            if count("owned"):
                parts.append("%d already in your library" % count("owned"))
            if self.had:
                parts.append("%s got before" % library_sorter.songs(self.had))
            if cancelled:
                parts.append("The rest were cancelled" if parts else "Cancelled")
            self.line = ". ".join(parts) + "." if parts else "Nothing was downloaded."
            self.done = True
        self._changed(True)

    # ---- inside ------------------------------------------------------------
    def _find(self, key, file_name):
        """The song's key; worked out from its file's name when it isn't known."""
        if key is not None and str(key) in self.songs:
            return str(key)
        title = Path(file_name).stem.split(" - ", 1)[-1]
        for k, song in self.songs.items():
            if song["state"] in WAITING and library_sorter.simple(song["title"]) == library_sorter.simple(title):
                return k
        key = str(key or "file:" + file_name)
        self.songs[key] = {"id": key, "title": title, "artist": "", "state": "found",
                           "p": 1, "folder": "", "why": ""}
        return key

    def _settle(self, key, state, why):
        with self.lock:
            song = self.songs.get(str(key))
            if not song or song["state"] not in WAITING:
                return
            song["state"], song["why"] = state, why
        self._changed(True)

    def _add_to_folder(self, key, folder, name, under, new):
        with self.lock:
            song = self.songs.get(str(key))
            if not song or song["state"] not in WAITING:
                return
            card = self.folders.setdefault(folder, {"id": folder, "name": name, "under": under,
                                                    "new": bool(new), "count": 0})
            card["count"] += 1
            song["state"], song["folder"] = "filed", folder
        self._changed(True)

    # ---- for the screen ------------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {"run": self.run, "done": self.done, "line": self.line, "had": self.had,
                    "more": 0 if self.done else max(0, self.expect - len(self.songs)),
                    "songs": [dict(s) for s in self.songs.values()],
                    "folders": [dict(f) for f in self.folders.values()]}

    def progress(self):
        with self.lock:
            return {k: s["p"] for k, s in self.songs.items() if s["state"] == "busy"}


class Together:
    """Downloads that run at the same time, one from Spotify and one from SoundCloud, seen as one Live sort."""

    def __init__(self, *parts):
        self.parts, self.run = list(parts), parts[0].run

    @property
    def done(self):
        return all(p.done for p in self.parts)

    def add(self, part):
        self.parts.append(part)

    def snapshot(self):
        seen = [p.snapshot() for p in self.parts]
        folders = {}
        for f in (f for s in seen for f in s["folders"]):
            card = folders.setdefault(f["id"], dict(f, count=0))
            card["count"] += f["count"]
            card["new"] = card["new"] or f["new"]
        return {"run": self.run, "done": all(s["done"] for s in seen), "line": " ".join(s["line"] for s in seen if s["line"]), "had": sum(s["had"] for s in seen),
                "more": sum(s["more"] for s in seen), "songs": [x for s in seen for x in s["songs"]], "folders": list(folders.values())}

    def progress(self):
        return {k: v for p in self.parts for k, v in p.progress().items()}


def shown(now, new):
    """What the screen shows when `new` starts: it alone, or next to what's still going on."""
    if now is None or now.done:
        return new
    if isinstance(now, Together):
        now.add(new)
        return now
    return Together(now, new)


# --------------------------------------------------------------------------
# What went wrong, in plain English
# --------------------------------------------------------------------------

# A site didn't answer: was it the site, or is the internet gone? Only then, one small look at Google's and
# Microsoft's own "is there internet?" addresses (the first is the one Health uses too). Nothing about you is sent.
_PROBES = (("https://www.gstatic.com/generate_204", lambda status, start: status == 204),
           ("http://www.msftconnecttest.com/connecttest.txt", lambda status, start: start.startswith(b"Microsoft Connect Test")))
_PATIENCE = 4                           # seconds each of them gets
_BELIEVED = 30                          # seconds an answer is good for, so a list of failed songs asks once
_last = [0.0, None]
_asking = threading.Lock()

NOT_REACHED = "The site couldn't be reached. If other sites won't open either, check your internet connection."


def _probe(url, right, timeout=_PATIENCE):
    """True: that site answered as it should. False: it couldn't be reached. None: something else answered."""
    request = urllib.request.Request(url, headers={"User-Agent": "MusicLibraryHelper/1.0"}, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            return True if right(reply.status, reply.read(64)) else None
    except urllib.error.HTTPError:
        return None
    except Exception:
        return False


def _within(seconds, ask, *args):
    """ask(*args), or False when it takes longer than that: looking a site's name up has no time limit of its own."""
    said = []
    worker = threading.Thread(target=lambda: said.append(ask(*args)), daemon=True)
    worker.start()
    worker.join(seconds)
    return said[0] if said else False


def online():
    """Is the internet there right now? True, False, or None when that can't be told. A few seconds at most."""
    with _asking:
        if _last[0] and time.monotonic() - _last[0] < _BELIEVED:
            return _last[1]
        said = []
        for url, right in _PROBES:
            said.append(_within(_PATIENCE + 1, _probe, url, right))
            if said[-1]:
                break
        _last[:] = [time.monotonic(), True if said[-1] else None if None in said else False]
        return _last[1]


def no_answer():
    """A site didn't answer. Whose doing that was, as far as it can be known; otherwise nobody's."""
    try:
        there = online()
    except Exception:
        there = None
    if there:
        return "The site didn't answer, but your internet connection was working when I checked. Try again in a while."
    if there is False:
        return "Your internet connection seemed to be down. Check it, then try again."
    return NOT_REACHED


_REASONS = [(re.compile(pattern, re.I), words) for pattern, words in (
    (r"sign in to confirm you.re|not a bot\b|rate-limited by YouTube",
     "YouTube wants proof you're not a robot. That happens after a lot of downloads, and passes by itself, usually within a few hours."),
    (r"\b429\b|too many requests|rate.?limit",
     "Spotify or YouTube says we've asked too often. Wait 15 minutes, then click Try again."),
    (r"HTTP Error 5\d\d|\b5\d\d Server Error|http status: 5\d\d|Internal Server Error|Bad Gateway|"
     r"Service Unavailable|Gateway Time-?out",
     "The site is having trouble right now. Try again in a while."),
    (r"getaddrinfo|NameResolution|failed to resolve|max retries|ConnectionError|timed? ?out|"
     r"connection (?:aborted|reset|refused|broken)|unreachable|RemoteDisconnected|"
     r"failed to establish a new connection|actively refused|forcibly closed|WinError 100(?:5[134]|6[015])\b",
     no_answer),
    (r"no space left|WinError 112|disk full", "The disk is full. Free some space, then click Try again."),
    (r"PermissionError|access is denied|WinError (?:5|32)\b",
     "Windows wouldn't let the app save a file. Close anything using it, then click Try again."),
    (r"DRM protected", "That copy is locked by the website it's on, so it can't be fetched. Choose another copy."),
    (r"confirm your age|age.?restricted", "YouTube only plays this song to signed-in adults, so it can't be fetched."),
    (r"video unavailable|not available in your country|private video",
     "The only copy on YouTube can't be played from here."),
    (r"no results found", "It couldn't be found on YouTube."),
    (r"MetadataError", "The song downloaded, but its details couldn't be added. Click Try again."),
    (r"ffmpeg", "The download couldn't be turned into a music file. Click Try again."),
    (r"yt-?dlp|HTTP Error 403|forbidden|requested format",
     "YouTube refused the download. Click Try again. If that doesn't help, click Update under Download engine."),
    (r"\b404\b|no longer exists|wrong playlist id|invalid playlist|resource not found|"
     r"correct (?:track|album|artist) id",
     "That link doesn't lead anywhere. It may be private or deleted."),
    (r"no module named|ModuleNotFound", "Part of the download engine is missing. Click Update, then Try again."),
    (r"spotif|spotipy|KeyError|TypeError|AttributeError|JSONDecode",
     "Spotify didn't give a usable answer, so the link may be private or deleted. If it opens "
     "in Spotify, click Update under Download engine, then Try again."),
)]


_WAIT = re.compile(r"sign in to confirm you.re not a bot|not a bot\b|\b429\b|too many requests|rate.?limit|getaddrinfo|"
                   r"NameResolution|failed to resolve|max retries|connection (?:aborted|reset|refused)|unreachable|"
                   r"RemoteDisconnected|no space left|WinError (?:5|32|112)\b|disk full|No module named", re.I)


_ROBOT = re.compile(r"sign in to confirm you.re not a bot|not a bot\b|rate-limited by YouTube", re.I)


def robot_check(text):
    """Does YouTube want proof that it isn't talking to a robot? Other websites can still help."""
    return bool(_ROBOT.search(text))


def no_use_trying_now(text):
    """Is it a problem that another try straight away can't help with?"""
    return bool(_WAIT.search(text))


def explain(text):
    """The first reason that fits spotDL's own words, or a general one."""
    lines = text.splitlines() if isinstance(text, str) else list(text)
    # a crash report quotes spotDL's own code in a box; only the words after it say what happened
    text = "\n".join(line for line in lines if line.lstrip()[:1] not in ("│", "┌", "└", "╭", "╰"))
    for pattern, words in _REASONS:
        if pattern.search(text):
            return words() if callable(words) else words
    return "Click Try again. If it keeps failing, click Update under Download engine."


def explain_crash(exc, folder):
    """Why the app itself couldn't start a download."""
    if isinstance(exc, OSError):
        if not Path(Path(folder).anchor or "/").exists():
            return "Your music library's drive isn't connected. Plug it in, then click Try again."
        if getattr(exc, "errno", None) == 28:
            return "The disk is full. Free some space, then click Try again."
        return "Your music library folder can't be used. Choose it again under Music library, then click Try again."
    return "Something unexpected went wrong. " + explain("")
