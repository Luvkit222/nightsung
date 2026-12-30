"""The songs that couldn't be downloaded, why, and what to do about it.

The list is kept in a file, so it's still there tomorrow. A song leaves it when it has been
downloaded (or turns out to be in the library), or when you clear it.
"""

import re
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import gentle
import keep
import library_sorter
import live_sort

MAX_KEPT = 1000
WEEK = 7 * 86400
# songs that trying again straight away won't bring: they're set aside and looked for once a week
HOPELESS = re.compile(r"couldn't be found|can't be played from here|signed-in adults|doesn't lead anywhere", re.I)
# what older versions said whenever a site didn't answer
BLAMED = "The internet connection dropped. Check it, then click Try again."


def check_pick(text):
    """(a clean link to one song on YouTube, SoundCloud, Bandcamp or the Internet Archive, "") or ("", why not)."""
    text = text.strip().strip("<>\"'")
    if not re.match(r"https?://", text, re.I):
        text = "https://" + text
    try:
        url = urlparse(text)
        host = (url.hostname or "").lower()
    except ValueError:
        host = ""
    site = re.sub(r"^(?:www|m|music)\.", "", host)
    video = ""
    if site == "youtube.com":
        video = (parse_qs(url.query).get("v") or [""])[0]
        m = re.match(r"/(?:shorts|live)/([\w-]+)", url.path)
        video = video or (m.group(1) if m else "")
        if not video and "list" in parse_qs(url.query):
            return "", "That's a whole YouTube playlist. Open the one song you want, then copy its link."
    elif site == "youtu.be":
        video = url.path.strip("/")
    elif site == "soundcloud.com":
        parts = [p for p in url.path.split("/") if p]
        if len(parts) == 2 and parts[1] not in ("sets", "tracks", "albums", "likes", "reposts"):
            return "https://soundcloud.com/" + "/".join(parts), ""
        return "", "Open the one song you want on SoundCloud, then copy its link."
    elif site.endswith(".bandcamp.com") or site == "bandcamp.com":
        m = re.fullmatch(r"/track/([\w-]+)/?", url.path)
        if m and re.fullmatch(r"[\w-]+\.bandcamp\.com", site):
            return "https://%s/track/%s" % (site, m.group(1)), ""
        return "", "Open the one song you want on Bandcamp, then copy its link."
    elif site in ("audius.co", "hearthis.at"):
        m = re.fullmatch(r"/([\w.-]+)/([\w-]+)/?", url.path)
        if m and m.group(2) not in ("playlist", "album", "set", "reposts"):
            return "https://%s/%s/%s" % (site, m.group(1), m.group(2)) + ("/" if site == "hearthis.at" else ""), ""
        return "", "Open the one song you want, then copy its link."
    elif site == "archive.org":
        if re.fullmatch(r"/download/[\w.-]+/[^?#]+\.(?:mp3|m4a|ogg|flac)", url.path, re.I) and ".." not in url.path:
            return "https://archive.org" + url.path, ""
        return "", "Open the one song you want on the Internet Archive, then copy the link to its MP3."
    if re.fullmatch(r"[\w-]{11}", video):
        return "https://www.youtube.com/watch?v=" + video, ""
    return "", "That isn't a link to one song on YouTube, SoundCloud, Bandcamp, Audius, hearthis.at or the Internet Archive."


class FailedSongs:
    def __init__(self, store, lock, changed):
        self.store, self.lock, self.changed = Path(store), lock, changed
        self.songs = {}                 # Spotify id -> the song
        try:
            for s in (keep.read(self.store) or {}).get("songs") or []:
                if s.get("id") and s.get("title"):
                    self.songs[s["id"]] = s
                    if "rest" not in s and (s.get("tries") or 1) >= 2 and HOPELESS.search(s.get("why") or ""):
                        s["rest"] = int(time.time()) + WEEK
                    if live_sort.robot_check(s.get("said") or ""):      # (older versions explained it differently)
                        s["why"] = live_sort.explain(s["said"])
                    if s.get("why") == BLAMED:                          # (...and blamed your connection for every site that didn't answer)
                        s["why"] = live_sort.NOT_REACHED
        except (ValueError, AttributeError, TypeError):
            pass

    def _save(self):
        try:
            keep.write(self.store, {"songs": list(self.songs.values())})
        except OSError:
            pass

    def update(self, failed, fixed, thorough=False, later=0):
        """`failed`: [(song, why, spotDL's own words)]. `fixed`: the ids that are fine now.
        `thorough`: every site was looked on, so one that couldn't be found can wait a week.
        `later`: when to try the songs again that YouTube wanted proof for, or 0."""
        with self.lock:
            for ident in fixed:
                self.songs.pop(ident, None)
            for song, why, said in failed:
                old = self.songs.pop(song["id"], {})
                rest = int(time.time()) + WEEK if HOPELESS.search(why) and (thorough or old.get("tries", 0)) else 0
                if later and live_sort.robot_check(said):
                    rest = int(later)
                self.songs[song["id"]] = {
                    "id": song["id"], "title": song["title"], "artists": song.get("artists") or [""],
                    "seconds": song.get("seconds") or 0, "why": why, "said": said[:600],
                    "tries": old.get("tries", 0) + 1,
                    "album": song.get("album") or old.get("album") or "", "by": song.get("by") or old.get("by") or "",
                    "count": song.get("count") or old.get("count") or 0,
                    "rest": rest, "when": time.strftime("%b %d, %I:%M %p").replace(" 0", " ")}
            for ident in list(self.songs)[:-MAX_KEPT]:
                del self.songs[ident]
            if failed or fixed:
                self._save()
        self.changed()

    def clear(self, ident=None):
        with self.lock:
            if ident:
                for one in [ident] if isinstance(ident, str) else ident:
                    self.songs.pop(one, None)
            else:
                self.songs.clear()
            self._save()
        self.changed()

    def try_later(self, when):
        """Songs YouTube wanted proof for, with no time set yet: try them by ourselves then."""
        with self.lock:
            for s in self.songs.values():
                if not s.get("rest") and live_sort.robot_check(s.get("said") or ""):
                    s["rest"] = int(when)

    def refused(self):
        """The ids of the songs YouTube wanted proof for."""
        with self.lock:
            return {k for k, s in self.songs.items() if live_sort.robot_check(s.get("said") or "")}

    def due(self):
        """The ids of the set-aside songs whose time has come."""
        with self.lock:
            return [k for k, s in self.songs.items() if s.get("rest") and s["rest"] <= time.time()]

    def resting(self):
        with self.lock:
            return {k for k, s in self.songs.items() if (s.get("rest") or 0) > time.time()}

    def pick(self, ids=None):
        with self.lock:
            return [dict(s) for k, s in self.songs.items() if not ids or k in ids]

    def snapshot(self, busy=()):
        with self.lock:
            return [{"id": s["id"], "title": s["title"], "artist": ", ".join(s.get("artists") or []),
                     "album": s.get("album") or "", "by": s.get("by") or "", "type": library_sorter.type_of(s.get("count"), s.get("album")),
                     "why": s.get("why") or "", "said": s.get("said") or "", "tries": s.get("tries") or 1,
                     "when": s.get("when") or "", "busy": s["id"] in busy, "rest": gentle.words(s["rest"]) if (s.get("rest") or 0) > time.time() else ""}
                    for s in reversed(list(self.songs.values()))][:200]
