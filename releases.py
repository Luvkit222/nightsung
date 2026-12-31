"""New music from the artists you have.

Now and then, while nothing is downloading, it looks up what each artist has put out in the last
two months. Artists you have a lot of are checked every day, the others once a week. It only tells
you; nothing is downloaded until you say so.
"""

import json
import tempfile
import threading
import time
import traceback
from pathlib import Path

import organizer
import sweep

RECENT = 60                      # days: older than this isn't new
OFTEN, SELDOM = 86400, 7 * 86400
MANY = 3                         # with this many songs, an artist is checked every day
BATCH = 40


def day(ago=0):
    return time.strftime("%Y-%m-%d", time.localtime(time.time() - ago * 86400))


class Releases:
    """`read(args, on_event)` reads Spotify; `owned()` says what's on this PC; `quiet()`: nothing else is going on."""

    def __init__(self, folder, lock, changed, book, read, owned, options, on, quiet):
        self.store, self.lock, self.changed, self.book = Path(folder) / "new_releases.json", lock, changed, book
        self.read, self.owned, self.options, self.on, self.quiet = read, owned, options, on, quiet
        kept = organizer.Organizer._load(self.store)
        self.artists = kept.get("artists") if isinstance(kept.get("artists"), dict) else {}
        self.list = [r for r in kept.get("rows") or [] if isinstance(r, dict) and r.get("songs")]
        self.gone = dict(kept.get("gone") or {})         # releases you don't want, and when
        self.seen = int(kept.get("seen") or 0)           # when you last looked at the list
        self.status, self.step, self.error, self.run, self.at, self.total = "idle", "", "", 0, 0, 0
        self.skip = lambda artist: False                 # an artist whose new music you don't want
        self.only = ""                                   # the one artist that's being checked
        self.stopping, self.tired, self.news = False, 0, {"n": 0, "words": ""}

    def save(self):
        with self.lock:
            data = {"artists": dict(self.artists), "rows": list(self.list), "gone": dict(self.gone), "seen": self.seen}
        organizer.Organizer._write(self.store, data)

    # ---- for the screen ---------------------------------------------------------
    def _rows(self):
        since = day(RECENT + 60)
        with self.lock:
            return [r for r in self.list if r["id"] not in self.gone and r.get("missing") and r["date"] >= since and not self.skip(r["artist"])]

    def snapshot(self):
        rows = self._rows()
        with self.lock:
            return {"status": self.status, "step": self.step, "only": self.only, "error": self.error, "run": self.run, "at": self.at, "total": self.total,
                    "count": len(rows), "fresh": sum(1 for r in rows if r["found"] > self.seen), "songs": sum(len(r["missing"]) for r in rows),
                    "checked": len(self.artists), "last": max((int(a.get("at") or 0) for a in self.artists.values()), default=0),
                    "news": dict(self.news)}

    def rows(self, find=""):
        words = organizer.plain(find).casefold().split()
        out = [{"id": r["id"], "artist": r["artist"], "name": r["name"], "kind": r["kind"], "date": r["date"], "total": len(r["songs"]),
                "have": len(r["songs"]) - len(r["missing"]), "missing": [s["title"] for s in r["missing"]], "fresh": r["found"] > self.seen}
               for r in self._rows() if all(w in organizer.plain(r["artist"] + " " + r["name"]).casefold() for w in words)]
        out.sort(key=lambda r: (r["date"], r["artist"].casefold()), reverse=True)
        return {"rows": out[:1000], "total": len(out)}

    def of(self, artist):
        """One artist, for their page: when they were last checked, whether Spotify knows them, and what's new that you don't have."""
        kept, plain = self.artists.get(artist) or {}, organizer.plain(artist).casefold()
        rows = [{"id": r["id"], "name": r["name"], "kind": r["kind"], "date": r["date"], "total": len(r["songs"]), "missing": [s["title"] for s in r["missing"]],
                 "cover": r.get("cover") or ""} for r in self._rows() if organizer.plain(r["artist"]).casefold() == plain]
        return {"at": int(kept.get("at") or 0), "known": bool(kept.get("id")), "days": RECENT, "rows": sorted(rows, key=lambda r: r["date"], reverse=True)}

    def wanted(self, ids):
        songs = [dict(s, **{"in": r["name"]}) for r in self._rows() if ids is None or r["id"] in ids for s in r["missing"]]
        return organizer.without_repeats(songs)

    def dismiss(self, ids):
        with self.lock:
            for i in ids:
                self.gone[i] = int(time.time())
            self.run += 1
        self.save()
        self.changed()

    def looked(self):
        """You've seen the list: nothing in it is fresh any more."""
        with self.lock:
            self.seen = int(time.time())
        self.save()
        self.changed()

    def forget(self):
        """Another music folder."""
        self.stopping = True
        with self.lock:
            self.list, self.artists, self.run = [], {}, self.run + 1
        self.save()

    # ---- checking ------------------------------------------------------------------
    def due(self, songs, everyone=False):
        now, out = time.time(), []
        for a in sweep.artists(songs):
            kept = self.artists.get(a["name"]) or {}
            if everyone or now - (kept.get("at") or 0) > (OFTEN if a["n"] >= MANY else SELDOM):
                out.append({"name": a["name"], "id": kept.get("id") or ""})
        return out

    def start(self, everyone=True, only=""):
        """Check everyone, whoever is due, or `only` one artist."""
        with self.lock:
            if self.status == "running":
                return False, "It's already checking %s." % (self.only or "all your artists") + ("" if self.only else " Stop that first, under Organize > New releases, or wait until it's done.")
            self.only = only
            self.status, self.step, self.error, self.stopping, self.at, self.total = "running", "Looking through your music…", "", False, 0, 0
        self.changed()
        threading.Thread(target=self._go, args=(everyone, only), daemon=True).start()
        return True, ""

    def _go(self, everyone, only=""):
        error = ""
        try:
            if only:
                todo = [{"name": only, "id": (self.artists.get(only) or {}).get("id") or ""}]
            else:
                songs = self.book.songs or (self.book.read() if everyone else []) or []
                todo = self.due(songs, everyone)
            with self.lock:
                self.total, self.step = len(todo), "Asking Spotify about %s…" % only if only else "Asking Spotify…"
            before, heard, stuck = {r["id"] for r in self._rows()}, [0], 0
            while todo and not self.stopping and stuck < 2:
                if not everyone and not self.quiet():
                    break                                  # it carries on later
                n = heard[0]
                self._ask(todo[:BATCH], heard)
                n = heard[0] - n
                stuck = 0 if n else stuck + 1
                todo = todo[max(n, 1):]
                self.save()
            if stuck and not only:                         # don't keep asking a website that doesn't answer
                self.tired = time.time() + 3600
            if stuck and not heard[0] and not self.stopping:
                error = "Spotify couldn't be reached. Check your internet connection, then try again."
            if only and not stuck and not self.stopping and only not in self.artists:
                error = "Spotify didn't answer about %s. Try again in a minute." % only
            new = [r for r in self._rows() if r["id"] not in before]
            if new and not only:
                who = list(dict.fromkeys(r["artist"] for r in new))
                with self.lock:
                    self.news = {"n": self.news["n"] + 1, "words": "New from %s: %s" % (new[0]["artist"], new[0]["name"]) if len(new) == 1 else
                                 "%d new releases, from %s%s" % (len(new), ", ".join(who[:3]), " and others" if len(who) > 3 else "")}
        except organizer._Plain as exc:
            error = str(exc)
        except Exception:
            traceback.print_exc()
            error = "Something unexpected went wrong. Try again."
        finally:
            with self.lock:
                old = time.time() - 120 * 86400
                self.list = [r for r in self.list if r["date"] >= day(RECENT + 60)]
                self.gone = {k: v for k, v in self.gone.items() if v > old}
                self.status, self.step, self.error = "idle", "", error if everyone else ""
                self.run += 1
                self.only = ""
            self.save()
            self.changed()

    def _ask(self, artists, heard):
        owned = self.owned()
        with self.lock:
            known = [r["id"] for r in self.list] + list(self.gone)

        def on_event(event):
            name = event.get("new")
            if not name:
                return
            heard[0] += 1
            with self.lock:
                self.at += 1
                self.step = "Checked %s" % name
                if not event.get("error"):
                    self.artists[name] = {"id": event.get("id") or "", "at": int(time.time())}
                    have = {r["id"] for r in self.list}
                    for r in event.get("releases") or []:
                        if r["id"] not in have and r.get("songs"):
                            r.update(artist=name, found=int(time.time()), missing=[s for s in r["songs"] if not owned.find(s)])
                            self.list.append(r)
                            self.run += 1
            self.changed()

        with tempfile.TemporaryDirectory(prefix="MusicDownloader-", ignore_cleanup_errors=True) as temp:
            path = Path(temp) / "artists.json"
            path.write_text(json.dumps(dict(self.options(), artists=artists, since=day(RECENT), known=known)), encoding="utf-8")
            self.read(["--new", str(path)], on_event)

    def recheck(self):
        """Songs may have been downloaded: which of the new ones are still missing?"""
        if not self.list:
            return

        def work():
            owned = self.owned()
            for r in list(self.list):
                missing = [s for s in r["songs"] if not owned.find(s)]
                with self.lock:
                    r["missing"] = missing
            with self.lock:
                self.run += 1
            self.save()
            self.changed()

        threading.Thread(target=work, daemon=True).start()

    def by_itself(self):
        """Called every now and then: check whoever is due."""
        if self.on() and self.status != "running" and self.book.songs and self.quiet() and time.time() > self.tired and self.due(self.book.songs):
            self.start(everyone=False)
