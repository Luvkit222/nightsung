"""The shape of your music folder: music videos with their artist, empty folders gone, and
Albums, EPs and Singles folders for every artist.

Nothing here removes a file. Songs and videos are only moved after you say yes (through
cleanup.py, so it can be undone), and "Unreleased" folders are never touched.
"""

import collections
import os
import re
from pathlib import Path

import library_sorter
import namer
import organizer
import smart
import songbook
from library_sorter import TYPES, same_key

ASIDE = songbook.NOT_MUSIC
NOT_ALBUMS = {"playlists", "playlist", "mix", "mixes", "youtube", "audio", "videos", "musicvideos"}
TALKING = re.compile(r"audio ?books?", re.I)


def is_types(library):
    """Are the folders arranged Artist > Albums, EPs or Singles?"""
    return library.style.startswith("{artist}/{type}/")


# ---- empty folders -----------------------------------------------------------------
def sweep(root, keep_types=True, stop=lambda: False):
    """Remove the folders with nothing in them. Returns how many. Never a file, never "Unreleased"."""
    gone = [0]
    types = {same_key(t) for t in TYPES}

    def remove(path):
        try:
            os.rmdir(path)                 # Windows refuses if anything is in it
            gone[0] += 1
            return True
        except OSError:
            return False

    def visit(path, depth):
        """Is the folder empty now?"""
        try:
            entries = list(os.scandir(path))
        except OSError:
            return False
        left, bare = 0, []
        for e in entries:
            try:
                folder = e.is_dir(follow_symlinks=False) and not (hasattr(e, "is_junction") and e.is_junction())
            except OSError:
                folder = False
            if not folder or e.name.strip().casefold() == "unreleased" or stop():
                left += 1
                continue
            if depth == 0 and e.name.startswith("_"):
                continue
            if not visit(e.path, depth + 1):
                left += 1
            elif depth == 1 and keep_types and same_key(e.name) in types:
                bare.append(e.path)        # an artist's own Albums, EPs or Singles folder
            elif not remove(e.path):
                left += 1
        if bare and not left:              # an artist with nothing at all
            left += sum(not remove(p) for p in bare)
        elif bare:
            left += len(bare)
        return not left

    visit(root, 0)
    return gone[0]


# ---- Albums, EPs and Singles --------------------------------------------------------
def add_types(library, files):
    """Give every artist in `files` an Albums, an EPs and a Singles folder. Returns how many were made."""
    if not is_types(library):
        return 0
    n = 0
    for artist in sorted({f.split("/")[0] for f in files if f.count("/")}):
        folder = library.root / artist
        if library_sorter.skip_top_folder(artist) or library_sorter.is_video_home(artist) or not folder.is_dir():
            continue
        n += library.start_artist(folder)
    return n


# ---- music videos that aren't with their artist ---------------------------------------
def stray(library, songs, owned, every, tidy, style):
    """What's in a "Music Videos" folder, or in an artist's loose Videos folder, and where it belongs.

    `every`: the files to look at. `owned(song)` finds the library's own copy of one.
    Returns [{"id", "file", "to", "why", "kind", "tick"}]; "to" is "" when nobody can tell."""
    root, out, taken = library.root, [], set()
    byname = collections.defaultdict(list)
    for s in songs:
        top = s["file"].split("/")[0]
        if s["review"] or s["locked"] or library_sorter.is_video_home(top):
            continue
        for k in organizer.artist_keys([s["artist"], s["home"]]):
            byname[(k, organizer.title_key(s["title"]))].append(s)
    todo = []
    for file in every:
        parts = file.split("/")
        if len(parts) < 2 or "unreleased" in (p.strip().casefold() for p in parts[:-1]):
            continue
        ext = os.path.splitext(file)[1].lower()
        video, home = ext in songbook.VIDEO, library_sorter.is_video_home(parts[0])
        loose = video and not home and len(parts) == 3 and same_key(parts[1]) == same_key(library_sorter.VIDEOS)
        if not home and not (loose and library.labelled) or not video and not library_sorter.is_audio(Path(file)):
            continue
        try:
            tags = organizer.read_tags(root / file)
        except Exception:
            tags = ("", [], 0, "", "", "", 0, 0, "", False, "")
        title, artists, seconds, _, album, owner, track, total, genre, _, year = tags
        stem = library_sorter.NUMBERED_RE.sub(r"\2", parts[-1].rpartition(".")[0])
        various = organizer.simple(owner) == "variousartists"
        artist = (artists[0] if artists else "") if various or not owner else owner
        if loose:
            artist = parts[0]
        elif not artist and " - " in stem:
            artist, _, rest = stem.partition(" - ")
            title = title or rest
        artist = re.split(r"\s+(?:feat\.?|ft\.?|featuring)\s+|\s*[;/\x00]\s*", artist, flags=re.I)[0].strip()
        title = (title or smart.clean(stem)).strip()
        before, dash, after = title.partition(" - ")
        if dash and after and artist and organizer.simple(before) == organizer.simple(artist):
            title = after                  # "Ann - Song" by Ann
        if various or organizer.simple(album) in NOT_ALBUMS:
            album, total = "", 0
        row = {"file": file, "parts": parts, "video": video, "title": title, "base": songbook.OTHER_VIDEO.sub("", smart.clean(title)).strip() or title, "artist": artist, "album": album, "track": track,
               "total": total, "year": year, "genre": genre, "seconds": seconds or 0, "talk": bool(TALKING.search(file)), "sounds": tags}
        todo.append(row)
    for r in todo:
        file = r["file"]
        row = {"id": file, "file": file, "to": "", "why": "", "kind": "video" if r["video"] else "song", "tick": True}
        out.append(row)
        if r["talk"] and not r["video"]:
            row.update(to=ASIDE + "/Audiobooks/" + r["parts"][-1], why="It looks like an audiobook, so it goes with the things that aren't music.", tick=False)
        elif not r["artist"] or not r["title"]:
            row.update(why="It doesn't say who made it. Right-click it and choose What is this?", tick=False)
            continue
        elif r["video"]:
            mate = next((s for k in organizer.artist_keys([r["artist"]]) for s in byname.get((k, organizer.title_key(r["base"])), ())), None)
            n = r["total"]
            folder = library.video_folder(mate["home"] if mate and not is_types(library) else r["artist"], r["base"],
                                          mate["album"] if mate else r["album"], root / mate["file"] if mate else None, n, r["year"], r["genre"])
            row["to"] = (folder / library_sorter.safe_name(r["title"] + os.path.splitext(file)[1].lower())).relative_to(root).as_posix()
            row["why"] = "With the song you have." if mate else ""
            if _loose_home(folder, library):
                row.update(to=file)
        else:
            have = owned({"id": "-", "title": r["title"], "artists": [r["artist"]], "seconds": r["seconds"]})
            album = r["album"] or r["title"]
            n = r["total"] or int(organizer.simple(album) == organizer.simple(r["title"]))
            dest, loose = library.folder_for(r["artist"], library.quick_type(n, album), album, str(r["year"] or "")[:4], r["genre"])
            number = r["track"] if r["album"] and r["total"] else 0      # its place in a YouTube list says nothing
            name = library_sorter.safe_name(namer.file_stem(style, number, tidy(r["title"]), r["artist"], album)) + os.path.splitext(file)[1].lower()
            row["to"] = (library.inside(dest, loose) / name).relative_to(root).as_posix()
            if not have or library_sorter.is_video_home(have.split("/")[0]):      # (it may have found this very file)
                have = next((s["file"] for k in organizer.artist_keys([r["artist"]]) for s in byname.get((k, organizer.title_key(r["title"])), ())
                             if not s["seconds"] or not r["seconds"] or abs(s["seconds"] - r["seconds"]) <= 10), "")
            if have:
                row.update(why="You have this song already: " + have.rpartition("/")[2], tick=False)
        if row["to"] == file:
            out.pop()
            continue
        base, ext = os.path.splitext(row["to"])
        n = 2
        while row["to"].casefold() in taken or os.path.lexists(root / row["to"]):
            row["to"] = "%s (%d)%s" % (base, n, ext)
            n += 1
        taken.add(row["to"].casefold())
        if len(str(root / row["to"])) > library_sorter.MAX_PATH:
            row.update(to="", tick=False, why="The folder and file names together are too long for Windows.")
    return out


def _loose_home(folder, library):
    """Is this only the artist's loose Videos folder again?"""
    return same_key(folder.name) == same_key(library_sorter.VIDEOS) and not library.labelled


def media(root, stop=lambda: False):
    """The songs and videos that may be in the wrong place: only those two kinds of folder are looked in."""
    root, out = Path(root), []
    for top in library_sorter._entries(root):
        if stop() or not top.is_dir() or top.name.startswith("_"):
            continue
        if library_sorter.is_video_home(top.name):
            for base, dirs, files in os.walk(top.path):
                dirs[:] = [d for d in dirs if d.strip().casefold() != "unreleased"]
                out += [(Path(base) / f).relative_to(root).as_posix() for f in files if not f.startswith("._")]
        elif not library_sorter.skip_top_folder(top.name):
            place = library_sorter.find_folder(top.path, library_sorter.VIDEOS)
            if place:
                out += ["%s/%s/%s" % (top.name, place.name, e.name) for e in library_sorter._entries(place) if not e.is_dir()]
    return out
