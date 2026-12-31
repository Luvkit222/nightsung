"""The app on your phone: the same page, opened in the phone's browser over your home Wi-Fi.

Off until you switch it on. It only answers devices on the same network, and only ones that have
signed in: by pointing the camera at the square in Settings (it works once), or with the passcode.
On a network it wasn't switched on at, it stays shut until you say it's fine there too.
Your PC still does all the work. A signed-in phone may ask for what its page needs, and nothing else.
"""

import ctypes
import hashlib
import http.server
import ipaddress
import json
import re
import secrets
import socket
import struct
import threading
import time
from pathlib import Path

import gentle
import keep
import organizer

HOME = Path(__file__).resolve().parent
PAGE = HOME / "phone.html"
PORT = 47616
TRIES, REST = 5, 60                # wrong passcodes from one device, then a minute's wait
ALL_TRIES, PAUSE, LONGEST = 40, 15 * 60, 86400     # wrong ones from everybody, then nobody may type it for a while: longer every time
LOOK = 20                          # seconds between looks at which network the PC is on
IN_USE = 600                       # seconds after the last song was asked for
TICKET = 600                       # seconds the square in Settings works for
STAY = 180 * 86400                 # seconds a phone stays signed in after it was last used
NEED_PC = "That has to be done on the PC."
AGAIN = "Close it, then click Sign out every phone in Settings on the PC."
# All a phone may ask for (/api/match/list is match_list). A new button needs its name here, or it's only for the PC.
# Left out: windows that would open on the PC, programs to install, updates, where the AI's key and questions go,
# this page's own switches, other players, and the pass for YouTube.
ALLOWED = set("""
add auto_sort cancel clear format held_file live_sort name_example option remove retry songs theme
catalog_artists catalog_download catalog_gaps catalog_list catalog_start clean_apply clean_list clean_scan clean_structure clean_undo
failed_clear failed_fix failed_pick match_decide match_decide_all match_download match_file_remove match_forget match_ignore match_list match_start
song_bin song_edit song_video song_words
more_activity_clear more_activity_drop more_activity_stop more_ai_models more_ai_test more_allwords_fine more_allwords_list more_allwords_over
more_allwords_start more_allwords_stop more_ask more_assist more_assist_forget more_assist_run more_assist_say more_assist_schedule more_assist_seen
more_assist_stop more_assist_undo more_assist_yes more_auto_new more_backup_daily more_backup_start more_backup_stop more_batch more_batch_get
more_carry_plan more_carry_start more_carry_stop more_check more_checkup_fix more_checkup_list more_checkup_start more_clean_apply more_clean_preview
more_clean_rounds more_clean_undo more_cloud_decide more_cloud_get more_cloud_ignore more_cloud_list more_cloud_start more_cloud_stop more_dj
more_elsewhere_decide more_elsewhere_get more_elsewhere_ignore more_elsewhere_list more_elsewhere_start more_elsewhere_stop
more_find more_find_ai more_find_get more_find_stop more_follow more_follow_add more_follow_check more_follow_remove more_get more_getting_files
more_getting_songs more_health more_hints_again more_home more_later_add more_later_done more_later_list more_like more_likes more_likes_set
more_lists more_lists_add more_lists_copy more_lists_export more_lists_forget more_lists_rename more_lists_save more_look more_look_first more_look_get
more_lost_check more_lost_find more_lost_get more_lost_list more_lost_name more_lost_out more_lost_stop more_loud more_loud_all more_loud_stop
more_names_guess more_names_save more_new_artist more_new_get more_new_gone more_new_list more_new_seen more_new_start more_new_stop
more_night more_night_choose more_night_seen more_night_start more_night_stop more_paste more_picture_reset more_picture_set more_plan more_plan_do
more_plays_counts more_plays_playing more_profile_get more_profile_save more_quality more_quality_start more_quality_stop
more_rules_add more_rules_edit more_rules_remove more_scdl_start more_scdl_stop more_scout more_second
more_selflists more_selflists_add more_selflists_off more_selflists_on more_selflists_remove
more_smart_apply more_smart_dismiss more_smart_rows more_smart_start more_smart_stop more_song_cover more_song_details more_song_mix more_song_move
more_song_rename more_sounds_start more_space more_story more_stray more_stray_fix more_stuck more_stuck_again more_stuck_bin more_stuck_file
more_swap_find more_swap_hear more_swap_judge more_swap_use more_sweep_get more_sweep_list more_sweep_start more_sweep_stop
more_sync_save more_sync_start more_sync_stop more_tempo_all more_tidy_empty more_tidy_types
more_twins more_twins_apart more_twins_bin more_twins_judge more_twins_keep_apart more_twins_together more_types more_types_of
more_video_bin more_video_find more_video_get more_video_mine more_video_use more_web_options more_web_use more_words_exact more_words_help more_words_rhythm
more_words_save more_words_shift more_wordsearch
""".split())
OPTIONS = set("""
auto_sort live_sort ask_first auto_compare auto_get auto_retry already singles use_types layout split_av type_folders empty_folders single_max
album_min versions length videos video_height name_style fix_junk fix_feat fix_spaces fix_caps fix_tags fix_places auto_words auto_sync auto_exact
get_genre recommend new_music at_once hear_words watch_videos stay_open ai ai_model
""".split())


def may(what, asked):
    """Is this something a signed-in phone may ask for? `asked`: what it sent along."""
    if what == "option":
        changes = asked.get("changes")
        return changes is None or isinstance(changes, dict) and OPTIONS.issuperset(changes)
    if what == "more_assist_schedule" and "wake" in asked:            # this has Windows wake the PC
        return False
    return what in ALLOWED


def home_address():
    """This PC's address on the home network, or "". (Nothing is sent to find out.)"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 9))
        ip = s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()
    a = ipaddress.ip_address(ip)
    return ip if a.is_private and not a.is_loopback and not a.is_link_local else ""


def home_network():
    """Which network this PC is on: a code made from its router's own number, or "". (Only the router is asked, and Windows mostly knows already.)"""
    ip, number = home_address(), lambda a: struct.unpack("<I", socket.inet_aton(a))[0]
    if not ip or not hasattr(ctypes, "windll"):
        return ""
    way, mac, size = (ctypes.c_uint32 * 14)(), (ctypes.c_ubyte * 8)(), ctypes.c_ulong(6)
    try:
        windows = ctypes.windll.iphlpapi
        if windows.GetBestRoute(number("8.8.8.8"), number(ip), way) or way[3] in (0, number(ip)):      # way[3]: the router
            return ""
        if windows.SendARP(way[3], number(ip), mac, ctypes.byref(size)) or size.value != 6 or not any(mac):
            return ""
    except (OSError, AttributeError):
        return ""
    return hashlib.sha256(b"network:" + bytes(mac[:6])).hexdigest()[:32]


class Phone:
    handler = None                 # the app's own pages, with Door in front (music_downloader.py)

    def __init__(self, folder, lock, changed, book, plays):
        self.store, self.lock, self.changed, self.book, self.plays = Path(folder) / "phone.json", lock, changed, book, plays
        kept = organizer.Organizer._load(self.store)
        self.code = str(kept.get("code") or "")
        self.keys = [k for k in kept.get("keys") or [] if isinstance(k, str)]      # phones that are signed in (hashed)
        self.homes = [h for h in kept["homes"] if isinstance(h, str)] if isinstance(kept.get("homes"), list) else None
        self.port = PORT               # homes: the networks you switched it on at. None: an older version never wrote them down
        self.server, self.address, self.net, self.error, self.used = None, "", "", "", 0
        self.wanted = self.away = self.watching = False      # wanted: it comes back by itself. away: this isn't one of your networks
        self.turning = threading.RLock()
        self.wrong, self.all_wrong, self.pauses, self.paused = {}, 0, 0, 0
        self.tickets = {}              # the squares shown lately: {hash: works until}
        if not re.fullmatch(r"\d{6}", self.code):
            self._fresh()
            self.save()

    def _kept(self):
        kept = {"code": self.code, "keys": self.keys[-20:]}
        return kept if self.homes is None else dict(kept, homes=self.homes[-20:])

    def save(self):
        organizer.Organizer._write(self.store, self._kept())

    def _save_out(self):
        """Saved after a sign-out, with no old copy left that could let a phone in again. What went wrong with that, or ""."""
        try:
            left = keep.replace(self.store, self._kept())
        except OSError:
            return "But that couldn't be saved, so it may be undone when the app starts again. Another program may be using phone.json in the app folder. " + AGAIN
        return "But an old copy of the sign-ins couldn't be deleted: %s in the app folder. Another program may be using it. %s" % (" and ".join(left), AGAIN) if left else ""

    def new_code(self):
        """Signs every phone out, and makes a new passcode. What went wrong with that, or ""."""
        self._fresh()
        wrong = self._save_out()
        self.changed()
        return wrong

    def _fresh(self):
        with self.lock:
            self.code, self.keys, self.tickets = "%06d" % secrets.randbelow(1_000_000), [], {}
            self.all_wrong = self.pauses = self.paused = 0

    @property
    def on(self):
        return self.server is not None

    @property
    def active(self):
        return self.on and time.time() - self.used < IN_USE

    def snapshot(self):
        with self.lock:
            return {"on": self.on, "address": "http://%s:%d" % (self.address, self.port) if self.on else "", "code": self.code,
                    "error": self.error, "away": self.away, "wanted": self.on or self.wanted, "phones": len(self.keys), "used": self.active}

    # ---- on and off --------------------------------------------------------------------
    def start(self, address=None, by_hand=False):
        """`by_hand`: you've just said it may be used on the network this PC is on now. `address`: for the checks."""
        with self.turning:
            if self.on:
                return True, ""
            ok, why = self._open(address, by_hand)
            self.wanted = not address and (ok or self.wanted or not by_hand)
            if self.wanted and not self.watching:
                self.watching = True
                threading.Thread(target=self._watch, daemon=True).start()
        if why != self.error or ok:
            self.error = why
            self.changed()
        return ok, why

    def _open(self, address, by_hand):
        ip = address or home_address()
        self.away = False
        if not ip:
            return False, "This PC isn't on a home network right now. " + (
                "Connect it to your Wi-Fi, then switch this on again." if by_hand else "Your phone can use the app again once it is.")
        net = "" if address else home_network()
        if net and (by_hand or self.homes is None) and net not in (self.homes or []):
            self.homes = (self.homes or []) + [net]
            self.save()
        elif not (address or by_hand or net in (self.homes or [])):
            self.away = True
            return False, "The PC is on another network, so your phone can't open the app here. It works again by itself at home."
        handler = type("PhoneHandler", (self.handler,), {"phone": self})
        server = None
        for port in (self.port, self.port + 1, self.port + 2, 0):
            try:
                server = Server((ip, port), handler)
                break
            except OSError:
                continue
        if server is None:
            return False, "Windows wouldn't let the app answer your phone. Restart the app, then try again."
        with self.lock:
            self.server, self.address, self.net, self.port = server, ip, net, server.server_address[1]
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .5}, daemon=True).start()
        return True, ""

    def stop(self):
        """Off, until it's switched on again."""
        with self.turning:
            self.wanted = self.away = False
            self.error = ""
            self._shut()
        self.changed()

    def _shut(self):
        with self.lock:
            server, self.server = self.server, None
        if server:
            server.shutdown()
            server.server_close()

    def forget_network(self):
        """You switched it off here, so here it stays off."""
        net = home_network()
        if net and net in (self.homes or []):
            self.homes = [h for h in self.homes if h != net]
            self.save()

    def check(self):
        """The PC may have joined another network since, or come back home."""
        with self.turning:
            if not self.wanted:
                return
            if self.on:
                ip, net = home_address(), home_network()
                if not ip or ip == self.address and (not net or not self.net or net == self.net):      # "": the router didn't say who it is
                    return
                self._shut()
                self.changed()
            self.start()

    def _watch(self):
        while True:
            time.sleep(LOOK)
            with self.turning:
                if not self.wanted:
                    self.watching = False
                    return
                try:
                    self.check()
                except OSError:
                    pass

    # ---- who may listen -------------------------------------------------------------------
    @staticmethod
    def _hash(key):
        return hashlib.sha256(key.encode()).hexdigest()

    def ticket(self):
        """The address the square holds: whoever opens it first is signed in, if it's soon."""
        one = secrets.token_urlsafe(16)
        now = time.time()
        with self.lock:
            self.tickets = {k: t for k, t in self.tickets.items() if t > now}
            self.tickets[self._hash(one)] = now + TICKET
        return "http://%s:%d/#k=%s" % (self.address, self.port, one)

    def _right(self, code):
        if secrets.compare_digest(code.encode(), self.code.encode()):
            return True
        return len(code) > 6 and self.tickets.pop(self._hash(code), 0) > time.time()

    def let_in(self, who, code):
        """(a key for this phone, "") or ("", why not). code: the passcode, or what was in the square."""
        now = time.time()
        with self.lock:
            n, until = self.wrong.get(who, (0, 0))
            if now < until:
                return "", "Too many wrong tries. Wait a minute, then try again."
            typed = len(code) <= 6                   # the square can't be guessed, so it goes on working
            if typed and now < self.paused:
                return "", "Too many wrong tries. The passcode works again %s. The square in Settings on your PC still works now." % gentle.words(self.paused)
            if self._right(code):
                self.wrong.pop(who, None)
                key = secrets.token_urlsafe(32)
                self.keys.append(self._hash(key))
                del self.keys[:-20]
            else:
                key = ""
                self.wrong[who] = (0, now + REST) if n + 1 >= TRIES else (n + 1, 0)
                self.all_wrong += typed
                if self.all_wrong >= ALL_TRIES:
                    if now > self.paused + LONGEST:              # it has been quiet for a day
                        self.pauses = 0
                    self.all_wrong, self.paused, self.pauses = 0, now + min(PAUSE * 2 ** self.pauses, LONGEST), self.pauses + 1
        if key:
            self.save()
            self.changed()
            return key, ""
        return "", "That square has been used already. Look at Settings on your PC for a new one." if len(code) > 6 else \
            "That isn't the passcode. It's shown on your PC, in Settings."

    def forget(self, key):
        """One phone signs itself out. What went wrong with that, or ""."""
        with self.lock:
            self.keys = [k for k in self.keys if k != self._hash(key)]
        wrong = self._save_out()
        self.changed()
        return wrong

    def knows(self, key):
        return bool(key) and self._hash(key) in self.keys


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):      # a phone that went out of reach
        pass


class Door:
    """Stands in front of the app's own pages (music_downloader.Handler) on the home network."""
    server_version, sys_version, timeout = "Music", "", 60
    phone = None
    _asked = None
    _cookie = ""

    # ---- who's asking ----------------------------------------------------------------------
    def _host_ok(self):
        """Only from the home network, and only by the address we gave out."""
        try:
            near = ipaddress.ip_address(self.client_address[0]).is_private
        except ValueError:
            near = False
        host = (self.headers.get("Host") or "").lower()
        return near and host == "%s:%d" % (self.phone.address, self.phone.port)

    def _key(self):
        m = re.search(r"(?:^|;\s*)music=([\w-]{20,80})", self.headers.get("Cookie") or "")
        return m.group(1) if m else ""

    def _still_in(self):
        return self.phone.on and self.phone.knows(self._key())

    def _token(self):
        """This phone's own; the PC's is never sent."""
        return hashlib.sha256(("page:" + self._key()).encode()).hexdigest()

    # ---- answering -------------------------------------------------------------------------
    def end_headers(self):
        for k, v in (("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")):
            self.send_header(k, v)
        if self._cookie:
            self.send_header("Set-Cookie", "music=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=%d" % (self._cookie, STAY))
        super().end_headers()

    def _sign_in_page(self):
        nonce = secrets.token_urlsafe(12)
        body = PAGE.read_text(encoding="utf-8").replace("__NONCE__", nonce).replace("__NEW__", "1").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'nonce-%s'; style-src 'nonce-%s'; connect-src 'self'; img-src 'self'; "
                         "manifest-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'" % (nonce, nonce))
        self.end_headers()
        self.wfile.write(body)

    def _launch(self):
        return "off"                     # a phone shows the page straight away

    def _dress(self, html):
        """The app's page, for a phone."""
        html = html.replace('<meta name="viewport" content="width=device-width, initial-scale=1">', HEAD, 1)
        html = html.replace("</head>", '<link rel="stylesheet" href="phone.css">\n</head>', 1)
        return html.replace("</body>", '<script src="phone.js"></script>\n</body>', 1)

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        path = self.path.partition("?")[0]
        if path == "/phone.webmanifest":
            return self._send_bytes(MANIFEST, "application/manifest+json", "max-age=3600")
        if path == "/phone.png":
            try:
                return self._send_bytes((HOME / "phone.png").read_bytes(), "image/png", "max-age=3600")
            except OSError:
                return self.send_error(404)
        known = self._still_in()
        if path in ("/", "/index.html"):
            if not known:
                return self._sign_in_page()
            self._cookie = self._key()                  # ...and it stays signed in
        elif path == "/phone/in":
            return self._send_json({"ok": known})
        elif not known:
            return self.send_error(401)
        elif path == "/api/song/file":
            self.phone.used = time.time()
        super().do_GET()

    def _read_json(self):
        return super()._read_json() if self._asked is None else self._asked

    def _refuse(self, status):
        """What came along is read first, and dropped: when a line is closed on something unread, Windows cuts it, and the phone would
        see "no answer" instead of this one."""
        try:
            self.connection.settimeout(2)
            self.rfile.read(min(max(int(self.headers.get("Content-Length") or 0), 0), 1 << 16))
        except (OSError, ValueError):
            pass
        self.send_error(status)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self._host_ok() or origin and origin != "http://%s:%d" % (self.phone.address, self.phone.port):
            return self._refuse(403)
        path = self.path.partition("?")[0]
        if path == "/in":
            return self._let_in()
        if not self._still_in():
            return self._refuse(401)
        if not self._token_ok():
            return self._refuse(403)
        if path == "/out":
            wrong = self.phone.forget(self._key())
            return self._send_json({"ok": True, "message": "This phone is signed out. " + wrong if wrong else ""})
        what = re.sub(r"\W", "_", path[len("/api/"):]) if path.startswith("/api/") else ""
        self._asked = super()._read_json()
        if not may(what, self._asked):
            return self._send_json({"ok": False, "message": NEED_PC})
        super().do_POST()

    def _let_in(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(length)) if 0 < length < 5000 else {}
            code = data.get("code") if isinstance(data, dict) else ""
        except ValueError:
            code = ""
        key, why = self.phone.let_in(self.client_address[0], str(code or "").strip())
        self._cookie = key
        self._send_json({"ok": bool(key), "message": why}, 200 if key else 403)


HEAD = """<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#101011">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Music">
<link rel="manifest" href="phone.webmanifest">
<link rel="apple-touch-icon" href="phone.png">
<script>window.ON_PHONE = true; document.documentElement.classList.add("phone");</script>"""
MANIFEST = json.dumps({"name": "Nightsung", "short_name": "Nightsung", "start_url": "/", "display": "standalone", "background_color": "#101011",
                       "theme_color": "#101011", "icons": [{"src": "phone.png", "sizes": "512x512", "type": "image/png"}]}).encode()
