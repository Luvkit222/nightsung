"""Health › Is everything working? A quick check of what the app needs, in plain words.

Each row: {"id", "name", "ok": True / False / None (only for your information), "said", "fix"}.
"fix" names a button the page shows next to a row that isn't right. The checks run side by side,
so the whole check takes a few seconds at most. Nothing is changed by looking.
"""

import os
import shutil
import threading
import time
import urllib.request
from pathlib import Path

SLOW = 20          # seconds to wait for the slowest check (the AI helper)


def _reach(url, timeout=6):
    request = urllib.request.Request(url, headers={"User-Agent": "MusicLibraryHelper/1.0"}, method="GET")
    started = time.time()
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        reply.read(512)
    return time.time() - started


def _gb(n):
    return "%.1f GB" % (n / 1e9) if n < 100e9 else "%d GB" % (n / 1e9)


class Doctor:
    def __init__(self, app, extras):
        self.app, self.x = app, extras

    def check(self):
        rows, lock = {}, threading.Lock()

        def put(ident, name, ok, said, fix=""):
            with lock:
                rows[ident] = {"id": ident, "name": name, "ok": ok, "said": said, "fix": "" if ok else fix}

        def internet():
            try:
                took = _reach("https://www.gstatic.com/generate_204")
                put("internet", "Internet", True, "Connected." + (" It's slow right now." if took > 3 else ""))
            except Exception:
                put("internet", "Internet", False, "This PC can't reach the internet. Check the Wi-Fi or cable, then check again.")

        def spotify():
            try:
                _reach("https://open.spotify.com/")
                put("spotify", "Spotify", True, "Spotify answers, so links can be read.")
            except Exception:
                put("spotify", "Spotify", False, "Spotify isn't answering. It may be down for a moment, or blocked on this network.")

        def youtube():
            try:
                _reach("https://music.youtube.com/")
                put("youtube", "YouTube Music", True, "It answers, so songs can be downloaded.")
            except Exception:
                put("youtube", "YouTube Music", False, "YouTube Music isn't answering, and that's where songs come from. Try again later.")

        def engine():
            with self.app.lock:
                setup = dict(self.app.setup)
            state = setup.get("state")
            if state == "ready":
                put("engine", "Download engine", True, "Ready%s." % (" (spotDL %s)" % setup["version"] if setup.get("version") else ""))
            elif state in ("running", "checking"):
                put("engine", "Download engine", None, "Getting ready… %s" % (setup.get("step") or ""))
            else:
                missing = setup.get("missing") or []
                put("engine", "Download engine", False, setup.get("message") or (
                    "Missing: %s, so nothing can download. Set it up again." % ", ".join(missing) if missing else
                    "It isn't set up yet, so nothing can download."), "setup")

        def ffmpeg():
            with self.app.lock:
                setup = dict(self.app.setup)
            if setup.get("state") in ("running", "checking"):
                return put("ffmpeg", "Sound tools (FFmpeg)", None, "Being checked…")
            found = "FFmpeg" not in (setup.get("missing") or [])
            put("ffmpeg", "Sound tools (FFmpeg)", found, "Found." if found else
                "Missing, so songs can't be converted. Setting up the download engine again brings it back.", "setup")

        def folder():
            where = Path(self.app.settings.get("save_folder") or "")
            if not str(where) or not where.is_dir():
                return put("folder", "Music folder", False, "The music folder can't be found%s. Plug in its drive, or choose the folder again." % (": " + str(where) if str(where) else ""), "folder")
            if not os.access(where, os.W_OK):
                return put("folder", "Music folder", False, "The app isn't allowed to save into %s." % where, "folder")
            free = shutil.disk_usage(where).free
            if free < 2e9:
                return put("folder", "Music folder", False, "Only %s free on that drive. Make some room so downloads don't fail." % _gb(free), "folder")
            put("folder", "Music folder", True, "%s, with %s free." % (where, _gb(free)))

        def app_space():
            free = shutil.disk_usage(self.x.folder).free
            put("space", "Room for the app", free > 5e8, "%s free where the app keeps its lists." % _gb(free) if free > 5e8 else
                "Only %s free where the app keeps its lists. Make some room on that drive." % _gb(free))

        def words():
            if self.x.sync_ready:
                put("sync", "Lyric sync", True, "Set up. Words can light up in time.")
            else:
                put("sync", "Lyric sync", None, "Not set up. You only need it for words that light up in time.", "sync")

        def ai():
            if not self.x.ai.on:
                return put("ai", "AI helper", None, "None chosen. Simple things work without one.", "ai")
            ok, said = self.x.ai.test()
            put("ai", "AI helper", ok, said, "ai")

        jobs = [internet, spotify, youtube, engine, ffmpeg, folder, app_space, words, ai]
        threads = []
        for job in jobs:
            t = threading.Thread(target=self._safe, args=(job, put), daemon=True)
            t.start()
            threads.append(t)
        ends = time.time() + SLOW
        for t in threads:
            t.join(max(0.1, ends - time.time()))
        if "ai" not in rows:
            put("ai", "AI helper", False, "It's taking a long time to answer. It may be busy or too slow on this PC.", "ai")
        order = ["internet", "spotify", "youtube", "engine", "ffmpeg", "folder", "space", "sync", "ai"]
        with lock:
            return [rows[k] for k in order if k in rows]

    @staticmethod
    def _safe(job, put):
        try:
            job()
        except Exception as exc:
            put(job.__name__, job.__name__.capitalize(), False, "This couldn't be checked: %s" % exc)
