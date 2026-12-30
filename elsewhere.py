"""Apple Music, or a song or artist's name, next to the music on this PC: what you don't have yet.

Reading a page or searching changes nothing. Songs you choose come from Spotify when the very same
song is there, and from other sites (YouTube Music and the like) when it isn't.
"""

import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import cloud
import library_sorter
import organizer
import smart

APPLE_HOSTS = ("music.apple.com", "geo.music.apple.com", "embed.music.apple.com", "itunes.apple.com")


def apple_link(text):
    """(a clean link, "") for an Apple Music page; ("", "") when it isn't one; ("", why) when it's one I can't read."""
    text = text.strip().strip("<>\"'")
    if not re.match(r"(?:https?://)?(?:[\w-]+\.)*apple\.com/", text, re.I):
        return "", ""
    if not re.match(r"https?://", text, re.I):
        text = "https://" + text
    try:
        url = urllib.parse.urlparse(text)
    except ValueError:
        return "", "That isn't an Apple Music link I can read."
    if (url.hostname or "").lower() not in APPLE_HOSTS:
        return "", "That isn't an Apple Music link. Open a playlist, album or song in Apple Music, then copy its link."
    parts = [p for p in url.path.split("/") if p]
    if len(parts) < 3 or parts[1] not in ("album", "playlist", "song", "artist"):
        return "", "Paste the link to a playlist, an album or a song in Apple Music."
    keep = urllib.parse.parse_qs(url.query).get("i") or []
    return "https://music.apple.com/" + "/".join(parts) + ("?i=" + keep[0] if keep and keep[0].isdigit() else ""), ""


def _fetch(link):
    req = urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                                              "(KHTML, like Gecko) Chrome/131.0 Safari/537.36", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=25) as reply:
        return reply.read(20_000_000).decode("utf-8", "replace")


def read_apple(link):
    """(name, [songs], how many the page says it has). Songs: {id, title, artists, seconds, art, link}."""
    try:
        page = _fetch(link)
    except urllib.error.HTTPError as exc:
        raise organizer._Plain("Apple Music says there's nothing at that link. Copy it again from the Share menu." if exc.code == 404
                               else "Apple Music didn't answer properly. Try again in a minute.")
    except (OSError, ValueError):
        raise organizer._Plain("Apple Music couldn't be reached. Check your internet connection, then try again.")
    m = re.search(r'<script type="application/json" id="serialized-server-data">(.*?)</script>', page, re.S)
    if not m:
        return _from_ld(page)
    try:
        data = json.loads(m.group(1))
        data = data.get("data", data) if isinstance(data, dict) else data
        sections = (data[0] if isinstance(data, list) else data)["data"]["sections"]
    except (ValueError, KeyError, IndexError, TypeError):
        return _from_ld(page)
    name, total, cover, owner, songs = "", 0, "", "", []
    for s in sections:
        items = s.get("items") or []
        if s.get("itemKind") == "containerDetailHeaderLockup" and items:
            head = items[0]
            name, total = str(head.get("title") or ""), int(head.get("trackCount") or 0)
            cover = _art(head.get("artwork"))
            owner = ", ".join(str(x.get("title") or "") for x in head.get("subtitleLinks") or [] if isinstance(x, dict)).strip(", ")
        elif s.get("itemKind") == "trackLockup":
            for it in items:
                ident = str(((it.get("contentDescriptor") or {}).get("identifiers") or {}).get("storeAdamID") or it.get("id") or "")
                title = str(it.get("title") or "").strip()
                if not title or not ident or it.get("isDisabled"):
                    continue
                who = str(it.get("artistName") or owner or "").strip()
                songs.append({"id": "am" + ident, "title": title, "artists": [who] if who else ["Unknown artist"],
                              "seconds": round((it.get("duration") or 0) / 1000), "art": _art(it.get("artwork")) or cover,
                              "link": "https://music.apple.com/song/" + ident if ident.isdigit() else ""})
    one = (urllib.parse.parse_qs(urllib.parse.urlparse(link).query).get("i") or [""])[0]
    if one:
        songs = [s for s in songs if s["id"] == "am" + one] or songs
    return html.unescape(name), songs, total


def _art(artwork):
    url = str(((artwork or {}).get("dictionary") or {}).get("url") or "")
    return url.replace("{w}x{h}", "600x600").replace("{f}", "jpg").replace("{c}", "bb") if url else ""


def _from_ld(page):
    """The plainer description some pages carry instead."""
    for block in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            d = json.loads(block)
        except ValueError:
            continue
        tracks = d.get("track") or (d.get("tracks") if isinstance(d.get("tracks"), list) else None) or []
        if not tracks:
            continue
        by = d.get("byArtist") or {}
        owner = by.get("name") if isinstance(by, dict) else ""
        songs = []
        for i, t in enumerate(tracks):
            t = t.get("item", t) if isinstance(t, dict) else {}
            who = t.get("byArtist") or {}
            who = (who[0] if isinstance(who, list) and who else who).get("name") if isinstance(who, (dict, list)) and who else owner
            m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(t.get("duration") or ""))
            secs = sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else 0
            if t.get("name"):
                songs.append({"id": "am%s-%d" % (re.sub(r"\D", "", str(t.get("url") or "")) or "x", i), "title": html.unescape(t["name"]),
                              "artists": [html.unescape(who or "Unknown artist")], "seconds": secs, "art": "", "link": str(t.get("url") or "")})
        return html.unescape(str(d.get("name") or "")), songs, len(tracks)
    raise organizer._Plain("There are no songs on that Apple Music page I can read. Paste the link to a playlist, an album or a song.")


class Elsewhere(cloud.Cloud):
    """Like the SoundCloud check, for Apple Music links and for typed names (searched on Spotify)."""

    def __init__(self, app, more):
        super().__init__(app, more)
        self.store = Path(app.book.folder) / "elsewhere.json"
        kept = organizer.Organizer._load(self.store)
        self.link = kept.get("link") if isinstance(kept.get("link"), str) else ""
        self.same = dict(kept.get("same") or {})
        self.different, self.ignored = set(kept.get("different") or []), dict(kept.get("ignored") or {})
        self.site, self.kind = "Apple Music", ""

    def snapshot(self):
        out = super().snapshot()
        with self.lock:
            out.update(kind=self.kind, site=self.site)
        return out

    def start(self, text):
        text = " ".join(str(text or "").split())[:300]
        if not text:
            return False, "Paste a link, or type a song or an artist."
        link, why = apple_link(text)
        if why:
            return False, why
        if not link and re.match(r"(?:https?://|www\.)\S+$", text, re.I):
            return False, "Paste a Spotify, SoundCloud or Apple Music link, or type a song or an artist."
        with self.lock:
            if self.status == "running":
                return False, "It's busy already. Wait a moment."
            if (link or text) != self.link:
                self.result = None
            self.link = link or text
        self.save()
        if link:
            return self._begin("Reading Apple Music…", self._apple, link)
        return self._begin("Looking on Spotify…", self._named, text)

    def _apple(self, link):
        name, songs, total = read_apple(link)
        if not songs:
            raise organizer._Plain("There are no songs on that Apple Music page I can read. If it's your own playlist, share it publicly first.")
        seen, out = set(), []
        for s in songs:
            if s["id"] not in seen:
                seen.add(s["id"])
                out.append(dict(s, said=s["title"], by=s["artists"][0], locked=False))
        short = "Apple Music shows the first %s of its %s songs, so only those were compared." % (format(len(songs), ","), format(total, ",")) \
            if total > len(songs) else ""
        self._keep_run("apple", "Apple Music", name, out, short)

    def _named(self, words):
        found = self.more._spotify_list(words, 20)
        if not found:
            raise organizer._Plain("Spotify found nothing for “%s”. Check the spelling, or paste a link instead." % words)
        seen, out = set(), []
        for f in found:
            ident = f["link"].rsplit("/", 1)[-1]
            twin = (organizer.title_key(f["title"]), tuple(sorted(organizer.artist_keys(f["artists"]))), round((f["seconds"] or 0) / 3))
            if ident in seen or twin in seen:
                continue
            seen.update((ident, twin))
            out.append({"id": ident, "title": f["title"], "artists": f["artists"] or ["Unknown artist"], "seconds": f["seconds"], "art": f.get("art") or "",
                        "link": f["link"], "said": f["title"], "by": (f["artists"] or [""])[0], "locked": False, "album": f.get("album") or ""})
        bare = lambda x: " ".join(re.findall(r"\w+", organizer.plain(x).casefold()))
        asked = bare(words).split()
        exact = [s for s in out if all(w in bare(" ".join([s["title"]] + s["artists"])) for w in asked)]
        self._keep_run("name", "Spotify", "“%s”" % words, exact or out, "" if exact else "Nothing matched every word, so these are Spotify's closest.")

    def _keep_run(self, kind, site, name, songs, notes):
        files = self._files()
        with self.lock:
            self.kind, self.site = kind, site
            self.songs, self.files, self.name, self.notes = songs, files, name, notes
            self.when = time.strftime("%I:%M %p").lstrip("0")
        self._sort()

    # ---- getting what's missing ------------------------------------------------------
    def _get(self, rows):
        with self.lock:
            kind = self.kind
        queue, lost = [], []
        if kind == "name":                          # these came from Spotify already
            queue = [{"id": r["id"], "title": r["title"], "artists": r["artists"], "seconds": r["seconds"]} for r in rows]
        else:
            for at in range(0, len(rows), 50):
                if self.stopping:
                    break
                self._say("Looking on Spotify first…", at, len(rows))
                part = rows[at:at + 50]
                found = {h["asked"]: h for h in self.more._on_spotify([{"artist": r["artists"][0], "title": r["title"]} for r in part])["rows"]}
                for r in part:
                    hit = found.get(" - ".join((r["artists"][0], r["title"])))
                    if hit and hit["sure"] and organizer.same_length(r, hit) and organizer.version_of(hit["title"]) == organizer.version_of(r["title"]):
                        if not hit["have"]:
                            queue.append({"id": hit["id"], "title": hit["title"], "artists": hit["artists"], "seconds": hit["seconds"]})
                    else:
                        lost.append(r)
        told = []
        if queue:
            ok, msg = self.app.add_songs(queue, "Missing songs from " + ("your search" if kind == "name" else self.site), "You have them already.")
            told.append("%s added to the queue." % library_sorter.songs(len(queue)) if ok else msg)
        if lost and not self.stopping:
            self._say("Looking on YouTube Music and other sites…", 0, len(lost))
            some = lost[:60]
            found = self.more.finder.rescue([{"artist": r["artists"][0], "title": smart.clean(r["title"])} for r in some])
            ids = [f["id"] for f in found if f and not f.get("have")]
            if ids:
                ok, msg = self.more.finder.get(ids, "Missing songs from " + self.site)
                told.append(msg)
            nowhere = sum(1 for f in found if not f) + len(lost) - len(some)
            if nowhere:
                told.append("%s couldn't be found on any site." % ("1 song" if nowhere == 1 else "%d songs" % nowhere))
        with self.lock:
            self.told = " ".join(told) or "You have them all already."
