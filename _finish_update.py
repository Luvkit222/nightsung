"""Puts a new version in, all of it or nothing, and finishes the job at the next start when it was cut off.

updater.py calls put_in() when the app closes. music_downloader.py calls at_start() before it loads any other file of the
app, because after a power cut those files can be a mix of the old and the new version that doesn't start.
Version 1.0.0's own music_downloader.py doesn't call it, and is swapped late. So catalog.py (the first file it loads) and ai.py
(the first one it swaps of those it loads) do: whichever new file is there, only old ones are loaded before this one.

So this file needs nothing but Python itself. Its name puts it first in the row: it's the first file that is swapped, and
whichever other new file is there, this one is too. What it writes in ".update" is read by the versions after this one as
well: "going.json" is {"from": the new version's folder, "files": [[name, new sum, old sum or ""], ...]}, and ".old" holds
the files as they were.
"""

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# Never written by an update, whatever a version holds: the person's own files and our own leftovers.
NEVER = re.compile(r"(^|/)(\.git|__pycache__|\.update)(/|$)|\.(log|tmp|img)$|^[^/]+\.json(\.bak|\.bad\d*)?$|^\.running", re.I)
# Needed only to BUILD the app, not to run it: the setup leaves them out, so an update does too. THIS LIST MUST MATCH $devOnly IN
# installer\build.ps1 (a check in test_auto_sort.py compares the two).
DEV_ONLY = re.compile(r"^(installer|src|docs|\.github|desktop/(src|capabilities|splash))(/|$)|^(Cargo\.(toml|lock)|\.gitignore|test_auto_sort\.py|Test auto-sort\.bat|"
                      r"desktop/(Cargo\.(toml|lock)|build\.rs|tauri\.conf\.json))$", re.I)
PATIENCE = 8                             # seconds to wait for files that another program (a virus scanner, say) holds
MAIN = "music_downloader.py"
FIRST = [1, 1]                           # the first version that has this file
_looked = []                             # filled once this start has looked


class _Lost(OSError):
    """The copy a file should come from is gone or damaged: waiting won't bring it back."""


def inside(where, rel):
    """where/rel as a path, or None when it isn't plainly inside `where`: absolute, with a drive letter or a colon, with "..",
    or one that ends up elsewhere once links are followed."""
    parts = re.split(r"[\\/]", rel)
    if not rel or ":" in rel or rel[0] in "/\\" or ".." in parts or "" in parts[:-1]:
        return None
    root = Path(where).resolve()
    target = (root / rel).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None
    return target


def _patient(work, until):
    """work(), again and again until `until` while another program holds the file."""
    while True:
        try:
            return work()
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.2)


def _sum(path, until=0):
    """What's in a file, as a short code. "" when there's no such file."""
    try:
        return hashlib.sha256(_patient(Path(path).read_bytes, until)).hexdigest()
    except FileNotFoundError:
        return ""


def _copy(src, dest):
    """A copy that's really on the disk before anything counts on it."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    with open(dest, "rb+") as fh:
        os.fsync(fh.fileno())


def _beside(dest):
    return dest.with_name(dest.name + ".tmp")


def _forget(paths):
    for path in paths:
        try:
            path.unlink()
        except OSError:
            pass


def _wipe(path):
    shutil.rmtree(path, ignore_errors=True)


def changed(app, where):
    """The version's files that differ from the app's: [[name, new sum, old sum or ""], ...], version.txt last."""
    app, where, out, until = Path(app), Path(where), [], time.monotonic() + PATIENCE
    for path in sorted(where.rglob("*")):
        rel = path.relative_to(where).as_posix()
        if not path.is_file() or path.is_symlink() or rel == ".ready" or NEVER.search(rel) or DEV_ONLY.search(rel) or inside(where, rel) is None:
            continue
        new, old = _sum(path), _sum(app / rel, until)
        if new != old:
            out.append([rel, new, old])
    return sorted(out, key=lambda f: f[0] == "version.txt")


def _swap(app, files, side, folder):
    """Every file as it is on one side (1: new, 2: old), out of `folder`. Two rounds: first each one is copied beside its place
    (a failure there changes nothing that's live), then they're moved into place. How many were changed; OSError when it can't be."""
    until, todo, made = time.monotonic() + PATIENCE, [], []
    for f in files:
        dest = app / f[0]
        if _sum(dest, until) != f[side]:
            todo.append((dest, folder / f[0], f[side]))
    try:
        for dest, source, want in todo:
            if want and _sum(_beside(dest)) != want:
                if _sum(source, until) != want:
                    raise _Lost("there's no good copy of %s" % dest.name)
                made.append(_beside(dest))
                _copy(source, _beside(dest))
    except BaseException:
        _forget(made)
        raise
    for dest, source, want in todo:
        if want:
            _patient(lambda: os.replace(_beside(dest), dest), until)
        elif dest.exists():                                       # it wasn't there before this version
            _patient(dest.unlink, until)
    return len(todo)


class _Alone:
    """Only one program at a time puts a version in: a second start waits here until the first is done. Windows lets go of it
    by itself when a program ends, however it ends."""

    def __init__(self, app):
        self.name = "Local\\Nightsung-update-" + hashlib.sha1(str(Path(app).resolve()).lower().encode()).hexdigest()[:16]
        self.ok, self.handle, self.waited = True, None, False

    def __enter__(self):
        if os.name == "nt":
            k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.CreateMutexW.restype = ctypes.c_void_p
            k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            k.ReleaseMutex.argtypes = k.CloseHandle.argtypes = [ctypes.c_void_p]
            self.handle = k.CreateMutexW(None, False, self.name)
            got = k.WaitForSingleObject(self.handle, 0) if self.handle else None
            if got == 0x102:                                       # another one has it
                self.waited, got = True, k.WaitForSingleObject(self.handle, 60000)
            self.ok = got in (0, 0x80)                             # 0x80: the other one was cut off
        return self.ok

    def __exit__(self, *_):
        if self.handle:
            if self.ok:
                self.k.ReleaseMutex(self.handle)
            self.k.CloseHandle(self.handle)


def put_in(app, stage, where):
    """The version in `where` over the app's files. All of them, or OSError and the app as it was. How many were changed."""
    app, stage, where = Path(app), Path(stage), Path(where)
    with _Alone(app) as alone:
        if not alone:
            raise OSError("another copy is putting a version in")
        note, kept = stage / "going.json", stage / ".old"
        if note.exists():                                          # an earlier one was cut off, and the start couldn't finish it
            _settle(app, stage)
            if note.exists():
                raise OSError("the update before this one isn't finished")
        files = changed(app, where)
        made = [_beside(app / f[0]) for f in files]
        try:
            for f, tmp in zip(files, made):
                _copy(where / f[0], tmp)
            _wipe(kept)
            for rel, _, old in files:
                if old:
                    _copy(app / rel, kept / rel)
            stage.mkdir(parents=True, exist_ok=True)
            with open(note, "w", encoding="utf-8") as fh:
                json.dump({"from": os.path.relpath(where, app).replace("\\", "/"), "files": files}, fh)
                fh.flush()
                os.fsync(fh.fileno())
        except BaseException:                                      # nothing that's live has changed yet
            _forget(made + [note])
            _wipe(kept)
            raise
        try:
            _swap(app, files, 1, where)
        except BaseException:
            _swap(app, files, 2, kept)                             # if this fails too, the note stays: the next start does it
            _forget(made + [note])
            _wipe(kept)
            raise
        _forget([note])                                            # should it stay: the next start sees that everything is in
        _wipe(kept)
        return len(files)


def _note(stage):
    """What an update that was cut off was doing: (the new version's folder as written, its files), or None."""
    try:
        said = json.loads((stage / "going.json").read_text(encoding="utf-8"))
        files = [[str(rel), str(new), str(old)] for rel, new, old in said["files"]]
        return str(said["from"]), [f for f in files if inside(stage, f[0]) and not NEVER.search(f[0])]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _by_1_0_0(app, stage):
    """Version 1.0.0 swaps its files one after the other, by name, and leaves no note when it's cut off. It never had this file, though:
    an app that has it and still says it's older was cut off, and so was one that says it's the fetched version while some of
    that version's files (those after version.txt) aren't in. Same answer as _note."""
    def number(folder):
        try:
            return [int(n) for n in re.findall(r"\d+", (folder / "version.txt").read_text(encoding="utf-8"))[:3]]
        except (OSError, ValueError):
            return []
    now = number(app)
    for ready in stage.glob("*/.ready"):
        where = ready.parent
        try:
            if ready.read_text(encoding="utf-8").strip() != where.name or not (now < FIRST <= number(where) or now == number(where)):
                continue
            files = changed(app, where)
            for py in where.glob("*.py") if files else ():
                compile(py.read_bytes(), py.name, "exec")          # a power cut can leave a file of nothing but zeros
            if files and (where / MAIN).is_file():
                return os.path.relpath(where, app), files
        except (OSError, ValueError, SyntaxError):
            continue
    return None


def _settle(app, stage):
    """Finish what was cut off, or put everything back. (what was done, how many files changed)"""
    note = _note(stage)
    where, files = note or _by_1_0_0(app, stage) or ("", [])
    sums = [f[1:] for f in files if f[0] == "version.txt"]
    if note and sums and _sum(app / "version.txt", time.monotonic() + PATIENCE) not in sums[0]:
        files = []                                                 # the setup has put another version over it since: leave that alone
    why, later = [], False
    for side, folder, what in ((1, app / where, "finished"), (2, stage / ".old", "put back")):
        if not files or (side == 2 and not note):                  # 1.0.0 kept nothing to go back to
            break
        try:
            n = _swap(app, files, side, folder)
        except OSError as exc:
            why.append(str(exc))
            later = later or not isinstance(exc, _Lost)
            continue
        _forget([_beside(app / f[0]) for f in files] + [stage / "going.json"])
        _wipe(stage / ".old")
        if side == 1 and inside(stage, Path(where).name):
            _wipe(stage / Path(where).name)                        # it's in, so nothing waits any more
        return what, n
    if not later:                                                  # nothing to do, or it can't be done, now or later
        _forget([stage / "going.json"])
    return "nothing done %s" % "; ".join(why), 0


def _log(app, text):
    try:
        with open(app / "music_downloader.log", "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass


def at_start():
    """Called before anything else of the app is loaded. After an update that was cut off, it's finished here (or undone), and the
    app starts again with files that belong together."""
    main, app = getattr(sys.modules.get("__main__"), "__file__", None) or "", Path(__file__).resolve().parent
    if _looked or os.path.basename(main) != MAIN or Path(main).resolve().parent != app:       # a test, or a helper program
        return
    _looked.append(1)
    again = os.environ.pop("NIGHTSUNG_AGAIN", "")                  # this start is already a second try: that's enough
    stage = app / ".update"
    if not stage.is_dir() or (app / ".git").exists():
        return
    try:
        alone = _Alone(app)
        with alone as mine:                                        # an update that's going in right now is waited for
            going = (stage / "going.json").exists() or _by_1_0_0(app, stage)
            how, n = _settle(app, stage) if mine and going else ("another copy is still at it", 0)
        n = n or (alone.waited and mine and not again)             # the main file was read before that update went in
        if not going and not n:
            return
        if going:
            _log(app, "an update was cut off: %s (%d files)" % (how, n))
        failed = app / "update_failed.json"                        # the app tells the person once when an update isn't in
        if how == "finished":
            _forget([failed])
        elif how == "put back":
            failed.write_text("{}", encoding="utf-8")
    except Exception as exc:                                       # whatever it was, the app still gets its chance to start
        _log(app, "an update was cut off, and it couldn't be finished: %r" % exc)
        return
    if n:                                                          # Python has read this file as it was: go on with what's there now
        env = dict(os.environ, NIGHTSUNG_AGAIN="1") if alone.waited else None
        sys.exit(subprocess.Popen([sys.executable, str(app / MAIN)] + sys.argv[1:], cwd=str(app), env=env).wait())
