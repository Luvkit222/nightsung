"""Runs scdl (https://github.com/scdl-org/scdl), the SoundCloud downloader, with what it's given.

scdl has no `python -m scdl`, so this starts it the way its own command does.
If it isn't installed, this says so with MISSING and stops.
"""

import json
import os
import sys
import time
from pathlib import Path

MISSING = "@@SCDL@@missing"

here = Path(__file__).resolve().parent
# none of the app's own files may stand in for a part of scdl or yt-dlp
sys.path = [p for p in sys.path if p and Path(p).resolve() != here]

try:
    from scdl.scdl import _main
except ImportError:
    print(MISSING, flush=True)
    sys.exit(3)

TELL = "@@SCDL@@"               # a line for the app: what happens to which song
AHEAD, WAVE = 40, 30            # so many songs are known before their turn comes; a long list comes in waves


def tell(event, **about):
    print(TELL + json.dumps(dict(about, e=event)), flush=True)


class Watch:
    """Tells the app what happens to each song, for the Live sort. It only listens in on yt-dlp, which does the work for scdl:
    whatever goes wrong in here, the download goes on."""

    def __init__(self):
        self.known, self.told, self.next, self.lists = {}, set(), [], 0
        self.over, self.now, self.last = set(), "", 0.0

    def safe(self, what, *args):
        try:
            return what(*args)
        except Exception as exc:
            print("[debug] watch: %s: %s" % (type(exc).__name__, exc), flush=True)

    def hear(self, answer):
        """Every song SoundCloud mentions in an answer: its name, who it's by, and its picture."""
        rows = answer if isinstance(answer, list) else [answer]
        for r in rows:
            if not isinstance(r, dict):
                continue
            if r.get("title") and r.get("id") and (r.get("kind") == "track" or "publisher_metadata" in r or "media" in r):
                user = r.get("user") or {}
                art = r.get("artwork_url") or user.get("avatar_url") or ""
                self.known[str(r["id"])] = {"id": str(r["id"]), "title": r["title"], "by": user.get("username") or "", "artist": (r.get("publisher_metadata") or {}).get("artist") or "",
                                            "cover": "" if "default_avatar" in art else art.replace("-large.", "-t300x300.")}
            for more in ("collection", "tracks", "track", "playlist"):
                if isinstance(r.get(more), (dict, list)):
                    self.hear(r[more])

    def list(self, ydl, entries):
        """A list is about to be downloaded. The songs in it that were got before are only counted."""
        ids = [str(e.get("id")) for e in entries if e and str(e.get("id") or "").isdigit() and not any(x in str(e.get("url")) for x in ("/sets/", "/playlists/"))]
        ids = [i for i in dict.fromkeys(ids) if i not in self.told and i not in self.next]
        had = [i for i in ids if ydl.in_download_archive({"id": i, "ie_key": "Soundcloud", "extractor_key": "Soundcloud"})]
        gone = set(had)
        ids = [i for i in ids if i not in gone]
        self.next = ids + self.next
        tell("list", n=len(ids), had=len(had))
        self.wave(ydl)

    def wave(self, ydl):
        part, self.next = self.next[:WAVE], self.next[WAVE:]
        blank = [i for i in part if i not in self.known]
        if blank:                                    # the end of a long playlist comes as numbers only
            ie = ydl.get_info_extractor("Soundcloud")
            ie.initialize()
            self.hear(ie._call_api("https://api-v2.soundcloud.com/tracks", "songs", note=False, query={"ids": ",".join(blank)}, headers=ie._HEADERS, fatal=False) or [])
        self.told.update(part)
        songs = [self.known[i] for i in part if i in self.known]
        if songs:
            tell("songs", songs=songs)

    def begins(self, ydl, ident):
        self.now = ident
        while self.next and (ident in self.next or len(self.told) - len(self.over) < AHEAD - WAVE):
            self.wave(ydl)

    def ends(self, ident):
        if ident in self.told:
            self.over.add(ident)

    def moved(self, data):
        ident = str((data.get("info_dict") or {}).get("id") or self.now)
        done, size = data.get("downloaded_bytes") or 0, data.get("total_bytes") or data.get("total_bytes_estimate") or 0
        share = data["fragment_index"] / data["fragment_count"] if data.get("fragment_count") and data.get("fragment_index") else done / size if size else 0
        if data.get("status") == "finished" or time.monotonic() - self.last > 0.25:
            self.last = time.monotonic()
            tell("step", id=ident, p=round(min(1, share) * .9, 3) if data.get("status") != "finished" else .92)


def listen_in():
    """Puts a Watch next to yt-dlp."""
    import yt_dlp
    from yt_dlp.extractor.soundcloud import SoundcloudBaseIE
    watch, Ydl = Watch(), yt_dlp.YoutubeDL
    real_call, real_make, real_info, real_result, real_error = SoundcloudBaseIE._call_api, Ydl.__init__, Ydl.process_info, Ydl.process_ie_result, Ydl.report_error
    listing = "_YoutubeDL__process_playlist"
    real_list = getattr(Ydl, listing)

    def call(self, *args, **kwargs):
        answer = real_call(self, *args, **kwargs)
        watch.safe(watch.hear, answer)
        return answer

    def make(self, *args, **kwargs):
        real_make(self, *args, **kwargs)
        self.add_progress_hook(lambda data: watch.safe(watch.moved, data))
        self.add_post_hook(lambda path: (watch.safe(watch.ends, watch.now), tell("file", id=watch.now, path=str(Path(path).resolve()))))

    def playlist(self, ie_result, download):
        if download and ie_result.get("entries") is not None:
            ie_result["entries"] = list(ie_result["entries"])
            watch.safe(watch.list, self, ie_result["entries"])
        return real_list(self, ie_result, download)

    def result(self, ie_result, download=True, extra_info=None):
        ident = str(ie_result.get("id") or "")
        if download and ident.isdigit() and (ie_result.get("_type") or "video") not in ("playlist", "multi_video"):
            watch.safe(watch.begins, self, ident)
        return real_result(self, ie_result, download, extra_info)

    def info(self, info_dict):
        def first():
            ident = str(info_dict.get("id") or "")
            watch.now = ident
            if ident not in watch.told:
                watch.told.add(ident)
                tell("songs", songs=[watch.known.get(ident) or {"id": ident, "title": info_dict.get("title") or "Song", "by": info_dict.get("uploader") or "", "artist": "", "cover": info_dict.get("thumbnail") or ""}])
            tell("step", id=ident, p=.02)
        watch.safe(first)
        return real_info(self, info_dict)

    def error(self, message, *args, **kwargs):
        watch.safe(watch.ends, watch.now)
        watch.safe(lambda: tell("failed", id=watch.now, text=str(message)[:400]))
        return real_error(self, message, *args, **kwargs)

    SoundcloudBaseIE._call_api, Ydl.__init__, Ydl.process_info, Ydl.process_ie_result, Ydl.report_error = call, make, info, result, error
    setattr(Ydl, listing, playlist)


if __name__ == "__main__":
    sys.argv[0] = "scdl"
    if sys.argv[1:] == ["--check"]:
        try:
            import importlib.metadata
            print("@@SCDL@@version " + importlib.metadata.version("scdl"), flush=True)
        except Exception:
            pass
        print("@@SCDL@@ok", flush=True)
        sys.exit(0)
    if "--path" in sys.argv[1:-1]:                  # scdl leaves a playlist's cover where it stands: stand where it downloads to
        try:
            os.chdir(sys.argv[sys.argv.index("--path") + 1])
        except OSError:
            pass
    try:
        listen_in()
    except Exception as exc:                        # another yt-dlp than this knows: then without the Live sort
        print("[debug] watch: %s: %s" % (type(exc).__name__, exc), flush=True)
    _main()
