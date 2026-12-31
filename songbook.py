"""Every song in the music library, for the Library page: playing, editing, playlists.

Looking changes nothing. Edits go through cleanup.py, so each can be undone. The only thing
that removes a song is "Move to Recycle Bin", which the page always asks about first.
"""

import ctypes
import json
import os
import re
import threading
import time
import traceback
from pathlib import Path

import library_sorter
import organizer
import places
import tagger

REVIEW = "review"
VIDEO = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/mp4", ".mkv": "video/webm"}
SOUND = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".flac": "audio/flac", ".ogg": "audio/ogg", ".opus": "audio/ogg",
         ".wav": "audio/wav", ".aac": "audio/aac"}
OTHER_VIDEO = re.compile(r" \((?:Official|Fan-made|Lyrics|Live|Picture)(?: \d+)?\)$")       # "Song (Fan-made 2)": another video of "Song"
PLAYLISTS = "_Playlists"
NOT_MUSIC = "_Not music"
NOT_A_SONG = re.compile(
    r"\b(affirmations?|subliminals?|meditation|hypnosis|binaural|audiobook|chapter \d+|podcast|episode \d+|"
    r"white noise|rain sounds?|asmr|sound ?effects?|sfx|ringtone|voice ?memo|recording \d+|untitled|new project|"
    r"fl ?studio|bounce|test track|click track|metronome|808|kick|snare|hi-?hat|loop|one ?shot|sample pack)\b", re.I)


def video_key(s):
    return "%s|%s" % (organizer.simple(s["artist"]), organizer.title_key(s["title"]))


class Songbook:
    """`cleanup` makes the changes; `moods` are the AI's moods and genres, by file."""

    def __init__(self, folder, lock, changed, library, cleanup, option):
        self.folder, self.lock, self.changed, self.library = Path(folder), lock, changed, library
        self.cleanup, self.option = cleanup, option
        self.status, self.step, self.error, self.run, self.when = "idle", "", "", 0, 0.0
        self.songs, self.root, self.stopping, self.once_more = [], "", False, False
        self.videos, self.getting, self.video_told = {}, {}, None    # the music videos there are, and the ones on their way
        self.video_file = self.folder / "video_picks.json"              # which music video you'd rather watch
        self.video_picks = organizer.Organizer._load(self.video_file).get("picks") or {}
        self.moods_file, self.lists_file = self.folder / "moods.json", self.folder / "playlists.json"
        self.moods = organizer.Organizer._load(self.moods_file).get("songs") or {}
        self.lists = [p for p in organizer.Organizer._load(self.lists_file).get("lists") or [] if isinstance(p, dict)]
        self.saved_file = self.folder / "songs_cache.json"     # the songs as they were last time, shown at once on start

    @property
    def busy(self):
        return self.status == "running"

    def snapshot(self):
        with self.lock:
            return {"status": self.status, "step": self.step, "error": self.error, "run": self.run,
                    "count": len(self.songs), "getting": dict(self.getting), "video_told": self.video_told, "playlists": [
                        {"id": p["id"], "name": p["name"], "songs": len(p["files"]), "wanted": p.get("wanted") or 0,
                         "link": p.get("link") or "", "when": p.get("when") or ""} for p in self.lists]}

    # ---- looking -------------------------------------------------------------
    def look(self, again=False):
        if not self.songs:
            self._restore()
        with self.lock:
            self.once_more = again and self.busy         # asked again halfway: maybe there's another folder now
            if self.busy or (not again and self.when and time.time() - self.when < 30 and self.root == str(self.library())):
                return
            self.status, self.step, self.error = "running", "Looking through your music…", ""
        self.changed()
        threading.Thread(target=self._look, daemon=True).start()

    def _tell(self, n):
        with self.lock:
            self.step = "Looking through your music… %s songs so far" % format(n, ",")
        self.changed()

    def _tell_reading(self, n):
        """The second time through: opening each file, which can take minutes on a slow drive."""
        with self.lock:
            many = len(self.songs)
            self.step = "Reading albums and covers… %s%s" % (format(n, ","), " of %s songs" % format(many, ",") if many >= n else " songs so far")
        self.changed()

    # ---- the songs as they were last time ---------------------------------------
    SAVED_KEYS = ("file", "title", "artist", "home", "album", "track", "seconds", "genre", "art", "year", "spotify",
                  "version", "review", "tagged", "locked")

    def _restore(self):
        """Show last time's songs straight away; the look that follows brings them up to date."""
        root = str(self.library())
        saved = organizer.Organizer._load(self.saved_file)
        songs = saved.get("songs")
        if saved.get("root") != root or not isinstance(songs, list) or not songs or not Path(root).is_dir():
            return
        if not all(isinstance(s, dict) and all(k in s for k in self.SAVED_KEYS) for s in songs):
            return
        try:
            videos = {k: [(f, set(p)) for f, p in v] for k, v in (saved.get("videos") or {}).items()}
        except (TypeError, ValueError):
            videos = {}
        with self.lock:
            if self.songs:
                return
            self.songs, self.root, self.videos = [s for s in songs if places.known(s["file"])], root, videos
            self.run += 1

    def _save(self):
        with self.lock:
            songs, root = list(self.songs), self.root
            videos = {k: [[f, sorted(p)] for f, p in v] for k, v in self.videos.items()}
        try:
            organizer.Organizer._write(self.saved_file, {"root": root, "songs": songs, "videos": videos})
        except Exception:
            traceback.print_exc()      # only means a slower start next time

    def _look(self):
        error = "Something unexpected went wrong. Click Refresh."
        try:
            runs = self.run
            found = self.read()
            if found is not None:
                with self.lock:
                    if found != self.songs or self.root != str(self.library()):
                        self.songs, self.root = found, str(self.library())
                        self.run += 1
                    self.when = time.time()
                    changed = self.run != runs
                if changed or not self.saved_file.exists():
                    self._save()
            error = ""
        except organizer._Plain as exc:
            error = str(exc)
        except Exception:
            traceback.print_exc()
        finally:
            with self.lock:
                self.status, self.error, self.step = "error" if error else "done", error, ""
                again, self.once_more = self.once_more, False
            self.changed()
            if again and not self.stopping:
                self.look(again=True)

    def read(self):
        """Every song, looking again. None when the app is closing."""
        root = Path(self.library())
        if not root.is_dir():
            raise organizer._Plain("Your music library folder (%s) can't be found. Plug in its drive, or pick "
                                   "another folder in Settings." % root)
        known = self.cleanup._cache(root)
        self._find_videos(root)
        if not self.songs or self.root != str(root):     # show what's known already, then read the rest
            quick = [self.about(s) for s in organizer.scan(root, known, self._tell, lambda: self.stopping, True, True)[0]
                     + organizer.elsewhere(self.folder / "places_cache.json", quick=True, full=True)[0]]
            with self.lock:
                self.songs, self.root = quick, str(root)
                self.run += 1
            self.changed()
        songs, cache, _ = organizer.scan(root, known, self._tell_reading, lambda: self.stopping, full=True)
        if self.stopping:
            return None
        self.cleanup._keep_cache(root, cache)
        for s in songs:                                   # when the file last changed: a new cover gets a new address
            s["when"] = (cache.get(s["file"]) or [[0, 0]])[0][1]
            s["added"] = self._added(root, s["file"])
        if self.option("show_review"):
            songs += self._review(root)
        here = len(songs)
        more, kept = organizer.elsewhere(self.folder / "places_cache.json", lambda n: self._tell_reading(here + n), lambda: self.stopping, full=True)
        if self.stopping:
            return None
        for s in more:
            name, file = places.split(s["file"])
            s["when"] = ((kept[name].get("songs") or {}).get(file) or [[0, 0]])[0][1]
            s["added"] = self._added(root, s["file"])
        songs += more
        return [self.about(s) for s in songs]

    def add(self, files):
        """New songs that were just filed, without looking through everything."""
        root = Path(self.library())
        made = []
        for file in files:
            path = self.path(file)
            if path:
                s = self.about({"file": file, "tags": list(organizer.read_tags(path)), "added": self._added(root, file)})
                made.append(dict(s, when=int(path.stat().st_mtime)))
        with self.lock:
            new = {s["file"] for s in made}
            self.songs = [s for s in self.songs if s["file"] not in new] + made
            self.root = self.root or str(root)
            self.run += bool(made)
        self.changed()

    def _review(self, root):
        home = library_sorter.find_folder(root, "Review")
        if not home:
            return []
        store = self.folder / "review_cache.json"
        kept = organizer.Organizer._load(store)
        songs, cache, _ = organizer.scan(home, (kept.get("songs") if kept.get("root") == str(home) else None) or {},
                                         self._tell, lambda: self.stopping, full=True)
        if not self.stopping:
            organizer.Organizer._write(store, {"root": str(home), "songs": cache})
        out = []
        for s in songs:
            tags = s["tags"]
            out.append(dict(organizer.local_song(home.name + "/" + s["file"], *tags[:4]), tags=tags))
            out[-1]["artist"] = tags[1][0] if tags[1] else ""      # "Review" isn't an artist
        return out

    @staticmethod
    def about(s):
        """What the page shows of one song."""
        title, artists, seconds, spotify, album, owner, track, total, genre, art, year = s["tags"]
        parts = places.bare(s["file"]).split("/")
        stem = parts[-1].rpartition(".")[0]
        named = library_sorter.NUMBERED_RE.sub(r"\2", stem)
        review = parts[0].strip().casefold() == REVIEW
        mixed = review or library_sorter.is_video_home(parts[0])      # its folder doesn't say who made it
        artist = organizer.with_commas(artists[0]) if artists else (parts[0] if len(parts) > 1 and not mixed else "")
        home = owner or ("" if mixed or len(parts) < 2 else parts[0]) or artist
        return {"file": s["file"], "title": title or named, "artist": artist, "home": home, "album": album, "track": track,
                "seconds": seconds or 0, "genre": genre, "art": bool(art), "year": year, "spotify": spotify,
                "version": organizer.version_of(title or named) or organizer.version_of(named),
                "review": review, "tagged": bool(title and artists),
                "locked": "unreleased" in (p.strip().casefold() for p in parts[:-1]), "when": s.get("when") or 0,
                "added": s.get("added") or 0}

    @staticmethod
    def _added(root, file):
        """When the song came into the library: the day its file was made here (moving it keeps that)."""
        try:
            st = os.stat(places.at(root, file))
        except OSError:
            return 0
        made = getattr(st, "st_birthtime", None) or (st.st_ctime if os.name == "nt" else st.st_mtime)
        return int(made)

    # ---- music videos --------------------------------------------------------------
    def _find_videos(self, main):
        found = {}
        for top, root, base, dirs, files in ((n, r, *w) for n, r in [("", main), *places.every().items()] for w in os.walk(r)):
            if self.stopping:
                return
            if Path(base) == root:
                dirs[:] = [d for d in dirs if not d.startswith("_")]
            for name in files:
                stem, ext = os.path.splitext(name)
                if ext.lower() in VIDEO and not name.startswith("._"):
                    file = places.named(top, (Path(base) / name).relative_to(root).as_posix())
                    people = {library_sorter.simple(p) for p in places.bare(file).split("/")[:-1]}
                    before, dash, after = library_sorter.NUMBERED_RE.sub(r"\2", stem).partition(" - ")
                    other = OTHER_VIDEO.sub("", stem)       # "Song (Fan-made 2)" is a video of "Song" too
                    if other != stem:
                        found.setdefault(organizer.title_key(other), []).append((file, people))
                    for title in {organizer.title_key(stem)} | ({organizer.title_key(after)} if dash else set()):
                        found.setdefault(title, []).append((file, people | ({library_sorter.simple(before)} if dash else set())))
        with self.lock:
            if found != self.videos:
                self.videos = found
                self.run += 1

    def owner_of(self, video):
        """The song a music video belongs to, or None."""
        with self.lock:
            songs = self.songs
        stem = OTHER_VIDEO.sub("", video.rpartition("/")[2].rpartition(".")[0])
        keys = {organizer.title_key(stem), organizer.title_key(library_sorter.NUMBERED_RE.sub(r"\2", stem).rpartition(" - ")[2])}
        return next((s for s in songs if organizer.title_key(s["title"]) in keys and video in self.videos_of(s)), None)

    def video_of(self, s):
        """The music video you have of a song (the one you chose, if there are more), or ""."""
        files = self.videos_of(s)
        return next((f for f in files if f == self.video_picks.get(video_key(s))), files[0] if files else "")

    def videos_of(self, s):
        """Every music video you have of a song."""
        files = []
        people = {library_sorter.simple(p) for p in (s["home"], s["artist"], library_sorter.safe_name(s["home"] or s["artist"] or "-"),
                                                     places.bare(s["file"]).split("/")[0] if "/" in places.bare(s["file"]) else "") if p}
        stem = library_sorter.NUMBERED_RE.sub(r"\2", s["file"].rpartition("/")[2].rpartition(".")[0])
        for title in (s["title"], library_sorter.safe_name(s["title"]), stem):
            for file, theirs in self.videos.get(organizer.title_key(title)) or ():
                if people & theirs and file not in files:
                    files.append(file)
        return sorted(files, key=lambda f: bool(OTHER_VIDEO.search(f.rpartition(".")[0])))

    def rows(self):
        """The songs, small enough to send all at once."""
        keys = ("file", "title", "artist", "home", "album", "track", "seconds", "genre", "year", "version", "spotify", "when", "added")
        with self.lock:
            rows = [[s.get(k, 0) if k in ("when", "added") else s[k] for k in keys] + [(1 if s["art"] else 0) + (2 if s["review"] else 0) + (4 if s["locked"] else 0),
                                           *self._mood(s["file"]), self.video_of(s)] for s in self.songs]
        return {"run": self.run, "keys": list(keys) + ["flags", "mood", "style", "video"], "rows": rows}

    def _mood(self, file):
        m = self.moods.get(file) or {}
        return m.get("mood") or "", m.get("genre") or ""

    def find(self, file):
        with self.lock:
            return next((s for s in self.songs if s["file"] == file), None)

    def get(self, files):
        wanted = set(files)
        with self.lock:
            return [s for s in self.songs if s["file"] in wanted]

    def path(self, file, video=False):
        """Where a song (or music video) is, if it really is one inside the library; or None."""
        root = places.home(self.library(), file)
        if not library_sorter.inside(file):
            return None
        try:
            path = (root / places.bare(file)).resolve()
            if root.resolve() in path.parents and path.is_file() and (
                    library_sorter.is_audio(path) or video and path.suffix.lower() in VIDEO):
                return path
        except (OSError, ValueError):
            pass
        return None

    # ---- songs moved, renamed or changed ----------------------------------------
    def follow(self, moved, files):
        with self.lock:
            changed = set(files) | set(moved.values())
            for old, new in moved.items():
                if old in self.moods:
                    self.moods[new] = self.moods.pop(old)
            for p in self.lists:
                p["files"] = [moved.get(f, f) for f in p["files"]]
            songs = list(self.songs)
        many = len(changed) > 60            # quicker to look through everything again
        for i, s in enumerate(songs):
            file = moved.get(s["file"], s["file"])
            if file in changed and many:
                songs[i] = dict(s, file=file)
            elif file in changed:
                path = self.path(file)
                if path:
                    songs[i] = self.about(dict(tags=list(organizer.read_tags(path)), file=file))
        if moved:
            self.save_moods()
            self._write_lists([p for p in self.lists if set(p["files"]) & set(moved.values())])
        with self.lock:
            self.songs = [s for s in songs if not s["file"].startswith("_")]      # Undo put it back where the library doesn't look
            self.run += 1
        self.changed()
        if many and songs:
            self.look(again=True)

    def save_moods(self):
        organizer.Organizer._write(self.moods_file, {"songs": self.moods})

    # ---- editing ----------------------------------------------------------------
    def edit(self, files, tags, rename=True):
        """Change the details inside songs: the ones given, for every file."""
        tags = {k: str(v).strip()[:300] for k, v in tags.items() if k in tagger.FIELDS and isinstance(v, (str, int))}
        if tags.get("title") == "":
            return False, "A song needs a title."
        work = [{"file": f, "tags": tags} for f in files]
        return self.cleanup.make(work, "Changing")

    def rename(self, file, name):
        stem = library_sorter.safe_name(name.strip())
        if not name.strip():
            return False, "Type a name first."
        ext = os.path.splitext(file)[1]
        if stem.casefold().endswith(ext.casefold()):
            stem = stem[:-len(ext)]
        folder = file.rpartition("/")[0]
        return self.cleanup.make([{"file": file, "to": (folder + "/" if folder else "") + stem + ext}], "Renaming")

    def move(self, files, artist, kind, album):
        """Put songs in another release, and say so inside them too."""
        artist, album = artist.strip(), album.strip()
        if not artist or not album:
            return False, "Type the artist and the release first."
        library = library_sorter.Library(self.library(), options=self.option("library"))
        kind = kind if kind in library_sorter.TYPES else "Albums"
        if library.usual:
            dest, _, _ = library.release_folder(library.artist_folder(artist), kind, album)
        else:
            dest, _ = library.folder_for(artist, kind, album)
        base = library.inside(dest).relative_to(library.root).as_posix()
        work = [{"file": f, "to": base + "/" + f.rpartition("/")[2], "tags": {"album": album, "albumartist": artist}}
                for f in files]
        for w in work:
            if not self._editable(w["file"]):
                w.pop("tags")
        return self.cleanup.make(work, "Moving")

    def mixes(self, files, artist, look=False):
        """Put songs in the artist's Mixes folder, as they are. `look`: only say where each would go."""
        artist = artist.strip()
        if not artist:
            return False, "Type the artist first."
        library = library_sorter.Library(self.library(), options=self.option("library"))
        home = library.artist_folder(artist)
        dest = library_sorter.find_folder(home, library_sorter.MIXES) or home / library_sorter.MIXES
        base = dest.relative_to(library.root).as_posix()
        work = [{"file": f, "to": base + "/" + f.rpartition("/")[2]} for f in files if f.rpartition("/")[0] != base]
        if look:
            return {"to": base, "moves": [{"from": w["file"], "to": w["to"]} for w in work]}
        if not work:
            return False, "They're already in %s." % base.replace("/", " › ")
        return self.cleanup.make(work, "Moving")

    @staticmethod
    def _editable(file):
        return os.path.splitext(file)[1].lower() in (".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wav", ".aif", ".aiff")

    def picture(self, file, data):
        if len(data) > 3_000_000 or not (data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG"):
            return False, "Choose a JPG or PNG picture."
        return self.cleanup.make([{"file": f, "cover": data} for f in ([file] if isinstance(file, str) else file)],
                                 "Adding a cover to")

    def choose_video(self, s, video):
        """Which of a song's music videos plays from now on."""
        with self.lock:
            self.video_picks[video_key(s)] = video
            self.run += 1
            picks = dict(self.video_picks)
        organizer.Organizer._write(self.video_file, {"picks": picks})
        self.changed()

    def show(self, file):
        """Show a song in File Explorer."""
        path = self.path(file)
        if not path and library_sorter.inside(file):
            folder, root = places.at(self.library(), file), places.home(self.library(), file).resolve()
            if folder.is_dir() and (root in folder.resolve().parents or folder.resolve() == root):
                os.startfile(str(folder))
                return True, ""
        if not path:
            return False, "That song isn't there any more."
        import subprocess
        subprocess.Popen('explorer /select,"%s"' % path)      # the one way Explorer accepts it
        return True, ""

    # ---- the Recycle Bin -----------------------------------------------------------
    def bin(self, files):
        if self.cleanup.busy:
            return False, "It's already busy."
        gone, stuck = [], ""
        safe = self.cleanup.leave(set(files))[0] if len(files) > 1 else ()
        for f in files:
            path = self.path(f)
            if path is None:
                continue
            if f in safe:
                stuck = "Some were left alone, because of your rules"
                continue
            if "unreleased" in (p.strip().casefold() for p in f.split("/")[:-1]):
                stuck = "It's in an Unreleased folder, which is never touched"
                continue
            problem = recycle(path)
            if problem:
                stuck = problem
            else:
                gone.append(f)
        if gone:
            lost = set(gone)
            self.cleanup.show_bin(gone)
            with self.lock:
                self.songs = [s for s in self.songs if s["file"] not in lost]
                self.run += 1
                hit = [p for p in self.lists if lost & set(p["files"])]
                for p in hit:
                    p["files"] = [f for f in p["files"] if f not in lost]
            self._write_lists(hit)             # or they'd be back in them the next time the app opens
            self.changed()
        return bool(gone), ("%s moved to the Recycle Bin. " % library_sorter.songs(len(gone)) if gone else "") + (
            stuck + "." if stuck else "")

    # ---- playlists ------------------------------------------------------------------
    def save_lists(self):
        organizer.Organizer._write(self.lists_file, {"lists": self.lists})

    def playlist(self, ident):
        with self.lock:
            return next((p for p in self.lists if p["id"] == ident), None)

    def save_list(self, name, files, ident="", link="", wanted=0):
        """Make a playlist, or change one this app made. Other playlist files are never replaced."""
        name = library_sorter.safe_name(name.strip() or "My playlist")[:100]
        files = list(dict.fromkeys(f for f in files if isinstance(f, str)))
        with self.lock:
            p = self.playlist(ident) if ident else None
            if p is None:
                names = {x["name"].casefold() for x in self.lists}
                base, n = name, 2
                while name.casefold() in names:
                    name = "%s (%d)" % (base, n)
                    n += 1
                at = int(time.time() * 1000)
                while any(x["id"] == "p%d" % at for x in self.lists):          # several made in the same blink
                    at += 1
                p = {"id": "p%d" % at, "name": name, "files": [], "file": ""}
                self.lists.append(p)
            p.update(files=files, link=link or p.get("link") or "", wanted=wanted, when=time.strftime("%b %d").replace(" 0", " "))
        problem = self._write_list(p)
        self.save_lists()
        self.changed()
        return p, problem

    def rename_list(self, p, name):
        """Another name for a playlist, and for its file, if that's still ours."""
        home = Path(self.library()) / PLAYLISTS
        with self.lock:
            p["name"] = name
        try:
            place = home / p["file"] if p.get("file") else None
            if place and place.is_file() and place.read_text(encoding="utf-8", errors="replace") == p.get("text"):
                p["file"] = place.rename(library_sorter.free_name(home, name + ".m3u8")).name
        except OSError:
            pass                                    # then the file keeps its old name
        self._write_lists([p])

    def _write_lists(self, lists):
        """Save the playlists, then write these ones' files. Saved again after that: a file that isn't as we remember it counts
        as changed by someone else. Saved before it too, or a cut-off in between would lose the songs' new names."""
        self.save_lists()
        for p in lists:
            self._write_list(p)
        if lists:
            self.save_lists()

    def _write_list(self, p):
        """Write the .m3u8 file music players open."""
        home = Path(self.library()) / PLAYLISTS
        try:
            home.mkdir(exist_ok=True)
            place = home / p["file"] if p.get("file") else None
            if place is None or (place.exists() and place.read_text(encoding="utf-8", errors="replace") != p.get("text")):
                place = library_sorter.free_name(home, p["name"] + ".m3u8")     # not ours, or changed elsewhere
            text = "#EXTM3U\n#PLAYLIST:%s\n" % p["name"] + "".join("../%s\n" % f if not places.split(f)[0] else "%s\n" % places.at(self.library(), f) for f in p["files"])
            place.write_text(text, encoding="utf-8")
            p["file"], p["text"] = place.name, place.read_text(encoding="utf-8")
            return ""
        except OSError as exc:
            return library_sorter.plain_reason(exc).capitalize() + "."

    def forget_list(self, ident):
        """Take a playlist off the page. Its file goes to the Recycle Bin; songs stay."""
        with self.lock:
            p = self.playlist(ident)
            if p is None:
                return False, "That playlist isn't there any more."
        place = Path(self.library()) / PLAYLISTS / (p.get("file") or "-")
        if place.is_file():
            problem = recycle(place)
            if problem:
                return False, problem + "."
        with self.lock:
            self.lists.remove(p)
        self.save_lists()
        self.changed()
        return True, "The playlist is gone. Its songs are still here."


# --------------------------------------------------------------------------
# The Recycle Bin
# --------------------------------------------------------------------------

def _has_bin(path):
    """Does this file's drive really have a Recycle Bin? (Otherwise Windows would erase the file.)"""
    from ctypes import wintypes
    k, shell = ctypes.windll.kernel32, ctypes.windll.shell32
    root = ctypes.create_unicode_buffer(300)
    if not k.GetVolumePathNameW(str(path), root, 300) or k.GetDriveTypeW(root.value) != 3:
        return False

    class Info(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("size", ctypes.c_longlong), ("items", ctypes.c_longlong)]

    info = Info()
    info.cbSize = ctypes.sizeof(info)
    if shell.SHQueryRecycleBinW(root.value, ctypes.byref(info)) & 0xffffffff:
        return False
    try:                                    # "Don't move files to the Recycle Bin" switched on?
        import winreg
        name = ctypes.create_unicode_buffer(100)
        base = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket"
        if k.GetVolumeNameForVolumeMountPointW(root.value, name, 100):
            guid = re.search(r"\{.*\}", name.value).group(0)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base + "\\Volume\\" + guid) as key:
                return not winreg.QueryValueEx(key, "NukeOnDelete")[0]
    except (OSError, AttributeError):
        pass
    return True


def recycle(path):
    """Move one file to the Recycle Bin. Returns why it couldn't be, or ""."""
    if os.name != "nt":
        return "There's no Recycle Bin here"
    from ctypes import wintypes

    class Op(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_ushort), ("aborted", wintypes.BOOL), ("maps", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]

    try:
        path = Path(path).resolve()
        if not _has_bin(path):
            return "That drive has no Recycle Bin, so the song was left where it is"
        # delete, with "allow undo", asking before anything that can't be undone
        op = Op(None, 3, str(path) + "\0\0", None, 0x40 | 0x10 | 0x400 | 0x4 | 0x4000, False, None, None)
        code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    except Exception:
        traceback.print_exc()
        return "Windows couldn't move it to the Recycle Bin"
    if code or op.aborted or path.exists():
        return "The file is being used by another program" if code in (32, 0x20) else "Windows couldn't move it to the Recycle Bin"
    return ""
