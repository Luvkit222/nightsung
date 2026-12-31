"""Songs you drag into the app, or pick with "Bring in songs". The page sends copies here; your own files stay where they are.
They wait in "_Dropped" in your music folder, out of sight of the library, until you've looked through them (dropin.js).
Then the ones you ticked go to their places, or take the place of a copy that's worse, and the other copies are thrown away."""

import os
import re
import shutil
import threading
import time
import traceback
from pathlib import Path

import incoming
import places
import library_sorter
import organizer
import songbook
import swapper

FOLDER = "_Dropped"
MARK = "not filed yet"                  # in a folder of copies that may be thrown away: nothing in it was ever filed
MOST, BIGGEST = 5000, 2 << 30
WORDS = (".lrc", ".txt")                # a song's words come along with it
LOSSLESS = (".flac", ".wav", ".aif", ".aiff", ".ape", ".wv")
Plain = organizer._Plain


def quality(path):
    """("MP3 320", how good that is) of a file; a higher number is better."""
    ext = Path(path).suffix.lower()
    name = ext[1:].upper()
    try:
        import mutagen
        info = mutagen.File(str(path)).info
        rate = round((getattr(info, "bitrate", 0) or 0) / 1000)
        lossless = ext in LOSSLESS or str(getattr(info, "codec", "")).startswith("alac")
    except Exception:
        rate, lossless = 0, ext in LOSSLESS
    return (name, 2000) if lossless else ("%s %d" % (name, rate) if rate else name, rate)


class Dropped:
    def __init__(self, app, extras):
        self.app, self.extras, self.lock = app, extras, threading.RLock()
        self.ident, self.songs, self.owned, self.when = "", {}, None, 0
        self.state = {"status": "idle", "told": "", "n": 0, "added": []}
        self.stuck = incoming.Stuck(app, lambda: None, lambda: True)       # it knows how to make a place fit

    def root(self):
        root = Path(self.app.book.library())
        if not root.is_dir():
            raise Plain("Your music library folder (%s) can't be found. Plug in its drive, or pick another folder in Settings." % root)
        return root

    # ---- the copies come in ------------------------------------------------------------------
    def open(self, size):
        """A place for new copies. Returns its number."""
        root = self.root()
        with self.lock:
            if self.state["status"] == "running":
                raise Plain("The songs from before are still being filed. One moment.")
            self._clear()
            if size and shutil.disk_usage(root).free < size * 1.05 + (200 << 20):
                raise Plain("There isn't enough room for these on the drive with your music.")
            self.tidy(root)
            self.ident = "%x" % int(time.time() * 1000)
            home = root / FOLDER / self.ident
            home.mkdir(parents=True)
            (home / MARK).write_text("Copies of songs somebody was looking through. They can go.", encoding="utf-8")
            self.songs, self.owned, self.when = {}, None, time.time()
            return self.ident

    def home(self, ident):
        if not ident or ident != self.ident:
            raise Plain("That's closed already. Drag them in again.")
        return Path(self.app.book.library()) / FOLDER / ident

    def take(self, ident, n, name, read, size):
        """One file: `n` is the song's number, `name` where it was ("Folder/Song.mp3"). read(bytes) gives the next piece."""
        with self.lock:
            home = self.home(ident)
            parts = [p for p in re.split(r"[\\/]+", name) if p.strip(". ")][-6:]
            ext = os.path.splitext(parts[-1])[1].lower() if parts else ""
            song = library_sorter.is_audio(Path("x" + ext))
            if not parts or not (song or ext in WORDS) or not 0 < size <= BIGGEST or not 0 <= n < MOST:
                raise Plain("That isn't a song.")
            stem = library_sorter.safe_name(os.path.splitext(parts[-1])[0])[:90].strip() or "Song"
            folder = home / str(n)
            folder.mkdir(exist_ok=True)
        part = folder / (stem + ext + ".part")
        left = size
        try:
            with open(part, "wb") as f:
                while left:
                    piece = read(min(left, 1 << 20))
                    if not piece:
                        raise Plain("It stopped halfway.")
                    f.write(piece)
                    left -= len(piece)
            os.replace(part, folder / (stem + ext))
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        if song:
            with self.lock:
                if ident == self.ident:
                    self.songs[n] = {"path": folder / (stem + ext), "parts": parts, "size": size, "facts": None}

    # ---- looking through them -----------------------------------------------------------------
    def _facts(self, s):
        """What the file says of itself; looked at once."""
        if s["facts"] is None:
            tags = organizer.read_tags(s["path"])
            title, artists, seconds, spotify, album, owner, track, total, genre, art, year = tags
            stem = os.path.splitext(s["parts"][-1])[0].strip()
            m = library_sorter.NUMBERED_RE.match(stem)
            named, number = (m.group(2), int(m.group(1))) if m and m.group(1).isdigit() else (stem, 0)
            before, dash, after = named.partition(" - ")
            kind, good = quality(s["path"])
            s["facts"] = {"title": title or (after if dash and after.strip() else named).strip(), "artist": (artists[0] if artists else "") or (before.strip() if dash and after.strip() else ""),
                          "owner": owner, "album": album, "track": track or number, "total": total, "seconds": seconds, "spotify": spotify, "art": bool(art), "year": year, "kind": kind, "good": good}
        return s["facts"]

    def _named(self, s, edit):
        f = dict(self._facts(s))
        for k in ("title", "artist", "album"):
            if isinstance(edit.get(k), str):
                f[k] = edit[k].strip()[:200]
        if isinstance(edit.get("artist"), str):
            f["owner"] = ""
        return f

    def _mine(self, file):
        """What the page shows of the copy that's in the library."""
        path = self.app.book.path(file)
        s = self.app.book.find(file) or {}
        kind, good = quality(path) if path else ("", 0)
        return {"file": file, "title": s.get("title") or Path(file).stem, "artist": s.get("artist") or "", "seconds": s.get("seconds") or 0, "kind": kind, "good": good}

    def rows(self, ident, edits=None, keep=False):
        """Every song that has arrived: what it is, whether you have it, and where it would go."""
        self.home(ident)
        edits = {int(k): v for k, v in (edits or {}).items() if str(k).isdigit() and isinstance(v, dict)}
        with self.lock:
            songs = sorted(self.songs.items())
        root = self.root()
        library = library_sorter.Library(root, release_type=lambda a, r: None, options=self.app.library_options())
        self.owned = self.owned or self.app._owned(root)
        named = {n: self._named(s, edits.get(n) or {}) for n, s in songs}
        simple, together, best, taken, out = organizer.simple, {}, {}, set(), []
        for f in named.values():
            key = (simple(f["owner"] or f["artist"]), simple(f["album"]))
            together[key] = together.get(key, 0) + 1
        for n, f in named.items():                          # the same song twice in what you dragged: the better one counts
            key = (simple(f["title"]), simple(f["artist"]), round((f["seconds"] or 0) / 4))
            if f["title"] and f["artist"] and (key not in best or f["good"] > named[best[key]]["good"]):
                best[key] = n
        for n, s in songs:
            f = named[n]
            row = {"n": n, "title": f["title"], "artist": f["artist"], "album": f["album"], "seconds": f["seconds"], "kind": f["kind"], "art": f["art"], "size": s["size"], "from": "/".join(s["parts"][:-1]),
                   "state": "new", "to": "", "mine": None, "better": False, "why": ""}
            out.append(row)
            if not f["title"] or not f["artist"]:
                row.update(state="name", why="Who is it by? Fill that in, and it can be filed.")
                continue
            first = best.get((simple(f["title"]), simple(f["artist"]), round((f["seconds"] or 0) / 4)), n)
            owner = f["owner"] or f["artist"]
            count = max(f["total"] or 0, together[(simple(owner), simple(f["album"]))] if f["album"] else 1)
            song = library_sorter.Song(owner, count, f["album"], f["track"], f["title"], s["path"].suffix)
            try:
                dest, _, used = self.stuck.fit(library, song, s["path"])
                _, _, folder, loose, _ = library.place_for(used, None, s["path"])
                copy = library._already_there(folder, used, loose)
            except (ValueError, OSError) as exc:
                row.update(state="name", why=str(exc) if isinstance(exc, ValueError) else library_sorter.plain_reason(exc).capitalize() + ".")
                continue
            have = copy.relative_to(root).as_posix() if copy else self.owned.find({"id": f["spotify"] or "-", "title": f["title"], "artists": [f["artist"]], "seconds": f["seconds"] or 0})
            if have and have != "_Incoming":
                row["mine"] = mine = self._mine(have)
                row.update(state="have", better=bool(mine["good"] and f["good"] > mine["good"] * 1.15 and abs((mine["seconds"] or f["seconds"]) - f["seconds"]) < 8))
            elif first != n:
                row.update(state="twice", why="It's in here twice. The other one is ticked.")
            to = "/".join([library_sorter.safe_name(p)[:80] for p in s["parts"][:-1]] + [s["path"].name]) if keep else dest.relative_to(root).as_posix()
            if keep and (not library_sorter.inside(to) or to.startswith("_") or len(str(root / to)) > library_sorter.MAX_PATH):
                to = dest.relative_to(root).as_posix()
            stem, ext = os.path.splitext(to)
            k = 2
            while to.casefold() in taken or os.path.lexists(root / to):
                to = "%s (%d)%s" % (stem, k, ext)
                k += 1
            taken.add(to.casefold())
            row["to"] = to
        return out

    def file(self, ident, n):
        with self.lock:
            s = self.songs.get(n) if ident and ident == self.ident else None
        return s["path"] if s else None

    # ---- yes ------------------------------------------------------------------------------------
    def start(self, ident, picks, edits, keep, name):
        """picks: {number: "add", "both" or "swap"}. name: a playlist to put them in."""
        picks = {int(k): v for k, v in (picks or {}).items() if str(k).isdigit() and v in ("add", "both", "swap")}
        rows = {r["n"]: r for r in self.rows(ident, edits, keep)}
        home, root = self.home(ident), self.root()
        work, swaps = [], []
        for n, what in picks.items():
            r = rows.get(n)
            if not r or not r["to"]:
                continue
            if what == "swap" and r["mine"]:
                swaps.append((n, r))
                continue
            edit = {k: v for k, v in ((edits or {}).get(str(n)) or {}).items() if k in ("title", "artist", "album") and str(v).strip()}
            w = {"file": self.songs[n]["path"].relative_to(root).as_posix(), "to": r["to"]}
            if edit and self.app.book._editable(w["file"]):
                w["tags"] = edit
            work.append(w)
        if not work and not swaps:
            return False, "Tick a song first."
        why = self.extras.cleanup.busy_why() if len(work) > 1 else ""
        if why or self.extras.cleanup.busy:
            return False, why or "Another change is still running. Try again in a moment."
        with self.lock:
            self.state.update(status="running", told="", added=[])
        (home / MARK).unlink(missing_ok=True)                 # from here on these may be somebody's only copies
        self.extras.changed()
        threading.Thread(target=self._file, args=(root, work, swaps, name), daemon=True).start()
        return True, ""

    def _file(self, root, work, swaps, name):
        added, told = [], "That didn't work. Try again."
        book, cleanup = self.app.book, self.extras.cleanup
        try:
            stuck = 0
            if work:
                ok, why = cleanup.make(work, "Adding")
                if not ok:
                    raise Plain(why)
                while cleanup.busy:
                    time.sleep(.1)
                added = [w["to"] for w in work if (root / w["to"]).is_file()]
                stuck = len(work) - len(added)
                book.add(added)
            changed, where = [], ""
            for n, r in swaps:
                try:
                    now, where = self._swap(root, self.songs[n]["path"], r["mine"]["file"])
                    changed.append(now)
                except Exception as exc:                      # the others still get their turn
                    if not isinstance(exc, (swapper.CantSwap, OSError)):
                        traceback.print_exc()
                    stuck += 1
            both = added + changed
            said = []
            if added:
                said.append("%s added to your library." % library_sorter.songs(len(added)))
            if changed:
                said.append("%s swapped for the better one. The old %s in %s." % (library_sorter.songs(len(changed)), "copy is" if len(changed) == 1 else "copies are", where))
            if stuck:
                said.append("%s couldn't be filed." % library_sorter.songs(stuck))
            if name and both:
                with self.app.lock:
                    p = next((p for p in book.lists if p["name"].casefold() == name.casefold()), None)
                    files = list(p["files"]) if p else []
                _, why = book.save_list(p["name"] if p else name, files + [f for f in both if f not in files], ident=p["id"] if p else "")
                said.append(why or "They're in “%s”." % (p["name"] if p else name))
            told, added = " ".join(said) or told, both
        except Plain as exc:
            told = str(exc)
        except Exception:
            traceback.print_exc()
        finally:
            if added:                                          # what wasn't ticked was only a copy
                self._drop_rest()
            with self.lock:
                self.state.update(status="idle", told=told, added=added[:2000], n=self.state["n"] + 1)
            self.extras.changed()

    def _swap(self, root, new, file):
        """The new copy takes the place of yours, with its name, so likes and playlists still know it."""
        old = self.app.book.path(file)
        if old is None or "unreleased" in (p.strip().casefold() for p in file.split("/")[:-1]) or self.extras.cleanup.leave({file})[0]:
            raise swapper.CantSwap("Yours has to stay.")
        waiting = old.with_name(old.stem + ".swapping")
        shutil.copyfile(new, waiting)                          # not a music file until the old one is out of the way
        try:
            where = swapper.put_away(root.resolve(), old)
        except BaseException:
            waiting.unlink(missing_ok=True)
            raise
        to = old.with_suffix(new.suffix)
        if os.path.lexists(to):
            to = library_sorter.free_name(to.parent, to.name)
        os.rename(waiting, to)
        name = places.key(root.resolve(), to)
        moved = {file: name} if name != file else {}
        if moved:
            self.extras.cleanup.moved(moved)
        self.app.book.follow(moved, {name})
        return name, where

    # ---- done with them ---------------------------------------------------------------------------
    def _drop_rest(self):
        with self.lock:
            home = Path(self.app.book.library()) / FOLDER / self.ident if self.ident else None
            self.songs, self.ident = {}, ""
        if home:
            shutil.rmtree(home, ignore_errors=True)
            self._empty(home)

    @staticmethod
    def _empty(home):
        for folder in (home, home.parent):
            try:
                folder.rmdir()
            except OSError:
                pass

    def _clear(self):
        """Closed without filing: the copies go."""
        if self.ident:
            home = Path(self.app.book.library()) / FOLDER / self.ident
            self.ident, self.songs = "", {}
            if (home / MARK).is_file():
                shutil.rmtree(home, ignore_errors=True)
                self._empty(home)

    def close(self, ident):
        with self.lock:
            if ident == self.ident and self.state["status"] != "running":
                self._clear()

    def tidy(self, root):
        """Copies from a time the app was closed halfway. In a folder without the mark, Undo put songs back: those go to the
        Recycle Bin, because the files they came from may be gone by now, or stay where there isn't one."""
        try:
            for home in (root / FOLDER).iterdir():
                if home.is_dir() and (home / MARK).is_file():
                    shutil.rmtree(home, ignore_errors=True)
                elif home.is_dir() and os.name == "nt":
                    for f in [f for f in home.rglob("*") if f.is_file()]:
                        if songbook._has_bin(f):
                            songbook.recycle(f)
                    for folder in sorted(home.rglob("*"), key=lambda d: -len(d.parts)):
                        folder.rmdir()
                    home.rmdir()
        except OSError:
            pass

    def snapshot(self):
        with self.lock:
            return {k: v for k, v in self.state.items() if k != "added"}
