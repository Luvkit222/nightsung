"""Playing on another device: a Chromecast, a TV with Google Cast or a Google speaker on your home Wi-Fi.

The page's own player stays in charge, with its sound off; this file tells the device what to do.
The device fetches the song from this PC itself, so while you cast there's a small second server that
gives out one thing only: the song (and its cover) playing right now, behind a link nobody can guess.
It closes as soon as you stop. Talking to the device is done by PyChromecast, which is fetched the first
time you press the button.
"""

import http.server
import importlib
import importlib.util
import ipaddress
import queue
import re
import secrets
import site
import socket
import sys
import threading
import time
import traceback
from urllib.parse import quote

import organizer
import phone
import songbook
import tagger

LOOK_FOR = 25                      # seconds a look around the home takes
PART = 256 * 1024                  # how much of a song is read at once, so its file can still be moved
PLAYER = "CC1AD845"                # the plain player every Cast device has
ASK = 5                            # seconds between asking the device where it is in the song
SILENT = 25                        # seconds without hearing from the device before it counts as gone


class _Pages(http.server.BaseHTTPRequestHandler):
    """Gives out the song playing right now, and nothing else."""
    protocol_version = "HTTP/1.1"
    timeout = 60

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self.do_GET(False)

    def do_GET(self, body=True):
        try:
            near = ipaddress.ip_address(self.client_address[0].split("%")[0])
        except ValueError:
            return self.send_error(404)
        what = self.server.casting.behind(self.path.split("?", 1)[0]) if near.is_private else None
        if not what:
            return self.send_error(404)
        kind, thing = what
        if isinstance(thing, bytes):
            return self._head(200, kind, len(thing)) or (body and self.wfile.write(thing))
        try:
            size = thing.stat().st_size
        except OSError:
            return self.send_error(404)
        asked = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range") or "")
        first, last = 0, size - 1
        if asked and (asked.group(1) or asked.group(2)):
            a, b = asked.groups()
            first = int(a) if a else max(0, size - int(b))
            last = min(int(b), size - 1) if a and b else size - 1
            if first > last:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % size)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        self._head(206 if asked else 200, kind, last - first + 1, "bytes %d-%d/%d" % (first, last, size) if asked else "")
        while body and first <= last:
            try:
                with open(thing, "rb") as fh:
                    fh.seek(first)
                    piece = fh.read(min(PART, last - first + 1))
                if not piece:
                    break
                self.wfile.write(piece)
            except OSError:                      # the device skipped on, or the file was moved
                break
            first += len(piece)
        if body and first <= last:
            self.close_connection = True

    def _head(self, code, kind, size, piece=""):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(size))
        self.send_header("Accept-Ranges", "bytes")
        if piece:
            self.send_header("Content-Range", piece)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()


class Casting:
    def __init__(self, app, more):
        self.app, self.more, self.lock = app, more, threading.RLock()
        self.missing = importlib.util.find_spec("pychromecast") is None
        self.adding, self.line = False, ""           # fetching PyChromecast
        self.looking, self.looked = False, False
        self.found = {}                              # id -> what zeroconf said about a device
        self.browser = self.air = None
        self.status, self.on, self.error = "idle", None, ""       # idle, connecting, on
        self.cast = None
        self.turn = 0                                # goes up with each device, so an old one's news is ignored
        self.play = None                             # what the device is playing
        self.vol, self.muted, self.heard = None, False, 0
        self.server = None
        self.links = {}                              # the only addresses that work: {path: (kind, file or bytes)}
        self.now = None                              # what we asked it to play
        self.asks = queue.Queue()
        threading.Thread(target=self._work, daemon=True).start()

    def snapshot(self):
        with self.lock:
            rows = [{"id": i, "name": d.friendly_name or "Cast device", "model": d.model_name or "", "kind": d.cast_type or "cast"}
                    for i, d in self.found.items()]
            return {"missing": self.missing, "adding": self.adding, "line": self.line, "looking": self.looking, "looked": self.looked,
                    "devices": sorted(rows, key=lambda r: r["name"].lower()), "status": self.status, "on": self.on,
                    "play": dict(self.play) if self.play else None, "vol": self.vol, "muted": self.muted, "error": self.error}

    def _say(self, error=None, **changes):
        with self.lock:
            for k, v in changes.items():
                setattr(self, k, v)
            if error is not None:
                self.error = error
        self.app.changed()

    # ---- getting PyChromecast ------------------------------------------------------------
    def install(self):
        with self.lock:
            if self.adding:
                return True, ""
            self.adding, self.line, self.error = True, "Getting the casting part…", ""
        threading.Thread(target=self._install, daemon=True).start()
        self.app.changed()
        return True, ""

    def _install(self):
        heard, error = [], ""
        here = ["--user"] if sys.prefix == getattr(sys, "base_prefix", sys.prefix) else []    # a virtual Python has no "user" place
        try:
            code = self.more.run("-m", ["pip", "install", "-U", "--disable-pip-version-check"] + here + ["pychromecast"], heard.append, None)
            if code != 0:
                print("\n".join(heard[-30:]))
                net = any(re.search(r"resolve|connection|timed? ?out|getaddrinfo", h, re.I) for h in heard)
                error = "The casting part couldn't be fetched. " + ("Check your internet connection, then try again." if net else "Try again in a moment.")
            else:
                if here:
                    site.addsitedir(site.getusersitepackages())
                importlib.invalidate_caches()
                self.missing = importlib.util.find_spec("pychromecast") is None
                if self.missing:
                    error = "The casting part was added. Close Nightsung and open it again to use it."
        except Exception:
            traceback.print_exc()
            error = "The casting part couldn't be added. Try again in a moment."
        self._say(error=error, adding=False, line="")
        if not error:
            self.look()

    # ---- what's in the house ------------------------------------------------------------------
    def look(self):
        if self.missing:
            return False, "The casting part isn't there yet."
        with self.lock:
            if self.looking:
                return True, ""
            self.looking, self.error = True, ""
        threading.Thread(target=self._look, daemon=True).start()
        self.app.changed()
        return True, ""

    def _look(self):
        try:
            import zeroconf
            from pychromecast import discovery
            if self.browser is None:
                self.air = zeroconf.Zeroconf()

                def come(uuid, _service):
                    info = self.browser.devices.get(uuid) if self.browser else None
                    if info:
                        self._say(found={**self.found, str(uuid): info})

                def gone(uuid, _service, _info):
                    self._say(found={k: v for k, v in self.found.items() if k != str(uuid)})

                self.browser = discovery.CastBrowser(discovery.SimpleCastListener(come, gone, come), self.air)
                self.browser.start_discovery()
            end = time.time() + LOOK_FOR
            while time.time() < end and not self.more.closing:
                time.sleep(0.5)
        except Exception:
            traceback.print_exc()
            self._say(error="Nightsung couldn't look around your home network. Check that this PC is connected to it.")
        self._say(looking=False, looked=True)

    def _stop_looking(self):
        browser, air, self.browser, self.air = self.browser, self.air, None, None
        for stop in (browser and browser.stop_discovery, air and air.close):
            try:
                if stop:
                    stop()
            except Exception:
                pass

    # ---- one device -----------------------------------------------------------------------------
    def connect(self, which):
        with self.lock:
            info = self.found.get(str(which))
            if not info:
                return False, "That device isn't there any more. Look again."
            if self.status != "idle":
                self._drop()
            self.turn += 1
            self.status, self.error, self.play, self.vol = "connecting", "", None, None
            self.on = {"id": str(which), "name": info.friendly_name, "model": info.model_name, "kind": info.cast_type or "cast"}
            turn = self.turn
        threading.Thread(target=self._connect, args=(info, turn), daemon=True).start()
        self.app.changed()
        return True, ""

    def _connect(self, info, turn):
        import pychromecast
        cast = None
        try:
            cast = pychromecast.get_chromecast_from_cast_info(info, self.air, tries=2, retry_wait=2, timeout=8)
            ear = _Ear(self, turn)
            cast.register_status_listener(ear)
            cast.register_connection_listener(ear)
            cast.media_controller.register_status_listener(ear)
            cast.wait(timeout=15)
            if not cast.status:
                raise OSError("no answer")
            self._serve(info.host)
        except Exception as e:
            print("casting:", type(e).__name__, e)
            self._let_go(cast)
            if turn == self.turn:
                self._say(error="%s didn't answer. Check that it's on and on the same Wi-Fi as this PC." % (info.friendly_name or "The device"),
                          status="idle", on=None)
            return
        with self.lock:
            if turn != self.turn:                   # you've picked another one, or stopped
                threading.Thread(target=self._let_go, args=(cast,), daemon=True).start()
                return
            self.cast, self.status, self.heard = cast, "on", time.time()
            self.vol, self.muted = cast.status.volume_level, bool(cast.status.volume_muted)
        self.app.changed()

    def leave(self, why=""):
        """Stop casting. The device goes back to its own screen."""
        with self.lock:
            self._drop()
            self.error = why
        self.app.changed()
        return True, ""

    def _drop(self):
        with self.lock:
            cast, server = self.cast, self.server
            self.turn += 1
            self.cast = self.server = self.on = self.play = self.now = self.vol = None
            self.status, self.links = "idle", {}
        if cast:
            threading.Thread(target=self._let_go, args=(cast, True), daemon=True).start()
        if server:
            threading.Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True).start()

    @staticmethod
    def _let_go(cast, stop=False):
        if not cast:
            return
        try:
            if stop and cast.app_id == PLAYER:       # don't close what somebody else has put on since
                cast.quit_app(timeout=4)
        except Exception:
            pass
        try:
            cast.disconnect(timeout=4)
        except Exception:
            pass

    # ---- the song, for the device to fetch -----------------------------------------------------
    def _serve(self, host):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)          # which of this PC's addresses reaches the device
        try:
            s.connect((host, 9))
            here = s.getsockname()[0]
        finally:
            s.close()
        server = phone.Server((here, 0), _Pages)
        server.casting = self
        with self.lock:
            old, self.server = self.server, server
        threading.Thread(target=server.serve_forever, daemon=True).start()
        if old:
            threading.Thread(target=lambda: (old.shutdown(), old.server_close()), daemon=True).start()

    def behind(self, path):
        with self.lock:
            return self.links.get(path)

    def put_on(self, file, video, at, paused):
        """The page starts another song (or the same one from somewhere else)."""
        if self.status != "on":
            return False, "Nothing is connected."
        song = self.app.book.find(file)
        film = song and video and self.on["kind"] == "cast" and self.app.book.video_of(song) or ""
        path = self.app.book.path(film or file, video=True)
        if not song or not path:
            return False, "That song isn't in your library any more."
        self._ask("play", song, path, bool(film), max(0.0, float(at or 0)), bool(paused))
        return True, ""

    def _load(self, song, path, film, at, paused):
        kind = songbook.VIDEO.get(path.suffix.lower()) or songbook.SOUND.get(path.suffix.lower()) or "application/octet-stream"
        secret, cover = secrets.token_urlsafe(32), tagger.cover(self.app.book.path(song["file"]) or path)
        links = {"/%s/song" % secret: (kind, path)}
        if cover:
            links["/%s/cover" % secret] = (cover[0] or "image/jpeg", bytes(cover[1]))
        with self.lock:
            cast, server = self.cast, self.server
            if not cast or not server:
                return
            self.links = links
            self.now = {"file": song["file"], "film": film, "args": (song, path, film, at, paused)}
            self.play = {"file": song["file"], "film": film, "state": "loading", "at": at, "since": time.time()}
        home = "http://%s:%d" % server.server_address[:2]
        about = {"metadataType": 3, "title": song["title"], "artist": song.get("who") or song["artist"], "albumName": song.get("album") or ""}
        thumb = home + quote("/%s/cover" % secret) if cover else None
        cast.media_controller.play_media(home + "/%s/song" % secret, kind, title=song["title"], thumb=thumb, current_time=at,
                                         autoplay=not paused, stream_type="BUFFERED", metadata=about)
        self.app.changed()

    # ---- what you press ------------------------------------------------------------------------------
    def _ask(self, what, *how):
        self.asks.put((self.turn, what, how))

    def tell(self, what, *how):
        if self.status != "on":
            return False, "Nothing is connected."
        self._ask(what, *how)
        return True, ""

    def _work(self):
        """Does what's asked, in order, and asks the device now and then where it is."""
        asked = 0
        while True:
            try:
                turn, what, how = self.asks.get(timeout=1)
            except queue.Empty:
                cast, play = self.cast, self.play
                if cast and play and play["state"] in ("playing", "waiting") and time.time() - asked > ASK:
                    asked = time.time()
                    try:
                        cast.media_controller.update_status()
                    except Exception:
                        pass
                    if time.time() - self.heard > SILENT:
                        self.leave("%s stopped answering." % ((self.on or {}).get("name") or "The device"))
                continue
            waiting = list(self.asks.queue)
            if any(w[1] == what for w in waiting) or what in ("go", "seek") and any(w[1] == "play" for w in waiting):
                continue                              # something newer makes this one old
            cast = self.cast
            if turn != self.turn or not cast:
                continue
            try:
                m = cast.media_controller
                if what == "play":
                    self._load(*how)
                elif what == "go":
                    (m.play if how[0] else m.pause)()
                elif what == "seek":
                    m.seek(how[0])
                elif what == "volume":
                    cast.set_volume(how[0], timeout=5)
                elif what == "mute":
                    cast.set_volume_muted(how[0], timeout=5)
            except Exception as e:
                print("casting:", what, type(e).__name__, e)

    # ---- what the device says ----------------------------------------------------------------------------
    def media(self, turn, s):
        with self.lock:
            if turn != self.turn or not self.now:
                return
            self.heard = time.time()
            if s.content_id and not any(s.content_id.endswith(p) for p in self.links):
                return                                # about the song before
            state = {"PLAYING": "playing", "PAUSED": "paused", "BUFFERING": "waiting"}.get(s.player_state)
            if not state:
                if not s.idle_reason or (self.play or {}).get("state") == "loading":
                    return                            # it hasn't begun yet
                state = {"FINISHED": "ended", "ERROR": "broken"}.get(s.idle_reason, "stopped")
            since = s.last_updated.timestamp() if s.last_updated else time.time()
            play = {"file": self.now["file"], "film": self.now["film"], "state": state, "at": round(s.current_time or 0, 3), "since": round(since, 3)}
            if state == "broken":
                return self.broken(turn)
            if play == self.play:
                return
            self.play = play
        self.app.changed()

    def broken(self, turn):
        """It can't play this file. A music video gets a second chance as just the song."""
        with self.lock:
            if turn != self.turn or not self.now:
                return
            song, _path, film, at, paused = self.now["args"]
            path = film and self.app.book.path(song["file"])
            if not path:
                self.play = {"file": song["file"], "film": film, "state": "broken", "at": at, "since": time.time()}
        if path:
            self._ask("play", song, path, False, at, paused)
        self.app.changed()

    def device(self, turn, s):
        with self.lock:
            if turn != self.turn or self.status != "on":
                return
            self.heard = time.time()
            taken = self.now and self.play and self.play["state"] != "loading" and s.app_id != PLAYER
            name, changed = self.on["name"], (self.vol, self.muted) != (s.volume_level, bool(s.volume_muted))
            self.vol, self.muted = s.volume_level, bool(s.volume_muted)
        if taken:
            self.leave("Something else is on %s now, so casting stopped." % name if s.app_id else "%s stopped playing." % name)
        elif changed:
            self.app.changed()

    def line_to(self, turn, status):
        if turn == self.turn and self.status == "on" and status in ("LOST", "FAILED", "DISCONNECTED", "FAILED_RESOLVE"):
            self.leave("The connection to %s was lost." % self.on["name"])

    def close(self):
        with self.lock:
            cast, server = self.cast, self.server
            self.turn += 1
            self.cast = self.server = None
            self.status, self.links = "idle", {}
        self._let_go(cast, True)
        if server:
            server.shutdown()
            server.server_close()
        self._stop_looking()


class _Ear:
    """Passes on what one device says."""

    def __init__(self, casting, turn):
        self.casting, self.turn = casting, turn

    def new_media_status(self, status):
        self.casting.media(self.turn, status)

    def load_media_failed(self, _item, _code):
        self.casting.broken(self.turn)

    def new_cast_status(self, status):
        self.casting.device(self.turn, status)

    def new_connection_status(self, status):
        self.casting.line_to(self.turn, status.status)
