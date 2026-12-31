"""Music folders besides the main one.

Songs go by where they are in the main folder: "Artist/Albums/Album/Song.mp3". A song in another folder has that folder's name in
front, behind a star: "*My Music/Album/Song.mp3". Windows allows no star in a name, so the two can't be mixed up. Everything that
opens a song asks `at` where it is. Those folders are played from and searched, and their songs can be changed or put in playlists,
but nothing is ever moved into, out of or around in them."""

import os
from pathlib import Path

import library_sorter

STAR = "*"
_all = {}                       # name -> Path


class CantAdd(ValueError):
    pass


def use(rows):
    """The folders there are from now on: [{"name", "path"}]."""
    global _all
    _all = {str(r["name"]): Path(str(r["path"])) for r in rows or [] if isinstance(r, dict) and r.get("name") and r.get("path")}


def every():
    return dict(_all)


def rows():
    return [{"name": n, "path": str(p)} for n, p in _all.items()]


def split(file):
    """("My Music", "Album/Song.mp3"), or ("", file) for one in the main folder."""
    if file[:1] == STAR:
        name, _, rest = file[1:].partition("/")
        return name, rest
    return "", file


def bare(file):
    return split(file)[1]


def home(root, file):
    """The music folder a song is in."""
    name, _ = split(file)
    return Path(root) if not name else _all.get(name) or Path(root) / "_Not there any more"


def at(root, file):
    """Where a song really is."""
    return home(root, file) / bare(file)


def known(file):
    name, _ = split(file)
    return not name or name in _all


def key(root, path):
    """What the app calls the file at `path`."""
    path = Path(path)
    for name, folder in _all.items():
        for f in (folder, folder.resolve()):
            if f in path.parents:
                return "%s%s/%s" % (STAR, name, path.relative_to(f).as_posix())
    return path.relative_to(root).as_posix()


def named(name, file):
    return "%s%s/%s" % (STAR, name, file) if name else file


def _same(a, b):
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def _within(a, b):
    """Is folder a inside folder b?"""
    a, b = os.path.normcase(str(a)), os.path.normcase(str(b)).rstrip("\\/")
    return a.startswith((b + "\\", b + "/"))


def check(folder, main, others):
    """May this folder be added? Raises CantAdd with the reason."""
    folder, main = Path(folder), Path(main)
    if not folder.is_dir():
        raise CantAdd("That folder can't be found.")
    folder = folder.resolve()
    if _same(folder, main.resolve()):
        raise CantAdd("That's your main music folder already.")
    if _within(folder, main.resolve()):
        raise CantAdd("That one is inside your main music folder, so its songs are here already.")
    if _within(main.resolve(), folder):
        raise CantAdd("Your main music folder is inside that one. Choose a folder next to it, or use Change folder to make the big one your main folder.")
    for r in others:
        other = Path(r["path"]).resolve()
        if _same(folder, other):
            raise CantAdd("You've added that folder already.")
        if _within(folder, other):
            raise CantAdd("That one is inside “%s”, so its songs are here already." % r["name"])
        if _within(other, folder):
            raise CantAdd("“%s” is inside that one. Remove it first, then add the big one." % r["name"])
    return folder


def name_for(folder, others, before):
    """A name for a folder: the one it had before, or its own."""
    taken = {r["name"].casefold() for r in others}
    old = next((n for p, n in (before or {}).items() if _same(p, folder)), "")
    name = old or library_sorter.safe_name(Path(folder).name) or "Drive " + str(Path(folder).drive or folder).strip(":\\/")
    base, n = name, 2
    while name.casefold() in taken or not old and any(name.casefold() == b.casefold() and not _same(p, folder) for p, b in (before or {}).items()):
        name = "%s %d" % (base, n)
        n += 1
    return name
