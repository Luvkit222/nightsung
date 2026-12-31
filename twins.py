"""Songs you have more than once. Looking changes nothing; you decide what happens to each copy."""

import collections
import hashlib
import os
from pathlib import Path

import places
import library_sorter
import organizer

FOLDER = "_Duplicates"


KEEP = ("best", "mp3", "newest", "oldest", "big", "small", "album")     # which copy is kept
NEAR = 10                        # seconds: with a closer look, lengths this close count


def groups(songs, different=(), loose=False):
    """[[song, ...], ...]: copies of the same song, and the ones you keep apart left out.

    `loose`: a closer look, which also finds copies whose names or lengths aren't quite the same.
    """
    off = NEAR if loose else 3
    different, names = set(different), collections.defaultdict(list)
    boxes = collections.defaultdict(list)           # Review > Duplicates > Groups > each folder
    for s in songs:
        parts = s["file"].split("/")
        low = [p.casefold() for p in parts[:-1]]
        if s["review"]:
            if "groups" in low and low.index("groups") + 1 < len(low):
                boxes["/".join(parts[:low.index("groups") + 2])].append(s)
            continue
        first = min(organizer.artist_keys([s["artist"]]) or {""}, key=len)
        if loose and len(organizer.base_key(s["title"])) > 2:
            names[(organizer.base_key(s["title"]), "", first)].append(s)
        else:
            names[(organizer.title_key(s["title"]), s["version"], first)].append(s)
    out = []
    for pool in names.values():
        while len(pool) > 1:
            first, rest = pool[0], pool[1:]
            same = [first] + [s for s in rest if s["seconds"] and first["seconds"] and abs(s["seconds"] - first["seconds"]) <= off
                              and apart(first, s) not in different]
            if len(same) > 1:
                out.append(same)
            pool = [s for s in rest if s not in same]
    for pool in boxes.values():
        if len(pool) > 1 and not all(apart(pool[0], s) in different for s in pool[1:]):
            out.append(pool)
    return out


def apart(a, b):
    return "|".join(sorted((a["file"], b["file"])))


def facts(root, song):
    """What the page shows of one copy."""
    out = {k: song[k] for k in ("file", "title", "artist", "album", "seconds", "art", "year", "review", "locked")}
    try:
        st = os.stat(places.at(root, song["file"]))
        out["size"], out["when"] = st.st_size, int(st.st_ctime)
    except OSError:
        out["size"], out["when"] = 0, 0
    out["words"] = any(os.path.isfile(os.path.splitext(places.at(root, song["file"]))[0] + e) for e in (".lrc", ".txt"))
    out["genre"], out["home"] = song.get("genre") or "", song.get("home") or ""
    out["kbps"] = min(round(out["size"] * 8 / song["seconds"] / 1000), 9999) if song["seconds"] and out["size"] else 0
    out["type"] = song["file"].rpartition(".")[2].upper()
    return out


_prints = {}                     # (file, size, when) -> what's inside it, boiled down


def _print(root, r):
    key = (str(root), r["file"], r["size"], r["when"])
    if key not in _prints:
        try:
            with open(places.at(root, r["file"]), "rb") as fh:
                _prints[key] = hashlib.file_digest(fh, "sha1").hexdigest()
        except OSError:
            _prints[key] = ""
    return _prints[key]


def exact(root, rows):
    """Are these the very same file, byte for byte?"""
    if len({r["size"] for r in rows}) > 1 or not rows[0]["size"]:
        return False
    return len({_print(root, r) or r["file"] for r in rows}) == 1


def keeper(rows, keep="best"):
    """Which of the copies stays."""
    good = lambda r: (r["file"].count("/") > 1, r["type"] in ("FLAC", "WAV"), min(r["kbps"] // 24, 14), bool(r["album"]), r["art"], -len(r["file"]))
    first = {"mp3": lambda r: ("M4A", "WAV", "MP3").index(r["type"]) if r["type"] in ("M4A", "WAV", "MP3") else -1, "newest": lambda r: r["when"], "oldest": lambda r: -r["when"], "big": lambda r: r["size"], "small": lambda r: -r["size"],
             "album": lambda r: ("/albums/" in "/" + r["file"].casefold(), "/singles/" not in "/" + r["file"].casefold())}.get(keep, lambda r: 0)
    return max(rows, key=lambda r: (not r["review"], not r["locked"], first(r), good(r)))


def look(root, songs, different=(), keep="best", loose=False, check=False):
    """`check`: also say which copies are the very same file (they're read to find out)."""
    out = []
    for group in groups(songs, different, loose):
        rows = [facts(root, s) for s in group]
        best = keeper(rows, keep)
        albums = {library_sorter.loose_key(r["album"]) for r in rows if r["album"]}
        why = ""
        if len(albums) > 1 and not any(r["review"] for r in rows):
            why = "The same song on different releases. You may want both."
        if loose and not any(r["review"] for r in rows):
            kinds = list(dict.fromkeys(s["version"] or "the original" for s in group))
            seconds = [s["seconds"] for s in group]
            if len(kinds) > 1:
                why = "They may not be the same: one is %s, another is %s." % (_small(kinds[0]), _small(kinds[1]))
            elif len({organizer.title_key(s["title"]) for s in group}) > 1:
                why = "Their names aren't quite the same."
            elif max(seconds) - min(seconds) > 3:
                why = why or "One is %d seconds longer." % (max(seconds) - min(seconds))
        out.append({"id": rows[0]["file"], "title": best["title"], "artist": best["artist"], "why": why, "keep": best["file"], "exact": check and exact(root, rows),
                    "saves": sum(r["size"] for r in rows) - best["size"], "when": max(r["when"] for r in rows),
                    "songs": sorted(rows, key=lambda r: r["file"] != best["file"])})
    out.sort(key=lambda g: (bool(g["why"]), -len(g["songs"]), g["title"].casefold()))
    return out


def _small(kind):
    return kind if kind.startswith("the ") else "marked “%s”" % kind


def aside(file):
    return FOLDER + "/" + file
