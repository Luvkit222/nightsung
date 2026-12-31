"""The newest parts, mixed into Extras: overnight mode, stuck songs, playlists that build
themselves, the backup, your phone, your music story, Review later and file types.
"""

import collections
import json
import os
import re
import threading
import time
import traceback
from pathlib import Path

import backup
import folders
import incoming
import library_sorter
import organizer
import assistant
import overnight
import phone
import qr
import plays
import rules
import smart
import songbook
import twins
import wrapped

WANTED = (".mp3", ".m4a", ".mp4", ".wav")        # the kinds of file you like your songs to be
FOUR = (".m4a", ".mp4")


class Latest:
    def start_latest(self):
        app = self.app
        owned = lambda: app._owned(Path(app.settings.get("save_folder") or "."))
        self.plays = plays.Plays(self.folder, self.lock)
        self.selflists = plays.SelfLists(self.folder, self.book, self.plays, self._library)
        self.wrapped = wrapped.Wrapped(self.folder, self.lock, self.plays, self.songs, lambda: app.pick("file", str(Path.home() / "Downloads")))
        self.stuck = incoming.Stuck(app, owned, self._idle)
        self.backup = backup.Backup(self.folder, self.lock, self.changed, self.book.library)
        self.phone = phone.Phone(self.folder, self.lock, self.changed, self.book, self.plays)
        self.night = overnight.Night(self)
        kept = organizer.Organizer._load(self.folder / "assistant.json")
        self.rules = rules.Rules(kept.get("rules") or [], lambda: self.assistant._bump())
        self.assistant = assistant.Assistant(self, self.rules)
        self.cleanup.leave = self._leave
        threading.Thread(target=self._clock, daemon=True).start()
        self.later_file = self.folder / "later.json"
        self.later = [r for r in organizer.Organizer._load(self.later_file).get("songs") or [] if isinstance(r, dict) and r.get("file")]
        self.smart.hear = self._hear
        self.smart.set_aside = self._set_aside
        self.untidy, self.tidied = False, ""     # folders may be empty now; the day they were last looked at

    def _leave(self, files):
        """What the tidying leaves alone: (an artist's you said never to touch, where one of your rules put it)."""
        if not self.rules.rows:
            return set(), set()
        songs = self.songs()
        safe = self.rules.protected(songs)
        return {f for f in files if safe(f)}, self.rules.placed(songs)

    def _clock(self):
        """The assistant's alarm clock."""
        beat = 0
        while not self.closing:
            time.sleep(1)
            beat += 1
            if beat % 15 == 0:
                try:
                    self.assistant.tick()
                except Exception:
                    traceback.print_exc()

    @property
    def stays(self):
        """Keep going after the window is closed."""
        return self.app.option("stay_open") and (self.assistant.schedule["on"] or self.phone.on)

    def latest_snapshot(self):
        return {"night": self.night.snapshot(), "backup": self.backup.snapshot(), "phone": self.phone.snapshot(),
                "later": [r["file"] for r in self.later]}

    def latest_follow(self, moved):
        if not moved:
            return
        self.plays.follow(moved)
        with self.lock:
            for r in self.later:
                r["file"] = moved.get(r["file"], r["file"])
        self._save_later()
        self.untidy = True

    def latest_close(self):
        self.night.stop()
        self.backup.stop()
        self.phone.stop()

    @property
    def latest_busy(self):
        """Something is going on that the app stays open for, in a few words; or ""."""
        return (("working through the night's jobs" if self.night.kind == "night" else "busy with your assistant's jobs") if self.night.busy else "copying your backup" if self.backup.busy
                else "playing music on your phone" if self.phone.active else "splitting a song into its parts" if self.studio.state["status"] != "idle" else "")

    def look_after(self):
        """Now and then, when nothing is downloading."""
        self.selflists.by_itself()
        self.backup.by_itself()
        self.assistant.look_after()
        due = self.app.failed.due()
        if due and not self.night.busy and self.app.option("auto_retry"):
            self.app.fix_failed(set(due), "fix")
        today = time.strftime("%Y-%m-%d")
        if self.untidy or self.tidied != today:
            self.untidy = False
            if self.tidied != today and self.app.option("type_folders"):
                self._make_types()
            self.tidied = today
            self.sweep_empty()

    # ---- folders ---------------------------------------------------------------------
    def sweep_empty(self, asked=False):
        """Remove the folders with nothing in them. How many."""
        root = Path(self.book.library())
        if not (asked or self.app.option("empty_folders")) or not root.is_dir() or self.cleanup.busy:
            return 0
        return folders.sweep(root, self.app.option("type_folders"), lambda: self.closing)

    def _make_types(self):
        library = library_sorter.Library(self.book.library(), options=self.app.library_options())
        with self.lock:
            files = [s["file"] for s in self.book.songs if not s["review"]]
        return folders.add_types(library, files)

    def do_tidy_empty(self, data):
        n = self.sweep_empty(asked=True)
        return {"message": "%d empty folder%s removed." % (n, "" if n == 1 else "s") if n else "There are no empty folders.", "n": n}

    def do_tidy_types(self, data):
        self._library()
        n = self._make_types()
        return {"message": "%d folder%s made." % (n, "" if n == 1 else "s") if n else "Every artist has its Albums, EPs and Singles folders already."
                if folders.is_types(library_sorter.Library(self.book.library(), options=self.app.library_options())) else
                "Your folder layout doesn't use Albums, EPs and Singles. Choose one that does under Folder layout."}

    def do_stray(self, data):
        """Music videos and songs that aren't with their artist."""
        self._library()
        library = library_sorter.Library(self.book.library(), release_type=lambda a, r: None, options=self.app.library_options())
        with self.lock:
            songs = list(self.book.songs)
        owned = self.app._owned(library.root)
        rows = folders.stray(library, songs, lambda s: owned.find(s) or "", folders.media(library.root, lambda: self.closing),
                             self.app.library_options()["tidy"], self.app.option("name_style"))
        self.strays = {r["id"]: r for r in rows}
        return {"rows": rows[:3000], "total": len(rows)}

    def do_stray_fix(self, data):
        ids, known = self._ids(data) or set(), getattr(self, "strays", {})
        rows = [known[i] for i in ids if i in known and known[i]["to"]]
        if not rows:
            return False, "Tick something first."
        return self.cleanup.make([{"file": r["file"], "to": r["to"]} for r in rows], "Moving")

    # ---- overnight -----------------------------------------------------------------------
    def do_night(self, data):
        return {"rows": self.night.rows(), "left": len(self._can_get()), "state": self.night.snapshot()}

    def do_night_choose(self, data):
        self.night.choose(data.get("jobs"), data.get("batch"), data.get("fill"))

    def do_night_start(self, data):
        self.night.choose(data.get("jobs"), data.get("batch"), data.get("fill"))
        return self.night.start()

    def do_night_stop(self, data):
        self.night.stop()

    def do_night_seen(self, data):
        with self.lock:
            if not self.night.busy:
                self.night.report = {}
        self.night.save()
        self.changed()

    # ---- the assistant -----------------------------------------------------------------------
    def do_assist(self, data):
        return self.assistant.page()

    def do_assist_say(self, data):
        return self.assistant.say(str(data.get("text") or ""))

    def do_assist_seen(self, data):
        self.assistant.looked()

    def do_assist_forget(self, data):
        self.assistant.forget()

    def do_assist_yes(self, data):
        return self.assistant.settle(data.get("id"), data.get("yes") is True, self._ids(data))

    def do_assist_undo(self, data):
        return self.cleanup.undo()

    def do_assist_stop(self, data):
        self.night.stop()

    def do_assist_run(self, data):
        ok, why = self.assistant.run_jobs(["rules"] + self.assistant.schedule["jobs"], "routine")
        return ok, "Started. The report comes here when it's done." if ok else why

    def do_assist_schedule(self, data):
        return {"message": self.assistant.choose(data)}

    def do_rules_add(self, data):
        r, why = self.rules.add(data)
        return bool(r), why

    def do_rules_edit(self, data):
        r, why = self.rules.edit(str(data.get("id") or ""), data)
        return bool(r), why

    def do_rules_remove(self, data):
        self.rules.remove(str(data.get("id") or ""))

    # ---- the rest of your Spotify songs ------------------------------------------------------
    def _can_get(self):
        failing = {s["id"] for s in self.app.failed.pick()}
        return [s for s in self.app.organizer.missing() if s["id"] not in failing]

    def most_wanted(self, n):
        failing = {s["id"] for s in self.app.failed.pick()}
        with self.lock:
            failing |= {s["id"] for it in self.app.queue if it["status"] in ("waiting", "downloading") for s in it["songs"]}
        missing = [s for s in self.app.organizer.missing() if not self.rules.skips((s.get("artists") or [""])[0])]
        return overnight.most_wanted(missing, self.app.organizer.songs or [], failing, n)

    def do_batch(self, data):
        """What the next batch would be."""
        n = data.get("n") if data.get("n") in overnight.BATCHES else 25
        songs = self.most_wanted(n)
        who = collections.Counter((s.get("artists") or [""])[0] for s in songs)
        return {"songs": [{"title": s["title"], "artist": ", ".join(s.get("artists") or [])} for s in songs],
                "artists": [{"name": a, "n": k} for a, k in who.most_common(6)], "left": len(self._can_get()),
                "failed": len(self.app.organizer.missing()) - len(self._can_get())}

    def do_batch_get(self, data):
        n = data.get("n") if data.get("n") in overnight.BATCHES else 25
        return self.app.add_songs(self.most_wanted(n), "Most-wanted missing songs", "Nothing is missing that isn't in the queue already.")

    # ---- stuck songs ------------------------------------------------------------------------
    @staticmethod
    def _edits(data):
        edits = data.get("edits") if isinstance(data.get("edits"), dict) else {}
        return {str(k): v for k, v in edits.items() if isinstance(v, dict)}

    def do_stuck(self, data):
        if not Path(self.book.library()).is_dir():
            return {"rows": [], "unfinished": []}
        return {"rows": self.stuck.rows(self._edits(data)), "unfinished": self.stuck.unfinished() if self._idle() else []}

    def do_stuck_file(self, data):
        work = self.stuck.work(self._ids(data) or set(), self._edits(data))
        if not work:
            return False, "Tick a song that has a place to go first."
        return self.cleanup.make(work, "Filing")

    def do_stuck_bin(self, data):
        known = {r["id"] for r in self.stuck.rows()} | {r["id"] for r in (self.stuck.unfinished() if self._idle() else [])}
        return self._bin([i for i in self._ids(data) or () if i in known])

    def do_stuck_again(self, data):
        """Download half-finished songs again, from the start."""
        wanted = {r["song"] for r in self.stuck.unfinished() if r["song"] and r["id"] in (self._ids(data) or set()) and not r["have"]}
        songs = {s["id"]: s for s in self.app.organizer.songs or [] if s["id"] in wanted}
        return self.app.add_songs(list(songs.values()), "Unfinished songs", "Tick a song I know the name of first.")

    # ---- playlists that build themselves --------------------------------------------------------
    def do_selflists(self, data):
        songs = self._library()
        return {"rows": self.selflists.rows(), "moods": sum(1 for s in songs if s["mood"]), "songs": len(songs), "plays": len(self.plays.rows),
                "choices": list(smart.MOODS)}

    def do_selflists_on(self, data):
        n, problem = self.selflists.make(str(data.get("id") or ""))
        return bool(n), "Made, with %s. It changes by itself every day." % library_sorter.songs(n) if n and not problem else problem

    def do_selflists_off(self, data):
        self.selflists.off(str(data.get("id") or ""))
        return {"message": "It won't change by itself any more. The playlist stays."}

    def do_selflists_add(self, data):
        name = str(data.get("name") or "").strip()
        moods = [m for m in data.get("moods") or [] if m in smart.MOODS]
        genre = str(data.get("genre") or "").strip()
        if not name:
            return False, "Give it a name first."
        key = self.selflists.add(name, moods, genre, data.get("unheard") is True)
        n, problem = self.selflists.make(key)
        if not n:
            self.selflists.remove(key)
            return False, problem
        return True, "“%s” is made, with %s. It changes by itself every day." % (name, library_sorter.songs(n))

    def do_selflists_remove(self, data):
        self.selflists.remove(str(data.get("id") or ""))

    # ---- the backup --------------------------------------------------------------------------------
    def do_backup_choose(self, data):
        picked, why = self.app.pick("backup", self.backup.to)
        return self._backup_to(picked) if picked else (False, why)

    def _backup_to(self, picked):
        home, to = Path(self.book.library()).resolve(), Path(picked).resolve()
        if to == home or home in to.parents:
            return False, "Choose a folder outside your music folder, best on another drive."
        if to.name.casefold() != "music backup":
            to = to / "Music backup"
        try:
            to.mkdir(exist_ok=True)
        except OSError as exc:
            return False, "I can't make a folder there: %s." % library_sorter.plain_reason(exc)
        why = self.backup.choose(str(to))
        return not why, why or ("It's on the same drive as your music, so it won't help if that drive breaks." if self.backup.same_drive() else "")

    def do_backup_start(self, data):
        return self.backup.start()

    def do_backup_stop(self, data):
        self.backup.stop()

    def do_backup_daily(self, data):
        self.backup.daily = data.get("on") is True
        self.backup.save()
        self.changed()

    # ---- your phone ----------------------------------------------------------------------------------
    def do_phone_on(self, data):
        self._library()
        ok, why = self.phone.start(by_hand=True)
        if ok:
            self.app.choose({"phone": True})
        return ok, why

    do_phone_here = do_phone_on         # on a network it isn't used on yet

    def do_phone_off(self, data):
        self.phone.forget_network()
        self.phone.stop()
        self.app.choose({"phone": False})

    def do_phone_code(self, data):
        wrong = self.phone.new_code()
        return {"message": "Every phone is signed out. " + (wrong or "To use one again, point its camera at the square.")}

    def do_phone_qr(self, data):
        if not self.phone.on:
            return False, "Switch it on first."
        address = self.phone.ticket()
        side, path = qr.svg(address)
        return {"side": side, "path": path}

    # ---- what you listen to -----------------------------------------------------------------------------
    def do_plays_playing(self, data):
        file = str(data.get("file") or "")
        song = self.book.find(file) if file else None
        self.plays.playing({k: song[k] for k in ("file", "title", "artist", "seconds")} if song else None)

    def do_story(self, data):
        with self.lock:
            here = {s["file"] for s in self.book.songs}
        return self.plays.story(str(data.get("month") or ""), here)

    def do_wrapped(self, data):
        return self.wrapped.make(str(data.get("which") or ""))

    def do_wrapped_choices(self, data):
        return self.wrapped.choices()

    def do_wrapped_bring(self, data):
        return self.wrapped.bring()

    def do_wrapped_forget(self, data):
        self.wrapped.spotify.forget()
        return {"message": "Your Spotify history is out of Nightsung again. The file from Spotify is still where it was."}

    # ---- things to look at later ---------------------------------------------------------------------------
    def _save_later(self):
        with self.lock:
            rows = [dict(r) for r in self.later]
        organizer.Organizer._write(self.later_file, {"songs": rows})

    def _set_aside(self, files, why):
        """Songs a tool couldn't make sense of, for you to look at."""
        return self._later(files, why)

    def _later(self, files, why=""):
        with self.lock:
            have = {r["file"]: r for r in self.later}
            new = [f for f in dict.fromkeys(files) if f not in have]
            for f in files:
                if f in have and why:
                    have[f]["why"] = why
            self.later = [dict({"file": f, "when": int(time.time())}, **({"why": why} if why else {})) for f in new] + self.later
            del self.later[2000:]
        self._save_later()
        self.changed()
        return new

    def do_later_add(self, data):
        new = self._later([f for f in self._files(data) if self.book.path(f, video=True)])
        n = len(new)
        return {"message": "Put in To review, under Organize." if n == 1 else "%s put in To review, under Organize." % library_sorter.songs(n) if n
                else "That's in To review already."}

    def do_later_done(self, data):
        files = set(self._files(data))
        with self.lock:
            self.later = [r for r in self.later if r["file"] not in files]
        self._save_later()
        self.changed()

    def do_plays_counts(self, data):
        """How often each of these songs was played (for an artist's Popular songs)."""
        files = data.get("files")
        files = [str(f) for f in files[:20000]] if isinstance(files, list) else None
        return {"ok": True, "counts": self.plays.counts(files)}

    def do_later_list(self, data):
        rows = []
        with self.lock:
            later = list(self.later)
        for r in later:
            path = self.book.path(r["file"], video=True)
            s = self.book.find(r["file"]) or (self.smart._about(r["file"]) if path else None)
            rows.append({"file": r["file"], "when": r["when"], "here": bool(path), "why": r.get("why") or "", "title": s["title"] if s else smart.stem_of(r["file"]),
                         "artist": s["artist"] if s else "", "album": s["album"] if s else "", "seconds": s["seconds"] if s else 0,
                         "art": bool(s and s["art"]), "video": os.path.splitext(r["file"])[1].lower() in songbook.VIDEO})
        return {"rows": rows}

    # ---- what the web says a song is ------------------------------------------------------------------------
    def do_web_options(self, data):
        """What the music websites have that could be this file: the closest first."""
        file = str(data.get("file") or "")
        s = self.book.find(file) or (self.smart._about(file) if self.book.path(file, video=True) else None)
        if s is None:
            return False, "That song isn't there any more."
        said = smart.clean(smart.stem_of(file))
        asks = list(dict.fromkeys(q.strip()[:150] for q in (str(data.get("query") or ""), (s["artist"] + " " + s["title"]) if s["tagged"] else "", said) if q.strip()))
        path = self.smart.folder / ("find_web_%d.json" % (time.time() * 1000))
        path.write_text(json.dumps({"do": "match", "songs": [{"id": i, "query": q, "title": "", "artist": ""} for i, q in enumerate(asks)]}), encoding="utf-8")
        found = []

        def on_line(line):
            if line.startswith(smart.MARK):
                try:
                    found.extend(json.loads(line[len(smart.MARK):]).get("found") or [])
                except ValueError:
                    pass
        try:
            self.smart.run_program("songfinder.py", [str(path)], on_line)
        finally:
            path.unlink(missing_ok=True)
        rows, seen = [], set()
        for f in found:
            if not f.get("artists") or not f.get("title"):
                continue
            key = (organizer.simple(f["title"]), organizer.simple(f["artists"][0]))
            best = smart.judge(s, [f], str(data.get("query") or ""))
            sure = best[1] if best else 0
            if key in seen:
                for r in rows:
                    if r["key"] == key:
                        r["sure"] = max(r["sure"], sure)
                        r["sites"] = sorted(set(r["sites"]) | {f["source"]})
                continue
            seen.add(key)
            rows.append({"key": key, "title": f["title"], "artist": f["artists"][0], "artists": f["artists"][:4], "album": f.get("album") or "", "seconds": f.get("seconds") or 0,
                         "link": f.get("link") or "", "art": f.get("art") or "", "sites": [f["source"]], "sure": sure})
        rows.sort(key=lambda r: (-r["sure"], -len(r["sites"])))
        for r in rows:
            r.pop("key")
        return {"rows": rows[:8], "title": s["title"] or smart.stem_of(file), "artist": s["artist"], "seconds": s["seconds"], "query": asks[0] if asks else said}

    def do_web_use(self, data):
        """Give a song the name the web knows it by, and file it there. Clean up can undo it."""
        file = str(data.get("file") or "")
        s = self.book.find(file) or (self.smart._about(file) if self.book.path(file, video=True) else None)
        if s is None:
            return False, "That song isn't there any more."
        now = {k: re.sub(r"\s+", " ", str(data.get(k) or "")).strip()[:200] for k in ("title", "artist", "album")}
        if not now["title"] or not now["artist"]:
            return False, "Say the title and the artist first."
        if s["locked"]:
            return False, "Songs in an Unreleased folder are never changed."
        w = {"file": file}
        if self.book._editable(file):
            w["tags"] = dict({k: v for k, v in now.items() if v}, albumartist=now["artist"])
        to = self.smart.place(s, now)
        if to and to != file:
            w["to"] = to
        if len(w) == 1:
            return False, "This kind of file can't be changed."
        ok, msg = self.cleanup.make([w], "Sorting")
        if ok:
            with self.lock:
                self.later = [r for r in self.later if r["file"] != file]
            self._save_later()
            self.changed()
        return ok, msg

    # ---- what kind of file each song is ------------------------------------------------------------------------
    def _twin_index(self, songs):
        out = collections.defaultdict(list)
        for s in songs:
            for a in organizer.artist_keys([s["artist"], s["home"]]):
                out[(organizer.title_key(s["title"]), s["version"], a)].append(s)
        return out

    def _same_as(self, index, s):
        found = {}
        for a in organizer.artist_keys([s["artist"], s["home"]]):
            for o in index.get((organizer.title_key(s["title"]), s["version"], a), ()):
                if o["file"] != s["file"]:
                    found[o["file"]] = o
        return list(found.values())

    def do_types(self, data):
        """Songs you have as MPEG-4 and as something else too, music videos you have the song of, and odd kinds of file."""
        songs = [s for s in self._library() if not s["locked"]]
        root, ext = self.book.library(), lambda s: os.path.splitext(s["file"])[1].lower()
        index = self._twin_index(songs)
        counts, pairs, used, odd = collections.Counter(ext(s)[1:].upper() for s in songs), [], set(), []
        for s in songs:
            if ext(s) not in WANTED:
                odd.append(s)
            if s["file"] in used:
                continue
            group = [s] + [o for o in self._same_as(index, s) if o["file"] not in used]
            if len({ext(o) for o in group}) < 2 or not any(ext(o) in FOUR for o in group):
                continue
            used |= {o["file"] for o in group}
            rows = [twins.facts(root, o) for o in group]
            keep = twins.keeper(rows, "mp3")
            times = [r["seconds"] for r in rows if r["seconds"]]
            why = "" if not times or max(times) - min(times) <= 10 else "They aren't the same length, so listen first."
            pairs.append({"id": keep["file"], "title": keep["title"], "artist": keep["artist"], "why": why, "keep": keep["file"],
                          "saves": sum(r["size"] for r in rows) - keep["size"], "songs": sorted(rows, key=lambda r: r["file"] != keep["file"])})
        pairs.sort(key=lambda g: (bool(g["why"]), g["artist"].casefold(), g["title"].casefold()))
        videos = self._videos(songs)
        return {"counts": [[k, n] for k, n in counts.most_common()], "pairs": pairs[:600], "pairs_total": len(pairs), "videos": videos,
                "odd": [twins.facts(root, s) for s in odd[:400]], "odd_total": len(odd)}

    def _videos(self, songs):
        """Every music video: the song that goes with it, or "" when you only have the video."""
        names = collections.defaultdict(list)
        for s in songs:
            names[organizer.title_key(s["title"])].append(s)
        out = []
        for file in sorted({f for v in self.book.videos.values() for f, _ in v}):
            stem = songbook.OTHER_VIDEO.sub("", library_sorter.NUMBERED_RE.sub(r"\2", file.rpartition("/")[2].rpartition(".")[0]))
            stem = smart.clean(stem)
            before, dash, after = stem.partition(" - ")
            people = {library_sorter.simple(p) for p in file.split("/")[:-1]} | ({library_sorter.simple(before)} if dash else set())
            mate = next((s for t in (stem, after) if t for s in names.get(organizer.title_key(t), ())
                         if {library_sorter.simple(s["home"]), library_sorter.simple(s["artist"])} & people), None)
            artist = before if dash else file.split("/")[0] if not library_sorter.is_video_home(file.split("/")[0]) else ""
            out.append({"file": file, "title": after if dash else stem, "artist": mate["artist"] if mate else artist, "song": mate["file"] if mate else ""})
        return out

    def do_types_of(self, data):
        """Is there an MP3 of this one?"""
        file = str(data.get("file") or "")
        path = self.book.path(file, video=True)
        if path is None:
            return False, "That file isn't there any more. Click Refresh."
        songs = self._library()
        root = self.book.library()
        if path.suffix.lower() in songbook.VIDEO:
            row = next((v for v in self._videos(songs) if v["file"] == file), {"title": path.stem, "artist": "", "song": ""})
            found = [s for s in songs if s["file"] == row["song"]]
            song = {"title": row["title"], "artist": row["artist"], "seconds": 0}
        else:
            song = self._song(file)
            found = self._same_as(self._twin_index(songs), song)
            found += [s for s in songs if s["file"] not in {f["file"] for f in found} and s["file"] != file and s["artist"] and
                      organizer.base_key(s["title"]) == organizer.base_key(song["title"]) and
                      organizer.artist_keys([s["artist"]]) & organizer.artist_keys([song["artist"], song.get("home") or ""])]
        rows = [twins.facts(root, s) for s in found]
        rows.sort(key=lambda r: (r["type"] != "MP3", abs(r["seconds"] - (song["seconds"] or r["seconds"]))))
        return {"title": song["title"], "artist": song["artist"], "seconds": song["seconds"], "type": path.suffix[1:].upper(), "video": path.suffix.lower() in songbook.VIDEO,
                "rows": rows[:20], "mp3": any(r["type"] == "MP3" for r in rows)}

    # ---- what's sung, written down ------------------------------------------------------------------------------
    def _hear(self, path, seconds, started):
        if not self.sync_ready:
            return ""
        while self.sync["status"] != "idle" and not self.smart.stopping and not self.closing:     # one at a time: it's heavy work
            time.sleep(1)
        return self._engine_run({"do": "hear", "file": str(path), "seconds": seconds}, started).get("text") or ""

    def _engine_run(self, job, started):
        import json
        answer = {}

        def on_line(line):
            if line.startswith("@@SYNC@@"):
                event = json.loads(line[8:])
                if "step" not in event:
                    answer.update(event)

        path = self.engines / ("hear-%d.json" % (time.time() * 1000))
        path.write_text(json.dumps(dict(job, engine=str(self.engines / "lyrics"), models=str(self.engines / "models"))), encoding="utf-8")
        try:
            self.run("lyric_sync.py", [str(path)], on_line, started)
        except Exception:
            traceback.print_exc()
        finally:
            path.unlink(missing_ok=True)
        return answer
