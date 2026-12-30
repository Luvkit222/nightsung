"""What kind of music a song is, looked up in two free music databases (Deezer, then iTunes).

Only names are sent. When neither knows the song, the answer is nothing: it's never guessed.
"""

import collections
import json
import re
import threading
import time
import urllib.parse
import urllib.request

import organizer

AGENT = "MusicLibraryHelper/1.0"
NAMES = {"electro": "Electronic", "raphiphop": "Hip-Hop/Rap", "hiphop": "Hip-Hop/Rap", "rap": "Hip-Hop/Rap", "filmsgames": "Soundtrack", "films": "Soundtrack",
         "latinmusic": "Latin", "africanmusic": "African", "asianmusic": "Asian", "brazilianmusic": "Brazilian", "indianmusic": "Indian", "rb": "R&B/Soul",
         "soulfunk": "R&B/Soul", "rbsoul": "R&B/Soul", "kids": "Children's Music"}
NONE = {"", "music", "other", "unknown", "all", "none", "genre", "undefined", "misc", "unclassifiable"}


def tidy(name):
    """"Rap/Hip Hop" -> "Hip-Hop/Rap"; "" for one that says nothing."""
    key = re.sub(r"[^a-z0-9]", "", organizer.plain(str(name or "")).casefold())
    return "" if key in NONE or key.isdigit() else NAMES.get(key, str(name).strip()[:60])


def same_song(title, artist, seconds, t, a, s):
    if not organizer.artist_keys(re.split(r"[;,/\x00]", artist)[:1] + [artist]) & organizer.artist_keys([a]):
        return False
    if organizer.title_key(title) == organizer.title_key(t):
        return not seconds or not s or abs(seconds - s) <= 25
    return organizer.base_key(title) == organizer.base_key(t) and len(organizer.base_key(title)) > 2


class Finder:
    """Not more questions than the databases like: each waits for its turn."""
    PACE = {"api.deezer.com": 0.13, "itunes.apple.com": 3.2}

    def __init__(self, fetch=None):
        self.fetch = fetch or self._fetch
        self.lock, self.turn, self.known = threading.Lock(), collections.defaultdict(float), {}
        self.misses, self.rest = 0, 0.0

    @staticmethod
    def _fetch(url):
        request = urllib.request.Request(url, headers={"User-Agent": AGENT})
        with urllib.request.urlopen(request, timeout=7) as reply:
            return reply.read(3_000_000)

    def _ask(self, url):
        host = urllib.parse.urlparse(url).hostname
        with self.lock:
            now = time.monotonic()
            at = max(now, self.turn[host])
            self.turn[host] = at + self.PACE.get(host, 1)
        time.sleep(max(0, at - now))
        for attempt in (1, 2):
            data = json.loads(self.fetch(url))
            if not (isinstance(data, dict) and (data.get("error") or {}).get("code") == 4) or attempt == 2:
                return data                       # 4: "too many questions"
            time.sleep(2)

    def _deezer(self, title, artist, seconds):
        data = self._ask("https://api.deezer.com/search?" + urllib.parse.urlencode({"q": artist + " " + title, "limit": 5}))
        for r in data.get("data") or []:
            if same_song(title, artist, seconds, r.get("title") or "", (r.get("artist") or {}).get("name") or "", r.get("duration") or 0):
                album = str((r.get("album") or {}).get("id") or "")
                if not album:
                    continue
                key = ("album", album)
                if key not in self.known:
                    found = self._ask("https://api.deezer.com/album/" + album)
                    kinds = [tidy(g.get("name")) for g in (found.get("genres") or {}).get("data") or []]
                    self.known[key] = next((k for k in kinds if k), "")
                if self.known[key]:
                    return self.known[key]
        return ""

    def _itunes(self, title, artist, seconds):
        data = self._ask("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": artist + " " + title, "entity": "song", "limit": 5}))
        for r in data.get("results") or []:
            if same_song(title, artist, seconds, r.get("trackName") or "", r.get("artistName") or "", round((r.get("trackTimeMillis") or 0) / 1000)):
                kind = tidy(r.get("primaryGenreName"))
                if kind:
                    return kind
        return ""

    def find(self, title, artist, seconds=0):
        """(the genre, who says so), or ("", "")."""
        if not title or not artist or time.monotonic() < self.rest:
            return "", ""
        first = re.split(r"[;,/\x00]", artist)[0].strip() or artist
        key = (organizer.title_key(title), organizer.simple(organizer.plain(first)))
        if key in self.known:
            return self.known[key]
        bare = re.sub(r"\s*[(\[](?:feat|ft|with)\b[^)\]]*[)\]]", "", title, flags=re.I)
        answer, trouble = ("", ""), 0
        for name, site in (("Deezer", self._deezer), ("iTunes", self._itunes)):
            try:
                kind = site(bare, first, seconds)
                if kind:
                    answer = (kind, name)
                    break
            except Exception:
                trouble += 1
        if trouble == 2:
            self.misses += 1
            if self.misses >= 2:                 # offline: don't hold anything up
                self.misses, self.rest = 0, time.monotonic() + 300
        else:
            self.misses = 0
            if not trouble or answer[0]:
                self.known[key] = answer
        return answer


class Mine:
    """What most of an artist's other songs say they are, when they agree."""

    def __init__(self, songs):
        self.kinds = collections.defaultdict(collections.Counter)
        for s in songs:
            if s.get("genre") and tidy(s["genre"]):
                for key in organizer.artist_keys([s.get("home") or "", first_of(s.get("artist"))]):
                    self.kinds[key][s["genre"]] += 1

    def of(self, artist):
        found = [self.kinds[k] for k in organizer.artist_keys([first_of(artist)]) if k in self.kinds]
        if not found:
            return ""
        kinds = max(found, key=lambda c: sum(c.values()))
        kind, n = kinds.most_common(1)[0]
        return kind if n >= 2 and n >= 0.7 * sum(kinds.values()) else ""


def first_of(artist):
    return re.split(r"[;,/\x00]", artist or "")[0].strip() or (artist or "")
