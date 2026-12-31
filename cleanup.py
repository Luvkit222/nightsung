"""Looks through the whole music library for untidy names and songs in the wrong place.

Looking changes nothing. Only the changes you tick are made, only when you click, and the last
round can be undone. Nothing is ever deleted or replaced, and folders starting with "_", Review
and Unreleased are left alone.
"""

import collections
import hashlib
import json
import os
import re
import threading
import time
import traceback
from pathlib import Path

import keep
import library_sorter
import namer
import organizer
import places
import tagger
from library_sorter import FOLDERS, TYPES, same_key, simple

MAX_SHOWN = 1000
FEW = 200                            # this many songs can be changed while others download
TAGGED = ("artist", "album", "owner", "track", "same")   # lists of details to change inside the songs
CAN = ("name", "place", "title", "structure") + TAGGED
EDITABLE = (".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wav")
KEPT_ROUNDS = 60                     # how many changes can be undone, one after the other
_YEARED = re.compile(r"^((?:19|20)\d\d) - (.+)$")
_DISC = re.compile(r"^(?:cd|dis[ck])\s*\d+$", re.I)


class Cleanup:
    """`option(name)` gives a setting; `busy_why()` says why changes must wait, or ""."""

    def __init__(self, store, lock, changed, library, option, busy_why, moved):
        self.store = Path(store)              # the list of changes made, to undo them
        self.cache_file = self.store.with_name("organizer_cache.json")
        self.lock, self.changed, self.library, self.option = lock, changed, library, option
        self.busy_why, self.moved = busy_why, moved
        self.status, self.step, self.error, self.told, self.run = "idle", "", "", "", 0
        self.lists, self.checked, self.stopping = {}, 0, False
        self.root = ""
        self.preview = None                   # what another way of arranging the folders would do
        self.after = lambda moved, files: None     # told which songs moved or changed

    @staticmethod
    def leave(files):
        """(files your rules say to leave alone, files that are where a rule wants them)"""
        return set(), set()

    @property
    def busy(self):
        return self.status == "running"

    def _rounds(self):
        return keep.read(self.store, list) or []

    def snapshot(self):
        with self.lock:
            return {"status": self.status, "step": self.step, "error": self.error, "told": self.told,
                    "run": self.run, "checked": self.checked,
                    "counts": {k: len(v) for k, v in self.lists.items()} if self.status == "done" else None,
                    "undo": self.undo_count(), "preview": self.preview, "did": self.did}

    did = {"n": 0}

    def show_did(self, changes, back=False, stuck=()):
        """What was really done, for the page to act out: a few of the changes, and how many there were."""
        rows = []
        for c in changes:
            if c.get("side") or "cover_was" in c:
                continue
            if "from" in c:
                a, b = (c["to"], c["from"]) if back else (c["from"], c["to"])
                rows.append({"kind": "move" if a.rpartition("/")[0] != b.rpartition("/")[0] else "name", "was": a, "now": b})
            elif "tags_was" in c:
                a, b = (c["tags_now"], c["tags_was"]) if back else (c["tags_was"], c["tags_now"])
                both = [(f, str(a.get(f) or ""), str(b.get(f) or "")) for f in b if str(a.get(f) or "").strip() != str(b.get(f) or "").strip()]
                if both:
                    rows.append({"kind": "tags", "file": c["file"], "what": [list(x) for x in both[:3]]})
            elif "was" in c:
                a, b = (c["now"], c["was"]) if back else (c["was"], c["now"])
                rows.append({"kind": "tags", "file": c["file"], "what": [["title", a, b]]})
        rows += [{"kind": "stuck", "file": f, "why": why} for f, why in list(stuck)[:6]]
        if rows:
            with self.lock:
                self.did = {"n": self.did["n"] + 1, "back": back, "total": len(rows), "rows": rows[:40]}

    def show_bin(self, files):
        with self.lock:
            self.did = {"n": self.did["n"] + 1, "back": False, "total": len(files), "rows": [{"kind": "bin", "file": f} for f in files[:40]]}

    def undo_count(self):
        if not hasattr(self, "_undo"):
            rounds = self._rounds()
            self._undo = _count(rounds)
        return self._undo

    def rows(self, which, find=""):
        rows = self._found(which, find)
        return {"rows": rows[:MAX_SHOWN], "total": len(rows)}

    def _found(self, which, find=""):
        words = organizer.plain(find).casefold().split()
        with self.lock:
            rows = list(self.lists.get(which) or [])
        return [r for r in rows if all(w in organizer.plain(r["file"] + " " + r.get("to", "")).casefold()
                                       for w in words)] if words else rows

    def forget(self):
        with self.lock:
            if not self.busy:
                self.status, self.lists, self.error, self.told, self.preview = "idle", {}, "", "", None
        self.changed()

    def _begin(self, step, work, *args):
        with self.lock:
            if self.busy:
                return False, "It's already busy."
            self.status, self.step, self.error, self.told = "running", step, "", ""
        self.changed()
        threading.Thread(target=self._guard, args=(work,) + args, daemon=True).start()
        return True, ""

    def _guard(self, work, *args):
        error = ""
        try:
            work(*args)
        except organizer._Plain as exc:
            error = str(exc)
        except Exception:
            traceback.print_exc()
            error = "Something unexpected went wrong. Nothing more was changed. Click Scan again."
        finally:
            with self.lock:
                self.status, self.error, self.step = "error" if error else "done", error, ""
                self.run += 1
            self.changed()

    def _say(self, step):
        with self.lock:
            self.step = step
        self.changed()

    # ---- looking -------------------------------------------------------------
    def scan(self):
        return self._begin("Looking through your music…", self._scan)

    def _cache(self, root):
        try:
            kept = json.loads(self.cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = {}
        return (kept.get("songs") if kept.get("root") == str(root) else None) or {}

    def _keep_cache(self, root, songs):
        organizer.Organizer._write(self.cache_file, {"root": str(root), "songs": songs})

    def _look(self):
        """(the music folder, every song in it); the songs are None when the app is closing."""
        root = Path(self.library())
        if not root.is_dir():
            raise organizer._Plain("Your music library folder (%s) can't be found. Plug in its drive, or pick "
                                   "another folder with Change folder." % root)
        songs, cache, unread = organizer.scan(
            root, self._cache(root), lambda n: self._say("Looking through your music… %s songs so far. The first "
                                                         "time can take a few minutes." % format(n, ",")),
            lambda: self.stopping, full=True)
        if self.stopping:
            return root, None
        self._keep_cache(root, cache)
        self.unread = len(unread)
        return root, songs

    def _scan(self):
        root, songs = self._look()
        if songs is None:
            return
        unread = self.unread
        self._say("Working out what could be tidier…")
        lists = self.audit(songs)
        with self.lock:
            self.lists, self.checked, self.root = lists, len(songs), str(root)
            self.preview = None
            self.told = ("%d folders or files couldn't be opened, so they weren't checked." % unread
                         if unread else "")

    def audit(self, songs):
        out = {k: [] for k in ("name", "place", "title", "twice", "blank", "clash") + TAGGED}
        sizes = collections.Counter(s["file"].rpartition("/")[0] for s in songs)
        taken = {s["file"].casefold() for s in songs}
        library = library_sorter.Library(self.library(), options=self.option("library"))
        folders = {}                   # artist name -> its folder, so each is looked up once
        for s in songs:
            parts = s["file"].split("/")
            if len(parts) > 1 and library_sorter.skip_top_folder(parts[0]):
                continue
            if "unreleased" in (p.strip().casefold() for p in parts[:-1]):
                continue
            title, artists, _, _, album, owner, track, total = s["tags"][:8]
            if not title:
                out["blank"].append({"id": s["file"], "file": s["file"], "why": "The file doesn't say its title."})
            folder = self._better_place(s, parts, sizes, library, folders, out)
            name = self._better_name(s, parts, title, artists, album, track)
            new = "/".join(folder + [name])
            if new != s["file"]:
                row = {"id": s["file"], "file": s["file"], "to": new}
                if new.casefold() in taken and new.casefold() != s["file"].casefold():
                    out["clash"].append(dict(row, why="Another song already has that name."))
                else:
                    taken.add(new.casefold())
                    out["place" if folder != parts[:-1] else "name"].append(row)
            if title and (self.option("fix_tags") or self.option("fix_junk") and namer.without_rate(title) != title):
                better = self._tidy(title) if self.option("fix_tags") else namer.without_rate(title)
                if better != title:
                    out["title"].append({"id": "tag:" + s["file"], "file": s["file"], "to": better, "was": title})
        self._twice(songs, out["twice"])
        self._details(songs, out)
        safe, placed = self.leave({s["file"] for s in songs})
        if safe or placed:
            for which in out:
                if which != "twice":
                    out[which] = [r for r in out[which] if r["file"] not in safe and not (which == "place" and r["file"] in placed)]
        return out

    @staticmethod
    def _details(songs, out):
        """What could be filled in or put right inside the songs, going by the songs around them."""
        releases = collections.defaultdict(list)

        def say(which, s, was, to, tags, why=""):
            out[which].append({"id": which + ":" + s["file"], "file": s["file"], "was": was, "to": to, "tags": tags, "why": why})

        for s in songs:
            parts, low = s["file"].split("/"), s["file"].casefold()
            if (len(parts) > 1 and library_sorter.skip_top_folder(parts[0]) or not low.endswith(EDITABLE)
                    or "unreleased" in (p.strip().casefold() for p in parts[:-1])):
                continue
            title, artists, _, _, album, owner, track, total, genre, _, year = (list(s["tags"]) + [""] * 11)[:11]
            inner = library_sorter.real_folders([p for p in parts[:-1] if not _DISC.match(p)])
            if len(artists) == 1:
                better = tidy_artist(artists[0], inner[0] if inner else "")
                if better != artists[0]:
                    say("artist", s, artists[0], better, dict({"artist": better}, **({"albumartist": better} if owner == artists[0] else {})))
            if album:
                better = tidy_album(album)
                if better != album:
                    say("album", s, album, better, {"album": better})
            if title and album and not owner and inner and artists and organizer.artist_keys(artists) & organizer.artist_keys([inner[0]]):
                say("owner", s, "", inner[0], {"albumartist": inner[0]})
            if len(inner) > 1 and not (len(inner) == 2 and same_key(inner[1]) in {same_key(t) for t in TYPES + (library_sorter.MIXES,)}):
                m = library_sorter.NUMBERED_RE.match(parts[-1].rpartition(".")[0]) if re.match(r"^\d{1,2}\s*[-._)]\s*\D", parts[-1]) else None
                n = int(re.match(r"\d+", parts[-1]).group()) if m else 0
                if n and not track:
                    say("track", s, "", "Track %d" % n, {"track": str(n)})
                releases["/".join(parts[:-1])].append((s, year, genre))
        for mates in releases.values():
            if len(mates) < 3:
                continue
            for at, name in ((1, "year"), (2, "genre")):
                known = collections.Counter(m[at] for m in mates if m[at])
                if len(known) == 1 and sum(known.values()) >= 2:
                    for m in mates:
                        if not m[at]:
                            out["same"].append({"id": "same:%s:%s" % (name, m[0]["file"]), "file": m[0]["file"], "was": "", "to": "%s: %s" % (name.capitalize(), next(iter(known))),
                                                "tags": {name: str(next(iter(known)))}, "why": ""})

    def _tidy(self, title):
        return namer.tidy_title(title, self.option("fix_junk"), self.option("fix_feat"),
                                self.option("fix_spaces"), self.option("fix_caps"))

    def _better_name(self, s, parts, title, artists, album, track):
        stem, dot, ext = parts[-1].rpartition(".")
        m = library_sorter.NUMBERED_RE.match(stem) if re.match(r"^(?:\d{1,2}-)?\d{1,3}\s*[-._)]", stem) else None
        if not title:                  # go by the file's own name
            title = m.group(2) if m else stem
            before, dash, after = title.partition(" - ")
            if dash and len(parts) > 1 and organizer.artist_keys([before]) & organizer.artist_keys([parts[0]]):
                title = after
        artist = artists[0] if artists else (parts[0] if len(parts) > 1 else "")
        new = namer.file_stem(self.option("name_style"), track or (int(m.group(1)) if m else 0), self._tidy(title),
                              artist, album)
        new = library_sorter.safe_name(new)
        # a name Windows had to change ("What_" for "What?") says the same thing: leave it be
        return parts[-1] if _same_words(new, stem) else new + "." + ext.lower()

    def _better_place(self, s, parts, sizes, library, folders, out):
        """The folders the song belongs in; the ones it's in when they're fine or unknown."""
        here = parts[:-1]
        if here and library_sorter.is_video_home(here[0]):
            return here                    # "Sort music videos" is for these
        inner = library_sorter.real_folders([p for p in here if not _DISC.match(p)])
        typed = len(inner) > 1 and same_key(inner[1]) in {same_key(t) for t in TYPES}
        if len(inner) > 1 and same_key(inner[1]) == same_key(library_sorter.MIXES):
            return here                    # Artist > Mixes is where you put it
        if not self.option("fix_places"):
            return here
        if library.use_types:
            if len(inner) >= 3 or (len(inner) == 2 and typed and same_key(inner[1]) == "singles"):
                return here
        elif len(inner) >= 2 and not (len(inner) == 2 and typed):
            return here
        title, artists, _, _, album, owner, _, total = s["tags"][:8]
        if not library.usual:
            if len(inner) >= len(library.style.split("/")) or typed and same_key(inner[1]) == "singles":
                return here
            facts = self._facts(s, library.style, library)
            if not facts or "{album}" in library.style and not facts["album"]:
                return here
            facts["kind"] = facts["kind"] or library.quick_type(facts.pop("total"), facts["album"])
            facts.pop("total", None)
            facts.pop("title", None)
            dest = library.inside(*library.folder_for(**facts))
            return list(dest.relative_to(library.root).parts) + [p for p in here if _DISC.match(p)]
        artist = inner[0] if inner else (owner or (artists[0] if artists else ""))
        if len(inner) == 2 and not typed:
            album = inner[1]           # Artist > Release: it only lacks Albums, EPs or Singles
        if not artist or not album or simple(artist) == "variousartists" and not inner:
            out["blank"].append({"id": s["file"], "file": s["file"], "why": "It isn't in a release folder, and the file doesn't say "
                                 "which release it's from."})
            return here
        if artist not in folders:
            folders[artist] = library.artist_folder(artist)
        owner_dir = folders[artist]
        n = total or (sizes[s["file"].rpartition("/")[0]] if len(inner) == 2 and not typed else 0)
        kind = next((t for t in TYPES if typed and same_key(t) == same_key(inner[1])), "") or library.quick_type(n, album)
        dest, _, loose = library.release_folder(owner_dir, kind, album)
        new = list(library.inside(dest, loose).relative_to(library.root).parts)
        return new + [p for p in here if _DISC.match(p)]

    # ---- another way of arranging the folders --------------------------------
    @staticmethod
    def _facts(s, style, library):
        """{artist, kind, album, year, genre} of a song, from where it is and what it says; or None."""
        title, artists, _, _, album, owner, _, total, genre, _, year = s["tags"]
        inner = library_sorter.real_folders([p for p in s["file"].split("/")[:-1] if not _DISC.match(p)])
        if inner and library_sorter.is_video_home(inner[0]):
            inner = []                     # a "Music Videos" folder isn't an artist
        types = {same_key(t): t for t in TYPES}
        artist = kind = ""
        for st in [style] + [f[1] for f in FOLDERS if f[0] in ("types", "type-first", "release")]:
            parts = st.split("/")
            if len(parts) != len(inner) and not (st.startswith("{artist}/{type}/") and len(inner) == 2
                                                 and types.get(same_key(inner[1])) == "Singles"):
                continue
            named = dict(zip(parts, inner))
            if "{type}" in named and same_key(named["{type}"]) not in types or "{artist}" not in named:
                continue
            if st == FOLDERS[1][1] and (same_key(inner[1]) in types or same_key(inner[0]) in types):
                continue
            artist, kind = named["{artist}"], types.get(same_key(named.get("{type}", "")), "")
            folder = named.get(parts[-1], "") if "{album}" in parts[-1] else ""
            m = _YEARED.match(folder)
            if m:
                year = year or m.group(1)
            folder = library_sorter.release_name(folder)
            album = folder or album
            break
        if not artist:
            artist = inner[0] if inner and same_key(inner[0]) not in types else (owner or (artists[0] if artists else ""))
        if kind == "Singles" and not album:
            album = title
        if not artist or simple(artist) == "variousartists" and not inner:
            return None
        return {"artist": artist, "kind": kind, "album": album, "year": year, "genre": genre, "total": total, "title": title}

    def structure(self, style):
        why = library_sorter.check_folders(style)
        if why:
            return False, why
        return self._begin("Looking through your music…", self._structure, style)

    def _structure(self, style):
        root, songs = self._look()
        if songs is None:
            return
        self._say("Working out where each song would go…")
        rows, clash, stay, unsure = self.arranged(songs, style, _videos(root))
        with self.lock:
            self.lists["structure"], self.root = rows, str(root)
            self.lists["clash"] = clash
            self.preview = {"style": style, "move": len(rows), "stay": stay, "unsure": unsure, "clash": len(clash),
                            "sample": _sample(rows)}
            self.told = ""

    def arranged(self, songs, style, videos=()):
        """(songs that would move, ones that can't, how many stay, how many I'm not sure about)"""
        now = library_sorter.Library(self.library(), options=self.option("library"))
        then = library_sorter.Library(self.library(), options=dict(self.option("library"), folders=style))
        sure, unsure, stay = [], 0, 0
        for s in songs:
            parts = s["file"].split("/")
            if (len(parts) > 1 and library_sorter.skip_top_folder(parts[0])
                    or "unreleased" in (p.strip().casefold() for p in parts[:-1])):
                continue
            facts = self._facts(s, now.style, now)
            if not facts or "{album}" in style and not facts["album"]:
                unsure += 1
            else:
                sure.append((s, facts))
        releases, artists = collections.defaultdict(list), collections.defaultdict(collections.Counter)
        for s, f in sure:                  # a release's songs agree on its year and type, an artist's on the genre
            f["key"] = (simple(f["artist"]), simple(f["album"]) if f["album"] else s["file"].rpartition("/")[0])
            releases[f["key"]].append(f)
            if f["genre"]:
                artists[f["key"][0]][f["genre"]] += 1
        places, whole, mine = {}, {}, {}
        rows, clash, taken = [], [], {s["file"].casefold() for s in songs} | {v.casefold() for v in videos}
        for s, f in sure:
            key, mates = f["key"], releases[f["key"]]
            if key not in places:
                year = collections.Counter(m["year"] for m in mates if m["year"]).most_common(1)
                genre = artists[key[0]].most_common(1)
                total = max([m["total"] for m in mates] + [len(mates)])
                dest, loose = then.folder_for(f["artist"], f["kind"] or then.quick_type(total, f["album"]), f["album"],
                                              year[0][0] if year else "", genre[0][0] if genre else "")
                places[key], whole[key] = then.inside(dest, loose, rename=True), None if loose else dest
            for title in (f["title"], s["file"].rpartition("/")[2].rpartition(".")[0]):
                mine.setdefault((key[0], organizer.title_key(library_sorter.NUMBERED_RE.sub(r"\2", title))), key)
            parts = s["file"].split("/")
            new = "/".join(list(places[key].relative_to(then.root).parts) + [p for p in parts[:-1] if _DISC.match(p)]
                           + parts[-1:])
            if new == s["file"]:
                stay += 1
                continue
            row = {"id": s["file"], "file": s["file"], "to": new}
            if new.casefold() in taken and new.casefold() != s["file"].casefold():
                clash.append(dict(row, why="Another song would have that name."))
            else:
                taken.add(new.casefold())
                rows.append(row)
        for v in videos:                   # music videos go with the release their song is on
            parts = v.split("/")
            if len(parts) < 3 or not (parts[-2] == library_sorter.VIDEOS or library_sorter.is_half(parts[-2], parts[-3])):
                continue
            key = mine.get((simple(parts[0]), organizer.title_key(parts[-1].rpartition(".")[0])))
            if not key:
                continue
            if then.labelled and whole[key]:
                name = library_sorter.release_name(whole[key].name)
                folder = whole[key] / library_sorter.safe_name(name + library_sorter.VIDEO_LABEL)
            else:
                folder = then.root / parts[0] / library_sorter.VIDEOS
            new = folder.relative_to(then.root).as_posix() + "/" + parts[-1]
            if new.casefold() not in taken:
                taken.add(new.casefold())
                rows.append({"id": v, "file": v, "to": new})
        safe, placed = self.leave({r["file"] for r in rows})
        kept = [r for r in rows if r["file"] not in safe and r["file"] not in placed]
        return kept, clash, stay + len(rows) - len(kept), unsure

    @staticmethod
    def _twice(songs, out):
        names = collections.defaultdict(list)
        for s in songs:
            first = min(organizer.artist_keys([s["artist"]]) or {""}, key=len)
            names[(organizer.title_key(s["title"]), first)].append(s)
        for group in names.values():
            while group:
                first, rest = group[0], group[1:]
                same = [s for s in rest if s["seconds"] and first["seconds"] and abs(s["seconds"] - first["seconds"]) <= 3]
                if same:
                    out.append({"id": first["file"], "file": first["file"], "to": "\n".join(s["file"] for s in same), "why": ""})
                group = [s for s in rest if s not in same]

    # ---- changing --------------------------------------------------------------
    def apply(self, which, ids=None, find=""):
        if which not in CAN:
            return False, "Choose what to change first."
        rows = [(which, r) for r in self._found(which, "" if ids else find) if ids is None or r["id"] in ids]
        return self._apply_rows(rows)

    def picked(self, picks, limit=0):
        """[(which, row)] for {which: the ids, or None for all of it}; only the first `limit` songs."""
        rows, files = [], []
        for which in CAN[:3] + TAGGED:
            if which in picks:
                rows += [(which, r) for r in self._found(which) if picks[which] is None or r["id"] in picks[which]]
        if limit:
            seen = collections.Counter(r["file"] for _, r in rows)
            first = {}
            for which, r in rows:                  # something of each kind, if it can be
                first.setdefault(which, r["file"])
            files = list(dict.fromkeys(list(first.values()) + [f for f, _ in seen.most_common()]))[:limit]
            rows = [x for x in rows if x[1]["file"] in files]
        return rows

    def apply_many(self, picks, limit=0):
        """Several kinds of changes at once; each song is only changed the one time."""
        return self._apply_rows(self.picked(picks, limit))

    def preview_of(self, picks, limit=0):
        """What apply_many would do, without doing any of it."""
        rows = self.picked(picks, limit)
        files = {r["file"] for _, r in rows}
        goes = [(r["file"].rpartition("/")[0], r["to"].rpartition("/")[0]) for w, r in rows if w == "place"]
        root, counts = Path(self.library()), collections.Counter(w for w, _ in rows)
        fresh = sorted({b for _, b in goes if b and not (root / b).is_dir()})
        samples = {}
        for which, r in rows:
            if len(samples.setdefault(which, [])) < (50 if limit else 6):
                samples[which].append({"file": r["file"], "was": r.get("was") or "", "to": r["to"]})
        return {"songs": len(files), "changes": len(rows), "counts": dict(counts), "samples": samples, "folders": len(fresh), "fresh": fresh[:8]}

    def _apply_rows(self, rows):
        if not rows:
            return False, "Tick the songs you want to change first."
        safe, _ = self.leave({r["file"] for _, r in rows})
        rows = [x for x in rows if x[1]["file"] not in safe]
        if not rows:
            return False, "Your rules say to leave those alone. You can change them under Organize, Assistant."
        n = len({r["file"] for _, r in rows})
        why = self.busy_why() if n > FEW else ""
        if why:
            return False, why
        return self._begin("Changing %s…" % library_sorter.songs(n), self._apply, rows)

    def _apply(self, rows):
        root = Path(self.root)
        if root != Path(self.library()) or not root.is_dir():
            raise organizer._Plain("The music folder changed since the scan. Click Scan again first.")
        merged, mine = {}, collections.defaultdict(list)
        for which, r in rows:                      # everything about one song in one go
            w = merged.setdefault(r["file"], {"file": r["file"]})
            mine[r["file"]].append((which, r))
            if which == "title":
                w.update(was=r["was"], title=r["to"])
            elif which in TAGGED:
                w.setdefault("tags", {}).update(r["tags"])
            else:
                w["to"] = r["to"]
        work = list(merged.values())
        rows, which = [r for _, r in rows], rows[0][0]
        before = [mine[w["file"]] for w in work]
        _, stuck = self._change(root, work)
        gone = collections.defaultdict(set)
        for group in before:
            for kind, r in group:
                gone[kind].add(r["id"])
        with self.lock:
            for kind, ids in gone.items():
                self.lists[kind] = [r for r in self.lists.get(kind) or [] if r["id"] not in ids]
            self.lists["clash"] = [dict(before[i][0][1], why=why) for i, why in stuck] + self.lists.get("clash", [])
            if which == "structure" and self.preview:
                self.preview = dict(self.preview, move=len(self.lists[which]), sample=_sample(self.lists[which]),
                                    stay=self.preview["stay"] + len(rows) - len(stuck))

    def make(self, work, doing="Changing"):
        """Make changes you've said yes to: [{"file", "to", "tags": {...}, "cover": a picture}]. They can be undone."""
        why = self.busy_why() if len(work) > FEW else ""
        if why:
            return False, why
        if not work:
            return False, "Choose some songs first."
        if len(work) > 1:                          # many at once keep to your rules; one song is your own choice
            safe, _ = self.leave({w["file"] for w in work})
            work = [w for w in work if w["file"] not in safe]
            if not work:
                return False, "Your rules say to leave those alone. You can change them under Organize, Assistant."
        root = Path(self.library())
        for w in work:                             # nothing goes from one music folder to another
            if w.get("to") and places.split(w["to"])[0] != places.split(w["file"])[0]:
                w["to"] = ""
        work = [w for w in work if any(w.get(k) for k in ("to", "tags", "cover", "title"))]
        if not work:
            return False, "That's in one of your other music folders. Songs stay where they are in there; only the main folder is sorted."
        return self._begin("%s %s…" % (doing, library_sorter.songs(len(work))), self._change, root, work)

    def _change(self, root, work):
        """Make the changes. Returns (what was done, [(which one, why it couldn't be)])."""
        if not root.is_dir():
            raise organizer._Plain("Your music library folder (%s) can't be found. Plug in its drive first." % root)
        done, stuck, kept = [], [], 0
        rounds = self._rounds()
        rounds.append({"when": time.strftime("%Y-%m-%d %H:%M"), "root": str(root), "changes": done})
        try:
            for i, w in enumerate(work):
                if self.stopping:
                    break
                try:
                    self._one(root, w, done)
                except (OSError, ValueError) as exc:
                    stuck.append((i, library_sorter.plain_reason(exc).capitalize() if isinstance(exc, OSError) else str(exc)))
                if i % 25 == 24:
                    self._keep(root, rounds, _pairs(done[kept:]))
                    kept = len(done)
                    self._say("Changed %d of %s…" % (i + 1 - len(stuck), library_sorter.songs(len(work))))
            _bring_along(root, done)
        finally:
            self._keep(root, rounds, _pairs(done[kept:]))
        pairs = _pairs(done)
        if pairs:
            self.moved({})
        self.show_did(done, stuck=[(work[i]["file"], why) for i, why in stuck])
        moved, n = dict(pairs), len(work) - len(stuck)
        with self.lock:
            self.told = "%s changed." % library_sorter.songs(n) + (
                " %d couldn't be: %s." % (len(stuck), stuck[0][1].rstrip(".")) if stuck else "") + (
                " You can undo this." if done else "")
            for key, rows_ in self.lists.items():      # the other lists go by the new names now
                for r in rows_:
                    if key != "clash" and r["file"] in moved:
                        old, r["file"] = r["file"], moved[r["file"]]
                        if r["id"] != old and r["id"].endswith(old):      # "tag:" and the like
                            r["id"] = r["id"][:-len(old)] + r["file"]
        self.after({}, {moved.get(c["file"], c["file"]) for c in done if "file" in c})
        return done, stuck

    @tagger.alone
    def _one(self, root, w, done):
        """One song's changes, each written down so it can be undone."""
        file = w["file"]
        _allowed(root, file)
        if "title" in w:
            _set_title(places.at(root, file), w["was"], w["title"])
            done.append({"file": file, "was": w["was"], "now": w["title"]})
        if w.get("tags"):
            before = tagger.write(places.at(root, file), w["tags"])
            now = {f: str(v).strip() for f, v in w["tags"].items()}
            if any(before[f].strip() != now[f] for f in before):
                done.append({"file": file, "tags_was": before, "tags_now": now})
        if w.get("cover"):
            before = tagger.set_cover(places.at(root, file), w["cover"])
            done.append({"file": file, "cover_was": self._keep_picture(before) if before else ""})
        if w.get("to") and w["to"] != file:
            _allowed(root, w["to"])
            _rename(root, file, w["to"])
            done.append({"from": file, "to": w["to"]})
            for ext in (".lrc", ".txt"):           # its words go with it
                old, new = os.path.splitext(file)[0] + ext, os.path.splitext(w["to"])[0] + ext
                if (places.at(root, old)).is_file():
                    try:
                        _rename(root, old, new)
                        done.append({"from": old, "to": new, "side": True})
                    except (OSError, ValueError):
                        pass

    def _keep_picture(self, data):
        """The cover a song had, kept so it can be put back."""
        folder = self.store.with_name("kept_covers")
        name = hashlib.sha1(data).hexdigest() + ".img"
        folder.mkdir(exist_ok=True)
        if not (folder / name).exists():
            (folder / name).write_bytes(data)
        return name

    def _remember(self, rounds):
        rounds = [r for r in rounds if r["changes"]][-KEPT_ROUNDS:]
        organizer.Organizer._write(self.store, rounds)
        with self.lock:
            self._undo = _count(rounds)

    def _keep(self, root, rounds, pairs):
        """The undo list and what goes by the songs' names are saved together, every few songs: when the app is cut off,
        neither is far behind."""
        self._remember(rounds)
        self._follow(root, pairs)

    def _follow(self, root, pairs):
        """What's known about a song stays with it under its new name."""
        if not pairs:
            return
        cache = self._cache(root)
        for old, new in pairs:
            if old in cache:
                cache[new] = cache.pop(old)
        self._keep_cache(root, cache)
        self.moved(dict(pairs), more=True)
        self.after(dict(pairs), set())

    def rounds(self):
        """The changes that can be undone, the latest first."""
        out = []
        for i, r in enumerate(reversed(self._rounds())):
            kinds, names = collections.Counter(), []
            for c in r.get("changes") or []:
                if c.get("side"):
                    continue
                kind = ("moved" if c["from"].rpartition("/")[0] != c["to"].rpartition("/")[0] else "named") if "from" in c else "covers" if "cover_was" in c else "details"
                kinds[kind] += 1
                name = (c.get("to") or c.get("file") or "").rpartition("/")[2]
                if name not in names and len(names) < 4:
                    names.append(name)
            out.append({"n": i + 1, "when": r.get("when") or "", "songs": _count([r]), "kinds": dict(kinds), "names": names})
        return out

    def undo_many(self, n):
        """Undo the last few rounds, one after the other."""
        rounds = self._rounds()
        n = max(1, min(n, len(rounds)))
        why = self.busy_why() if sum(_count([r]) for r in rounds[-n:]) > FEW else ""
        if why or not rounds:
            return False, why or "There's nothing to undo."
        return self._begin("Undoing…", self._undo_some, n)

    def _undo_some(self, n):
        total = 0
        for _ in range(n):
            rounds = self._rounds()
            if not rounds:
                break
            total += _count(rounds)
            self._undo_last()
            if len(self._rounds()) >= len(rounds):     # some of it couldn't be: stop here
                return
        if n > 1:
            with self.lock:
                self.told = "%s put back." % library_sorter.songs(total)

    def undo(self):
        why = self.busy_why() if self.undo_count() > FEW else ""
        if why:
            return False, why
        if not self.undo_count():
            return False, "There's nothing to undo."
        return self._begin("Undoing…", self._undo_last)

    def _undo_last(self):
        rounds = self._rounds()
        last = rounds[-1]
        root, left, back, fine, kept, steps = Path(last["root"]), [], [], [], 0, last["changes"]
        later, held, changed, waits = False, [], [], {}    # the app closes; in use by another program; anything else; old names not back yet
        gone = set()                               # old names of songs that aren't there any more
        if not root.is_dir():
            raise organizer._Plain("The music library folder (%s) can't be found. Plug in its drive first." % root)
        files = set()
        for i, c in enumerate(reversed(steps)):
            if i % 25 == 24:
                last["changes"] = steps[:len(steps) - i] + left[::-1]
                self._keep(root, rounds, [b for b in back[kept:] if b])
                kept = len(back)
            if self.stopping:                      # the app is closing: the rest can be undone the next time
                left.append(c)
                later = True
                continue
            if c.get("file") in waits:             # its own name isn't back, so whatever has that name now is another song
                left.append(c)
                waits[c["file"]].append(c)
                continue
            if c.get("file") in gone:              # the same, but its song isn't there any more
                left.append(c)
                changed.append(c)
                continue
            try:
                if "file" in c:
                    files.add(c["file"])
                if "tags_was" in c:
                    now = tagger.read(places.at(root, c["file"]))
                    if any(now[f] != c["tags_now"][f].strip() for f in c["tags_now"]):
                        raise ValueError("It was changed again since")
                    tagger.write(places.at(root, c["file"]), c["tags_was"])
                    back.append(None)
                elif "cover_was" in c:
                    picture = self.store.with_name("kept_covers") / c["cover_was"] if c["cover_was"] else None
                    tagger.set_cover(places.at(root, c["file"]), picture.read_bytes() if picture else None)
                    back.append(None)
                elif "from" in c:
                    _rename(root, c["to"], c["from"])
                    back.append((c["to"], c["from"]))
                else:
                    _set_title(places.at(root, c["file"]), c["now"], c["was"])
                    back.append(None)
                fine.append(c)
            except (OSError, ValueError) as exc:
                left.append(c)
                why = held if isinstance(exc, PermissionError) else changed
                why.append(c)
                if "from" in c and (places.at(root, c["to"])).exists():
                    waits[c["from"]] = why
                elif "from" in c:
                    gone.add(c["from"])
        # what's still there can be tried again; songs that have since gone can't, unless it's the whole drive that went.
        # The other steps of a song go by its old name: they wait with it, or go with it.
        names = {c["from"] for c in left if "from" in c and (places.at(root, c["to"])).exists()}
        gone = {c["from"] for c in left if "from" in c} - names
        last["changes"] = [c for c in reversed(left) if c.get("file") in names or c.get("file") not in gone and (places.at(root, c.get("to", c.get("file")))).exists()]
        unplugged = not root.is_dir()
        if unplugged:
            last["changes"] = left[::-1]
        self._keep(root, rounds, [b for b in back[kept:] if b])
        self.show_did(fine, back=True)
        _tidy_folders(root, {b[0].rpartition("/")[0] for b in back if b})
        moved = {b[0]: b[1] for b in back if b}
        if moved:
            self.moved({})
        said = "%s put back." % library_sorter.songs(_count([{"changes": fine}]))
        if later and not unplugged:
            said += " Nightsung is closing. Undo again the next time to put the rest back."
        for some, why in ([(left, "your music folder can't be found any more. Plug in its drive and undo again.")] if unplugged else
                          [(held, "another program is using them. Close it and undo again."),
                           (changed, "they were moved or changed since.")]):
            if some:
                said += " %d couldn't be, because %s" % (len({c.get("from") or c["file"] for c in some}), why)
        with self.lock:
            self.lists, self.checked, self.preview = {}, 0, None
            self.told = said
        self.after({}, {moved.get(f, f) for f in files})


def _videos(root):
    """The music videos in a library, by where they are."""
    out = []
    for base, dirs, files in os.walk(root):
        if Path(base) == Path(root):
            dirs[:] = [d for d in dirs if not library_sorter.skip_top_folder(d)]
        dirs[:] = [d for d in dirs if d.strip().casefold() != "unreleased"]
        out += [(Path(base) / f).relative_to(root).as_posix() for f in files
                if os.path.splitext(f)[1].lower() in (".mp4", ".m4v", ".webm", ".mov", ".mkv")]
    return out


def _same_words(a, b):
    """Does the file's name `b` only differ from `a` in characters Windows doesn't allow?"""
    a, b = a.replace("’", "'"), b.replace("’", "'")
    if a == b or "_" not in b:
        return a == b
    plain = lambda t: re.sub(r"\s+", " ", re.sub(r"(?<=\w)-(?=\s)", "", t.replace("_", ""))).strip()
    return plain(a) == plain(b)


def tidy_artist(name, folder=""):
    """"Ann - Topic" -> "Ann"; "AnnLeeVEVO" -> "Ann Lee"."""
    better = re.sub(r"\s+-\s+Topic$", "", name, flags=re.I).strip()
    m = re.fullmatch(r"(\w+?)\s?VEVO", better)
    if m:
        better = folder if folder and simple(folder) == simple(m.group(1)) else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", m.group(1))
    return re.sub(r"\s+", " ", better).strip() or name


def tidy_album(name):
    """"Blue - Single" -> "Blue"; "Blue [Explicit]" -> "Blue"."""
    better = name
    for _ in range(2):
        better = re.sub(r"\s+-\s+(?:Single|EP)$|\s*[(\[](?:Explicit|Clean)(?: Version)?[)\]]$", "", better, flags=re.I).strip()
    return better or name


def _pairs(steps):
    """(old name, new name) of every file that moved."""
    return [(c["from"], c["to"]) for c in steps if "from" in c]


def _count(rounds):
    """How many songs the last change touched."""
    return len({c.get("to") or c.get("file") for c in rounds[-1]["changes"] if not c.get("side")}) if rounds else 0


def _allowed(root, file):
    """Stops at anything that must never be touched."""
    parts = file.split("/")
    if "unreleased" in (p.strip().casefold() for p in parts[:-1]):
        raise ValueError("It's in an Unreleased folder, which is never touched")
    if not library_sorter.inside(file) or places.home(root, file).resolve() not in places.at(root, file).resolve().parents:
        raise ValueError("That's outside your library")


def _sample(rows, most=12):
    """A few songs that show what would change: whole releases, from different artists."""
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r["file"].rpartition("/")[0]].append(r)
    out, seen = [], set()
    for folder, group in sorted(groups.items(), key=lambda g: (-min(len(g[1]), 3), g[0].casefold())):
        artist = folder.split("/")[0]
        if artist not in seen and len(out) < most:
            seen.add(artist)
            for other in [folder] + [f for f in groups if f != folder and f.split("/")[0] == artist][:1]:
                out += groups[other][:2]
    return [{"file": r["file"], "to": r["to"]} for r in out[:most]]


def _bring_along(root, done):
    """A moved release's pictures and notes go with it, and folders left empty are removed."""
    went = collections.defaultdict(set)
    for c in done:
        if "from" in c:
            went[c["from"].rpartition("/")[0]].add(c["to"].rpartition("/")[0])
    for old, new in went.items():
        if len(new) != 1 or not old or old in new:
            continue
        if library_sorter.is_video_home(old.split("/")[0]) or library_sorter.same_key(old.rpartition("/")[2]) == library_sorter.same_key(library_sorter.VIDEOS):
            continue                       # what's left there is somebody else's
        here = [e for e in library_sorter._entries(places.at(root, old))]
        if any(e.is_dir() or library_sorter.is_audio(Path(e.name)) for e in here):
            continue
        for e in here:
            if e.name.casefold() in ("desktop.ini", "thumbs.db", ".ds_store"):
                continue
            a, b = "%s/%s" % (old, e.name), "%s/%s" % (next(iter(new)), e.name)
            try:
                _rename(root, a, b.lstrip("/"))
                done.append({"from": a, "to": b.lstrip("/"), "side": True})
            except (OSError, ValueError):
                pass
    _tidy_folders(root, set(went))


def _tidy_folders(root, folders):
    """Remove folders that are completely empty now. Windows refuses if anything is in one."""
    for folder in sorted(folders, key=len, reverse=True):
        parts = folder.split("/") if folder else []
        while parts:
            try:
                os.rmdir(Path(root, *parts))
            except OSError:
                break
            parts.pop()


def _rename(root, old, new):
    """Rename or move one song inside the library. Never replaces anything."""
    if places.split(old)[0] != places.split(new)[0]:
        raise ValueError("Songs don't go from one music folder to another")
    root, old, new = places.home(root, old).resolve(), places.bare(old), places.bare(new)
    src, dst = places.at(root, old), root / new
    if not library_sorter.inside(old) or not library_sorter.inside(new) or root not in dst.resolve().parents:
        raise ValueError("That would put it outside your library")
    if len(str(dst)) > library_sorter.MAX_PATH:
        raise ValueError("The folder and song names together are too long for Windows")
    if os.path.lexists(dst) and not (src.exists() and os.path.samefile(src, dst)):
        raise FileExistsError(str(dst))
    library_sorter.Library._make_folder(dst.parent)
    os.rename(src, dst)


@tagger.alone
def _set_title(path, was, new):
    """Change the title kept inside a song file, if it's still what the scan saw."""
    import mutagen
    found = mutagen.File(str(path))
    tags = getattr(found, "tags", None)
    if not tags:
        raise ValueError("The file has no title inside to change")
    key = next((k for k in ("TIT2", "\xa9nam", "title", "Title") if k in tags), None)
    if key is None:
        raise ValueError("The file has no title inside to change")
    now = getattr(tags[key], "text", None) or tags[key]
    now = str(now[0] if isinstance(now, (list, tuple)) else now).strip()
    if now != was:
        raise ValueError("Its title changed since the scan")
    if key == "TIT2":
        tags[key].text = [new]
    else:
        tags[key] = [new]
    tagger.save(found, path)
