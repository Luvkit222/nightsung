"""Everything the app is doing, in one list, for the Activity page: what runs now, what's next and what has finished.

Nothing here starts work. Each job already says how it's doing in the app's state; this puts that in the same words for
all of them, notices when one ends, and knows how to stop it.
"""

import threading
import time
from pathlib import Path

import keep

KEEP = 60           # finished jobs remembered
SMART = {"check": "Checking titles", "detective": "Naming songs", "mixes": "Naming mixes and videos", "wrong": "Checking for wrong versions",
         "review": "Going through the Review folder", "covers": "Sorting cover songs", "listen": "Listening to songs", "versions": "Finding versions",
         "artists": "Finding artists written two ways", "notmusic": "Finding files that aren't music", "art": "Finding covers",
         "words": "Finding lyrics", "moods": "Adding moods", "genres": "Looking up genres", "setup": "Setting up song recognition"}


def count(n, word="song"):
    return "%s %s%s" % (format(n, ","), word, "" if n == 1 else "s")


def some(n, word, told, none):
    return told % count(n, word) if n else none


def _job(ident, icon, title, step="", done=0, total=0, p=None, stop=False, page="", part="", quiet=False):
    if p is None and total:
        p = done / total
    return {"id": ident, "icon": icon, "title": title, "step": step or "", "done": done or 0, "total": total or 0,
            "p": None if p is None else round(max(0.0, min(1.0, p)), 3), "stop": stop, "page": page, "part": part, "quiet": quiet}


def _called(it):
    return it["name"] or "Spotify " + it["kind_word"].lower()


def running(s):
    """The jobs that are running, out of the app's state."""
    m, out = s["more"], []

    def add(on, *args, **more):
        if on:
            out.append(_job(*args, **more))

    def usual(ident, r, icon, title, page, part="", stop=True, done="at"):
        add(r["status"] == "running", ident, icon, title, r.get("step"), r.get(done) or 0, r.get("total") or 0, stop=stop, page=page, part=part)

    for it in s["queue"]:
        if it["status"] == "downloading":
            step = it["latest"] if it["progress"] is None else "%d of %s" % (it["done"] or 0, count(it["total"] or 0))
            add(True, "get-%d" % it["id"], "down", _called(it), step, it["done"] or 0, it["total"] or 0, p=it["progress"],
                stop=it["latest"] != "Cancelling…", page="download")
    if not s["queue"] or not any(it["status"] == "downloading" for it in s["queue"]):
        add(s["setup_running"], "setup", "down", ("Updating" if s["setup"].get("version") else "Setting up") + " the download engine", s["setup"].get("step"), page="download")
    usual("find", dict(m["find"], step="Getting “%s” from another site" % m["find"]["now"] if m["find"]["now"] else ""), "look",
          "Getting songs from other sites", "download", done="done")
    usual("scdl", m["scdl"], "down", "The SoundCloud downloader" if "the SoundCloud downloader" in (m["scdl"].get("step") or "") else "Getting music from SoundCloud", "organize", "match")
    for file, p in s["library"]["getting"].items():
        add(True, "video-" + file, "film", "Getting a music video", file.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0], p=p, page="library", quiet=True)

    usual("match", s["match"], "look", "Comparing with Spotify", "organize", "match", stop=False)
    usual("cloud", m["cloud"], "link", "Comparing with SoundCloud", "organize", "match")
    usual("elsewhere", m["elsewhere"], "link", "Matching music from a link", "organize", "match")
    who = (s["catalog"]["artist"] or {}).get("name")
    usual("catalog", s["catalog"], "person", "Checking " + who if who else "Checking an artist", "organize", "gaps", stop=False)
    add(s["catalog"]["gaps"]["status"] == "running", "gaps", "disc", "Looking for incomplete releases", page="organize", part="gaps")
    usual("sweep", m["sweep"], "person", "Checking all your artists", "organize", "gaps")
    usual("new", m["new"], "spark", "Looking for new releases", "organize", "new")
    usual("clean", s["cleanup"], "wand", "Tidying up", "organize", "clean", stop=False)
    usual("checkup", m["checkup"], "folder", "Checking your folders", "organize", "folders", stop=False)
    usual("smart-" + (m["smart"]["tool"] or ""), m["smart"], "wand", SMART.get(m["smart"]["tool"], "Smart sort"), "organize", "smart", done="done")
    usual("lost", m["lost"], "look", "Looking for unreleased songs", "organize", "lost")

    words = m["allwords"]
    add(words["status"] != "idle", "words", "words", "Lyrics for everything", words.get("title") or words.get("step"), words["at"], words["total"],
        stop=words["status"] == "running", page="organize", part="lyrics")
    sync = m["sync"]
    add(sync["status"] in ("setup", "running"), "sync", "mic", "Getting lyric sync ready" if sync["status"] == "setup" else "Syncing lyrics",
        sync["step"], p=sync["p"] or None, stop=sync["status"] == "running", page="library")
    usual("sound", dict(m["sound"], step="So Ask AI knows how they sound"), "wave", "Listening to your songs", "ask", stop=False, done="done")
    add(m["tempo"]["on"], "tempo", "wave", "Working out tempos and keys", count(m["tempo"]["done"]) + " known", page="library", quiet=True)
    copying = m.get("copied") or {"status": "idle"}
    add(copying["status"] == "running", "copied", "list", "Copying playlists from Spotify", copying.get("step"), copying.get("at") or 0, copying.get("total") or 0, page="library")
    parts = m.get("studio") or {"status": "idle"}
    add(parts["status"] == "running", "studio", "queue", "Splitting a song into parts", parts.get("step"), p=parts.get("p") or None, page="library")
    usual("loud", m["loud"], "loud", "Evening out the volume", "controls", done="done")
    usual("quality", m["quality"], "pie", "Checking sound quality", "health", done="done")
    usual("wordsearch", m["wordsearch"], "look", "Reading your lyrics for search", "library", stop=False, done="done")

    usual("follow", m["follow"], "again", "Checking playlists you follow", "download", stop=False)
    usual("carry", m["carry"], "drive", "Copying to your USB stick", "controls", done="done")
    usual("backup", m["backup"], "copy", "Backing up", "controls", done="done")
    night = m["night"]
    add(night["busy"], "night", "moon", "The assistant's routine" if night["kind"] != "night" else "Overnight mode",
        "Stopping after this…" if night["stopping"] else night["name"], stop=not night["stopping"], page="organize", part="smart")
    add(m["assist"]["busy"], "assist", "spark", "The assistant is thinking", stop=True, page="organize", part="assist", quiet=True)
    up = m["update"]
    add(up["status"] in ("fetching", "restarting"), "update", "again", "Updating the app", up["told"], page="controls", quiet=True)
    for j in out:
        j["quiet"] = j["quiet"] or j["id"] in ("sound", "wordsearch", "catalog", "gaps", "follow")
    return out


def waiting(s):
    """What's next: links in the queue, songs whose lyrics are to be synced, and songs that are tried again later."""
    out = []
    for it in s["queue"]:
        if it["status"] == "waiting":
            n = it["todo"] or it["total"] or 0
            out.append({"id": "get-%d" % it["id"], "icon": "clock", "title": _called(it),
                        "step": it["kind_word"] + (", " + count(n) if n and it["kind"] != "track" else ""), "drop": True, "page": "download"})
    if s["more"]["sync"]["waiting"]:
        out.append({"id": "sync", "icon": "mic", "title": "Syncing lyrics", "step": count(s["more"]["sync"]["waiting"]), "drop": False, "page": "library"})
    later, again = {}, s.get("options", {}).get("auto_retry", True)
    for f in (s["failed"].get("songs") if isinstance(s["failed"], dict) else s["failed"]) or []:
        if f.get("rest"):
            later.setdefault(f["rest"], []).append(f)
    for when, songs in later.items():
        out.append({"id": "later-" + when, "icon": "again", "title": "“%s”" % songs[0]["title"] if len(songs) == 1 else count(len(songs)) + " that didn't work",
                    "step": "I'll try again " + when if again else "Waiting until " + when.removeprefix("at ").removeprefix("on "), "drop": False, "page": "download"})
    return out


def result(ident, s):
    """(went well, what came of it) for a job that has ended."""
    m = s["more"]
    if ident.startswith("get-"):
        it = next((i for i in s["queue"] if "get-%d" % i["id"] == ident), None)
        return (True, "Cleared from the list.") if it is None else (it["status"] in ("done", "cancelled"), it["message"] or {
            "done": "Done.", "cancelled": "Cancelled."}.get(it["status"], "Needs a look."))
    r = {"match": s["match"], "clean": s["cleanup"], "words": m["allwords"], "setup": {"told": s["setup"].get("message")}}.get(ident) or m.get(ident) or {}
    if not isinstance(r, dict):
        r = {}
    if r.get("error"):
        return False, r["error"]
    if ident.startswith("smart-"):
        if m["smart"]["error"]:
            return False, m["smart"]["error"]
        r = m["smart"]["tools"].get(ident[6:]) or {}
    told = r.get("told") or {
        "match": lambda: some((s["match"]["counts"] or {}).get("missing"), "song", "%s not on this PC yet.", "Every song is on this PC."),
        "sweep": lambda: some(m["sweep"]["count"], "release", "%s with songs missing.", "No songs missing."),
        "new": lambda: some(m["new"]["count"], "new release", "%s you don't have.", "Nothing new."),
        "quality": lambda: some(m["quality"]["found"], "song", "%s listed on the Health page.", "No fakes found."),
        "night": lambda: "The report is on its page.",
    }.get(ident, lambda: "")()
    if ident == "find" and "Couldn't get" in told and not r.get("landed"):        # nothing came of it
        return False, told
    return True, told or "Done."


class Activity:
    def __init__(self, app, file):
        self.app, self.file = app, Path(file)
        self.began, self.was, self.stopped = {}, {}, set()
        try:
            self.recent = [r for r in (keep.read(self.file) or {})["recent"] if isinstance(r, dict) and r.get("title") and r.get("when")][:KEEP]
        except (ValueError, KeyError, TypeError):
            self.recent = []

    def snapshot(self, s):
        """`s` is the app's state. Also notices which jobs have ended since last time."""
        now, jobs = time.time(), running(s)
        new = {j["id"]: j for j in jobs}
        over = [j for i, j in self.was.items() if i not in new]
        for j in over:
            began = self.began.pop(j["id"], now)
            stopped = j["id"] in self.stopped
            self.stopped.discard(j["id"])
            if j["quiet"] and not stopped:
                continue
            ok, told = result(j["id"], s)
            if stopped and ok:
                told = "You stopped it." if told in ("Done.", "Cancelled.") else told
            self.recent.insert(0, {"title": j["title"], "icon": j["icon"], "told": told, "ok": ok, "stopped": stopped, "when": round(now),
                                   "took": round(now - began), "page": j["page"], "part": j["part"]})
        if any(not j["quiet"] for j in over):
            del self.recent[KEEP:]
            self._save()
        self.was = new
        for j in jobs:
            j["began"] = round(self.began.setdefault(j["id"], now))
            if j["id"] in self.stopped:
                j["stop"], j["step"] = False, "Stopping…"
        return {"now": jobs, "next": waiting(s), "recent": self.recent[:30]}

    def watch(self):
        """With no window open nobody asks for the state, so this looks now and then: what ends meanwhile is listed too."""
        seen = -1
        while not self.app.stopping:
            with self.app.cond:
                self.app.cond.wait(5)
                if not self.app.clients and self.app.version != seen:
                    seen = self.app.version
                    self.app.snapshot()
            time.sleep(2)

    def start(self):
        threading.Thread(target=self.watch, daemon=True).start()

    def stop(self, ident):
        """Stop one job. Returns (it worked, why not)."""
        x = self.app.more
        if ident not in self.was or not self.was[ident]["stop"]:
            return False, "It has finished already."
        if ident.startswith("get-"):
            done = self.app.item_action("cancel", int(ident[4:]))
        else:
            {"find": x.do_find_stop, "scdl": x.do_scdl_stop, "cloud": x.do_cloud_stop, "elsewhere": x.do_elsewhere_stop, "sweep": x.do_sweep_stop,
             "new": x.do_new_stop, "smart": x.do_smart_stop, "lost": x.do_lost_stop, "words": x.do_allwords_stop, "sync": x.do_sync_stop,
             "loud": x.do_loud_stop, "quality": x.do_quality_stop, "carry": x.do_carry_stop, "backup": x.do_backup_stop, "night": x.do_night_stop,
             "assist": x.do_assist_stop}[ident.split("-")[0]]({})
            done = True, ""
        if done[0]:
            self.stopped.add(ident)
            self.app.changed()
        return done

    def drop(self, ident):
        """Take something out of what's next."""
        return self.app.item_action("remove", int(ident[4:])) if ident.startswith("get-") and ident[4:].isdigit() else (False, "That can't be taken out.")

    def clear(self):
        with self.app.lock:
            self.recent = []
            self._save()
        self.app.changed()

    def _save(self):
        try:
            keep.write(self.file, {"recent": self.recent})
        except OSError:
            pass
