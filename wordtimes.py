"""When each word of a song is sung, so that the lyrics page lights it up at the right moment (insync.js).

Words from the internet say when each line starts, more or less, and sometimes they were made for another cut of the song.
Once Lyric sync is set up, the app listens to a song the first time you play it and times every word, in the background
(lyric_sync.py "words", 10 to 20 seconds of work for most songs). It's done on this PC, nothing is sent anywhere, and your
music files and the words beside them aren't changed: what's found is kept in the app's own folder "wordtimes".
"""

import hashlib
import json
import os
import re
import threading
import time
import traceback
from pathlib import Path

import all_words
import lyric_sync

ROOM = 900 << 20                      # free memory it takes to listen (the model needs about half of that)
HARD_ROOM = all_words.NEED_MEMORY     # ...and when the voice is taken out of the music first
STAMP = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
OWN = re.compile(r"<\d+:\d+(?:\.\d+)?>")


def lines_of(synced):
    """Timed words as [(when, words)], in the order the page has them (library.js, showWords)."""
    out = []
    for line in re.split(r"\r?\n", synced or ""):
        text = STAMP.sub("", line).strip()
        out += [(int(m) * 60 + float(s), text) for m, s in STAMP.findall(line)]
    return sorted(out, key=lambda x: x[0])


class WordTimes:
    def __init__(self, extras):
        self.x, self.folder, self.lock = extras, extras.folder / "wordtimes", threading.Lock()
        self.waiting, self.busy, self.done, self.n, self.p, self.told, self.proc = [], "", [], 0, 0, "", None

    def snapshot(self):
        with self.lock:
            return {"busy": self.busy, "done": list(self.done), "told": self.told, "n": self.n, "p": self.p}

    def _place(self, file, synced):
        """Kept by what the words say and how long the song is, so other words or another recording never get these times."""
        song = self.x.book.find(file) or {}
        lines = json.dumps([[round(t, 2), x] for t, x in lines_of(synced)], ensure_ascii=False) + "|%d" % round(song.get("seconds") or 0)
        return self.folder / (hashlib.sha1(lines.encode("utf-8", "surrogatepass")).hexdigest() + ".json")

    def of(self, file, synced):
        """What's known: {"words": for each line [start, end, [each part's start]], [start] or null, "hard"}. "words" is null when listening found nothing."""
        if not synced or OWN.search(synced):              # those came with a time for each word
            return None
        try:
            got = json.loads(self._place(file, synced).read_text(encoding="utf-8"))
            return got if isinstance(got, dict) and "words" in got else None
        except (OSError, ValueError):
            return None

    def keep(self, file, synced, words, hard=False):
        try:
            self.folder.mkdir(exist_ok=True)
            place = self._place(file, synced)
            part = place.with_suffix(".part")
            part.write_text(json.dumps({"words": words, "hard": bool(hard)}, separators=(",", ":")), encoding="utf-8")
            os.replace(part, place)
        except OSError:
            traceback.print_exc()

    def want(self, files, hard=False):
        """Listen to these, the first one first. What was waiting makes way: that was for a song that's over."""
        with self.lock:
            self.waiting = [(f, hard and not i) for i, f in enumerate(files) if f and f != self.busy]
            start = bool(self.waiting) and not self.busy
            if start:
                self.busy = self.waiting[0][0]
        if start:
            threading.Thread(target=self._work, daemon=True).start()

    def stop(self):
        with self.lock:
            self.waiting, proc = [], self.proc
        if proc:
            self.x.kill(proc)

    def _work(self):
        while True:
            with self.lock:
                if not self.waiting or self.x.closing:
                    self.busy, self.p = "", 0
                    break
                file, hard = self.waiting.pop(0)
                self.busy, self.p, self.told = file, 0, ""
            self.x.changed()
            told = ""
            try:
                told = self._one(file, hard)
            except Exception:
                traceback.print_exc()
            with self.lock:
                self.done, self.told, self.n = (self.done + [file])[-4:], told or "", self.n + 1      # a few: the page may miss one that's quickly over
        self.x.changed()

    def _one(self, file, hard):
        """What to tell when it was asked for by hand, or ""."""
        synced, _, _ = self.x.words(file)
        path, had = self.x.book.path(file), self.of(file, synced)
        if path is None or not synced or OWN.search(synced) or had and (had["words"] or not hard):
            return ""
        free = all_words._free_memory()
        if free is not None and free < (HARD_ROOM if hard else ROOM):
            return "There isn't enough free memory to listen right now. Close a few programs, then try again." if hard else ""
        song = self.x.book.find(file) or {}
        if (song.get("seconds") or 0) > all_words.LONGEST:
            return "This is too long to listen to." if hard else ""
        lines, got = lines_of(synced), {}

        def on_line(line):
            if line.startswith(lyric_sync.MARK):
                event = json.loads(line[len(lyric_sync.MARK):])
                if "step" in event:
                    with self.lock:
                        self.p = event["p"]
                    self.x.changed()
                else:
                    got.update(event)

        home = self.x.engines
        job = home / ("words-%d.json" % (time.time() * 1000))
        job.write_text(json.dumps({"do": "words", "file": str(path), "lines": lines, "hard": hard, "engine": str(home / "lyrics"), "models": str(home / "models")}), encoding="utf-8")
        try:
            self.x.run("lyric_sync.py", [str(job)], on_line, self._started)
        finally:
            self.proc = None
            job.unlink(missing_ok=True)
        words = got.get("words")
        if isinstance(words, list) and len(words) == len(lines):
            self.keep(file, synced, words, hard)
            return "Every word is timed now." if hard else ""
        if got.get("error") in ("unsure", "silent"):      # it listened, and that won't be different next time
            self.keep(file, synced, None, hard)
            return "The singing doesn't fit these words, or it's too unclear. Look for other words, or sync them by hand." if hard else ""
        return "That didn't work this time." if hard else ""

    def _started(self, proc):
        self.proc = proc
