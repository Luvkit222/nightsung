"""Reads and changes what a song file says about itself: title, artist, album, cover picture.

Only the details named are changed; the music in the file is never touched. The change is made in a copy beside the
song, and the finished copy takes the song's place: a power cut on the way leaves the song as it was.
"""

import base64
import ctypes
import errno
import functools
import os
import re
import shutil
import threading
import time
from pathlib import Path

TIMED = re.compile(r"^\[\d+:\d\d", re.M)

FIELDS = ("title", "artist", "albumartist", "album", "track", "genre", "year")
_ID3 = {"title": "TIT2", "artist": "TPE1", "albumartist": "TPE2", "album": "TALB", "track": "TRCK", "genre": "TCON",
        "year": "TDRC"}
_MP4 = {"title": "\xa9nam", "artist": "\xa9ART", "albumartist": "aART", "album": "\xa9alb", "track": "trkn",
        "genre": "\xa9gen", "year": "\xa9day"}
_VORBIS = {"title": "title", "artist": "artist", "albumartist": "albumartist", "album": "album", "track": "tracknumber",
           "genre": "genre", "year": "date"}


# Held by everything that writes into a song. Two writers in one file at the same moment would each move its sound to
# where the other doesn't expect it, and the song would be damaged for good.
WRITING = threading.RLock()
COPY = ".nightsung.tmp"     # behind the song's name while its new copy is being written
ROOM = 20 << 20             # what has to stay free on the drive beside that copy
PATIENCE = 3                # seconds to wait for a program that has the song open for a moment
BUSY = (5, 32, 33, 1175, 1224)      # how Windows says another program has a file open


class CantEdit(ValueError):
    """Said in plain words."""


class _OnlyCopy(OSError):
    """The new copy is all there is of the song now, so it isn't thrown away."""


def alone(fn):
    """One song is written to at a time, whoever asks."""
    @functools.wraps(fn)
    def one_at_a_time(*args, **kwargs):
        with WRITING:
            return fn(*args, **kwargs)
    return one_at_a_time


@alone
def save(found, path):
    """Write an opened song's new details. The song is either as it was or finished, never something in between."""
    song = Path(os.path.realpath(path) if os.path.islink(path) else path)
    with open(song, "rb+"):                   # one that can't be written to says so here
        pass
    folder = song.parent
    for name in os.listdir(folder):           # what a power cut left behind
        if name.endswith(COPY) and (folder / name[:-len(COPY)]).exists():
            _drop(folder / name)
    try:
        free = shutil.disk_usage(folder).free
    except OSError:                           # a drive that doesn't say: writing the copy will show it
        free = None
    if free is not None and free < song.stat().st_size + ROOM:
        raise OSError(errno.ENOSPC, "The disk is full")
    copy = song.with_name(song.name + COPY)
    if len(str(copy)) > 259:                  # longer than Windows can rely on
        copy = song.with_name(COPY)
    try:
        shutil.copyfile(song, copy)
        found.save(str(copy))
        with open(copy, "rb+") as fh:
            os.fsync(fh.fileno())             # on the disk for certain before it counts
        _swap(copy, song)
    except _OnlyCopy:
        raise
    except BaseException:
        _drop(copy)
        raise


def _drop(path):
    try:
        os.unlink(path)
    except OSError:
        pass


def _swap(copy, song):
    """The finished copy takes the song's place. Windows keeps the song's own date, rights and the like."""
    if os.name != "nt":
        os.replace(copy, song)
        return
    windows = ctypes.WinDLL("kernel32", use_last_error=True)
    until, only = time.monotonic() + PATIENCE, False
    while only or not windows.ReplaceFileW(str(song), str(copy), None, 6, None, None):    # 6: a drive without rights is fine too
        code = 0 if only else ctypes.get_last_error()
        if only or code in (1176, 1177):      # Windows has taken the old one away and then couldn't go on
            only = True
            try:
                os.rename(copy, song)
                return
            except FileExistsError:           # it hadn't after all
                only = False
            except OSError:
                pass
        elif code not in BUSY:
            _swap_by_hand(windows, copy, song)
            return
        if time.monotonic() > until:
            raise _OnlyCopy("the song is whole, but it's called %s now" % copy.name) if only else ctypes.WinError(32)
        time.sleep(0.1)


def _swap_by_hand(windows, copy, song):
    """For a drive where Windows can't swap two files itself: the same, with the song's date put back."""
    was = song.stat()
    made = getattr(was, "st_birthtime_ns", was.st_ctime_ns)
    os.replace(copy, song)
    try:
        import msvcrt
        with open(song, "rb+") as fh:
            stamp = ctypes.c_ulonglong(made // 100 + 116444736000000000)     # Windows counts from 1601
            windows.SetFileTime(ctypes.c_void_p(msvcrt.get_osfhandle(fh.fileno())), ctypes.byref(stamp), None, None)
    except OSError:
        pass                                  # only the date it came in is new then


def _open(path):
    import mutagen                          # came with spotDL
    try:
        found = mutagen.File(str(path))
    except OSError:
        raise
    except Exception:
        raise CantEdit("The file is damaged or isn't really music")
    if found is None:
        raise CantEdit("This kind of file can't be edited")
    return found


def _kind(found):
    from mutagen.id3 import ID3
    from mutagen.mp4 import MP4
    if isinstance(found, MP4):
        return "mp4"
    if isinstance(found.tags, ID3) or type(found).__name__ in ("MP3", "WAVE", "AIFF", "AAC", "EasyMP3"):
        return "id3"
    if type(found).__name__ in ("FLAC", "OggVorbis", "OggOpus", "OggFLAC", "OggSpeex"):
        return "vorbis"
    raise CantEdit("This kind of file can't be edited")


def _get(found, kind, field):
    tags = found.tags
    if not tags:
        return ""
    if kind == "id3":
        frame = tags.get(_ID3[field])
        return "/".join(str(t) for t in getattr(frame, "text", [])) if frame else ""
    value = tags.get((_MP4 if kind == "mp4" else _VORBIS)[field])
    if not value:
        return ""
    if kind == "mp4" and field == "track":
        n = tuple(value[0]) + (0, 0)
        return "%d/%d" % n[:2] if n[1] else str(n[0] or "")
    return "/".join(str(v) for v in value) if isinstance(value, (list, tuple)) else str(value)


def _set(found, kind, field, text):
    if found.tags is None:
        found.add_tags()
    tags = found.tags
    if kind == "id3":
        import mutagen.id3
        name = _ID3[field]
        tags.delall(name)
        if text:
            tags.add(getattr(mutagen.id3, name)(encoding=3, text=[text]))
        return
    key = (_MP4 if kind == "mp4" else _VORBIS)[field]
    if not text:
        if key in tags:
            del tags[key]
        return
    if kind == "mp4" and field == "track":
        n = [int(x) if x.strip().isdigit() else 0 for x in (text + "/0").split("/")[:2]]
        tags[key] = [tuple(n)]
    else:
        tags[key] = [text]


def read(path):
    """{field: text} for every field; blanks when unknown."""
    found = _open(path)
    kind = _kind(found)
    return {f: _get(found, kind, f).strip() for f in FIELDS}


@alone
def write(path, changes):
    """Change some details. Returns what they were before, as {field: text}."""
    found = _open(path)
    kind = _kind(found)
    changes = {f: str(v).strip() for f, v in changes.items() if f in FIELDS}
    before = {f: _get(found, kind, f) for f in changes}
    for f, text in changes.items():
        if before[f].strip() != text:
            _set(found, kind, f, text)
    save(found, path)
    return before


def has_cover(found):
    """Does an opened file have a picture in it?"""
    tags = getattr(found, "tags", None)
    if getattr(found, "pictures", None):
        return True
    if not tags:
        return False
    try:
        return any(str(k).startswith("APIC") for k in tags.keys()) or "covr" in tags or "metadata_block_picture" in tags
    except Exception:
        return False


def cover(path):
    """(kind of picture, the picture), or None."""
    try:
        found = _open(path)
    except (CantEdit, OSError):
        return None
    tags = found.tags
    try:
        if getattr(found, "pictures", None):
            p = found.pictures[0]
            return p.mime, p.data
        if not tags:
            return None
        for key in tags.keys():
            if str(key).startswith("APIC"):
                return tags[key].mime, tags[key].data
        if "covr" in tags:
            return ("image/png" if bytes(tags["covr"][0][:4]) == b"\x89PNG" else "image/jpeg"), bytes(tags["covr"][0])
        if "metadata_block_picture" in tags:
            from mutagen.flac import Picture
            p = Picture(base64.b64decode(tags["metadata_block_picture"][0]))
            return p.mime, p.data
    except Exception:
        pass
    return None


@alone
def set_cover(path, data):
    """Put a picture in the file (or take it out, with None). Returns the one it had, or None."""
    before = cover(path)
    found = _open(path)
    kind = _kind(found)
    mime = "image/png" if data and data[:4] == b"\x89PNG" else "image/jpeg"
    if found.tags is None:
        found.add_tags()
    if kind == "id3":
        from mutagen.id3 import APIC
        found.tags.delall("APIC")
        if data:
            found.tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=data))
    elif kind == "mp4":
        from mutagen.mp4 import MP4Cover
        if data:
            found.tags["covr"] = [MP4Cover(data, MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG)]
        else:
            found.tags.pop("covr", None)
    else:
        from mutagen.flac import Picture
        p = Picture()
        p.type, p.mime, p.data = 3, mime, data or b""
        if hasattr(found, "add_picture"):
            found.clear_pictures()
            if data:
                found.add_picture(p)
        elif data:
            found.tags["metadata_block_picture"] = [base64.b64encode(p.write()).decode("ascii")]
        elif "metadata_block_picture" in found.tags:
            del found.tags["metadata_block_picture"]
    save(found, path)
    return before[1] if before else None


def lyrics(path):
    """Words kept inside the file itself, or ""."""
    try:
        tags = _open(path).tags or {}
        for key in list(tags.keys()):
            if str(key).startswith("USLT"):
                return str(tags[key].text)
        for key in ("\xa9lyr", "lyrics", "unsyncedlyrics"):
            try:
                if key in tags:
                    return str(tags[key][0])
            except ValueError:                # a FLAC or Ogg file can't have the first name, and says so this way
                pass
    except Exception:
        pass
    return ""


def timed_words(path):
    """Words kept inside the file that say when each line is sung, as "[01:23.45]line"; or ""."""
    try:
        tags = _open(path).tags or {}
        for key in list(tags.keys()):
            if str(key).startswith("SYLT") and tags[key].format == 2:
                return "\n".join("[%02d:%02d.%02d]%s" % (ms // 60000, ms // 1000 % 60, ms % 1000 // 10, text.strip("\n"))
                                 for text, ms in tags[key].text)
    except Exception:
        pass
    text = lyrics(path)
    return text if TIMED.search(text) else ""


@alone
def set_words(path, synced, plain, replace=False):
    """Keep a song's words inside the file. Words that are there already stay, unless told to replace them.

    A file with one place for its words (.m4a, .flac, .ogg, .opus) swaps plain words for ones with times.
    `replace=None` rules that out too: nothing that's there is changed.
    """
    found = _open(path)
    kind = _kind(found)
    if found.tags is None:
        found.add_tags()
    tags = found.tags
    if kind == "id3":
        from mutagen.id3 import SYLT, USLT
        lines = [(m.group(3).strip() or "♪", int((int(m.group(1)) * 60 + float(m.group(2))) * 1000))
                 for m in re.finditer(r"^\[(\d+):(\d+(?:\.\d+)?)\](.*)$", synced or "", re.M)]
        if replace:
            if lines:
                tags.delall("SYLT")
            if plain:
                tags.delall("USLT")
        if lines and not any(str(k).startswith("SYLT") for k in tags.keys()):
            tags.add(SYLT(encoding=3, lang="eng", format=2, type=1, desc="", text=lines))
        if plain and not any(str(k).startswith("USLT") for k in tags.keys()):
            tags.add(USLT(encoding=3, lang="eng", desc="", text=plain))
    else:
        key = "\xa9lyr" if kind == "mp4" else "lyrics"
        had = str(tags[key][0]) if key in tags else ""
        if replace or not had or synced and replace is not None and not TIMED.search(had):
            tags[key] = [synced or plain]
        else:
            return                            # what's there stays: the file isn't written to at all
    save(found, path)


def words_beside(path):
    """(synced words, plain words) saved next to a song."""
    out = []
    for ext in (".lrc", ".txt"):
        try:
            out.append(Path(path).with_suffix(ext).read_text(encoding="utf-8-sig", errors="replace")[:200_000])
        except OSError:
            out.append("")
    return tuple(out)
