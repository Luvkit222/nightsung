"""Compares your Spotify music with the music on this PC.

Your files are only ever read: nothing here moves, renames, changes or deletes a song.
A song that's only on this PC is fine, so it's checked off by itself and never counts
against the match.
"""

import collections
import difflib
import json
import os
import re
import threading
import time
import unicodedata
import zipfile
from pathlib import Path

import keep
import library_sorter
import places
import live_sort
import tagger
from library_sorter import simple

SKIP_FOLDERS = {"review", "duplicate review files"}    # plus anything starting with "_"
ID_RE = re.compile(r"^(?:[A-Za-z0-9]{22}|sc\d+)$")       # Spotify's, or "sc" and SoundCloud's
MAX_SHOWN = 1000

# Words about who else is on a song, or which pressing it is. They don't make it another song.
_GUEST = r"(?:feat\.?|ft\.?|featuring|with)\s"
_SAME = (r"(?:(?:\d{4}\s+)?(?:digital(?:ly)?\s+)?re-?master(?:ed)?(?:\s+\d{4})?(?:\s+version)?"
         r"|explicit|clean|album version|single version|original mix|original version|mono|stereo)")
_NOISE_RE = re.compile(
    r"\s*[(\[]\s*(?:%s[^)\]]*|%s)\s*[)\]]|\s+-\s+(?:%s|%s.*)$|\s+(?:feat\.?|ft\.?|featuring)\s.*$"
    % (_GUEST, _SAME, _SAME, _GUEST), re.I)
_EXTRA_RE = re.compile(r"\s*[(\[][^)\]]*[)\]]|\s+-\s+.*$")       # "(Live)", "- Radio Edit"...
_VERSION_RE = re.compile(
    r"\b(nightcore|daycore|slowed|reverb|sped[\s-]?up|speed[\s-]?up|live|acoustic|instrumental|karaoke|a ?cappella|"
    r"remix|mashup|bass[\s-]?boosted|8d|demo|cover|chopped|screwed)\b", re.I)
VERSIONS = {"nightcore": "Nightcore", "daycore": "Slowed", "slowed": "Slowed", "reverb": "Slowed", "live": "Live",
            "chopped": "Slowed", "screwed": "Slowed", "acoustic": "Acoustic", "instrumental": "Instrumental",
            "karaoke": "Karaoke", "acappella": "Acapella", "acappella": "Acapella", "remix": "Remix", "mashup": "Mashup",
            "bassboosted": "Bass boosted", "8d": "8D", "demo": "Demo", "cover": "Cover", "spedup": "Sped up",
            "speedup": "Sped up"}
_SPLIT_RE = re.compile(r"\s*(?:[,;/&+\x00]|\bfeat\.?\s|\bft\.?\s|\bfeaturing\s|\bx\s|\bvs\.?\s|\band\s)\s*", re.I)


# --------------------------------------------------------------------------
# Comparing names
# --------------------------------------------------------------------------

def plain(text):
    """Without accents: "Beyoncé" = "Beyonce"."""
    text = unicodedata.normalize("NFKD", text or "")
    return unicodedata.normalize("NFC", re.sub("[̀-ͯ]", "", text))


def title_key(title):
    """"Song (feat. X) - 2011 Remaster" = "Song", but "Song (Live)" stays different."""
    text = title = plain(title)
    for _ in range(3):
        text = _NOISE_RE.sub("", text)
    return simple(text) or simple(title)


def version_of(text):
    """"Song (Slowed + Reverb)" -> "Slowed"; "" for the ordinary version. Only words in brackets
    or after a dash count, so a song called "Live" is still just a song."""
    text = plain(text)
    extra = " ".join(re.findall(r"[(\[]([^)\]]*)[)\]]", text) + text.split(" - ")[1:])
    found = _VERSION_RE.search(extra) or re.search(
        r"\S.*\b(nightcore|slowed|sped[\s-]?up|remix)\s*$", text, re.I)
    if not found:
        return ""
    return VERSIONS.get(re.sub(r"[\s-]", "", found.group(1).lower()), found.group(1).capitalize())


def base_key(title):
    """The bare name, whichever version it is."""
    title = plain(title)
    return simple(_EXTRA_RE.sub("", title)) or simple(title)


def artist_keys(names):
    """Every way the artists might be written ("A & B" also counts as "A" and as "B")."""
    keys = set()
    for name in names:
        name = plain(name)
        for part in [name] + _SPLIT_RE.split(name):
            part = re.sub(r"^the\s+", "", part.strip(), flags=re.I)
            if part:
                keys.add(simple(part))
    return keys - {"variousartists", "unknownartist", ""}


def _digits(key):
    return re.findall(r"\d+", key)


def _clock(seconds):
    return "%d:%02d" % divmod(int(seconds), 60)


# --------------------------------------------------------------------------
# The music on this PC
# --------------------------------------------------------------------------

NO_TAGS = ("", [], 0, "", "", "", 0, 0, "", False, "")


def with_commas(artist):
    """"Kanye West/Ye" → "Kanye West, Ye": how spotDL puts more than one artist in a file, written the way people read it.
    A slash that belongs to the name stays: AC/DC, "Axwell /\\ Ingrosso", "w/ somebody"."""
    parts = re.split(r"(?<=[^\s/])/(?=[^\s/\\])", artist)
    out = parts[:1]
    for p in parts[1:]:
        if len(p) <= 2 and len(out[-1]) <= 2:           # (AC, DC)
            out[-1] += "/" + p
        else:
            out.append(p)
    return ", ".join(out)


def read_tags(path):
    """(title, artists, seconds, Spotify id, album, album artist, track, tracks on the release,
    genre, has a cover picture, year) from the file itself; blanks when it can't be read."""
    try:
        import mutagen                      # came with spotDL
        found = mutagen.File(str(path))
    except Exception:
        return NO_TAGS
    if found is None:
        return NO_TAGS
    tags = found.tags or {}

    def get(*names):
        out = []
        for name in names:
            try:
                value = tags.get(name)
            except Exception:
                value = None
            if value is None:
                continue
            value = getattr(value, "text", None) or getattr(value, "url", None) or value
            for v in value if isinstance(value, (list, tuple)) else [value]:
                if isinstance(v, tuple):              # M4A keeps (track, of how many)
                    v = "%s/%s" % (v + (0, 0))[:2]
                v = v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)
                if v.strip():
                    out.append(v.strip())
        return out

    title = get("TIT2", "\xa9nam", "title", "Title")
    artists = get("TPE1", "\xa9ART", "artist", "Author") + get("TPE2", "aART", "albumartist", "WM/AlbumArtist")
    link = get("WOAS", "woas", "----:spdl:WOAS", "----:spotdl:WOAS", "----:com.apple.iTunes:WOAS")
    m = re.search(r"open\.spotify\.com/track/([A-Za-z0-9]{22})", " ".join(link))
    seconds = getattr(getattr(found, "info", None), "length", 0) or 0
    album, owner = get("TALB", "\xa9alb", "album", "WM/AlbumTitle"), get("TPE2", "aART", "albumartist", "WM/AlbumArtist")
    number = [int(n) for n in re.findall(r"\d{1,3}", (get("TRCK", "trkn", "tracknumber", "WM/TrackNumber") or [""])[0])] + [0, 0]
    total = number[1] or int((re.findall(r"^\d{1,3}$", (get("tracktotal", "totaltracks") or [""])[0]) or [0])[0])
    return ((title[0] if title else ""), list(dict.fromkeys(artists)), round(seconds), (m.group(1) if m else ""),
            (album[0] if album else ""), (owner[0] if owner else ""), number[0], total,
            (get("TCON", "\xa9gen", "genre", "WM/Genre") or [""])[0][:80], tagger.has_cover(found),
            (re.findall(r"\b(?:19|20)\d\d\b", " ".join(get("TDRC", "TYER", "\xa9day", "date", "year", "WM/Year"))) or [""])[0])


def scan(root, cache, tell=lambda n: None, stopped=lambda: False, quick=False, full=False):
    """Every song under `root`: (songs, new cache, folders that couldn't be read).

    quick: only what's already known and what the names say; no file is opened.
    full: the album and track number too (under "tags").
    """
    root, songs, fresh, unread = Path(root), [], {}, []
    for base, dirs, files in os.walk(root, onerror=lambda exc: unread.append(str(exc.filename or ""))):
        if Path(base) == root:
            dirs[:] = [d for d in dirs if not d.startswith("_") and d.strip().casefold() not in SKIP_FOLDERS]
        dirs.sort()
        for name in sorted(files):
            path = Path(base) / name
            if not library_sorter.is_audio(path) or name.startswith("._"):
                continue
            if stopped():
                return songs, fresh, unread
            key = path.relative_to(root).as_posix()
            try:
                st = path.stat()
            except OSError:
                unread.append(key)
                continue
            stamp = [st.st_size, int(st.st_mtime)]
            old = cache.get(key)
            cloud = getattr(st, "st_file_attributes", 0) & 0x401000
            unread_yet = False
            if old and tuple(old[1][:3]) == ("", [], 0) and not quick:
                old = None                  # nothing could be read last time (before Set up, for one): try again
            if old and old[0] == stamp and (len(old[1]) >= len(NO_TAGS) or not full or quick):
                tags, fresh[key] = old[1], old
            elif cloud or quick:            # only in the cloud: reading it would download it
                tags, unread_yet = list(NO_TAGS), not cloud
            else:
                tags = list(read_tags(path))
                if tags[2] or tags[0] or tags[1]:       # an empty answer isn't worth remembering
                    fresh[key] = [stamp, tags]
            songs.append(local_song(key, *tags[:4]))
            if unread_yet:
                songs[-1]["unread"] = True
            if full:
                songs[-1]["tags"] = (list(tags) + list(NO_TAGS)[len(tags):])
            if len(songs) % 50 == 0:
                tell(len(songs))
    return songs, fresh, unread


def elsewhere(store, tell=lambda n: None, stopped=lambda: False, quick=False, full=False):
    """The songs of the other music folders (places.py), and what's remembered of each: [songs], {name: {file: [stamp, tags]}}.
    A folder that isn't there now, on a drive that's not plugged in, keeps what's remembered."""
    out, kept = [], {}
    if store:
        try:
            kept = json.loads(Path(store).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = {}
    fresh = {}
    for name, folder in places.every().items():
        old = kept.get(name) if isinstance(kept.get(name), dict) and kept[name].get("path") == str(folder) else {}
        if not folder.is_dir():
            if old:
                fresh[name] = old
            continue
        songs, cache, _ = scan(folder, old.get("songs") or {}, lambda n: tell(len(out) + n), stopped, quick, full)
        if stopped():
            return out, kept
        for s in songs:
            s["file"] = places.named(name, s["file"])
        out += songs
        fresh[name] = {"path": str(folder), "songs": cache}
    if store and full and not quick and fresh != kept:
        Organizer._write(Path(store), fresh)
    return out, fresh


def local_song(key, title="", artists=(), seconds=0, spotify=""):
    """One file, from what its tags say and where it is."""
    parts = key.split("/")
    folder_artist = parts[0] if len(parts) > 1 else ""
    stem = Path(parts[-1]).stem
    m = library_sorter.NUMBERED_RE.match(stem)
    named = m.group(2) if m else stem
    names = list(artists)
    if folder_artist:
        names.append(folder_artist)
    before, dash, after = named.partition(" - ")
    if dash and after.strip() and (not names or artist_keys([before]) & artist_keys(names)):
        names.append(before)
        named = after
    title = title or named
    label = version_of(named)
    if label and not version_of(title):      # "Song (slowed).mp3" whose title only says "Song":
        title = named                        # never mistake it for the original
    return {"file": key, "title": title, "artist": names[0] if names else "", "seconds": seconds or 0,
            "spotify": spotify, "titles": {title_key(title), title_key(named)},
            "bases": {base_key(title), base_key(named)}, "artists": artist_keys(names)}


# --------------------------------------------------------------------------
# Spotify's own "Download your data" file
# --------------------------------------------------------------------------

def read_data_file(path):
    """The songs in Spotify's data file (the .zip, or one of the .json files in it)."""
    path, found = Path(path), []
    try:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    name = info.filename.rsplit("/", 1)[-1]
                    if re.match(r"(?:YourLibrary|Playlist\d*)\.json$", name, re.I) and info.file_size < 200_000_000:
                        found.append(json.loads(z.read(info).decode("utf-8-sig")))
        elif path.stat().st_size < 200_000_000:
            found.append(json.loads(path.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError):
        raise ValueError("That file couldn't be read. Choose the .zip file Spotify emailed you.")
    songs = {}

    def add(uri, title, artist, where):
        ident = str(uri or "").rsplit(":", 1)[-1]
        if str(uri).startswith("spotify:track:") and ID_RE.match(ident) and title:
            songs.setdefault(ident, {"id": ident, "title": str(title), "artists": [str(artist or "")],
                                     "seconds": 0, "list": where})

    for data in found:
        if not isinstance(data, dict):
            continue
        for t in data.get("tracks") or []:
            if isinstance(t, dict):
                add(t.get("uri"), t.get("track"), t.get("artist"), "Liked Songs")
        for p in data.get("playlists") or []:
            if not isinstance(p, dict):
                continue
            for entry in p.get("items") or []:
                t = entry.get("track") if isinstance(entry, dict) else None
                if isinstance(t, dict):
                    add(t.get("trackUri"), t.get("trackName"), t.get("artistName"), str(p.get("name") or "Playlist"))
    if not songs:
        raise ValueError("There are no Liked Songs or playlists in that file. Choose the .zip file Spotify emailed you.")
    return list(songs.values())


# --------------------------------------------------------------------------
# The comparison
# --------------------------------------------------------------------------

def same_length(song, file):
    a, b = song.get("seconds") or 0, file["seconds"]
    return not a or not b or abs(a - b) <= max(12, a * 0.08)


def without_repeats(songs):
    """Each Spotify song once, even if it's in several playlists or was released twice."""
    repeats = Repeats()
    return [s for s in songs if not repeats.seen(s)]


class Repeats:
    """Spots the second copy of a song in one list of songs."""

    def __init__(self, other_releases=True):
        self.ids, self.names, self.other_releases = set(), collections.defaultdict(list), other_releases

    def seen(self, s):
        if s["id"] in self.ids:
            return True
        self.ids.add(s["id"])
        if not self.other_releases:
            return False
        first = min(artist_keys(s["artists"][:1]) or {""}, key=len)
        twins = self.names[(title_key(s["title"]), first)]
        if any(same_length(t, dict(seconds=s.get("seconds") or 0)) for t in twins):
            return True
        twins.append(s)
        return False


class Owned:
    """Which Spotify songs are in the music folder already.

    rule: "library" (anywhere), "release" (only on the same album, EP or single) or "off".
    versions: a live version or remix counts too. length: the lengths must match as well.
    """

    def __init__(self, files, rule="library", versions=False, length=True, same=None, different=(), have=(),
                 read=None):
        self.rule, self.versions, self.length, self.read = rule, versions, length, read
        self.same, self.different, self.have = same or {}, set(different), set(have)
        self.by_file, self.by_id = {}, collections.defaultdict(list)
        self.by_title, self.by_base = collections.defaultdict(list), collections.defaultdict(list)
        for f in files:
            self._add(f)

    @classmethod
    def load(cls, given):
        """From the details the app wrote down, looking through the music folder now."""
        root, rule, files = Path(given["root"]), given.get("rule", "library"), []
        if rule != "off":
            try:
                kept = json.loads(Path(given["cache"]).read_text(encoding="utf-8"))
            except (OSError, ValueError, KeyError):
                kept = {}
            files = scan(root, (kept.get("songs") if kept.get("root") == str(root) else None) or {}, quick=True)[0]
            if "places" in given:                                # the helper that downloads is another program
                places.use(given["places"])
            files += elsewhere(given.get("places_cache"), quick=True)[0]
        return cls(files, rule, bool(given.get("versions")), given.get("length", True), given.get("same"),
                   given.get("different") or (), given.get("have") or (), lambda key: read_tags(places.at(root, key)))

    def _add(self, f):
        self.by_file[f["file"]] = f
        if f["spotify"]:
            self.by_id[f["spotify"]].append(f)
        for key in f["titles"]:
            self.by_title[key].append(f)
        for key in f["bases"]:
            self.by_base[key].append(f)

    def _on_release(self, f, song):
        album, folders = song.get("album") or "", f["file"].split("/")[1:-1]
        if not album or any(library_sorter.loose_key(library_sorter.release_name(x)) == library_sorter.loose_key(album) for x in folders):
            return True
        return folders[-1:] == ["Singles"] and title_key(album) == title_key(song["title"])

    def find(self, song):
        """The file that's this song already, or ""."""
        if song["id"] in self.have:
            return "_Incoming"              # downloaded, waiting for your OK
        if self.rule == "off":
            return ""
        told = self.by_file.get(self.same.get(song["id"]))
        for f in ([told] if told else []) + self.by_id.get(song["id"], []):
            if self.rule != "release" or self._on_release(f, song):
                return f["file"]
        people, key, base = artist_keys(song["artists"]), title_key(song["title"]), base_key(song["title"])
        pool = list(self.by_title.get(key, ())) + (list(self.by_base.get(base, ())) if self.versions else [])
        for f in pool:
            if "%s|%s" % (song["id"], f["file"]) in self.different:
                continue
            if self.rule == "release" and not self._on_release(f, song):
                continue
            if f.pop("unread", False) and self.read:     # its name fits: now look inside
                f.update(local_song(f["file"], *self.read(f["file"])[:4]))
            if f["artists"] & people and (not self.length or self.versions or same_length(song, f)):
                return f["file"]
        return ""


def compare(songs, files, same=None, different=(), versions=False, length=True):
    """Sort songs into both / ask / missing, and files into the rest ("only").

    `same` (Spotify id -> file) and `different` ("id|file") are the answers you've given.
    versions: a live version or remix counts as the same song. length: lengths must match.
    """
    same, different = same or {}, set(different)
    by_file = {f["file"]: f for f in files}
    by_id, by_title, by_artist = {}, collections.defaultdict(list), collections.defaultdict(list)
    by_base = collections.defaultdict(list)
    for f in files:
        if f["spotify"]:
            by_id.setdefault(f["spotify"], f)
        for key in f["titles"]:
            by_title[key].append(f)
        for key in f["bases"]:
            by_base[key].append(f)
        for key in f["artists"]:
            by_artist[key].append(f)

    both, ask, missing, used, rest = [], [], [], set(), []
    for s in songs:
        people = artist_keys(s["artists"])
        hit = by_file.get(same.get(s["id"])) or by_id.get(s["id"])
        hits = [hit] if hit else []
        pool = by_base.get(base_key(s["title"]), ()) if versions else by_title.get(title_key(s["title"]), ())
        namesakes = [f for f in pool if f["artists"] & people
                     and "%s|%s" % (s["id"], f["file"]) not in different]
        hits = hits or [f for f in namesakes if versions or not length or same_length(s, f)]
        if hits:
            used.update(f["file"] for f in hits)
            both.append({"title": s["title"], "artist": ", ".join(s["artists"]), "file": hits[0]["file"]})
        else:
            rest.append((s, people, namesakes))

    maybe = set()
    for s, people, namesakes in rest:          # only now is it known which files are spoken for
        pick, why = None, ""
        namesakes = [f for f in namesakes if f["file"] not in used]
        if namesakes:
            pick = min(namesakes, key=lambda f: abs(f["seconds"] - (s.get("seconds") or 0)))
            why = "Same name, but yours is %s long and Spotify's is %s." % (
                _clock(pick["seconds"]), _clock(s["seconds"]))
        else:
            key, base, best = title_key(s["title"]), base_key(s["title"]), 0.86
            near = {f["file"]: f for p in people for f in by_artist.get(p, ())}
            for f in near.values():
                if f["file"] in used or "%s|%s" % (s["id"], f["file"]) in different:
                    continue
                if base in f["bases"] and len(base) > 1:
                    pick, why = f, "Yours may be another version of it."
                    break
                for other in f["titles"]:
                    if _digits(other) != _digits(key):      # "Part 1" isn't "Part 2"
                        continue
                    m = difflib.SequenceMatcher(None, key, other, autojunk=False)
                    if m.real_quick_ratio() > best and m.quick_ratio() > best and m.ratio() > best:
                        pick, why, best = f, "The names are nearly the same.", m.ratio()
        entry = {"id": s["id"], "title": s["title"], "artist": ", ".join(s["artists"]), "artists": s["artists"],
                 "seconds": s.get("seconds") or 0, "list": s.get("list") or ""}
        if pick:
            maybe.add(pick["file"])
            ask.append(dict(entry, file=pick["file"], why=why))
        else:
            missing.append(entry)
    only = [{"title": f["title"], "artist": f["artist"], "file": f["file"]}
            for f in files if f["file"] not in used and f["file"] not in maybe]
    return {"both": both, "ask": ask, "missing": missing, "only": only}


def song_list_file(songs):
    """The songs as a list spotDL can download (its ".spotdl" format); it looks the blanks up."""
    blanks = ("genres disc_number disc_count album_name album_artist year date track_number tracks_count "
              "explicit publisher isrc cover_url copyright_text").split()
    return json.dumps([dict({b: None for b in blanks}, name=s["title"], artists=s["artists"],
                            artist=s["artists"][0], duration=s["seconds"] or None, song_id=s["id"],
                            url="https://open.spotify.com/track/" + s["id"],
                            download_url=s.get("link") or None, list_name=s.get("in") or None) for s in songs])


# --------------------------------------------------------------------------
# Running it
# --------------------------------------------------------------------------

def plain_problem(text):
    """Why a link couldn't be read, in plain words."""
    if re.search(r"public|not accessible|playlistV2|albumUnion|KeyError", text, re.I):
        return "It's private or was deleted. In Spotify, make it public, then click Compare again."
    if re.search(r"resolve|connection|timed? ?out|unreachable|curl", text, re.I):
        try:
            there = live_sort.online()         # one small look, may take a few seconds: never call this under a lock
        except Exception:
            there = None
        if there:
            return "Spotify didn't answer, but your internet connection was working when I checked. Click Compare again in a while."
        if there is False:
            return "Your internet connection seemed to be down. When it's back, click Compare again."
        return "Spotify couldn't be reached. If other sites won't open either, check your internet connection. Then click Compare again."
    if re.search(r"No module named", text):
        return "Part of the download engine is missing. Click Update under Download engine."
    return "Spotify didn't give a usable answer. Click Compare again in a minute."


class Organizer:
    """`library()` gives the music folder. `reader(links, on_event)` reads Spotify."""

    def __init__(self, store, lock, changed, library, reader):
        self.store, self.cache_file = Path(store), Path(store).with_name("organizer_cache.json")
        self.lock, self.changed, self.library, self.reader = lock, changed, library, reader
        saved = self._load(self.store)
        self.links = [x for x in saved.get("links") or [] if isinstance(x, str)]
        self.file = saved.get("file") if isinstance(saved.get("file"), dict) else None   # {"name", "songs"}
        self.same = dict(saved.get("same") or {})
        self.different = set(saved.get("different") or [])
        self.ignored = dict(saved.get("ignored") or {})      # songs you don't want: Spotify id -> {title, artist}
        self.option = lambda name: {"versions": False, "length": True}.get(name)
        self.after = lambda fetched: None    # called when a comparison has finished
        self.status, self.step, self.error, self.when, self.run = "idle", "", "", "", 0
        self.problems, self.stopping = [], False
        self.lists = {}                  # link -> its songs
        self.songs, self.files, self.result = [], [], None

    # ---- saving ------------------------------------------------------------
    @staticmethod
    def _load(path):
        return keep.read(path) or {}

    @staticmethod
    def _write(path, data):
        try:
            keep.write(path, data)
        except OSError:
            pass                            # it works without; it's only slower or forgets next time

    def save(self):
        with self.lock:
            data = {"links": self.links, "file": self.file, "same": self.same, "different": sorted(self.different),
                    "ignored": self.ignored}
        self._write(self.store, data)

    # ---- for the screen ------------------------------------------------------
    @property
    def busy(self):
        return self.status == "running"

    def snapshot(self):
        with self.lock:
            r = self.result
            return {"status": self.status, "step": self.step, "error": self.error, "when": self.when,
                    "run": self.run, "links": list(self.links), "problems": list(self.problems),
                    "file": {"name": self.file["name"], "songs": len(self.file["songs"])} if self.file else None,
                    "answers": len(self.same) + len(self.different),
                    "counts": dict({k: len(v) for k, v in r.items()},
                                   spotify=len(self.songs) - len(r["ignored"])) if r else None}

    def rows(self, which, find=""):
        words = plain(find).casefold().split()
        with self.lock:
            rows = (self.result or {}).get(which) or []
        if words:
            rows = [r for r in rows if all(w in plain(" ".join((r["title"], r["artist"], r.get("file") or "",
                                                                r.get("list") or ""))).casefold() for w in words)]
        return {"rows": rows[:MAX_SHOWN], "total": len(rows)}

    def missing(self, ids=None):
        with self.lock:
            return [s for s in (self.result or {}).get("missing") or [] if ids is None or s["id"] in ids]

    # ---- what you do -----------------------------------------------------------
    def use_file(self, path):
        songs = read_data_file(path)
        with self.lock:
            self.file = {"name": Path(path).name, "songs": songs}
        self.save()
        self.changed()

    def forget_file(self):
        with self.lock:
            self.file = None
        self.save()
        self.changed()

    def forget_result(self):
        """The music folder changed, so the old answer no longer applies."""
        with self.lock:
            if not self.busy:
                self.result, self.files, self.status, self.error = None, [], "idle", ""
        self.changed()

    def decide(self, ident, file, is_same):
        self._answer([(ident, file)], is_same)

    def decide_all(self, is_same):
        with self.lock:
            asked = [(r["id"], r["file"]) for r in (self.result or {}).get("ask") or []]
        self._answer(asked, is_same)

    def _answer(self, pairs, is_same):
        with self.lock:
            for ident, file in pairs:
                if is_same:
                    self.same[ident] = file
                    self.different.discard("%s|%s" % (ident, file))
                else:
                    self.different.add("%s|%s" % (ident, file))
                    if self.same.get(ident) == file:
                        del self.same[ident]
        self.sort_again()

    def forget_answers(self):
        with self.lock:
            self.same, self.different = {}, set()
        self.sort_again()

    def ignore(self, ids, on):
        """Songs you don't want: they stop counting as missing (or count again)."""
        with self.lock:
            for s in (self.result or {}).get("missing" if on else "ignored") or []:
                if s["id"] in ids and on:
                    self.ignored[s["id"]] = {"title": s["title"], "artist": s["artist"]}
            if not on:
                for ident in ids:
                    self.ignored.pop(ident, None)
        self.sort_again()

    def _compare(self, songs, files):
        with self.lock:
            same, different, ignored = dict(self.same), set(self.different), set(self.ignored)
        result = compare(songs, files, same, different, self.option("versions"), self.option("length"))
        result["ignored"] = [s for s in result["missing"] if s["id"] in ignored]
        result["missing"] = [s for s in result["missing"] if s["id"] not in ignored]
        return result

    def sort_again(self):
        """Compare again with what's already known, after an answer or a setting changed."""
        with self.lock:
            songs, files = self.songs, self.files
            ready = self.result is not None and not self.busy
        if ready:
            result = self._compare(songs, files)
            with self.lock:
                if self.songs is songs and self.files is files and not self.busy:
                    self.result = result
                    self.run += 1
        self.save()
        self.changed()

    def start(self, links=None, fetch=True):
        with self.lock:
            if self.busy:
                return False, "It's already comparing."
            if links is not None:
                self.links = list(dict.fromkeys(links))
            if not self.links and not self.file:
                return False, "Paste a playlist link first, or use your Spotify data file."
            self.status, self.step, self.error = "running", "Starting…", ""
        self.save()
        self.changed()
        threading.Thread(target=self._run, args=(fetch,), daemon=True).start()
        return True, ""

    def recheck(self):
        """Look at the music folder again, without asking Spotify again."""
        if self.result is not None and not self.busy and not self.stopping:
            self.start(fetch=False)

    def _say(self, step):
        with self.lock:
            self.step = step
        self.changed()

    def _run(self, fetch):
        status, error = "error", "Something unexpected went wrong. Click Compare again."
        try:
            root = Path(self.library())
            if not root.is_dir():
                raise _Plain("Your music library folder (%s) can't be found. Plug in its drive, or pick "
                             "another folder with Change folder." % root)
            if fetch:
                self._read_spotify()
            songs = [s for link in self.links for s in self.lists.get(link, ())]
            songs = without_repeats(songs + (self.file["songs"] if self.file else []))
            if not songs:
                raise _Plain("No songs could be read from Spotify.")
            self._say("Looking through your music…")
            cache = self._load(self.cache_file)
            known = cache.get("songs") if cache.get("root") == str(root) else {}
            files, known, unread = scan(root, known or {}, lambda n: self._say(
                "Looking through your music… %s songs so far" % format(n, ",")), lambda: self.stopping)
            if self.stopping:
                return
            self._write(self.cache_file, {"root": str(root), "songs": known})
            files += elsewhere(self.store.with_name("places_cache.json"), stopped=lambda: self.stopping)[0]
            self._say("Comparing…")
            result = self._compare(songs, files)
            with self.lock:
                self.songs, self.files, self.result = songs, files, result
                self.problems = [p for p in self.problems if p["name"] != "Your music library"]
                if unread:
                    self.problems.append({"name": "Your music library", "reason":
                        "%d folder%s or file%s couldn't be opened, so songs in there look missing." % (
                            len(unread), *(("", "") if len(unread) == 1 else ("s", "s")))})
                self.run += 1
                self.when = time.strftime("%I:%M %p").lstrip("0")
            status, error = "done", ""
        except _Plain as exc:
            error = str(exc)
        except Exception:
            import traceback
            traceback.print_exc()
        finally:
            with self.lock:
                self.status, self.error, self.step = status, error, ""
                if status == "error":
                    self.result = None
            self.changed()
        if status == "done":
            self.after(fetch)

    def _read_spotify(self):
        links, n = list(self.links), len(self.links)
        with self.lock:
            self.problems, self.lists = [], {}
        answered, count = set(), [0]

        def on_event(event):
            i = event.get("list")
            if not isinstance(i, int) or not 0 <= i < n:
                return
            reason = plain_problem(str(event["error"])) if event.get("error") else ""      # not under the lock
            with self.lock:
                if event.get("error"):
                    answered.add(i)
                    self.problems.append({"name": links[i], "reason": reason})
                for s in event.get("songs") or []:
                    if ID_RE.match(str(s.get("id"))) and s.get("title"):
                        self.lists.setdefault(links[i], []).append(
                            {"id": s["id"], "title": s["title"], "artists": s.get("artists") or [""],
                             "seconds": s.get("seconds") or 0, "list": event.get("name") or ""})
                        count[0] += 1
                if event.get("end"):
                    answered.add(i)
                    lost = event.get("lost") or 0
                    if lost:
                        self.problems.append({"name": event.get("name") or links[i], "reason":
                            "%d of its songs %s no longer on Spotify or can't be read, so %s left out." % (
                                lost, *(("is", "it's") if lost == 1 else ("are", "they're")))})
            self._say("Reading Spotify… %d of %d links, %s songs so far" % (len(answered), n, format(count[0], ",")))

        if n:
            self._say("Reading Spotify… 0 of %d link%s" % (n, "" if n == 1 else "s"))
            self.reader(links, on_event)
            with self.lock:
                for i in range(n):
                    if i not in answered:
                        self.problems.append({"name": links[i], "reason": plain_problem("")})


class _Plain(Exception):
    """A problem already described in plain words."""
