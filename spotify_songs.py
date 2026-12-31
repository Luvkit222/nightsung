"""Lists the songs in public Spotify playlists, albums and songs, for the Organize page.

Uses the same no-sign-in reader spotDL uses. Prints "@@SPOTIFY@@{json}" lines for the app:
    {"list": 0, "name": "My mix", "songs": [...]}     some of link 0's songs
    {"list": 0, "name": "My mix", "end": true, "lost": 2}
    {"list": 0, "error": "..."}

With "--artist <name or link> <kinds> <single_max> <album_min>", an artist's releases instead:
    {"artist": {"id", "name"}, "others": [...]}       the artist, and others with that name
    {"releases": [{"id", "name", "kind", "year", "total"}], "listed": 43, "total": 43}
    {"release": "...", "songs": [...]}                 one release's songs
    {"error": "..."}

With "--sweep <file>", many artists, one after the other; only the releases you have songs from are read:
    {"at": "Artist", "found": true, "releases": [{"id", "name", "kind", "year", "songs"}]}

With "--new <file>", what many artists have put out lately:
    {"new": "Artist", "id": "...", "releases": [{"id", "name", "kind", "date", "songs"}]}
"""

import json
import re
import sys
import time

import catalog
import organizer
import spotdl_live

MARK = "@@SPOTIFY@@"


def report(**event):
    sys.stdout.write("\n" + MARK + json.dumps(event) + "\n")
    sys.stdout.flush()


def song(track):
    return {"id": track["id"], "title": track["name"], "seconds": round((track.get("duration_ms") or 0) / 1000),
            "artists": [a["name"] for a in track.get("artists") or [] if a.get("name")]}


def read(spotify, link):
    """(name, how many songs it says it has, the songs)"""
    kind, ident = link.rstrip("/").split("/")[-2:]
    if kind == "track":
        track = spotify.track(ident)
        return track["name"], 1, [track]
    if kind == "album":
        tracks = spotify.album_tracks(ident)["items"]
        return spotify.album(ident)["name"], len(tracks), tracks
    info = spotify.playlist(ident)
    entries = [i["track"] for i in spotify.playlist_items(ident)["items"]]
    tracks = [t for t in entries if t.get("type") == "track"]          # not podcasts
    total = (info.get("content") or {}).get("totalCount") or len(entries)
    return info["name"], total - (len(entries) - len(tracks)), tracks


def find_artist(artists, who):
    """(the artist, others it could be), from a name or a link."""
    m = re.search(r"artist[/:]([A-Za-z0-9]{22})", who)
    if m:
        found = artists.get_artist(m.group(1))["data"]["artistUnion"]
        return {"id": m.group(1), "name": found["profile"]["name"]}, []
    items = artists.query_artists(who, limit=10)["data"]["searchV2"]["artists"]["items"]
    found = []
    for i in items:
        data = i.get("data") or {}
        name, uri = (data.get("profile") or {}).get("name"), data.get("uri") or ""
        if name and uri.startswith("spotify:artist:"):
            found.append({"id": uri.rsplit(":", 1)[-1], "name": name})
    key = organizer.simple(organizer.plain(who))
    found.sort(key=lambda a: organizer.simple(organizer.plain(a["name"])) != key)
    return (found[0], found[1:5]) if found else (None, [])


def read_artist(who, kinds, single_max, album_min):
    from spotapi import Artist
    from SpotipyFree import Spotify
    artists, spotify = Artist(), Spotify()
    artist, others = find_artist(artists, who)
    if not artist:
        return report(error="no artist")
    report(artist=artist, others=others)
    releases, listed, total = discography(artists, artist, kinds, single_max, album_min)
    report(releases=releases, listed=listed, total=total)
    for r in releases:
        songs, problem = release_songs(spotify, r["id"])
        report(release=r["id"], songs=songs, **({"error": problem} if problem else {}))
        time.sleep(0.1)


def release_songs(spotify, ident):
    """(the songs, what went wrong)"""
    for attempt in (1, 2):
        try:
            return [song(t) for t in spotify.album_tracks(ident)["items"] if t.get("id") and t.get("name")], ""
        except Exception as exc:
            problem = "%s: %s" % (type(exc).__name__, exc)
            time.sleep(1)
    return [], problem


def cover_of(release):
    """The smallest picture of a release that's still clear, or ""."""
    try:
        pics = [s for s in release["coverArt"]["sources"] if str(s.get("url") or "").startswith("https://")]
    except (KeyError, TypeError):
        return ""
    pics.sort(key=lambda s: abs((s.get("width") or 300) - 300))
    return pics[0]["url"] if pics else ""


def discography(artists, artist, kinds, single_max, album_min):
    """(an artist's releases, how many Spotify listed, how many it says there are)"""
    listed, total, offset = [], 0, 0
    while True:
        page = artists.get_artist_discography(artist["id"], section="all", offset=offset, limit=50)
        page = page["data"]["artistUnion"]["discography"]["all"]
        items = page.get("items") or []
        total = page.get("totalCount") or len(items)
        listed += items
        offset += 50
        if not items or offset >= total:
            break
    releases, seen = [], set()
    for item in listed:
        try:
            r = item["releases"]["items"][0]       # the others are the same release again
            one = {"id": r["id"], "name": r["name"], "type": r.get("type") or "", "total": r["tracks"]["totalCount"],
                   "year": (r.get("date") or {}).get("year") or "", "cover": cover_of(r)}
        except (KeyError, IndexError, TypeError):
            continue
        one["kind"] = catalog.kind_of(one, single_max, album_min)
        key = (organizer.simple(one["name"]), one["total"])
        if one["kind"] in kinds and key not in seen:
            seen.add(key)
            releases.append(one)
    return releases, len(listed), total


def sweep(job):
    """Every artist of a library. Keeps going past the ones that can't be read."""
    from spotapi import Artist
    from SpotipyFree import Spotify
    artists, spotify = Artist(), Spotify()
    for one in job["artists"]:
        try:
            report(at=one["name"], **sweep_one(artists, spotify, one, job))
        except Exception as exc:
            report(at=one["name"], error="%s: %s" % (type(exc).__name__, exc))
            time.sleep(2)
        time.sleep(0.2)


def sweep_one(artists, spotify, one, job):
    artist, _ = find_artist(artists, one["name"])
    plain = lambda name: organizer.simple(organizer.plain(name))
    if not artist or plain(artist["name"]) != plain(one["name"]):
        return {"found": False, "releases": []}
    albums, titles, out = set(one["albums"]), set(one["titles"]), []
    releases, _, _ = discography(artists, artist, job["kinds"], job["single_max"], job["album_min"])
    for r in releases:
        # only the ones you seem to have something of: reading every one of them would take days
        if catalog.release_key(r["name"]) in albums or r["total"] <= 3 and organizer.title_key(r["name"]) in titles:
            songs, problem = release_songs(spotify, r["id"])
            if songs and not problem:
                out.append(dict(r, songs=songs))
            report(step=r["name"])
            time.sleep(0.1)
    return {"found": True, "releases": out}


def lately(job):
    """What each artist has put out since a day."""
    from spotapi import Artist
    from SpotipyFree import Spotify
    artists, spotify = Artist(), Spotify()
    for one in job["artists"]:
        try:
            ident, out = lately_one(artists, spotify, one, job)
            report(new=one["name"], id=ident, releases=out)
        except Exception as exc:
            report(new=one["name"], error="%s: %s" % (type(exc).__name__, exc))
            time.sleep(2)
        time.sleep(0.2)


def lately_one(artists, spotify, one, job):
    ident, plain = one.get("id") or "", lambda name: organizer.simple(organizer.plain(name))
    if not ident:
        artist, _ = find_artist(artists, one["name"])
        if not artist or plain(artist["name"]) != plain(one["name"]):
            return "", []
        ident = artist["id"]
    page = artists.get_artist_discography(ident, section="all", offset=0, limit=50)
    out, seen, today = [], set(job["known"]), time.strftime("%Y-%m-%d")
    names = set()
    for item in page["data"]["artistUnion"]["discography"]["all"].get("items") or []:
        r = new_one(item, job)
        if not r or not job["since"] <= r["date"] <= today or r["id"] in seen or (organizer.simple(r["name"]), r["total"]) in names:
            continue
        names.add((organizer.simple(r["name"]), r["total"]))
        songs, problem = release_songs(spotify, r["id"])
        if songs and not problem:
            out.append({"id": r["id"], "name": r["name"], "kind": r["kind"], "date": r["date"], "songs": songs, "cover": r["cover"]})
        time.sleep(0.1)
        if len(out) >= 12:
            break
    return ident, out


def new_one(item, job):
    """One release in an artist's list, with the day it came out; None when it doesn't say."""
    try:
        r = item["releases"]["items"][0]
        date = r.get("date") or {}
        day = str(date.get("isoString") or "")[:10]
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
            return None
        one = {"id": r["id"], "name": r["name"], "type": r.get("type") or "", "total": r["tracks"]["totalCount"], "date": day,
               "cover": next((p.get("url") or "" for p in (r.get("coverArt") or {}).get("sources") or []), "")}
    except (KeyError, IndexError, TypeError):
        return None
    one["kind"] = catalog.kind_of(one, job["single_max"], job["album_min"])
    return one


def look(link, single_max, album_min):
    """One link for the Download page: what it is, who it's by, its cover and its songs."""
    from SpotipyFree import Spotify
    kind, ident = link.rstrip("/").split("/")[-2:]
    if kind == "artist":
        from spotapi import Artist
        artists = Artist()
        union = artists.get_artist(ident)["data"]["artistUnion"]
        artist = {"id": ident, "name": union["profile"]["name"]}
        releases, _, _ = discography(artists, artist, ("Albums", "EPs", "Singles"), single_max, album_min)
        pics = ((union.get("visuals") or {}).get("avatarImage") or {}).get("sources") or []
        return report(look={"name": artist["name"], "cover": pics[0].get("url") if pics else "", "releases": releases,
                            "total": sum(r["total"] for r in releases)})
    if kind == "playlist":
        import threading
        info, problem = {}, []

        def about():
            try:
                info.update(Spotify().playlist(ident))
            except Exception as exc:
                problem.append(exc)

        side = threading.Thread(target=about)
        side.start()
        entries = [i.get("track") or {} for i in Spotify().playlist_items(ident)["items"]]
        side.join()
        if problem:
            raise problem[0]
        tracks = [t for t in entries if t.get("type") == "track"]          # not podcasts
        pics, owner = info.get("images") or [], info.get("owner") or {}
        about = {"name": info["name"], "by": owner.get("name") or owner.get("display_name") or "", "cover": pics[0].get("url") if pics else "", "said": info.get("description") or "",
                 "total": max(len(tracks), ((info.get("content") or {}).get("totalCount") or 0) - (len(entries) - len(tracks)))}
    elif kind == "album":
        album = Spotify().album(ident)
        tracks = album["tracks"]["items"]
        about = {"name": album["name"], "by": ", ".join(names(album.get("artists"))), "cover": cover_of(album) or cover_of({"coverArt": {"sources": album.get("images") or []}}),
                 "year": str((album.get("date") or {}).get("isoString") or album.get("release_date") or "")[:4], "total": len(tracks)}
    else:
        track = Spotify().track(ident)
        tracks = [track]
        about = {"name": track["name"], "by": ", ".join(names(track.get("artists"))), "total": 1,
                 "cover": cover_of({"coverArt": {"sources": (track.get("album") or {}).get("images") or []}})}
    songs = []
    for t in tracks:
        try:
            pics = (t.get("album") or {}).get("images") or []
            songs.append(dict(song(t), cover=cover_of({"coverArt": {"sources": pics}}) or (about["cover"] if kind != "playlist" else "")))
        except (KeyError, TypeError):
            pass
    report(look=about)
    for n in range(0, len(songs), 200):
        report(songs=songs[n:n + 200])


def names(artists):
    """Artists' names, in whichever shape Spotify's answer has them."""
    items = artists.get("items") if isinstance(artists, dict) else artists
    return [n for n in (a.get("name") or (a.get("profile") or {}).get("name") for a in items or []) if n]


def profile(user):
    """Somebody's public playlists: {"name", "lists": [{"link", "name", "by", "own", "cover"}]}."""
    import urllib.parse
    from spotapi.playlist import PublicPlaylist
    client = PublicPlaylist("37i9dQZF1DXcBWIGoYBM5M").base.client          # any playlist: it's only for the way in
    home = "https://spclient.wg.spotify.com/user-profile-view/v3/profile/" + urllib.parse.quote(user, safe="")
    name, lists = "", []

    def ask(address):
        got = client.get(address, authenticate=True, headers={"Accept": "application/json"})
        if got.status_code != 200 or not isinstance(got.response, dict):
            raise RuntimeError("Spotify answered %s" % got.status_code)
        return got.response

    name = str(ask(home + "?playlist_limit=1&artist_limit=0&episode_limit=0").get("name") or user)
    for offset in range(0, 1000, 200):
        page = ask(home + "/playlists?offset=%d&limit=200" % offset).get("public_playlists") or []
        for p in page:
            ident = str(p.get("uri") or "").rsplit(":", 1)[-1]
            if re.fullmatch(r"[A-Za-z0-9]{22}", ident) and p.get("name"):
                own = str(p.get("owner_uri") or "").rsplit(":", 1)[-1]
                lists.append({"link": "https://open.spotify.com/playlist/" + ident, "name": str(p["name"]), "by": str(p.get("owner_name") or ""),
                              "own": urllib.parse.unquote(own).casefold() == user.casefold(), "cover": str(p.get("image_url") or "")})
        if len(page) < 200:
            break
    report(name=name, lists=list({p["link"]: p for p in lists}.values()))


def main(links):
    spotdl_live.ask_once()
    from SpotipyFree import Spotify
    spotify = Spotify()
    for i, link in enumerate(links):
        try:
            name, total, tracks = read(spotify, link)
            songs = []
            for t in tracks:
                try:
                    songs.append(song(t))
                except (KeyError, TypeError):
                    pass
            for n in range(0, len(songs), 200):
                report(list=i, name=name, songs=songs[n:n + 200])
            report(list=i, name=name, end=True, lost=max(0, total - len(songs)))
        except Exception as exc:
            report(list=i, error="%s: %s" % (type(exc).__name__, exc))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--look"]:
        spotdl_live.ask_once()
        try:
            look(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
        except Exception as exc:
            report(error="%s: %s" % (type(exc).__name__, exc))
    elif sys.argv[1:2] == ["--profile"]:
        spotdl_live.ask_once()
        try:
            profile(sys.argv[2])
        except Exception as exc:
            report(error="%s: %s" % (type(exc).__name__, exc))
    elif sys.argv[1:2] == ["--sweep"]:
        spotdl_live.ask_once()
        with open(sys.argv[2], encoding="utf-8") as fh:
            sweep(json.load(fh))
    elif sys.argv[1:2] == ["--new"]:
        spotdl_live.ask_once()
        with open(sys.argv[2], encoding="utf-8") as fh:
            lately(json.load(fh))
    elif sys.argv[1:2] == ["--artist"]:
        spotdl_live.ask_once()
        try:
            read_artist(sys.argv[2], sys.argv[3].split(","), int(sys.argv[4]), int(sys.argv[5]))
        except Exception as exc:
            report(error="%s: %s" % (type(exc).__name__, exc))
    else:
        main(sys.argv[1:])
