"""Songs straight from SoundCloud with scdl (https://github.com/scdl-org/scdl): one song, a playlist,
or what's on somebody's profile. Each song is filed into the music library as soon as it's finished.

scdl runs on its own (scdl_run.py) into a folder of its own in the temp folder, so a half-done song
never shows up in the library. With "skip", the songs it got before are listed in a file kept with
the app's other notes (not in the music folder), and they're left out next time.
"""

import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
from pathlib import Path

import cloud
import library_sorter
import organizer
import tagger

MISSING, TELLS = "@@SCDL@@missing", "@@SCDL@@{"
KINDS = {"uploads": "-t", "likes": "-f", "playlists": "-p", "reposts": "-r", "all": "-a"}
PAGES = {"likes": "likes", "tracks": "uploads", "popular-tracks": "uploads", "reposts": "reposts", "sets": "playlists", "albums": "playlists"}
NOT_SONGS = (".part", ".ytdl", ".temp", ".tmp", ".jpg", ".jpeg", ".png", ".webp", ".txt", ".json")


def check_link(text):
    """(a clean link, what it is: "track", "set", "profile" or "short", the profile page it was on or "") or ("", why not, "")."""
    text = (text or "").strip().strip("<>\"'")
    if not text:
        return "", "Paste a link from SoundCloud first.", ""
    if not re.match(r"https?://", text, re.I):
        text = "https://" + text
    try:
        url = urllib.parse.urlparse(text)
        host = re.sub(r"^(?:www|m)\.", "", (url.hostname or "").lower())
    except ValueError:
        host, url = "", None
    if host == "on.soundcloud.com" and re.fullmatch(r"/\w+/?", url.path):
        return "https://on.soundcloud.com" + url.path.rstrip("/"), "short", ""
    if host != "soundcloud.com":
        return "", "That isn't a SoundCloud link. Open a song, a playlist or a profile on SoundCloud, then copy its address.", ""
    parts = [p for p in url.path.split("/") if p]
    if not parts or parts[0] in ("you", "discover", "search", "stream", "upload", "feed", "charts", "messages", "settings"):
        return "", "That address only works for you. Open the song, playlist or profile itself on SoundCloud, then copy its address.", ""
    if not all(re.fullmatch(r"[\w-]+", p) for p in parts):
        return "", "That isn't a SoundCloud link I can read.", ""
    if len(parts) == 1 or (len(parts) == 2 and parts[1] in PAGES):
        return "https://soundcloud.com/" + parts[0], "profile", PAGES.get(parts[1], "") if len(parts) == 2 else ""
    kind = "set" if parts[1] == "sets" else "track"
    keep = parts[:4] if kind == "set" else parts[:3]
    out = "https://soundcloud.com/" + "/".join(keep)
    secret = (urllib.parse.parse_qs(url.query).get("secret_token") or [""])[0]
    if re.fullmatch(r"s-\w+", secret) and secret not in keep:
        out += "/" + secret
    return out, kind, ""


def problem(text):
    """What went wrong, in plain words."""
    if re.search(r"DRM protected", text, re.I):
        return "SoundCloud keeps that music locked, so it only plays on SoundCloud itself. It can't be downloaded."
    if re.search(r"not available in your country|geo.?restrict|from your location", text, re.I):
        return "SoundCloud doesn't let that one be played where you are."
    if re.search(r"go\+|premium|preview only|snipped|requires? (?:a )?subscription", text, re.I):
        return "SoundCloud plays that one in full only for people who pay."
    if re.search(r"client_id", text, re.I):
        return "SoundCloud didn't let the downloader in just now. Try again in a minute."
    return cloud.problem(text)


def _who(stem):
    """'[123] Uploader - Title' → 'Uploader - Title': what scdl calls a song while it downloads it."""
    return re.sub(r"^\[\d+\]\s*", "", stem).strip() or stem


class Scdl:
    """`more` is the Extras: it runs the app's programs, finds genres and checks where songs go."""

    def __init__(self, app, more):
        self.app, self.more, self.lock, self.changed = app, more, app.lock, app.changed
        self.archive = Path(app.book.folder) / "soundcloud_got.txt"
        self.status, self.step, self.error, self.told, self.run = "idle", "", "", "", 0
        self.link, self.song, self.at, self.total, self.p = "", "", 0, 0, 0
        self.stopping, self.proc, self.mine = False, None, {"landed": []}     # mine: its songs that are in the library now
        self.missing = importlib.util.find_spec("scdl") is None
        self.version = self._version()
        self._last = 0.0
        self.remembered = self._remembered()

    # ---- for the screen ------------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {"status": self.status, "step": self.step, "error": self.error, "told": self.told, "run": self.run, "landed": len(self.mine["landed"]),
                    "link": self.link, "song": self.song, "at": self.at, "total": self.total, "p": self.p,
                    "missing": self.missing, "remembered": self.remembered, "version": self.version}

    @staticmethod
    def _version():
        try:
            import importlib.metadata
            return importlib.metadata.version("scdl")
        except Exception:
            return ""

    def _remembered(self):
        try:
            with open(self.archive, encoding="utf-8") as f:
                return sum(1 for line in f if line.strip())
        except OSError:
            return 0

    def _say(self, step=None, now=False, **values):
        with self.lock:
            if step is not None:
                self.step = step
            for k, v in values.items():
                setattr(self, k, v)
        if now or time.time() - self._last > 0.25:      # the percent changes many times a second
            self._last = time.time()
            self.changed()

    def _begin(self, step, work, *args):
        with self.lock:
            if self.status != "idle":
                return False, "It's busy with SoundCloud already. Wait a moment, or click Stop."
            self.status, self.step, self.error, self.told, self.stopping = "running", step, "", "", False
            self.song, self.at, self.total, self.p, self.mine = "", 0, 0, 0, {"landed": []}
        self.changed()

        def go():
            error = ""
            try:
                work(*args)
            except organizer._Plain as exc:
                error = str(exc)
            except Exception:
                traceback.print_exc()
                error = "Something unexpected went wrong. Try again."
            with self.lock:
                self.status, self.step, self.error, self.proc = "idle", "", error, None
                self.song, self.p = "", 0
                self.run += 1
            self.changed()

        threading.Thread(target=go, daemon=True).start()
        return True, ""

    def stop(self):
        with self.lock:
            self.stopping = True
            proc = self.proc
        if proc is not None:
            self.more.kill(proc)

    def _started(self, proc):
        with self.lock:
            self.proc = proc
        if self.stopping:
            self.more.kill(proc)

    # ---- getting scdl ----------------------------------------------------------------
    def install(self):
        return self._begin("Adding the SoundCloud downloader…", self._install)

    def _install(self):
        heard = []

        def on_line(line):
            heard.append(line)
            if re.match(r"(Collecting|Downloading|Installing collected)", line):
                self._say("Adding the SoundCloud downloader… " + re.sub(r"\s+\(.*$", "", line)[:80])

        here = ["--user"] if sys.prefix == getattr(sys, "base_prefix", sys.prefix) else []    # a virtual Python has no "user" place
        had = self.version
        code = self.more.run("-m", ["pip", "install", "-U", "--disable-pip-version-check"] + here + ["scdl"], on_line, self._started)
        if self.stopping:
            return
        if code != 0:
            print("\n".join(heard[-30:]))
            if any(re.search(r"resolve|connection|timed? ?out|getaddrinfo", h, re.I) for h in heard):
                raise organizer._Plain("The SoundCloud downloader couldn't be fetched. Check your internet connection, then try again.")
            raise organizer._Plain("The SoundCloud downloader couldn't be added. Try again, or close other programs that use Python first.")
        works, now = self._works()
        if not works:
            raise organizer._Plain("The SoundCloud downloader was added, but it doesn't start yet. Close Nightsung and open it again.")
        now = now or had
        with self.lock:
            self.missing, self.version = False, now
            if had and now == had:
                self.told = "The SoundCloud downloader is up to date (scdl " + now + ")."
            elif had:
                self.told = "The SoundCloud downloader was updated to scdl " + now + "."
            else:
                self.told = "The SoundCloud downloader is ready. Paste a link and click Download."

    def _works(self):
        """(does it start, its version). Asked of a new Python, which sees what pip just put in place."""
        said = []
        self.more.run("scdl_run.py", ["--check"], said.append, None)
        said = [s.strip() for s in said]
        version = next((s[len("@@SCDL@@version "):] for s in said if s.startswith("@@SCDL@@version ")), "")
        return "@@SCDL@@ok" in said, version

    # ---- downloading ------------------------------------------------------------------
    def start(self, data):
        link, kind, page = check_link(str(data.get("link") or ""))
        if not link:
            return False, kind
        what = str(data.get("what") or page or "uploads")
        if what not in KINDS:
            what = "uploads"
        with self.lock:
            if self.status == "idle":
                self.link = link
        return self._begin("Asking SoundCloud…", self._get, link, kind, what,
                           data.get("original") is not False, data.get("skip") is not False, data.get("flac") is True)

    def _get(self, link, kind, what, original, skip, flac):
        root = Path(self.app.book.library())
        if not root.is_dir():
            raise organizer._Plain(self.app._library_gone())
        stage = Path(tempfile.mkdtemp(prefix="md-soundcloud-"))
        args = ["-l", link, "--path", str(stage), "--debug"]
        if kind == "profile":
            args.append(KINDS[what])
            if what != "playlists":
                args.append("--no-album-tag")       # likes or uploads aren't an album: each one is filed by its own artist
        if not original:
            args.append("--no-original")
        elif flac:
            args.append("--flac")
        if skip:
            self.archive.parent.mkdir(parents=True, exist_ok=True)
            args += ["--download-archive", str(self.archive)]
        else:
            args.append("-c")
        state = {"done": set(), "got": [], "failed": [], "skipped": 0, "errors": [], "missing": False, "heard": []}
        library = library_sorter.Library(root, options=self.app.library_options())
        taken, live, who = set(), [], {}

        def on_song(event):
            """What scdl_run.py says about one song, for the Live sort."""
            kind, ident = event.get("e"), "sc" + str(event.get("id") or "")
            if not live and kind in ("list", "songs"):
                live.append(self.app.live_also("sc"))
            if not live:
                return
            if kind == "list":
                live[0].coming(int(event.get("n") or 0), int(event.get("had") or 0))
            elif kind == "songs":
                found = []
                for s in event.get("songs") or []:
                    title, people = cloud.names_of(s)
                    found.append({"id": "sc" + str(s["id"]), "title": title, "artist": ", ".join(people), "cover": s.get("cover") or ""})
                live[0].found(found)
            elif kind == "step":
                live[0].step(ident, event.get("p") or 0)
            elif kind == "failed":
                live[0].failed(ident, problem(event.get("text") or ""))
            elif kind == "file":
                who[Path(event.get("path") or "")] = ident
                sweep()

        def sweep():
            for path in sorted(p for p in stage.rglob("*") if p.is_file()):
                low = path.name.lower()
                if path in state["done"] or low.endswith(NOT_SONGS) or ".part-frag" in low or path.suffix.lower() not in library_sorter.AUDIO:
                    continue
                state["done"].add(path)
                try:
                    state["got"].append(self._file(path, root, library, taken, live[0] if live else None, who.get(path)))
                except organizer._Plain:
                    raise
                except Exception as exc:
                    traceback.print_exc()
                    state["failed"].append(path.stem)
                    if live and path in who:
                        live[0].failed(who[path], str(exc) if isinstance(exc, ValueError) and str(exc) else "It couldn't be filed.")
                    if isinstance(exc, ValueError) and str(exc):
                        state["errors"].append(str(exc))

        def on_line(line):
            if line.startswith(MISSING):
                state["missing"] = True
                return
            if line.startswith(TELLS):
                try:
                    on_song(json.loads(line[len(TELLS) - 1:]))
                except organizer._Plain:
                    raise
                except Exception:                   # only the picture of it: the download goes on
                    traceback.print_exc()
                return
            if line.startswith("[debug]"):
                return
            state["heard"] = (state["heard"] + [line])[-40:]
            m = re.search(r"Downloading item (\d+) of (\d+)", line)
            if m:
                sweep()
                self._say(None, now=True, at=int(m.group(1)), total=int(m.group(2)), p=0, song="")
                self._say(self._words())
                return
            m = re.match(r"\[download\] Destination: (.+)$", line)
            if m:
                name = _who(Path(m.group(1)).stem)
                self._say(None, now=True, song=name, p=0, at=max(self.at, 1), total=max(self.total, 1))
                self._say(self._words(), now=True)
                return
            m = re.match(r"\[download\]\s+([\d.]+)%", line)
            if m:
                self._say(None, p=min(100.0, float(m.group(1))))
                return
            if "has already been recorded in the archive" in line or "has already been downloaded" in line:
                state["skipped"] += 1
                return
            if line.startswith("ERROR:") or re.match(r"\[scdl\].*(error|invalid|failed)", line, re.I):
                state["errors"].append(line)
                return
            if line.startswith("[soundcloud") and "Downloading" in line and not self.song:
                self._say("Asking SoundCloud…")

        try:
            code = self.more.run("scdl_run.py", args, on_line, self._started)
            if state["missing"]:
                with self.lock:
                    self.missing = True
                raise organizer._Plain("SoundCloud downloads need a helper called scdl. Click Install to add it.")
            if not self.stopping:
                sweep()                             # the last song: everything left is finished
        finally:
            shutil.rmtree(stage, ignore_errors=True)
            if live:
                live[0].finish(self.stopping)
            if state["got"]:
                try:
                    self.app.book.look(again=True)
                    self.more.downloaded()
                except Exception:
                    traceback.print_exc()
        got, failed, skipped, errors = len(state["got"]), len(state["failed"]), state["skipped"], state["errors"]
        if not got and not skipped and not self.stopping and (code != 0 or errors):
            print("\n".join(state["heard"]))
            raise organizer._Plain(problem(" ".join(errors or state["heard"][-5:])))
        told = []
        if got:
            where = state["got"][0] if got == 1 else None
            told.append("Got %s from SoundCloud%s." % (library_sorter.songs(got), " and filed it in " + where if where else " and filed them in your library"))
        if self.stopping:
            told.append("Stopped.")
        if skipped:
            told.append("%s skipped: you got %s before." % ("1 song was" if skipped == 1 else "%d songs were" % skipped, "it" if skipped == 1 else "them"))
        bad = failed + len([e for e in errors if e.startswith("ERROR:")])
        if bad and not self.stopping:
            told.append("%d couldn't be downloaded: %s" % (bad, problem(" ".join(errors))))
        if not told:
            told.append("There was nothing to download at that link. It may be empty, or private.")
        with self.lock:
            self.told = " ".join(told)
            self.remembered = self._remembered()

    def _words(self):
        with self.lock:
            name, at, total = self.song, self.at, self.total
        if not name:
            return "Downloading from SoundCloud… (%d of %d)" % (at, total) if total > 1 else "Downloading from SoundCloud…"
        return "Downloading “%s”%s…" % (name, " (%d of %d)" % (at, total) if total > 1 else "")

    def _file(self, path, root, library, taken, live=None, ident=None):
        """Tidy one finished song's details and move it into the library. Where it went, for the person."""
        try:
            had = tagger.read(path)
            title, people = cloud.names_of({"title": had["title"] or _who(path.stem), "by": had["artist"], "artist": ""})
            changes = {}
            if title != had["title"]:
                changes["title"] = title
            if ", ".join(people) != had["artist"] and people != ["Unknown artist"]:
                changes["artist"] = ", ".join(people)
            if had["album"] and not had["albumartist"]:
                changes["albumartist"] = people[0]
            if changes:
                tagger.write(path, changes)
        except (tagger.CantEdit, OSError, KeyError):
            pass                                    # it goes as it came
        self.more.fill_genre(path)
        if not root.is_dir():
            raise organizer._Plain(self.app._library_gone())
        place = root / self.more.checkup._place(library, {"file": path.name, "tags": list(organizer.read_tags(path))}, taken)
        new = not place.parent.exists()
        library._make_folder(place.parent)
        library._move(path, place)
        if live and ident:
            live.landed(ident, place, root, new)
        self.more.getting.landed(self.mine, place)
        parts = [p for p in place.relative_to(root).parent.parts if not p.endswith(library_sorter.AUDIO_LABEL)]
        return " › ".join(dict.fromkeys([parts[0], parts[-1]])) if parts else "your music folder"
