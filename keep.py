"""Saves what the app remembers (settings, playlists, likes and the rest) so that nothing can lose it.

A file is written in full beside its place and really on the disk before it takes that place, and the same goes for a second
copy (".bak"). A file that's there but can't be read is never taken for an empty one: the copy is used instead, the bad file is
kept (".bad"), and the person hears about it.
"""

import json
import os
import re
import threading
import time
from pathlib import Path

GONE, BUSY, DAMAGED = "gone", "busy", "damaged"
WAITS = (0.05, 0.1, 0.25, 0.6, 1)       # seconds between tries: a virus scan or OneDrive soon lets go
NAMES = {"settings.json": "your settings", "playlists.json": "your playlists", "likes.json": "your liked songs", "copied.json": "your copied playlists", "plays.json": "your play counts",
         "failed_songs.json": "the songs that failed", "cleanup_log.json": "the changes you can undo", "organizer.json": "your Spotify links",
         "assistant.json": "the assistant's choices", "ai_keys.json": "your AI key"}
_LOCKS, _GUARD = {}, threading.Lock()
_UNREAD = set()                         # files that are there but couldn't be read or moved: never written over
_USED, _LOST = [], []                   # what the person still has to hear


def _lock(path):
    with _GUARD:
        return _LOCKS.setdefault(os.path.normcase(os.path.abspath(path)), threading.RLock())


def _beside(path, end):
    return path.with_name(path.name + end)


def _look(path, kind):
    """(what's in the file, "") or (None, what's wrong)"""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, GONE
    except OSError:
        return None, BUSY
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return None, DAMAGED
    return (data, "") if isinstance(data, kind) else (None, DAMAGED)


def _put(path, raw):
    """All of it, or nothing: also when the power goes."""
    tmp = _beside(path, ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(raw)
        fh.flush()
        os.fsync(fh.fileno())
    for wait in WAITS + (None,):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if wait is None:
                raise
            time.sleep(wait)


def _aside(path):
    """A file that can't be used is kept, under a name nothing else has."""
    n = 1
    while _beside(path, ".bad" + str(n if n > 1 else "")).exists():
        n += 1
    os.rename(path, _beside(path, ".bad" + str(n if n > 1 else "")))


def read(path, kind=dict):
    """What was saved there, or None when nothing was yet (or nothing of it could be saved)."""
    path = Path(path)
    with _lock(path):
        for wait in WAITS + (None,):
            data, wrong = _look(path, kind)
            if wrong != BUSY or wait is None:
                break
            time.sleep(wait)
        spare = _beside(path, ".bak")
        if not wrong:
            _UNREAD.discard(path)
            if not spare.exists():                       # saved by an older version, which kept no copy
                _copy(spare, data)
            return data
        kept, also = _look(spare, kind)
        if wrong == GONE and also == GONE:
            return None                                  # the very first start
        for file, why in ((path, wrong), (spare, also)):
            if why in (BUSY, DAMAGED):
                try:
                    if why == BUSY:
                        raise PermissionError(str(file))
                    _aside(file)
                except OSError:
                    _UNREAD.add(file)
        if kept is None:
            _LOST.append(path.name)
            return None
        _USED.append(path.name)
        if path not in _UNREAD:
            _copy(path, kept)
        return kept


def _copy(path, data):
    try:
        _put(path, json.dumps(data, ensure_ascii=False).encode("utf-8"))
    except OSError:
        pass                                             # the next save tries again


def write(path, data, indent=None):
    """Save it, and a copy. Raises OSError when it couldn't be; what was there is still there then."""
    path = Path(path)
    raw = json.dumps(data, ensure_ascii=False, indent=indent).encode("utf-8")
    with _lock(path):
        for file in (path, _beside(path, ".bak")):
            try:
                if file in _UNREAD:
                    _aside(file)
                    _UNREAD.discard(file)
                _put(file, raw)
            except OSError:
                if file == path:
                    raise


def replace(path, data):
    """Save it and leave no older copy of it: for a key that was removed or a phone that was signed out.

    The names of the copies that couldn't be deleted. Raises OSError like write()."""
    path, left = Path(path), []
    with _lock(path):
        write(path, data)
        spare, now = _beside(path, ".bak"), path.read_bytes()
        old = re.compile(re.escape(path.name) + r"(\.bak)?(\.bad\d*|\.tmp)", re.I)
        for file in [spare] + [f for f in path.parent.iterdir() if old.fullmatch(f.name)]:
            for wait in WAITS + (None,):
                try:
                    if file != spare or file.read_bytes() != now:
                        file.unlink()
                    break
                except FileNotFoundError:
                    break
                except OSError:
                    if wait is None:
                        left.append(file.name)
                    else:
                        time.sleep(wait)
    return left


def news():
    """What the person should hear about files that couldn't be read: a sentence, or "". Said once."""
    def names(files):
        said = list(dict.fromkeys(NAMES.get(f, "one of its own files (%s)" % f) for f in files))
        return " and ".join([", ".join(said[:-1]), said[-1]] if len(said) > 1 else said)
    used, lost = _USED[:], _LOST[:]
    del _USED[:], _LOST[:]
    said = []
    if used:
        said.append("Nightsung couldn't read %s, so it used the last good copy." % names(used))
    if lost:
        said.append("Nightsung couldn't read %s and there was no good copy, so that starts empty; what was there is kept in the app "
                    "folder, with a name that ends in .bad." % names(lost))
    return " ".join(said)
