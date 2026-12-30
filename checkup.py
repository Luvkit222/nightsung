"""The folder check-up: is there anything in the music library that doesn't belong there?

Songs set aside in a "Quarantine" folder are compared with the library: the ones you have
already, and the ones you don't. Everything that isn't music is listed too. Looking changes
nothing. "Unreleased" folders are never touched.
"""

import collections
import os
import re
import threading
import traceback
from pathlib import Path

import library_sorter
import namer
import organizer
import songbook

ASIDE = "_Not music"
FINE = re.compile(r"^(?:desktop\.ini|thumbs\.db|\.ds_store|folder\.jpe?g|folder\.png|cover\.\w+|front\.\w+|albumart\w*\.\w+)$", re.I)
KINDS = ((".zip .rar .7z", "A packed folder. It may hold an album that was never unpacked."),
         (".png .jpg .jpeg .webp .gif .bmp .heic", "A picture"), (".csv .log .json .jsonl .xlsx .nfo .txt .md .html .rtf .doc .docx .pdf", "A document"),
         (".exe .msi .bat .cmd .ps1 .py .js .lnk .url", "A program or shortcut"), (".part .tmp .crdownload .ytdl", "A download that never finished"))
WHAT = {ext: words for exts, words in KINDS for ext in exts.split()}


class Checkup:
    """`owned()` says what's in the library; `option` gives settings."""

    def __init__(self, folder, lock, changed, book, owned, option):
        self.store, self.lock, self.changed = Path(folder) / "checkup_cache.json", lock, changed
        self.book, self.owned, self.option = book, owned, option
        self.status, self.step, self.error, self.run, self.lists, self.stopping = "idle", "", "", 0, {}, False

    def snapshot(self):
        with self.lock:
            return {"status": self.status, "step": self.step, "error": self.error, "run": self.run,
                    "counts": {k: len(v) for k, v in self.lists.items()}}

    def rows(self, which, find=""):
        words = organizer.plain(find).casefold().split()
        with self.lock:
            rows = [r for r in self.lists.get(which) or [] if all(
                w in organizer.plain(r["file"] + " " + r.get("to", "")).casefold() for w in words)]
        return {"rows": rows[:2000], "total": len(rows)}

    def start(self):
        with self.lock:
            if self.status == "running":
                return False, "It's already looking."
            self.status, self.step, self.error = "running", "Looking through your folders…", ""
        self.changed()
        threading.Thread(target=self._go, daemon=True).start()
        return True, ""

    def _go(self):
        error = ""
        try:
            lists = self.look()
            with self.lock:
                self.lists = lists
        except organizer._Plain as exc:
            error = str(exc)
        except Exception:
            traceback.print_exc()
            error = "Something unexpected went wrong. Click Check my folders again."
        finally:
            with self.lock:
                self.status, self.step, self.error = "error" if error else "done", "", error
                self.run += 1
            self.changed()

    def _say(self, step):
        with self.lock:
            self.step = step
        self.changed()

    def look(self):
        root = Path(self.book.library())
        if not root.is_dir():
            raise organizer._Plain("Your music library folder (%s) can't be found. Plug in its drive first." % root)
        out = collections.defaultdict(list, {k: [] for k in ("again", "new", "unsure", "other", "locked", "empty")})
        self._files(root, out)
        for home in [e for e in library_sorter._entries(root) if e.is_dir() and "quarantine" in e.name.casefold()]:
            self._quarantine(root, Path(home), out)
        return dict(out)

    # ---- what isn't music -------------------------------------------------------
    def _files(self, root, out):
        n = 0
        for base, dirs, files in os.walk(root):
            if self.stopping:
                return
            inside, holds = Path(base).relative_to(root).parts, bool(dirs)
            if not inside:
                dirs[:] = [d for d in dirs if not d.startswith("_") and d.casefold() != "playlists"]
            dirs[:] = [d for d in dirs if d.strip().casefold() != "unreleased"]
            n += 1
            if n % 200 == 0:
                self._say("Looking through your folders… %s so far" % format(n, ","))
            stems = {os.path.splitext(f)[0].casefold() for f in files if library_sorter.is_audio(Path(f))}
            if len(inside) == 2 and self.option("type_folders") and inside[1] in library_sorter.TYPES:
                holds = True               # an artist's own Albums, EPs or Singles folder may be empty
            if inside and not holds and all(f.casefold() in ("desktop.ini", "thumbs.db") for f in files):
                out["empty"].append({"id": "/".join(inside), "file": "/".join(inside), "why": "Nothing is in it."})
                continue
            for f in files:
                stem, ext = os.path.splitext(f)
                ext = ext.lower()
                file = "/".join(inside + (f,))
                if ext == ".m4p":
                    out["locked"].append({"id": file, "file": file, "why": "Bought from iTunes long ago and locked. It only plays in iTunes."})
                elif (library_sorter.is_audio(Path(f)) or ext in songbook.VIDEO or ext in (".mp4", ".m4v", ".webm", ".mov", ".mkv")
                      or ext in (".lrc", ".m3u", ".m3u8", ".pls", ".cue") or ext == ".txt" and stem.casefold() in stems or FINE.match(f)):
                    continue
                else:
                    try:
                        size = os.path.getsize(Path(base) / f)
                    except OSError:
                        size = 0
                    out["other"].append({"id": file, "file": file, "size": size, "why": WHAT.get(ext, "Not a song")})

    # ---- songs set aside ----------------------------------------------------------
    def _quarantine(self, root, home, out):
        kept = organizer.Organizer._load(self.store)
        songs, cache, _ = organizer.scan(home, (kept.get("songs") if kept.get("root") == str(home) else None) or {},
                                         lambda n: self._say("Looking at the songs in %s… %d so far" % (home.name, n)),
                                         lambda: self.stopping, full=True)
        if self.stopping:
            return
        organizer.Organizer._write(self.store, {"root": str(home), "songs": cache})
        self._say("Comparing them with your library…")
        owned = self.owned()
        taken = set()
        library = library_sorter.Library(root, options=self.option("library"))
        for s in songs:
            file = home.name + "/" + s["file"]
            if "unreleased" in (p.strip().casefold() for p in file.split("/")[:-1]):
                continue
            title, artists, seconds, spotify, album, owner, track, total, genre, _, year = s["tags"]
            if not title or not artists:
                out["unsure"].append({"id": file, "file": file, "why": "It doesn't say its title and artist."})
                continue
            have = owned.find({"id": spotify or "-", "title": title, "artists": artists, "seconds": seconds or 0})
            if have:
                out["again"].append({"id": file, "file": file, "to": have, "why": ""})
                continue
            to = self._place(library, s, taken)
            out["new"].append({"id": file, "file": file, "to": to, "why": ""})

    def _place(self, library, s, taken):
        title, artists, _, _, album, owner, track, total, genre, _, year = s["tags"]
        artist = owner if owner and organizer.simple(owner) != "variousartists" else artists[0]
        artist = re.split(r"\s*[,;/\x00]\s*", artist)[0] or artist
        kind = library.quick_type(total, album) if album else "Singles"
        if library.usual:
            dest, _, loose = library.release_folder(library.artist_folder(artist), kind, album or title)
        else:
            dest, loose = library.folder_for(artist, kind, album or title, year or "", genre or "")
        folder = library.inside(dest, loose).relative_to(library.root).as_posix()
        tidy = self.option("library").get("tidy") or (lambda t: t)
        stem = library_sorter.safe_name(namer.file_stem(self.option("name_style"), track, tidy(title), artist, album or title))
        ext = os.path.splitext(s["file"])[1].lower()
        to, n = "%s/%s%s" % (folder, stem, ext), 2
        while to.casefold() in taken or os.path.lexists(library.root / to):
            to = "%s/%s (%d)%s" % (folder, stem, n, ext)
            n += 1
        taken.add(to.casefold())
        return to

    # ---- changing -------------------------------------------------------------------
    def pick(self, which, ids):
        with self.lock:
            return [dict(r) for r in self.lists.get(which) or [] if ids is None or r["id"] in ids]

    def gone(self, which, ids):
        with self.lock:
            if which in self.lists:
                self.lists[which] = [r for r in self.lists[which] if r["id"] not in ids]
            self.run += 1
        self.changed()
