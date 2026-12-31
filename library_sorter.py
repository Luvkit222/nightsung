"""Files finished songs into a music library.

    <Library>\\<Artist>\\Albums\\<Release>\\01 - Song.mp3     (also EPs and Singles)

Standard library only. Two promises hold everywhere in this file:
  * nothing is ever deleted or overwritten;
  * the only files ever moved are the ones the caller passes in, which the app
    downloaded into <Library>\\_Incoming itself.
"""

import collections
import http.client
import json
import os
import re
import socket
import ssl
import threading
import time
import unicodedata
import urllib.parse
from pathlib import Path

import namer

INCOMING = "_Incoming"
OWNED = "Already in library"
UNFINISHED = "Unfinished"
VIDEOS = "Videos"
AUDIO_LABEL, VIDEO_LABEL = " (Audio)", " (Video)"      # "Album" holds "Album (Audio)" and "Album (Video)"
LABELS = (AUDIO_LABEL, VIDEO_LABEL, " (Music Video)")
TYPES = ("Albums", "EPs", "Singles")
MIXES = "Mixes"                    # an artist's mixes, loose; never sorted into a release

# Where spotDL puts a song inside _Incoming; the path alone says where it belongs.
TEMPLATE = "{album-artist}/{tracks-count}/{album}/{track-number} - {title}.{output-ext}"

AUDIO = {".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wav", ".aac", ".wma", ".aif", ".aiff", ".alac"}
NOT_ARTISTS = {"review", "duplicate review files", "unreleased"}   # plus anything starting with "_"
DEVICE_NAMES = {"con", "prn", "aux", "nul"} | {p + str(n) for p in ("com", "lpt") for n in range(1, 10)}
VIDEO_HOMES = {"musicvideos", "musicvideo", "videos", "videoclips", "musicclips"}   # folders that hold many artists' videos
MAX_PATH = 259   # longest path Windows programs can rely on

# Ready-made ways to arrange the folders (id, style). The first is how it has always worked.
FOLDERS = (
    ("types", "{artist}/{type}/{album}"),
    ("release", "{artist}/{album}"),
    ("year", "{artist}/{year} - {album}"),
    ("types-year", "{artist}/{type}/{year} - {album}"),
    ("type-first", "{type}/{artist}/{album}"),
    ("genre", "{genre}/{artist}/{album}"),
    ("artist", "{artist}"),
)
FOLDER_PARTS = ("artist", "type", "album", "year", "genre")
NO_GENRE = "Other music"

EP_RE = re.compile(r"\bE\.?P\b\.?", re.I)
NUMBERED_RE = re.compile(r"^(?:\d{1,2}-)?(\d{1,3})\s*[-._)\s]\s*(.+)$")

Song = collections.namedtuple("Song", "artist count album track title ext")
# kind: "filed", "owned" (already in the library), "held" (waiting for your OK) or "stuck" (left in
# _Incoming, see reason)
Result = collections.namedtuple(
    "Result", "kind name artist type release dest new_folder check_type reason")


# --------------------------------------------------------------------------
# Names
# --------------------------------------------------------------------------

def simple(text):
    """Letters and digits only, to compare titles ("Don't Stop!" = "dont stop")."""
    text = unicodedata.normalize("NFC", text).casefold()
    return re.sub(r"[\W_]+", "", text) or text.strip()


def same_key(name):
    """A folder name without upper/lower case differences."""
    name = unicodedata.normalize("NFC", name).replace("’", "'")
    return re.sub(r"\s+", " ", name).strip().rstrip(". ").casefold()


def loose_key(name):
    """A folder name without the characters Windows doesn't allow and the ones used in their
    place. spotDL drops them where your library may have "_", and it drops dots and dollar
    signs at the ends: its "What" still finds your "What_", its "Joey Bada" your "Joey Bada$$"."""
    bare = "".join(c for c in name if c not in "/?\\*|<>\":'_-\u2019")
    return same_key(bare.lstrip(".* ").rstrip(".*$ ")) or same_key(name)


def type_of(count, album, single_max=3, album_min=10):
    """"Albums", "EPs" or "Singles" from the number of songs on it alone, "" when that isn't known."""
    try:
        count = int(count or 0)
    except (TypeError, ValueError):
        count = 0
    if not count or not album:
        return ""
    if count <= single_max:
        return "Singles"
    return "EPs" if count < album_min and (EP_RE.search(str(album)) or count <= 6) else "Albums"


def safe_name(name):
    """A file or folder name Windows accepts."""
    name = re.sub(r'[<>"/\\|?*\x00-\x1f]', "", name.replace(":", "-"))
    name = re.sub(r"\s+", " ", name).strip().rstrip(". ")
    if name.split(".")[0].strip().lower() in DEVICE_NAMES:
        name = "_" + name
    return name or "Unknown"


def inside(file):
    """Can this name be a file in the library? Not if it names another drive or another computer, which would be called
    as soon as anything looks there. So this comes first, and only reads the name."""
    return not file.startswith(("/", "\\")) and ":" not in file


def is_audio(path):
    return path.suffix.lower() in AUDIO


def _entries(folder):
    try:
        with os.scandir(folder) as found:
            return sorted(found, key=lambda e: e.name)
    except (FileNotFoundError, NotADirectoryError):
        return []


def find_folder(parent, name, skip=lambda n: False):
    """The folder in `parent` called `name`, ignoring upper/lower case; or None."""
    folders = [e.name for e in _entries(parent) if e.is_dir() and not skip(e.name)]
    for key in (same_key, loose_key):
        wanted = key(name)
        for folder in folders:
            if key(folder) == wanted:
                return Path(parent) / folder
    return None


def check_folders(style):
    """Why a way to arrange folders can't be used, or "" when it can."""
    if "{artist}" not in style:
        return "The folders need the artist in them."
    unknown = [p for p in re.findall(r"\{(.*?)\}", style) if p not in FOLDER_PARTS]
    if unknown:
        return "“{%s}” isn't something I can fill in." % unknown[0]
    bad = re.findall(r'[<>:"|?*{}\\]', re.sub(r"\{\w+\}", "", style))
    if bad:
        return "Folder names can't have a %s in them." % bad[0]
    parts = style.split("/")
    if not all(p.strip(" .") for p in parts):
        return "Every folder needs a name."
    if parts[0].startswith("_"):
        return "The first folder can't start with _, because those folders are left alone."
    return "That's too many folders inside each other." if len(parts) > 5 or len(style) > 100 else ""


def fill_folders(style, values):
    """The folder names a style gives. Parts that aren't known are left out."""
    out = []
    for part in style.split("/"):
        for name in FOLDER_PARTS:
            value = values.get(name) or (NO_GENRE if name == "genre" else "")
            if not value:
                part = re.sub(r"\{%s\}[\s.\-_)]*" % name, "", part)
            part = part.replace("{%s}" % name, value.replace("/", "") if value else "")
        if re.sub(r"[\W_]+", "", part) or part.strip() and any(values.get(n) and values[n] in part for n in FOLDER_PARTS):
            out.append(part.strip())
    return out


def release_name(folder):
    """The release a folder is for: "2021 - First Light (Audio)" is "First Light"."""
    name = re.sub(r"^(?:19|20)\d\d - (?=.)", "", folder)
    for label in LABELS:
        if name.casefold().endswith(label.casefold()) and len(name) > len(label):
            name = name[:-len(label)]
    return name


def is_half(name, parent):
    """Is this the "Album (Audio)" or "Album (Video)" folder inside "Album"?"""
    short = next((name[:-len(x)] for x in LABELS if name.casefold().endswith(x.casefold())), "")
    return bool(short) and loose_key(short) in (loose_key(parent), loose_key(release_name(parent)))


def real_folders(folders):
    """Folder names without the (Audio) and (Video) halves: what they say about artist and release."""
    return [f for i, f in enumerate(folders) if not (i and is_half(f, folders[i - 1]))]


def is_video_home(name):
    """Is this top folder only a place for videos, and not an artist?"""
    return simple(name) in VIDEO_HOMES


def skip_top_folder(name):
    return name.startswith("_") or name.strip().casefold() in NOT_ARTISTS


def free_name(folder, name):
    """`name`, or "name (2)"... when that's taken."""
    path = Path(folder) / name
    stem, ext, n = path.stem, path.suffix, 2
    while path.exists():
        path = path.with_name("%s (%d)%s" % (stem, n, ext))
        n += 1
    return path


# --------------------------------------------------------------------------
# MusicBrainz: is this release an Album, an EP or a Single?
# --------------------------------------------------------------------------

class _IPv4Connection(http.client.HTTPSConnection):
    """HTTPS over IPv4 only (IPv6 lookups have hung on this PC)."""

    def connect(self):
        address = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)[0][4]
        sock = socket.create_connection(address[:2], self.timeout)
        try:
            self.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


class MusicBrainz:
    HOST = "musicbrainz.org"
    AGENT = "MusicDownloader/2.0 (personal music sorter)"
    TIMEOUT = 5
    WORDS = {"album": "Albums", "ep": "EPs", "single": "Singles"}

    def __init__(self):
        self._lock = threading.Lock()
        self._next = 0.0
        self._known = {}

    def release_type(self, artist, release):
        """"Albums", "EPs" or "Singles"; None when MusicBrainz can't say."""
        key = (simple(artist), simple(release))
        with self._lock:
            if key not in self._known:
                answer = self._ask(artist, release)
                if answer is False:          # no reply: ask again next time
                    return None
                self._known[key] = answer
            return self._known[key]

    def _ask(self, artist, release):
        quote = lambda t: '"%s"' % re.sub(r'(["\\])', r"\\\1", t)
        path = "/ws/2/release-group/?" + urllib.parse.urlencode({
            "query": "releasegroup:%s AND artist:%s" % (quote(release), quote(artist)),
            "fmt": "json", "limit": "10"})
        for _ in range(4):                   # it often says "busy"; a few more tries
            status, data = self._get(path)
            if status != 503:
                break
        if status != 200 or not isinstance(data, dict):
            return False
        for group in data.get("release-groups") or []:
            if simple(group.get("title", "")) != simple(release):
                continue
            credit = [(c.get("name") or "") for c in group.get("artist-credit") or [] if isinstance(c, dict)]
            if credit and simple(artist) not in [simple(c) for c in credit]:
                continue
            kind = self.WORDS.get(str(group.get("primary-type") or "").lower())
            if kind:
                return kind
        return None

    def _get(self, path):
        """(status, data), waiting so it's never more than one request a second."""
        wait = self._next - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        box = {}

        def work():
            conn = _IPv4Connection(self.HOST, timeout=self.TIMEOUT)
            try:
                conn.request("GET", path, headers={"User-Agent": self.AGENT, "Accept": "application/json"})
                reply = conn.getresponse()
                box["status"] = reply.status
                box["data"] = json.loads(reply.read(2_000_000).decode("utf-8"))
            except Exception as exc:         # offline, too slow, not JSON...
                box.setdefault("status", 0)
                box["error"] = exc
            finally:
                conn.close()

        # In its own thread, so that even a stuck name lookup can't take longer.
        self._next = time.monotonic() + 1.1
        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        thread.join(self.TIMEOUT)
        done = not thread.is_alive()
        return (box.get("status", 0), box.get("data")) if done else (0, None)


MUSICBRAINZ = MusicBrainz()


# --------------------------------------------------------------------------
# The library
# --------------------------------------------------------------------------

def plain_reason(exc):
    """Why a move failed, in plain words."""
    code = getattr(exc, "winerror", None)
    if isinstance(exc, FileExistsError):
        return "a different file with that name is already there"
    if isinstance(exc, PermissionError) or code in (32, 33):
        return "the file is being used by another program"
    if code == 206 or isinstance(exc, _TooLong):
        return "the folder and song names together are too long for Windows"
    if code in (123, 161):
        return "its name has characters Windows doesn't allow"
    if code == 17:
        return "the _Incoming folder is on a different drive from your library"
    if getattr(exc, "errno", None) == 28 or code in (39, 112):
        return "the disk is full"
    if isinstance(exc, _NoDrive):
        return "the drive it goes to can't be found"
    if isinstance(exc, FileNotFoundError):
        return "the file couldn't be found any more"
    return "Windows said: %s" % (getattr(exc, "strerror", None) or exc)


class _TooLong(OSError):
    pass


class _NoDrive(FileNotFoundError):
    pass


_STYLES = {}   # library folder -> how it stores singles


class Library:
    """`options`: singles ("match", "folders" or "loose"), use_types, single_max, album_min,
    name_style and tidy (see the Controls page); anything left out stays as it always was."""

    def __init__(self, root, release_type=None, tries=6, pause=0.5, options=None):
        options = options or {}
        self.singles = options.get("singles", "match")
        self.style = options.get("folders") or FOLDERS[0 if options.get("use_types", True) else 1][1]
        self.labelled = bool(options.get("split_av")) and "{album}" in self.style
        if self.labelled and self.singles == "match":          # each half needs the single's own folder
            self.singles = "folders"
        self.use_types = "{type}" in self.style
        self.usual = self.style in (FOLDERS[0][1], FOLDERS[1][1])     # arranged as it always was
        self.type_folders = bool(options.get("type_folders"))     # every artist gets Albums, EPs and Singles
        self.single_max, self.album_min = options.get("single_max", 3), options.get("album_min", 10)
        self.name_style, self.tidy = options.get("name_style") or namer.NORMAL, options.get("tidy") or (lambda t: t)
        self.root = Path(root)
        self.incoming = self.root / INCOMING
        self.later = None                      # empty folders to remove when the download is over (tidy_later)
        self.ask_type = release_type or MUSICBRAINZ.release_type
        self.tries, self.pause = tries, pause
        self._types = {}            # (artist, release) -> (type, check) for this run

    # ---- _Incoming --------------------------------------------------------
    def output_template(self):
        return str(self.incoming / TEMPLATE)

    def incoming_files(self):
        """Every song waiting in _Incoming (not the ones already set aside)."""
        found = []
        for base, dirs, files in os.walk(self.incoming):
            if Path(base) == self.incoming:
                dirs[:] = [d for d in dirs if d not in (OWNED, UNFINISHED, VIDEOS)]
            found += [Path(base) / f for f in files if Path(f).suffix.lower() in AUDIO]
        return found

    def read_path(self, path):
        """What the song's place in _Incoming says about it, or None."""
        try:
            parts = Path(path).relative_to(self.incoming).parts
        except ValueError:
            return None
        if len(parts) == 1:                    # its name was too long for its folders: ask the song itself
            return self._read_inside(Path(path))
        if len(parts) != 4:
            return None
        artist, count, album, name = parts
        stem, ext = os.path.splitext(name)
        number, dash, title = stem.partition(" - ")
        if not dash or not title.strip() or (number.strip() and not number.strip().isdigit()):
            return None
        return Song(artist, int(count) if count.isdigit() else 0, album,
                    int(number) if number.strip() else 0, title.strip(), ext)

    @staticmethod
    def _read_inside(path):
        import organizer
        title, artists, _, spotify, album, owner, track, total = organizer.read_tags(path)[:8]
        if not (spotify and title and album and (owner or artists)):      # not one of our downloads
            return None
        return Song(owner or artists[0], total or 0, album, track or 0, title, path.suffix)

    # ---- where a song belongs --------------------------------------------
    def singles_style(self):
        """("loose" or "folders", number loose, number in their own folder)."""
        if self.singles in ("loose", "folders"):
            return self.singles, 0, 0
        known = _STYLES.get(str(self.root))
        if known is None:
            loose = folders = 0
            for artist in _entries(self.root):
                if not artist.is_dir() or skip_top_folder(artist.name):
                    continue
                try:                       # (Windows itself ignores upper/lower case here)
                    for entry in _entries(os.path.join(artist.path, "Singles")):
                        if entry.is_dir():
                            folders += 1
                        else:
                            loose += is_audio(Path(entry.name))
                except OSError:            # a folder Windows won't let us look into
                    continue
            known = ("loose" if loose > folders else "folders", loose, folders)
            if loose or folders:           # a big library takes a while to look through: only once
                _STYLES[str(self.root)] = known
        return known

    def singles_note(self):
        style, loose, folders = self.singles_style()
        if self.singles in ("loose", "folders"):
            return "Singles go %s, as you chose under Controls." % (
                "loose in the Singles folder" if style == "loose" else "in their own folder")
        if not loose and not folders:
            return ("Your library has no singles yet, so each single gets its own release "
                    "folder inside Singles.")
        counts = "%d loose, %d in their own folder" % (loose, folders)
        if style == "loose":
            return "Your library keeps singles loose in the Singles folder (%s), so new ones go there too." % counts
        return ("Your library keeps singles in their own release folder (%s), so new ones do too."
                % counts)

    def _type_for(self, song):
        """(type, needs checking) from how many tracks the whole release has."""
        key = (same_key(song.artist), same_key(song.album))
        if key not in self._types:
            self._types[key] = self._work_out_type(song)
        return self._types[key]

    def _work_out_type(self, song):
        n = song.count
        if 1 <= n <= self.single_max:
            return "Singles", False
        if n >= self.album_min:
            return "Albums", False
        if EP_RE.search(song.album):
            return "EPs", False
        answer = self.ask_type(song.artist, song.album)
        if answer in TYPES:
            return answer, False
        return ("EPs" if n <= 6 else "Albums"), True

    def quick_type(self, count, album):
        """The type from the number of songs alone, without asking MusicBrainz."""
        if 1 <= count <= self.single_max:
            return "Singles"
        return "EPs" if count < self.album_min and (EP_RE.search(album) or 0 < count <= 6) else "Albums"

    def artist_folder(self, artist):
        """The artist's folder: the one you have, or where a new one would go."""
        folder = find_folder(self.root, artist, skip_top_folder)
        if folder is None:
            name = safe_name(artist)
            if skip_top_folder(name):      # an artist called "Review" must not use that folder
                name = safe_name(name.lstrip("_ ") + " (artist)")
            folder = find_folder(self.root, name) or self.root / name
        return folder

    def release_folder(self, artist_dir, kind, album):
        """(folder, type, is it loose) for a release of type `kind`; the folder you have, if any."""
        existing = {}
        for t in TYPES:
            found = find_folder(find_folder(artist_dir, t) or artist_dir / t, album)
            if found:
                existing[t] = found
        if not self.use_types:
            name = safe_name(album)
            if same_key(name) in {same_key(t) for t in TYPES}:
                name += " (release)"
            for t, found in existing.items():
                return found, t, False
            return find_folder(artist_dir, name) or artist_dir / name, "", False
        if kind in existing:
            return existing[kind], kind, False
        type_dir = find_folder(artist_dir, kind) or artist_dir / kind
        if kind == "Singles" and self.singles_style()[0] == "loose":
            return type_dir, kind, True
        return type_dir / safe_name(album), kind, False

    def folder_for(self, artist, kind, album, year="", genre=""):
        """(folder, is it loose) for any way of arranging folders, using the folders you have."""
        values = {"artist": artist, "type": kind, "album": album, "year": year, "genre": genre}
        style, loose = self.style, "{album}" not in self.style
        if (kind == "Singles" and self.use_types and "{album}" in style.split("/")[-1]
                and (self.singles_style()[0] if style.startswith("{artist}/{type}/") else self.singles) == "loose"):
            style, loose = style.rpartition("/")[0], True
        folder, pieces = self.root, style.split("/")
        for piece in pieces:
            for name in fill_folders(piece, values):
                name = safe_name(name)
                if piece != "{type}" and same_key(name) in {same_key(t) for t in TYPES + (VIDEOS,)}:
                    name += " (artist)" if piece == "{artist}" else " (release)"
                if folder == self.root and skip_top_folder(name):
                    name = safe_name(name.lstrip("_ ") + " (artist)")
                skip = skip_top_folder if folder == self.root else lambda n: False
                found = find_folder(folder, name, skip)
                folder = found or folder / name
        return folder, loose

    def inside(self, release, loose=False, rename=False):
        """Where a release's songs go: its "Album (Audio)" folder, or the release's own folder.

        A release whose songs were filed before there were halves stays together, until you
        rearrange your folders (`rename`)."""
        release = Path(release)
        if loose or rename and not self.labelled:
            return release
        here = _entries(release)
        mine = next((e.name for e in here if e.is_dir() and e.name.casefold().endswith(AUDIO_LABEL.casefold())
                     and is_half(e.name, release.name)), None)
        if mine:
            return release / mine
        if not self.labelled or not rename and any(is_audio(Path(e.name)) for e in here):
            return release
        half = release / safe_name(release_name(release.name) + AUDIO_LABEL)
        return half if len(str(half)) < MAX_PATH - 70 else release      # or the names get too long for Windows

    @staticmethod
    def _whole(folder):
        """The release's folder, given the one its songs go in."""
        return folder.parent if is_half(folder.name, folder.parent.name) else folder

    def _place_styled(self, song, forced, path):
        kind, check = (forced, False) if forced in TYPES else self._type_for(song) if self.use_types else ("", False)
        year = genre = ""
        if path and ("{year}" in self.style or "{genre}" in self.style):
            import organizer
            genre, _, year = organizer.read_tags(path)[8:11]
        tries = [kind] + [t for t in TYPES if self.use_types and not forced and t != kind]
        for t in tries:                    # reuse the release you have, whatever type it's under
            folder, loose = self.folder_for(song.artist, t, song.album, year, genre)
            if t != kind and not loose and folder.is_dir():
                return Path(safe_name(song.artist)), t, folder, loose, False
        folder, loose = self.folder_for(song.artist, kind, song.album, year, genre)
        return Path(safe_name(song.artist)), kind, folder, loose, check

    def place_for(self, song, forced=None, path=None):
        """(artist folder, type, release folder or the Singles folder, is it loose, check type).

        `forced`: the type you chose yourself.
        """
        artist_dir, kind, folder, loose, check = self._release_for(song, forced, path)
        return artist_dir, kind, self.inside(folder, loose), loose, check

    def _release_for(self, song, forced, path):
        if not self.usual:
            return self._place_styled(song, forced, path)
        artist_dir = self.artist_folder(song.artist)
        if forced in TYPES and self.use_types:
            folder, kind, loose = self.release_folder(artist_dir, forced, song.album)
            return artist_dir, kind, folder, loose, False
        existing = {t: found for t in TYPES
                    if (found := find_folder(find_folder(artist_dir, t) or artist_dir / t, song.album))}
        if len(existing) == 1:             # reuse it, whatever type it's under
            (kind, release_dir), = existing.items()
            return artist_dir, kind, release_dir, False, False
        if not self.use_types:
            folder, kind, loose = self.release_folder(artist_dir, "", song.album)
            return artist_dir, kind, folder, loose, False

        kind, check = self._type_for(song)
        if existing:
            kind = kind if kind in existing else next(iter(existing))
            return artist_dir, kind, existing[kind], False, False
        folder, kind, loose = self.release_folder(artist_dir, kind, song.album)
        return artist_dir, kind, folder, loose, check

    def preview(self, path):
        """Where a song in _Incoming would go, without moving it; None if that isn't clear."""
        song = self.read_path(path)
        if song is None:
            return None
        artist_dir, kind, folder, loose, check = self.place_for(song, path=path)
        return {"title": song.title, "artist": artist_dir.name, "type": kind,
                "release": song.album if loose else self._whole(folder).name, "check": check}

    def file_name(self, song):
        return safe_name(namer.file_stem(self.name_style, song.track, self.tidy(song.title), song.artist,
                                         song.album) + song.ext)

    def _beside_song(self, song):
        """The same, for a song in a release's folder already."""
        folder = self._whole(Path(song).parent) if song else self.root
        if folder == self.root or self.root not in folder.parents:
            return None
        if re.match(r"(?:cd|dis[ck])\s*\d+$", folder.name, re.I):
            folder = folder.parent
        if len(folder.relative_to(self.root).parts) != len(self.style.split("/")):
            return None
        return self._half(folder)

    @staticmethod
    def _half(release):
        mine = [e.name for e in _entries(release) if e.is_dir() and is_half(e.name, release.name)
                and not e.name.casefold().endswith(AUDIO_LABEL.casefold())]
        half = release / (mine[0] if mine else safe_name(release_name(release.name) + VIDEO_LABEL))
        return half if len(str(half)) < MAX_PATH - 70 else None

    def _beside(self, artist, album):
        """The "Album (Video)" folder inside the album's folder, or None."""
        wanted = loose_key(safe_name(album))
        base = self.artist_folder(artist) if self.style.startswith("{artist}") else self.root
        depth = len(self.style.split("/"))
        for here, dirs, _ in os.walk(base):
            if len(Path(here).relative_to(self.root).parts) >= depth:
                dirs[:] = []
                continue
            if Path(here) == self.root:
                dirs[:] = [d for d in dirs if not skip_top_folder(d)]
            for d in sorted(dirs):
                if loose_key(release_name(d)) == wanted and (base != self.root or same_key(artist) in map(
                        same_key, Path(here).relative_to(self.root).parts)):
                    return self._half(Path(here) / d)
        return None

    def video_folder(self, artist, title, album="", song=None, total=0, year="", genre=""):
        """The folder a music video goes in: the "(Video)" half of the release its song is on."""
        if self.labelled:
            beside = self._beside_song(song) or album and self._beside(artist, album) or None
            if beside:
                return beside
            kind = self.quick_type(total, album) if album and (total or simple(album) != simple(title)) else "Singles"
            release, loose = self.folder_for(artist, kind, album or title, str(year or "")[:4], genre or "")
            return release if loose else self._half(release) or release
        return self._video_place(artist, title)[0].parent

    def video_place(self, artist, title, album="", song=None, total=0):
        """(where a music video goes, the one you already have or None). `song`: the song it belongs to, if it's there."""
        place, mine = self._video_place(artist, title)
        if mine:
            return place, mine
        folder = self.video_folder(artist, title, album, song, total)
        for e in _entries(folder):
            if not e.is_dir() and simple(Path(e.name).stem) == simple(safe_name(title)):
                return folder / e.name, Path(e.path)
        return folder / place.name, None

    def start_artist(self, folder):
        """Give the artist an Albums, an EPs and a Singles folder, unless they're there. Returns how many were made."""
        n = 0
        for t in TYPES:
            if find_folder(folder, t) is None:
                try:
                    os.mkdir(Path(folder) / t)
                    n += 1
                except OSError:
                    pass
        return n

    def _start(self, folder):
        """The same, for whichever artist `folder` belongs to, when that's switched on."""
        folder = Path(folder)
        if self.type_folders and self.style.startswith("{artist}/{type}/") and self.root in folder.parents:
            artist = folder.relative_to(self.root).parts[0]
            if not skip_top_folder(artist):
                self.start_artist(self.root / artist)

    def _video_place(self, artist, title):
        if self.style.startswith("{artist}/") or self.style == "{artist}":
            folder = self.artist_folder(artist) / VIDEOS
        else:                              # "Albums > Artist" gets "Videos > Artist"
            parts = self.style.split("/")
            parts = [re.sub(r"\{(type|genre)\}", VIDEOS, p) for p in parts[:[("{artist}" in p) for p in parts].index(True) + 1]]
            folder = self.root
            for piece in parts:
                for name in fill_folders(piece, {"artist": artist}):
                    folder = find_folder(folder, safe_name(name)) or folder / safe_name(name)
            if VIDEOS not in parts:
                folder = folder / VIDEOS
        for e in _entries(folder):
            if not e.is_dir() and simple(Path(e.name).stem) == simple(safe_name(title)):
                return folder / e.name, Path(e.path)
        return folder / safe_name(title + ".mp4"), None

    def _already_there(self, folder, song, loose):
        """The library's own copy of this song in `folder`, or None."""
        title, artist, own = simple(song.title), simple(song.artist), simple(Path(self.file_name(song)).stem)
        folder = folder if loose else self._whole(folder)
        names = [(e.name, e.path) for e in _entries(folder) if not e.is_dir()]
        if not loose:                      # "Disc 1" folders and the like
            for sub in _entries(folder):
                if sub.is_dir():
                    names += [(e.name, e.path) for e in _entries(sub.path) if not e.is_dir()]
        for name, path in names:
            if not is_audio(Path(name)):
                continue
            stem = Path(name).stem
            if simple(stem) in (title, artist + title, own):      # no track number in the name
                return Path(path)
            m = NUMBERED_RE.match(stem)
            if m and int(m.group(1)) == song.track and simple(m.group(2)) in (title, artist + title):
                return Path(path)
        return None

    # ---- moving -----------------------------------------------------------
    def _move(self, src, dst):
        """Move without ever replacing a file. Waits a little if the file is busy."""
        for attempt in range(self.tries):
            try:
                if os.path.lexists(dst):
                    raise FileExistsError(str(dst))
                os.rename(src, dst)        # on Windows this refuses to replace a file
                return
            except PermissionError:        # a virus scan or OneDrive often lets go quickly
                if attempt == self.tries - 1:
                    raise
                time.sleep(self.pause)

    @staticmethod
    def _make_folder(folder):
        """Create `folder`; returns the folders that had to be made, deepest first."""
        made, folder = [], Path(folder)
        missing = []
        while not folder.exists():
            if folder.parent == folder:    # not even the drive is there: there's nothing above it to look at
                raise _NoDrive(2, "The drive can't be found", str(folder))
            missing.append(folder)
            folder = folder.parent
        for step in reversed(missing):
            os.mkdir(step)
            made.insert(0, step)
        return made

    @staticmethod
    def _tidy(folders):
        """Remove folders that are empty (Windows refuses if anything is in them)."""
        for folder in folders:
            try:
                os.rmdir(folder)
            except OSError:
                break

    def _tidy_incoming(self, src):
        parents = [p for p in Path(src).parents if self.incoming in p.parents]
        if self.later is None:
            self._tidy(parents)
        else:
            self.later.append(parents)

    def tidy_later(self):
        """While songs still come in, an empty folder in _Incoming may be the one the next song is about to be saved in. So they
        stay until tidy_now()."""
        self.later = []

    def tidy_now(self):
        waiting, self.later = self.later or [], None
        for parents in waiting:
            self._tidy(parents)

    def file_song(self, path, forced=None):
        """File one finished song. Never raises: a problem becomes a "stuck" Result.

        `forced`: the type (Albums, EPs or Singles) you chose yourself.
        """
        path = Path(path)
        blank = Result("stuck", path.name, "", "", "", "", False, False, "")
        song = self.read_path(path)
        if song is None:
            return blank._replace(reason="I couldn't tell which artist and release it belongs to")
        made = []
        try:
            artist_dir, kind, folder, loose, check = self.place_for(song, forced, path)
            result = blank._replace(artist=artist_dir.name, type=kind,
                                    release="" if loose else self._whole(folder).name, check_type=check)
            copy = self._already_there(folder, song, loose)
            if copy:
                aside = self.incoming / OWNED
                self._make_folder(aside)
                dest = free_name(aside, path.name)
                self._move(path, dest)
                self._tidy_incoming(path)
                return result._replace(kind="owned", dest=str(copy.parent), check_type=False)
            dest = folder / self.file_name(song)
            if len(str(dest)) > MAX_PATH:
                raise _TooLong("path too long")
            made = self._make_folder(folder)
            self._move(path, dest)
            self._tidy_incoming(path)
            self._start(folder)
            self.filed_as = dest
            return result._replace(kind="filed", dest=str(folder), new_folder=bool(made))
        except OSError as exc:
            self._tidy(made)
            return blank._replace(reason=plain_reason(exc))

    def set_aside(self, path):
        """Move a half-finished download out of the way, so it's fetched fresh next time."""
        try:
            folder = self.incoming / UNFINISHED
            self._make_folder(folder)
            self._move(path, free_name(folder, Path(path).name))
            if self.incoming in Path(path).parents:
                self._tidy_incoming(path)
            return True
        except OSError:
            return False


# --------------------------------------------------------------------------
# Telling the person
# --------------------------------------------------------------------------

def songs(n):
    return "%d song%s" % (n, "" if n == 1 else "s")


def summary(results, failed=0):
    """One or two plain sentences: where everything went."""
    filed = [r for r in results if r.kind == "filed"]
    owned = [r for r in results if r.kind == "owned"]
    stuck = [r for r in results if r.kind == "stuck"]
    held = [r for r in results if r.kind == "held"]
    out = []
    if filed:
        places = list(dict.fromkeys((r.artist, r.type, r.release) for r in filed))
        artists = list(dict.fromkeys(r.artist for r in filed))
        if len(places) == 1:
            out.append("Filed in " + " > ".join(p for p in places[0] if p))
        elif len(artists) == 1:
            out.append("%s filed under %s, in %d releases" % (songs(len(filed)), artists[0], len(places)))
        else:
            out.append("%s filed across %d artists" % (songs(len(filed)), len(artists)))
    if held:
        out.append("%s waiting for your OK on the Download page" % (songs(len(held)) + (" is" if len(held) == 1 else " are")))
    if owned:
        out.append("Already in your library" if len(owned) == 1 and not filed and not stuck and not held
                   else "%s already in your library" % songs(len(owned)))
    if failed:
        out.append("%s couldn't be downloaded" % songs(failed))
    unsure = list(dict.fromkeys(r.release for r in filed if r.check_type))
    if unsure:
        out.append("Check type: I had to guess whether %s %s" % (
            " and ".join("“%s”" % u for u in unsure[:3]) + (" (and others)" if len(unsure) > 3 else ""),
            "is an album or an EP" if len(unsure) == 1 else "are albums or EPs"))
    if stuck:
        shown = "; ".join("“%s”: %s" % (r.name, r.reason) for r in stuck[:3])
        more = "; and %d more" % (len(stuck) - 3) if len(stuck) > 3 else ""
        out.append("%s couldn't be filed and stayed in the _Incoming folder (%s%s)"
                   % (songs(len(stuck)), shown, more))
    return ". ".join(out) + ("." if len(out) > 1 else "")


def best_folder(results, root):
    """The folder to show in File Explorer for these songs."""
    dests = list(dict.fromkeys(r.dest for r in results if r.kind in ("filed", "owned") and r.dest))
    if not dests:
        return ""
    if len(dests) == 1:
        return dests[0]
    try:
        common = os.path.commonpath(dests)
    except ValueError:
        return str(root)
    return common
