"""Backup: copies the songs that aren't on your other drive yet.

It only ever adds. Nothing is deleted or replaced there, or here.
"""

import os
import shutil
import threading
import time
import traceback
from pathlib import Path

import places
import library_sorter
import organizer

PIECE = 4 << 20
OTHERS = "Other music folders"
SPARE = 200 << 20             # room that's left free on the other drive


class _Full(Exception):
    pass


class Backup:
    def __init__(self, folder, lock, changed, library):
        self.store, self.lock, self.changed, self.library = Path(folder) / "backup.json", lock, changed, library
        kept = organizer.Organizer._load(self.store)
        self.to, self.when, self.daily = str(kept.get("to") or ""), str(kept.get("when") or ""), kept.get("daily") is True
        self.day = str(kept.get("day") or "")
        self.told = str(kept.get("told") or "")
        self.status, self.step, self.error, self.done, self.total, self.stopping = "idle", "", "", 0, 0, False

    @property
    def busy(self):
        return self.status == "running"

    def save(self):
        organizer.Organizer._write(self.store, {"to": self.to, "when": self.when, "daily": self.daily, "told": self.told, "day": self.day})

    def snapshot(self):
        with self.lock:
            return {"to": self.to, "when": self.when, "daily": self.daily, "status": self.status, "step": self.step,
                    "error": self.error, "done": self.done, "total": self.total, "told": self.told}

    def choose(self, folder):
        """Where the copies go. Returns why it can't be there, or ""."""
        home, to = Path(self.library()).resolve(), Path(folder)
        if not to.is_absolute() or not to.is_dir():
            return "That folder can't be found. Plug in its drive first."
        to = to.resolve()
        if to == home or home in to.parents or to in home.parents:
            return "Choose a folder outside your music folder, best on another drive."
        with self.lock:
            self.to = str(to)
        self.save()
        self.changed()
        return ""

    def same_drive(self):
        a, b = os.path.splitdrive(str(self.library()))[0], os.path.splitdrive(self.to)[0]
        return bool(self.to) and a.casefold() == b.casefold()

    def start(self):
        if not self.to:
            return False, "Choose where the copies go first."
        if not Path(self.to).is_dir():
            return False, "The backup folder (%s) can't be found. Plug in its drive first." % self.to
        if not Path(self.library()).is_dir():
            return False, "Your music folder can't be found. Plug in its drive first."
        with self.lock:
            if self.busy:
                return False, "It's already copying."
            self.status, self.step, self.error, self.done, self.total, self.stopping = "running", "Comparing your music with the backup…", "", 0, 0, False
        self.changed()
        threading.Thread(target=self._go, daemon=True).start()
        return True, ""

    def stop(self):
        self.stopping = True

    def _go(self):
        error, told = "", ""
        try:
            told = self._copy(Path(self.library()), Path(self.to))
            for name, folder in places.every().items():          # the other music folders, each in one of its own
                if self.stopping:
                    break
                if folder.is_dir():
                    to = Path(self.to) / OTHERS / name
                    to.mkdir(parents=True, exist_ok=True)
                    told += " %s: %s" % (name, self._copy(folder, to))
                else:
                    told += " %s isn't plugged in, so it was left out." % name
        except _Full:
            error = "The other drive is full. What's been copied so far is fine."
        except OSError as exc:
            error = "Copying stopped: %s. What's been copied so far is fine." % library_sorter.plain_reason(exc)
        except Exception:
            traceback.print_exc()
            error = "Something unexpected went wrong. What's been copied so far is fine."
        with self.lock:
            self.status, self.error, self.step = "error" if error else "done", error, ""
            self.told = told or self.told
            self.day = time.strftime("%Y-%m-%d")
            if not error and not self.stopping:
                self.when = time.strftime("%b %d, %I:%M %p").replace(" 0", " ")
        self.save()
        self.changed()

    @staticmethod
    def look(home, to, stop=lambda: False, tell=lambda n: None):
        """([(file, its size)] to copy, how many are there already, how many are different there)"""
        todo, there, differ, n = [], 0, 0, 0
        moved = set()              # (name, size, time) of what's there: a song that has since moved folder
        for base, dirs, files in os.walk(to):
            for f in files:
                try:
                    st = os.stat(os.path.join(base, f))
                    moved.add((f.casefold(), st.st_size, int(st.st_mtime) // 3))
                except OSError:
                    pass
        for base, dirs, files in os.walk(home):
            if stop():
                return todo, there, differ
            if Path(base) == Path(home):
                dirs[:] = [d for d in dirs if d != library_sorter.INCOMING]
            for f in files:
                if f.casefold() in ("desktop.ini", "thumbs.db") or f.endswith((".part", ".tmp")):
                    continue
                src = Path(base) / f
                try:
                    st = src.stat()
                except OSError:
                    continue
                n += 1
                if n % 500 == 0:
                    tell(n)
                dst = Path(to) / src.relative_to(home)
                try:
                    size = dst.stat().st_size
                except OSError:
                    key = (f.casefold(), st.st_size)
                    if any((key + (int(st.st_mtime) // 3 + d,)) in moved for d in (-1, 0, 1)):
                        there += 1
                    else:
                        todo.append((src, st.st_size))
                    continue
                there += 1
                differ += size != st.st_size
        return todo, there, differ

    def _copy(self, home, to):
        def tell(n):
            with self.lock:
                self.step = "Comparing your music with the backup… %s files so far" % format(n, ",")
            self.changed()

        todo, there, differ = self.look(home, to, lambda: self.stopping, tell)
        size = sum(s for _, s in todo)
        if size + SPARE > shutil.disk_usage(to).free and todo and shutil.disk_usage(to).free < SPARE + todo[0][1]:
            raise _Full
        with self.lock:
            self.total, self.done = size, 0
        n, skipped, long, last = 0, 0, 0, 0.0
        for src, length in todo:
            if self.stopping:
                break
            with self.lock:
                self.step = "Copying %s of %s: %s" % (format(n + 1, ","), format(len(todo), ","), src.stem[:80])
            if time.time() - last > .5:
                last = time.time()
                self.changed()
            if shutil.disk_usage(to).free < SPARE + length:
                raise _Full
            dst = to / src.relative_to(home)
            if len(str(dst)) > library_sorter.MAX_PATH - 8:
                long += 1
                continue
            try:
                self._one(src, dst)
                n += not self.stopping
            except FileNotFoundError:          # moved while we were busy: next time
                skipped += 1
            except PermissionError:
                skipped += 1
        out = "%s new file%s copied. %s already there." % (format(n, ","), "" if n == 1 else "s", format(there, ","))
        if not n and not skipped and not long and not self.stopping:
            out = "Everything is backed up: %s files." % format(there, ",")
        if differ:
            out += " %s changed since and I left the older copy alone." % ("1 has" if differ == 1 else format(differ, ",") + " have")
        if long:
            out += " %s left out: the name is too long for that folder." % format(long, ",")
        if skipped:
            out += " %s couldn't be copied just now; the next backup tries again." % format(skipped, ",")
        return out + (" You stopped it early." if self.stopping else "")

    def _one(self, src, dst):
        dst.parent.mkdir(parents=True, exist_ok=True)
        part = dst.with_name(dst.name + ".part")
        try:
            with open(src, "rb") as a, open(part, "wb") as b:
                while True:
                    piece = a.read(PIECE)
                    if not piece:
                        break
                    if self.stopping:
                        return
                    b.write(piece)
                    with self.lock:
                        self.done += len(piece)
            shutil.copystat(src, part)
            if os.path.lexists(dst):
                return
            os.rename(part, dst)           # Windows refuses to replace a file
        finally:
            if part.exists():              # our own unfinished copy
                part.unlink()

    def by_itself(self):
        """Once a day, when that's on and the drive is there."""
        if self.daily and not self.busy and self.day != time.strftime("%Y-%m-%d") and self.to and Path(self.to).is_dir():
            self.start()
