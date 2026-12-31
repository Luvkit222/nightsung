"""Shows the song you're playing in your Discord status. Only when you've switched it on, and only through the Discord program
that's open on this PC (a named pipe): nothing goes to a website from here. Discord then shows it to whoever sees your status.
"""

import json
import os
import socket
import struct
import sys
import threading
import time
import uuid

APP_ID = ""          # Nightsung's own number at Discord (discord.com/developers/applications). It isn't secret.
LOGO = "https://raw.githubusercontent.com/Luvkit222/nightsung/main/docs/images/icon.png"
REST = 4             # seconds between two messages: Discord takes five in twenty seconds


class Pipe:
    """Discord's own connection on this PC."""

    def __init__(self, app_id):
        self.file = self.sock = None
        for n in range(10):
            try:
                if sys.platform == "win32":
                    self.file = open(r"\\.\pipe\discord-ipc-%d" % n, "r+b", buffering=0)
                else:
                    self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    self.sock.settimeout(5)
                    self.sock.connect(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "discord-ipc-%d" % n))
                break
            except OSError:
                self.close()
        else:
            raise ConnectionError("Discord isn't open")
        answer = self.ask(0, {"v": 1, "client_id": app_id})
        if answer.get("evt") != "READY":
            self.close()
            raise ConnectionRefusedError(str(answer.get("message") or "Discord said no"))

    def ask(self, code, data):
        body = json.dumps(data).encode("utf-8")
        self._send(struct.pack("<II", code, len(body)) + body)
        _, size = struct.unpack("<II", self._read(8))
        return json.loads(self._read(min(size, 1 << 20)).decode("utf-8", "replace") or "{}")

    def _send(self, raw):
        self.file.write(raw) if self.file else self.sock.sendall(raw)

    def _read(self, n):
        out = b""
        while len(out) < n:
            piece = self.file.read(n - len(out)) if self.file else self.sock.recv(n - len(out))
            if not piece:
                raise ConnectionError("Discord closed")
            out += piece
        return out

    def close(self):
        for x in (self.file, self.sock):
            try:
                x and x.close()
            except OSError:
                pass
        self.file = self.sock = None


def activity(now):
    """What Discord shows for a song: {"title", "artist", "album", "at", "long", "since"}."""
    def words(text):                 # Discord wants 2 to 128 letters
        text = str(text or "").strip()[:128]
        return text if len(text) > 1 else text + "\u200b" if text else None
    start = int((now["since"] - now["at"]) * 1000)
    out = {"type": 2, "details": words(now["title"]) or "A song", "assets": {"large_image": LOGO, "large_text": words(now["album"]) or "Nightsung"}, "timestamps": {"start": start}}
    if words(now["artist"]):
        out["state"] = words(now["artist"])
    if now["long"] > now["at"]:
        out["timestamps"]["end"] = start + int(now["long"] * 1000)
    return out


class Presence:
    def __init__(self, app, changed):
        self.app, self.changed = app, changed
        self.now, self.news = None, threading.Event()
        self.pipe, self.told, self.thread, self.closing, self.shown = None, "", None, False, None

    def app_id(self):
        return APP_ID or str(self.app.option("discord_id") or "")

    def snapshot(self):
        return {"told": self.told, "own": bool(APP_ID), "ready": bool(self.app_id())}

    def say(self, words):
        if words != self.told:
            self.told = words
            self.changed()

    def set(self, now):
        """The page says what's playing (None: nothing, or it's paused)."""
        self.now = now
        self.news.set()
        if (now or self.pipe) and self.app.option("discord") and self.app_id() and not (self.thread and self.thread.is_alive()):
            self.thread = threading.Thread(target=self._work, daemon=True)
            self.thread.start()

    def close(self):
        self.closing, self.now = True, None
        self.news.set()
        thread = self.thread
        if thread and thread.is_alive():
            thread.join(2)

    def _work(self):
        quiet = time.time()
        while True:
            self.news.wait(20)
            self.news.clear()
            on = self.app.option("discord") and self.app_id() and not self.closing
            want = self.now if on else None
            try:
                if want and not self.pipe:
                    self.pipe, self.shown = Pipe(self.app_id()), None
                if self.pipe and want != self.shown:
                    self.pipe.ask(1, {"cmd": "SET_ACTIVITY", "nonce": uuid.uuid4().hex, "args": {"pid": os.getpid(), "activity": activity(want) if want else None}})
                    self.shown = want
                if want:
                    self.say("Your friends see “%s” now." % want["title"])
                    quiet = time.time()
                elif self.pipe:
                    self.say("")
            except ConnectionRefusedError:
                self._drop("Discord doesn't know that application ID. Check the number.")
                return
            except (OSError, ValueError, struct.error):
                self._drop("Discord isn't open on this PC. It shows up when both are open.")
                if want:                   # Discord may be opened later
                    time.sleep(1 if self.closing else 8)
                    self.news.set()
                    quiet = time.time() if self.now else quiet
            if not on or time.time() - quiet > 300:
                self._drop("")
                return
            if not self.closing:
                time.sleep(REST)

    def _drop(self, words):
        pipe, self.pipe, self.shown = self.pipe, None, None
        if pipe:
            pipe.close()
        self.say(words)
