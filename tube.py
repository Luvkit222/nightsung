"""Your own visit to YouTube.

When YouTube wants proof that it isn't talking to a robot, only a person can give it. So the app's window opens
YouTube's real page in a small window of its own, you do what it asks there, and YouTube hands that visit a pass
(cookies). The window gives the pass to the app (desktop/src/main.rs), and the downloads show it to YouTube.

    - nothing here answers the check for you, and nothing is read from your normal browser
    - only YouTube's own cookies are taken, never Google's
    - they're kept in memory. A download gets them in a file in the temp folder, which goes when it ends
    - downloads stay slow while it's used (gentle.py): YouTube can lock an account that asks for too much

Run as a program it asks YouTube for one video's details and says whether YouTube answered.
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

MARK = "@@TUBE@@"
ENV = "NIGHTSUNG_VISIT"                    # where a program of ours finds the pass
FOLDER = "Nightsung-visit-"
USERS = ("spotdl_live.py", "copies.py", "videos.py", "songfinder.py", "tube.py")     # the only ones that get it
TRY = "https://www.youtube.com/watch?v=jNQXAC9IVRw"     # the first video on YouTube
MOST = 200
SIGNED = ("LOGIN_INFO", "SAPISID", "__Secure-3PAPISID")


def options():
    """For yt-dlp: the pass, when there is one."""
    file = os.environ.get(ENV) or ""
    return {"cookiefile": file} if file and os.path.isfile(file) else {}


def clean(cookies):
    """Only what belongs to youtube.com, and only what fits on a line."""
    out = []
    for c in (cookies if isinstance(cookies, list) else [])[:MOST]:
        if not isinstance(c, dict):
            continue
        name, value, domain, path = (str(c.get(k) or "") for k in ("name", "value", "domain", "path"))
        domain = domain.lower().lstrip(".")
        if not name or (domain != "youtube.com" and not domain.endswith(".youtube.com")):
            continue
        if any(ch in x for x in (name, value, path) for ch in "\t\r\n") or len(name) + len(value) > 8000:
            continue
        try:
            until = max(0, int(c.get("expires") or 0))
        except (TypeError, ValueError, OverflowError):
            until = 0
        out.append({"name": name, "value": value, "domain": "." + domain, "path": path if path.startswith("/") else "/", "secure": bool(c.get("secure", True)), "expires": until})
    return out


def as_file(cookies):
    """The way every downloader reads them."""
    rows = ["# Netscape HTTP Cookie File"]
    for c in cookies:
        rows.append("\t".join((c["domain"], "TRUE", c["path"], "TRUE" if c["secure"] else "FALSE", str(c["expires"]), c["name"], c["value"])))
    return "\n".join(rows) + "\n"


class Tube:
    """`run(script, args, on_line)` runs one of the app's programs. `fine()` is called when YouTube lets us in."""

    def __init__(self, store, gentle, run, changed, fine):
        self.store, self.gentle, self.run, self.changed, self.fine = Path(store), gentle, run, changed, fine
        self.lock, self.cookies, self.folder = threading.Lock(), [], ""
        self.status, self.n = "", 0                  # "", "checking", "in", "no", "offline", "old"
        self.visit = 0                               # which pass this is: one up each time the window brings one
        try:
            self.wanted = bool(json.loads(self.store.read_text(encoding="utf-8")).get("on"))
        except (OSError, ValueError, AttributeError):
            self.wanted = False
        for old in Path(tempfile.gettempdir()).glob(FOLDER + "*"):     # left behind when the PC went off
            shutil.rmtree(old, ignore_errors=True)

    def _keep(self, on):
        self.wanted = on
        try:
            self.store.write_text(json.dumps({"on": on}), encoding="utf-8")
        except OSError:
            pass

    def signed(self):
        return any(c["name"] in SIGNED for c in self.cookies)

    def snapshot(self):
        return {"status": self.status, "signed": self.signed(), "on": bool(self.cookies) and self.status in ("in", "checking"), "wanted": self.wanted}

    # ---- what the window brings ------------------------------------------------------
    def take(self, cookies, quiet=False):
        """The pass from the window. Sees at once whether YouTube accepts it."""
        good = clean(cookies)
        with self.lock:
            if self.status == "checking":
                return True, "Already looking."
            if not good:
                self.cookies, self.status = [], "" if quiet else "no"
                self.gentle.known = False
                return False, "YouTube hasn't given anything yet. Wait until its page has loaded, then try again."
            self.cookies, self.status = good, "checking"
            self.visit += 1
        self.changed()
        threading.Thread(target=self._check, daemon=True).start()
        return True, "Asking YouTube…"

    def _check(self):
        told = {}

        def heard(line):
            if line.startswith(MARK):
                told.update(json.loads(line[len(MARK):]))

        try:
            self.run("tube.py", ["check"], heard)
        except OSError:
            pass
        kind = told.get("is") or "offline"
        with self.lock:
            if self.status != "checking":            # forgotten in the meantime
                return
            self.status = kind
            self.gentle.known = kind == "in"
        if kind == "in":
            self._keep(True)
            self.gentle.let_in()
            self.fine()
        self.changed()

    def refused(self, shown=()):
        """YouTube said no to downloads that showed it these passes (`ticket`). Today's pass among them is worn out."""
        with self.lock:
            if self.status == "in" and self.visit in shown:
                self.status = "old"
                self.gentle.known = False

    def unused(self, shown=()):
        """Has YouTube accepted a pass that none of those downloads showed it? Then its no wasn't meant for you."""
        with self.lock:
            return bool(self.cookies) and self.status == "in" and self.visit not in shown

    def forget(self):
        with self.lock:
            self.cookies, self.status = [], ""
            self.gentle.known = False
        self._keep(False)
        self._sweep()
        self.changed()

    # ---- for the downloads -------------------------------------------------------------
    def ticket(self):
        """A fresh copy of the pass for one program and which pass it is, or ("", 0)."""
        with self.lock:
            if not self.cookies or self.status not in ("in", "checking"):
                return "", 0
            if not self.folder or not os.path.isdir(self.folder):
                self.folder = tempfile.mkdtemp(prefix=FOLDER)          # only this Windows user can open it
            for old in os.scandir(self.folder):
                if time.time() - old.stat().st_mtime > 12 * 3600:
                    try:
                        os.remove(old.path)
                    except OSError:
                        pass
            self.n += 1
            path = os.path.join(self.folder, "%d.txt" % self.n)
            Path(path).write_text(as_file(self.cookies), encoding="utf-8", newline="\n")
            return path, self.visit

    def file(self):
        return self.ticket()[0]

    def env(self, args):
        """What a program gets told, if it's one that talks to YouTube."""
        if not any(os.path.basename(str(a)) in USERS for a in args[:3]):
            return {}
        path = self.file()
        return {ENV: path} if path else {}

    def done(self, path):
        """The program that got this copy has ended."""
        if path and self.folder and os.path.dirname(path) == self.folder:
            try:
                os.remove(path)
            except OSError:
                pass

    def _sweep(self):
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder = ""

    close = _sweep


def main():
    import yt_dlp
    import copies
    import live_sort
    try:
        with yt_dlp.YoutubeDL(dict(copies.quiet(), skip_download=True, retries=1)) as ydl:
            info = ydl.extract_info(TRY, download=False)
        kind = "in" if info and info.get("formats") else "no"
    except Exception as exc:
        kind = "no" if live_sort.robot_check(str(exc)) else "offline"
    print("\n" + MARK + json.dumps({"is": kind}), flush=True)


if __name__ == "__main__":
    main()
