"""Swaps a song for another version of it: finds copies online, plays them, and puts one in its place.

The new copy keeps the old one's name, place, details and cover. The old one goes to the Recycle
Bin, or, on a drive without one, into "_Old versions"; it's never erased.
"""

import json
import os
import secrets
import shutil
import tempfile
import threading
from pathlib import Path

import failed_songs
import places
import library_sorter
import organizer
import songbook
import tagger

MARK = "@@COPY@@"
OLD = "_Old versions"
KEPT = 12                        # copies kept ready to listen to again


class CantSwap(ValueError):
    """Said in plain words."""


class Swapper:
    """`run(script, args, on_line)` runs a program of this app."""

    def __init__(self, book, run, moved):
        self.book, self.run, self.moved = book, run, moved
        self.lock, self.busy = threading.Lock(), threading.Lock()
        self.home = None
        self.clips, self.by_link = {}, {}        # id -> file, link -> id

    def _folder(self):
        with self.lock:
            if self.home is None or not self.home.is_dir():
                self.home = Path(tempfile.mkdtemp(prefix="MusicDownloader-copies-"))
        return self.home

    def close(self):
        if self.home:
            shutil.rmtree(self.home, ignore_errors=True)

    def _ask(self, job):
        """Run copies.py; its last answer."""
        answer = {}

        def on_line(line):
            if line.startswith(MARK):
                try:
                    answer.update(json.loads(line[len(MARK):]))
                except ValueError:
                    pass

        path = self._folder() / ("job-%s.json" % secrets.token_hex(6))
        path.write_text(json.dumps(job), encoding="utf-8")
        try:
            self.run("copies.py", [str(path)], on_line)
        finally:
            path.unlink(missing_ok=True)
        return answer

    # ---- finding ---------------------------------------------------------------
    def find(self, title, artist, seconds, query="", file=""):
        got = self._ask({"do": "search", "title": title, "artist": artist, "seconds": seconds, "query": query[:200]})
        if "found" not in got:
            raise CantSwap("The music websites couldn't be reached. Check your internet connection, then try again.")
        path = self.book.path(file) if file else None
        have = comment(path) if path else ""
        mine = organizer.version_of(title)
        for f in got["found"]:
            f["have"] = bool(have) and f["link"].rsplit("=", 1)[-1] == have.rsplit("=", 1)[-1]
            f["off"] = f["seconds"] - seconds if seconds and f["seconds"] else 0
            f["other"] = f["version"] if f["version"] != mine else ""
        return got["found"]

    def hear(self, link):
        """Fetch a copy to listen to. Its id."""
        link, why = failed_songs.check_pick(link)
        if not link:
            raise CantSwap(why)
        with self.busy:                       # one at a time
            with self.lock:
                ident = self.by_link.get(link)
                if ident and self.clips[ident].is_file():
                    return ident
            ident = secrets.token_hex(8)
            folder = self._folder() / ident
            folder.mkdir()
            got = self._ask({"do": "fetch", "link": link, "folder": str(folder)})
            file = Path(got.get("file") or "-")
            if not file.is_file() or folder not in file.parents:
                import live_sort
                raise CantSwap("That copy couldn't be downloaded. " + live_sort.explain(got.get("error") or ""))
            with self.lock:
                self.clips[ident], self.by_link[link] = file, ident
                for old in list(self.clips)[:-KEPT]:
                    shutil.rmtree(self.clips.pop(old).parent, ignore_errors=True)
                    self.by_link = {k: v for k, v in self.by_link.items() if v != old}
        return ident

    def clip(self, ident):
        with self.lock:
            return self.clips.get(ident)

    # ---- swapping ---------------------------------------------------------------
    def use(self, file, link):
        """Put the copy at `link` where `file` is. Returns what to tell the person, and the file's name now."""
        old = self.book.path(file)
        if old is None:
            raise CantSwap("That song isn't there any more. Click Refresh.")
        if "unreleased" in (p.strip().casefold() for p in file.split("/")[:-1]):
            raise CantSwap("It's in an Unreleased folder, which is never touched.")
        source = self.clip(self.hear(link))
        kind = old.suffix.lower() if old.suffix.lower() in (".mp3", ".m4a") else ".mp3"
        made = source.with_name("ready" + kind)
        with self.busy:
            if not made.is_file() or made.stat().st_size < 10_000:
                got = self._ask({"do": "make", "file": str(source), "to": str(made)})
                if not got.get("file"):
                    raise CantSwap("That copy couldn't be turned into a music file.")
            keep_details(old, made, failed_songs.check_pick(link)[0])
            root = Path(self.book.library()).resolve()
            waiting = old.with_name(old.stem + ".swapping")          # not a music file until the old one is out of the way
            try:
                shutil.copyfile(made, waiting)
            except OSError as exc:
                raise CantSwap("The new copy couldn't be saved: %s." % library_sorter.plain_reason(exc))
            try:
                where = put_away(root, old)
            except CantSwap:
                waiting.unlink(missing_ok=True)                      # only the copy just made
                raise
            new = old.with_suffix(kind)
            if os.path.lexists(new):
                new = library_sorter.free_name(new.parent, new.name)
            os.rename(waiting, new)
            made.unlink(missing_ok=True)
        name = places.key(root, new)
        moved = {file: name} if name != file else {}
        if moved:
            self.moved(moved)
        self.book.follow(moved, {name})
        return "Swapped. The old one is in %s." % where, name


def comment(path):
    """The page a song was downloaded from, when the file says."""
    try:
        tags = tagger._open(path).tags or {}
        for key in list(tags.keys()):
            if str(key).startswith("COMM"):
                text = str(tags[key].text[0])
            elif key in ("\xa9cmt", "comment"):
                text = str(tags[key][0])
            else:
                continue
            if text.startswith("http"):
                return text
    except Exception:
        pass
    return ""


@tagger.alone
def keep_details(old, new, link):
    """Everything the old file says about itself goes into the new one."""
    try:
        a = tagger._open(old)
        same = tagger._kind(a) if a.tags else ""
    except tagger.CantEdit:
        return                                # nothing to keep
    if same == "id3" and new.suffix == ".mp3":
        from mutagen.id3 import ID3, COMM
        b = ID3()
        for frame in a.tags.values():
            if frame.FrameID not in ("TLEN", "TSSE", "TENC", "COMM"):
                b.add(frame)
        b.add(COMM(encoding=3, lang="eng", desc="", text=[link]))
        b.save(str(new))
    elif same == "mp4" and new.suffix == ".m4a":
        b = tagger._open(new)
        if b.tags is None:
            b.add_tags()
        for k, v in a.tags.items():
            b.tags[k] = v
        b.tags["\xa9cmt"] = [link]
        b.save()
    elif same:
        tagger.write(new, {k: v for k, v in tagger.read(old).items() if v})
        picture = tagger.cover(old)
        if picture:
            tagger.set_cover(new, picture[1])


def put_away(root, path):
    """The old copy goes to the Recycle Bin, or aside. Where it went, in words."""
    if songbook._has_bin(path):
        why = songbook.recycle(path)
        if why:
            raise CantSwap(why + ", so nothing was changed.")
        return "the Recycle Bin"
    root = places.home(root, places.key(root, path)).resolve()       # each music folder keeps its own
    aside = root / OLD / path.relative_to(root).parent
    try:
        library_sorter.Library._make_folder(aside)
        os.rename(path, library_sorter.free_name(aside, path.name))
    except OSError as exc:
        raise CantSwap("The old copy couldn't be moved out of the way: %s." % library_sorter.plain_reason(exc))
    return "the “%s” folder" % OLD
