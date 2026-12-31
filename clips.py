"""Music videos to choose from: official and fan-made. A song can have several, and you pick which one plays.

Extra ones are saved beside the first, as "Song (Fan-made).mp4" and so on. Nothing is overwritten,
and one you replace goes to the Recycle Bin.
"""

import json
import os
import re
import tempfile
import threading
import traceback
from pathlib import Path

import places
import library_sorter
import live_sort
import organizer
import songbook

MARK = "@@VIDEO@@"
WORDS = {"official": "Official", "fan": "Fan-made", "lyrics": "Lyrics", "live": "Live", "still": "Picture"}
LINK = re.compile(r"https://www\.youtube\.com/watch\?v=[\w-]{11}")


class CantGet(ValueError):
    """Said in plain words."""


class Clips:
    """`app` is the App; `run(script, args, on_line, started)` runs one of its programs."""

    def __init__(self, app, run):
        self.app, self.book, self.run = app, app.book, run
        self.lock, self.wanted, self.working = threading.Lock(), [], False

    def _song(self, file):
        song = self.book.find(file)
        if song is None:
            raise CantGet("That song isn't there any more. Click Refresh.")
        if not song["artist"] or not song["title"]:
            raise CantGet("I need to know the song's artist and title to look for its video.")
        return song

    @staticmethod
    def _people(song):
        return [p for p in re.split(r"\s*[,;/\x00]\s*", song["artist"]) if p] or [song["artist"]]

    def _ask(self, job, on_event):
        with tempfile.TemporaryDirectory(prefix="MusicDownloader-", ignore_cleanup_errors=True) as temp:
            path = os.path.join(temp, "video.json")
            Path(path).write_text(json.dumps(job), encoding="utf-8")

            def on_line(line):
                if line.startswith(MARK):
                    try:
                        on_event(json.loads(line[len(MARK):]))
                    except ValueError:
                        pass

            self.run("videos.py", [path], on_line)

    # ---- the ones you have ----------------------------------------------------------
    def mine(self, file):
        song = self._song(file)
        playing = self.book.video_of(song)
        out = []
        for f in self.book.videos_of(song):
            stem = f.rpartition("/")[2].rpartition(".")[0]
            found = songbook.OTHER_VIDEO.search(stem)
            path = self.book.path(f, video=True)
            out.append({"file": f, "name": stem, "kind": found.group(0).strip(" ()") if found else "Official",
                        "playing": f == playing, "size": path.stat().st_size if path else 0})
        return out

    def pick(self, file, video):
        song = self._song(file)
        if video not in self.book.videos_of(song):
            raise CantGet("That video isn't there any more.")
        self.book.choose_video(song, video)

    def bin(self, file, video):
        song = self._song(file)
        path = self.book.path(video, video=True) if video in self.book.videos_of(song) else None
        if path is None:
            raise CantGet("That video isn't there any more.")
        if "unreleased" in (p.strip().casefold() for p in video.split("/")[:-1]):
            raise CantGet("It's in an Unreleased folder, which is never touched.")
        problem = songbook.recycle(path)
        if problem:
            raise CantGet(problem + ".")
        self._look()

    def _look(self):
        self.book._find_videos(Path(self.book.library()))
        with self.book.lock:
            self.book.run += 1
        self.app.changed()

    # ---- finding more -----------------------------------------------------------------
    def find(self, file, query=""):
        song, got = self._song(file), {}
        self._ask({"do": "find", "query": query[:200], "song": {"title": song["title"], "artists": self._people(song), "seconds": song["seconds"]}}, got.update)
        if "rows" not in got:
            raise CantGet("YouTube couldn't be reached. Check your internet connection, then try again.")
        return got["rows"]

    # ---- getting them -----------------------------------------------------------------
    def get(self, file, videos, replace=False):
        """`videos`: [{"link", "kind"}], got one after another."""
        self._song(file)
        jobs = [(file, v["link"], v.get("kind") if v.get("kind") in WORDS else "official") for v in videos
                if isinstance(v, dict) and LINK.fullmatch(str(v.get("link") or ""))][:10]
        if not jobs:
            raise CantGet("Tick a video first.")
        with self.lock:
            fresh = [j + (replace and i == 0,) for i, j in enumerate(jobs) if not any(w[:2] == j[:2] for w in self.wanted)]
            self.wanted += fresh
            first, self.working = not self.working, True
        with self.book.lock:
            self.book.getting.setdefault(file, 0.02)
        self.app.changed()
        if first:
            threading.Thread(target=self._worker, daemon=True).start()
        return len(fresh)

    def _worker(self):
        while True:
            with self.lock:
                if not self.wanted or self.app.quitting:
                    self.working = False
                    return
                job = self.wanted[0]
            says = {"file": job[0], "ok": False, "message": "Something went wrong getting the music video. Try again."}
            try:
                says.update(self._one(*job))
            except CantGet as exc:
                says["message"] = str(exc)
            except Exception:
                traceback.print_exc()
            with self.lock:
                self.wanted.pop(0)
                more = any(w[0] == job[0] for w in self.wanted)
            with self.book.lock:
                if not more:
                    self.book.getting.pop(job[0], None)
                self.book.run += 1
                self.book.video_told = dict(says, n=self.book.run)
            self.app.changed()

    def _one(self, file, link, kind, replace):
        song, root = self._song(file), Path(self.book.library())
        home = library_sorter.Library(root, options=self.app.library_options())
        got, why = [], [""]

        def on_event(event):
            if event.get("e") == "step":
                with self.book.lock:
                    self.book.getting[file] = event.get("p") or 0
                self.app.changed()
            elif event.get("e") == "file":
                got.append(Path(event["path"]))
            elif event.get("e") == "error":
                why[0] = event.get("text") or ""

        self._ask({"do": "get", "link": link, "height": self.app.option("video_height"), "folder": str(home.incoming / library_sorter.VIDEOS)}, on_event)
        if not got:
            raise CantGet("The music video couldn't be downloaded. " + live_sort.explain(why[0]))
        old = self.book.video_of(song)
        place, mine = home.video_place(song["home"] or self._people(song)[0], song["title"], song["album"], places.at(root, file))
        if mine or kind != "official":
            place = place.with_name(library_sorter.safe_name("%s (%s)" % (song["title"], WORDS[kind])) + ".mp4")
        place = place.with_suffix(got[0].suffix)
        stem, n = place.stem, 2
        while os.path.lexists(place):
            place = place.with_name(("%s %d)" % (stem[:-1], n) if stem.endswith(")") else "%s (%s %d)" % (stem, WORDS[kind], n)) + place.suffix)
            n += 1
        try:
            if len(str(place)) > library_sorter.MAX_PATH:
                raise OSError("its name is too long for Windows")
            home._make_folder(place.parent)
            home._move(got[0], place)
        except OSError as exc:
            raise CantGet("The music video couldn't be saved: %s." % library_sorter.plain_reason(exc))
        self.book._find_videos(root)
        self.book.choose_video(song, place.relative_to(root).as_posix())
        if replace and old:
            try:
                self.bin(file, old)
            except CantGet as exc:
                return {"ok": True, "message": "The new video is ready. The old one stayed: %s" % exc}
        return {"ok": True, "message": "The music video is ready."}
