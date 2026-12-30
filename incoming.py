"""Stuck songs: finished downloads that never got to their folder, and half-finished ones.

Each shows where it would go, with names made short enough for Windows. Nothing moves until
you say so, and every move can be undone.
"""

import os
import re
from pathlib import Path

import library_sorter
import organizer
import smart
import songbook

FIELDS = ("artist", "title", "album")


def cut(text, most):
    """`text` at most `most` letters long, ending at a word."""
    text = text.strip()
    if len(text) <= most:
        return text
    short = text[:most + 1].rsplit(" ", 1)[0] if " " in text[:most + 1] else text[:most]
    return re.sub(r"[\s\-–—,;:(\[&+]+$", "", short)[:most] or text[:most]


class Stuck:
    """`held`, `left` and `idle` say what the app is doing; `songs()` are the songs on your Spotify list."""

    def __init__(self, app, owned, idle):
        self.app, self.owned, self.idle = app, owned, idle

    def library(self):
        # (asks nobody whether a release is an album or an EP: the number of songs decides)
        return library_sorter.Library(self.app.book.library(), release_type=lambda a, r: None, options=self.app.library_options())

    def _files(self, library):
        app = self.app
        with app.lock:
            held = {os.path.normcase(p) for p in app.held}
            left = {os.path.normcase(p) for p in app.settings.get("left_in_incoming") or []}
        found = [p for p in library.incoming_files() if os.path.normcase(str(p)) not in held]
        return found if self.idle() else [p for p in found if os.path.normcase(str(p)) in left]

    def about(self, library, path, edit=None):
        """What's known of a file: a library_sorter.Song, maybe with an empty artist or title."""
        song = library.read_path(path)
        tags = organizer.read_tags(path)
        if song is None:
            title, artists, _, _, album, owner, track, total = tags[:8]
            parts = path.relative_to(library.incoming).parts
            stem = smart.clean(smart.stem_of(path.name))
            before, dash, after = stem.partition(" - ")
            song = library_sorter.Song(owner or (artists[0] if artists else "") or (parts[0] if len(parts) > 1 else before if dash else ""),
                                       total or 0, album or "", track or 0, title or (after if dash else stem), path.suffix)
        if edit:
            song = song._replace(**{k: str(edit[k]).strip()[:200] for k in FIELDS if k in edit})
        return song, tags

    def fit(self, library, song, path):
        """(where it goes, were its names shortened). Raises ValueError when it can't be made to fit."""
        song = song._replace(album=song.album or song.title)
        if not song.count and organizer.simple(song.album) == organizer.simple(song.title):
            song = song._replace(count=1)
        for album, title in ((0, 0), (0, 60), (60, 60), (40, 45), (25, 30), (18, 20)):
            s = song._replace(album=cut(song.album, album) if album else song.album, title=cut(song.title, title) if title else song.title)
            _, _, folder, loose, _ = library.place_for(s, None, path)
            dest = folder / library.file_name(s)
            if len(str(dest)) <= library_sorter.MAX_PATH:
                return dest, (s.album, s.title) != (song.album, song.title), s
        raise ValueError("Your music folder's own name is too long for this one.")

    def rows(self, edits=None):
        library, out, taken = self.library(), [], set()
        root = library.root
        for path in sorted(self._files(library), key=lambda p: str(p).casefold()):
            ident = path.relative_to(root).as_posix()
            song, tags = self.about(library, path, (edits or {}).get(ident))
            row = {"id": ident, "file": ident, "artist": song.artist, "title": song.title, "album": song.album, "to": "", "short": False,
                   "why": "", "have": "", "seconds": tags[2] or 0}
            out.append(row)
            if not song.artist or not song.title:
                row["why"] = "I don't know who it's by. Listen to it, then fill it in."
                continue
            try:
                dest, row["short"], used = self.fit(library, song, path)
                _, _, folder, loose, _ = library.place_for(used, None, path)
                copy = library._already_there(folder, used, loose)
            except (ValueError, OSError) as exc:
                row["why"] = str(exc) if isinstance(exc, ValueError) else library_sorter.plain_reason(exc).capitalize() + "."
                continue
            have = copy.relative_to(root).as_posix() if copy else self.owned().find(
                {"id": tags[3] or "-", "title": song.title, "artists": [song.artist], "seconds": tags[2] or 0})
            if have:
                row.update(have=have, why="You have this song already.")
                continue
            to, n = dest.relative_to(root).as_posix(), 2
            base, ext = os.path.splitext(to)
            while to.casefold() in taken or os.path.lexists(root / to):
                to = "%s (%d)%s" % (base, n, ext)
                n += 1
            taken.add(to.casefold())
            row["to"] = to
            if row["short"]:
                row["why"] = "Its name was too long for Windows, so I shortened it."
        return out

    def unfinished(self):
        """Half-finished downloads, and which song each one was."""
        folder = Path(self.app.book.library()) / library_sorter.INCOMING / library_sorter.UNFINISHED
        wanted, out, owned = {}, [], None
        for s in self.app.organizer.songs or []:
            wanted.setdefault(organizer.title_key(s["title"]), []).append(s)
        for e in sorted(library_sorter._entries(folder), key=lambda e: e.name.casefold()):
            if e.is_dir() or not library_sorter.is_audio(Path(e.name)):
                continue
            title = smart.clean(smart.stem_of(e.name))
            match = (wanted.get(organizer.title_key(title)) or [None])
            match = match[0] if len(match) == 1 else None
            have = ""
            if match:
                owned = owned or self.owned()
                have = owned.find(match) or ""
            out.append({"id": "%s/%s/%s" % (library_sorter.INCOMING, library_sorter.UNFINISHED, e.name), "title": title,
                        "artist": ", ".join(match["artists"]) if match else "", "song": match["id"] if match else "", "have": have or ""})
        return out

    def work(self, ids, edits):
        """[{"file", "to", "tags"}] for the ones you said yes to."""
        out = []
        for r in self.rows(edits):
            if r["id"] not in ids or not r["to"]:
                continue
            w, edit = {"file": r["file"], "to": r["to"]}, (edits or {}).get(r["id"]) or {}
            tags = {k: str(edit[k]).strip()[:200] for k in FIELDS if str(edit.get(k) or "").strip()}
            if tags and songbook.Songbook._editable(r["file"]):
                w["tags"] = tags
            out.append(w)
        return out
