"""Overnight mode: does the slow jobs one after the other while you sleep.

It only runs jobs you could click yourself, and keeps the PC awake until they're done. What
it finds is a list of suggestions, as always: nothing is renamed or moved until you say yes.
Filling in blank genres is the one thing it can do by itself, if you leave that on; it can be
undone. In the morning there's a short report.
"""

import collections
import ctypes
import os
import threading
import time
import traceback

import organizer

# id, name, what it does, is it on to start with
JOBS = (
    ("get", "Download missing Spotify songs", "The next ones, your most-wanted artists first.", True),
    ("genres", "Genres", "Looks up the genre of songs that don't say.", True),
    ("words", "Lyrics", "Finds the words of every song and saves them.", True),
    ("wrong", "Wrong versions", "Finds songs that aren't as long as the real one.", True),
    ("review", "The Review folder", "Works out what each song in it is.", True),
    ("detective", "Songs with no name", "Works out the title and artist.", True),
    ("check", "Title check", "Checks every title is a real song. Ones it can't confirm go in To review.", False),
    ("listen", "Listen to the rest", "Recognises the ones nobody knew by their sound. Slow.", True),
    ("art", "Covers", "Finds pictures for songs without one.", False),
    ("backup", "Back up", "Copies new songs to your other drive.", True),
    ("tidy", "Empty folders", "Removes folders with nothing in them.", True),
)
# ...and what the assistant's routine can do besides
MORE = (
    ("rules", "My rules", "Puts right whatever doesn't follow them."),
    ("new", "New releases", "Looks for new music by your artists."),
    ("file", "New songs", "Files finished downloads that are waiting."),
    ("compare", "Compare with Spotify", "Checks what's missing from this PC."),
    ("fix", "Failed songs", "Tries them again."),
    ("twins", "Duplicates", "Counts songs you have twice. Removes nothing."),
)
ORDER = ("rules", "new", "compare", "fix", "file", "get", "genres", "words", "wrong", "review", "detective", "check", "listen", "art", "twins", "tidy", "backup")
NAMES = {j[0]: j[1] for j in JOBS + MORE}
HELPS = {j[0]: j[2] for j in JOBS + MORE}
TOOLS = ("genres", "words", "wrong", "review", "detective", "check", "listen", "art")
BATCHES = (10, 25, 50, 100)
PAUSE = 300                  # seconds before a job that couldn't reach the internet is tried again


class Night:
    def __init__(self, extras):
        self.x, self.lock, self.changed = extras, extras.lock, extras.changed
        self.store = extras.folder / "overnight.json"
        kept = organizer.Organizer._load(self.store)
        names = [j[0] for j in JOBS]
        picked = kept.get("jobs")
        self.jobs = [j for j in names if j in picked] if isinstance(picked, list) else [j[0] for j in JOBS if j[3]]
        self.batch = kept.get("batch") if kept.get("batch") in BATCHES else 50
        self.fill = kept.get("fill") is not False
        self.report = kept.get("report") if isinstance(kept.get("report"), dict) else {}
        self.job, self.busy, self.stopping, self.started = "", False, False, 0
        self.kind, self.counts = "night", collections.Counter()      # whose jobs these are; what came of them
        self.pause = PAUSE

    def save(self):
        with self.lock:
            data = {"jobs": self.jobs, "batch": self.batch, "fill": self.fill, "report": self.report}
        organizer.Organizer._write(self.store, data)

    def snapshot(self):
        with self.lock:
            return {"busy": self.busy, "kind": self.kind, "name": NAMES.get(self.job) or "", "job": self.job, "jobs": list(self.jobs), "batch": self.batch, "fill": self.fill, "report": self.report,
                    "started": self.started, "stopping": self.stopping}

    def rows(self):
        """Every job, whether it's ticked, and why it can't run."""
        out = []
        for ident, name, help_, _ in JOBS:
            out.append({"id": ident, "name": name, "help": help_, "on": ident in self.jobs, "why": self._cant(ident)})
        return out

    def _cant(self, job):
        x = self.x
        if job == "listen" and not (x.smart.engine / "shazamio").is_dir():
            return "Set up listening first, under Smart sort."
        if job == "backup" and not x.backup.to:
            return "Choose a backup folder in Settings first."
        if job == "get" and not x.app.organizer.missing():
            return "Nothing is missing, or you haven't compared with Spotify yet."
        return ""

    def choose(self, jobs=None, batch=None, fill=None):
        with self.lock:
            if isinstance(jobs, list):
                self.jobs = [j[0] for j in JOBS if j[0] in jobs]
            if batch in BATCHES:
                self.batch = batch
            if isinstance(fill, bool):
                self.fill = fill
        self.save()
        self.changed()

    def start(self, jobs=None, kind="night", done=None):
        """`kind`: "night", or the assistant's "routine" or "chat"; it's told what was done by done(kind, report, counts)."""
        jobs = [j for j in (self.jobs if jobs is None else jobs) if not self._cant(j)]
        if not jobs:
            return False, "Tick at least one job that's ready." if kind == "night" else "That isn't ready yet."
        if not os.path.isdir(self.x.book.library()):
            return False, "Your music folder can't be found. Plug in its drive first."
        with self.lock:
            if self.busy:
                return False, "It's running already." if kind == "night" else "I'm still busy with the last jobs. Ask me again when they're done."
            self.busy, self.stopping, self.job, self.started = True, False, "", int(time.time())
            self.kind, self.counts = kind, collections.Counter()
            report = {"start": self.started, "end": 0, "rows": [], "stopped": False}
            if kind == "night":
                self.report = report
        self.save()
        self.changed()
        threading.Thread(target=self._go, args=(jobs, report, done), daemon=True).start()
        return True, "Good night. I'll keep this PC awake until the jobs are done."

    def stop(self):
        if not self.busy:
            return
        self.stopping = True
        if self.job in TOOLS:
            self.x.smart.stop()
        if self.job == "backup":
            self.x.backup.stop()
        self.changed()

    # ---- the night ------------------------------------------------------------------
    def _go(self, jobs, report, done=None):
        awake(True)
        try:
            for job in jobs:
                if self.stopping:
                    break
                with self.lock:
                    self.job = job
                self.changed()
                ok, said = True, ""
                try:
                    ok, said = getattr(self, "_" + job, lambda: self._smart(job))()
                except Exception:
                    traceback.print_exc()
                    ok, said = False, "Something unexpected went wrong with this one."
                with self.lock:
                    if job in TOOLS:
                        self.counts["ok"] += len((self.x.smart.results.get(job) or {}).get("rows") or [])
                    report["rows"].append({"id": job, "name": NAMES[job], "said": said, "ok": ok})
                self.save()
            if "get" in jobs and not self.stopping and self.kind == "night":
                self._downloads()              # they run beside the others; wait for the last ones
        finally:
            awake(False)
            with self.lock:
                self.busy, self.job = False, ""
                report["end"], report["stopped"] = int(time.time()), self.stopping
            self.save()
            self.changed()
            if done:
                try:
                    done(self.kind, report, self.counts)
                except Exception:
                    traceback.print_exc()

    def _wait(self, test, most=12 * 3600):
        """Wait while test() is true. False when it took too long, or you clicked Stop."""
        end = time.time() + most
        while test():
            if self.stopping or self.x.closing or time.time() > end:
                return False
            time.sleep(.5)
        return not self.stopping

    def _smart(self, tool):
        smart, said = self.x.smart, ""
        for again in range(3):
            if not self._wait(lambda: smart.busy or self.x.cleanup.busy):
                return False, "Stopped before it was this one's turn."
            ok, said = smart.start(tool, more=True)
            if not ok:
                return False, said
            self._wait(lambda: smart.busy, 10 * 3600)
            if self.stopping:
                smart.stop()
                self._settle(smart)
            with self.lock:
                error = smart.error if smart.status == "error" else ""
                said = (smart.results.get(tool) or {}).get("told") or ""
            if not error or self.stopping:
                break
            said = error
            if again == 2:
                return False, said
            end = time.time() + self.pause
            self._wait(lambda: time.time() < end)
        if tool == "genres" and self.fill and not self.stopping:
            said = self._fill() or said
        return True, said or "Done."

    @staticmethod
    def _settle(smart):
        end = time.time() + 20
        while smart.busy and time.time() < end:
            time.sleep(.2)

    def _fill(self):
        """Put the genres that are sure into the songs that have none. It can be undone."""
        import smart as smart_sort
        safe = self.x.rules.protected(self.x.songs())
        rows = [r for r in self.x.smart.rows("genres")["rows"] if r["sure"] >= smart_sort.SURE and not safe(r["file"])]
        if not rows:
            return ""
        for _ in range(3):                  # not while a download is being filed
            if not self._wait(lambda: self.x.cleanup.busy):
                return ""
            ok, why = self.x.smart.apply("genres", {r["id"] for r in rows})
            if ok:
                self._wait(lambda: self.x.cleanup.busy)
                return "Filled in the genre of %s. You can undo that." % _songs(len(rows))
            if self.x._idle():
                break
            if not self._wait(lambda: not self.x._idle(), 3 * 3600):
                break
        return "Found the genre of %s. They're waiting for your OK." % _songs(len(rows))

    def _get(self):
        songs = self.x.most_wanted(self.batch)
        if not songs:
            return True, "Nothing is missing."
        ok, said = self.x.app.add_songs(songs, "Most-wanted missing songs", "Nothing is missing.")
        return ok, "%s put in the download queue." % _songs(len(songs)) if ok else said

    def _downloads(self):
        self._wait(lambda: not self.x._idle())

    # ---- the assistant's own ------------------------------------------------------------
    def _rules(self):
        n, left = self.x.assistant.follow_rules(ask=self.kind == "routine")
        self.counts["changed"] += n
        self.counts["ok"] += left
        return True, "%s changed." % _songs(n) if n else ""

    def _new(self):
        new, began = self.x.new, time.time()
        self.x._library()
        if new.status != "running":
            new.tired = 0
            new.start(everyone=False)
        self._wait(lambda: new.status == "running", 3 * 3600)
        rows = [r for r in new._rows() if r["found"] >= began - 1]
        self.counts["new"] += len(rows)
        if rows:
            who = list(dict.fromkeys(r["artist"] for r in rows))
            return True, "%d new: %s%s." % (len(rows), ", ".join(who[:4]), " and others" if len(who) > 4 else "")
        n = new.snapshot()["fresh"]
        return True, "Nothing new since last time." + (" %d you haven't looked at yet." % n if n else "")

    def _compare(self):
        o = self.x.app.organizer
        if not o.busy:
            ok, why = o.start()
            if not ok:
                return False, why
        self._wait(lambda: o.busy, 3600)
        if o.status == "error":
            return False, o.error
        n = self.counts["compare"] = len(o.missing())
        return True, "%s missing from this PC." % _songs(n) if n else "You have every song."

    def _fix(self):
        failed = self.x.app.failed
        n = len(failed.pick())
        if not n:
            return True, "No failed songs."
        if len(failed.resting()) >= n:
            return True, "Every failed song is waiting for a time of its own."
        ok, said = self.x.app.fix_failed(None, "fix")
        return ok, said

    def _file(self):
        """Downloads that are waiting go where they belong, unless you asked to see them first."""
        x, filed, left = self.x, 0, 0
        mine = x.app.option("ask_first") and self.kind == "routine"
        wanted = {}
        for g in x.app.held_groups():
            if g["check"] or mine:
                left += len(g["paths"])
            else:
                wanted.update({p: "" for p in g["paths"]})
        if wanted:
            ok, _ = x.app.file_held(wanted)
            filed += len(wanted) if ok else 0
        if x._idle() and self._wait(lambda: x.cleanup.busy, 600):
            rows = [r for r in x.stuck.rows() if r["to"]]
            if len(rows) > 20:
                left += len(rows)
            elif rows:
                work = x.stuck.work({r["id"] for r in rows}, {})
                ok, _ = x.cleanup.make(work, "Filing")
                self._wait(lambda: x.cleanup.busy, 600)
                filed += len(work) if ok else 0
        self.counts["filed"] += filed
        self.counts["ok"] += left
        self.counts["file"] = left
        return True, " ".join(([_songs(filed) + " filed."] if filed else []) + (["%s waiting for your OK." % _songs(left)] if left else [])) or "Everything is filed."

    def _twins(self):
        self.x._library()
        n = self.counts["twins"] = len([g for g in self.x._groups({}) if not g["why"]])
        self.counts["ok"] += n
        return True, "%s there more than once." % _songs(n) if n else "No duplicates."

    def _backup(self):
        ok, said = self.x.backup.start()
        if not ok:
            return ok, said
        self._wait(lambda: self.x.backup.busy)
        shot = self.x.backup.snapshot()
        return not shot["error"], shot["error"] or shot["told"]

    def _tidy(self):
        n = self.x.sweep_empty()
        return True, "%d empty folder%s removed." % (n, "" if n == 1 else "s") if n else "No empty folders."


def _songs(n):
    return "%s song%s" % (format(n, ","), "" if n == 1 else "s")


def awake(on):
    """Ask Windows not to go to sleep (the screen still may). Only while this thread says so."""
    if os.name == "nt":
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (1 if on else 0))
        except Exception:
            pass


def most_wanted(missing, every, skip=(), n=50):
    """The missing songs of the artists you have the most of on your Spotify list first."""
    first = lambda s: organizer.simple((s.get("artists") or [""])[0])
    count = collections.Counter(first(s) for s in every)
    return sorted((s for s in missing if s["id"] not in skip), key=lambda s: -count[first(s)])[:n]
