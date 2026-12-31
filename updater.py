"""Looks for a newer Nightsung and puts it in.

A new version is a git tag ("v1.2.0") in the app's GitHub repository. That one is public, so no key
is needed. For a private copy of it, this PC can have a read-only key of its own (a GitHub "deploy
key") in %APPDATA%\\Nightsung\\update_key: never in the app folder, in git or in the setup file.

A new version is fetched into the ".update" folder and checked first. It's put in when the app
closes, so the running app is never changed under its own feet. Only the app's own files are
replaced: settings, playlists, likes, play counts and the other notes are never in a version,
so they're never touched. Nothing is deleted.

The copy the app is built from (it has a ".git" folder) never updates itself.
"""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import zipfile
from pathlib import Path

import _finish_update
from _finish_update import DEV_ONLY      # noqa: F401 (test_auto_sort.py compares it with what the setup leaves out)

REPO = "Luvkit222/nightsung"
APP_DIR = Path(__file__).resolve().parent
VERSION_FILE = APP_DIR / "version.txt"
HOME = Path(os.environ.get("APPDATA") or Path.home()) / "Nightsung"
KEY = HOME / "update_key"
STAGE = APP_DIR / ".update"
# A switch for test copies only: a file of this name, next to the app, holding the folder of a local git repository
# with version tags. Nothing ships it (it's in .gitignore, and the setup is built from git), the Settings never write it,
# and an address from the outside world (the environment, a web page) can't switch it on.
TEST_FROM = APP_DIR / "update_test_from.txt"
FAILED = APP_DIR / "update_failed.json"          # left by an update that couldn't be put in, so the next start can say so
OLDEST = (1, 1, 0)                               # going back further would lose the way forward again
FIRST, EVERY = 90, 12 * 3600             # seconds: the first look after starting, then how often
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
DETACHED = 0x00000008 if os.name == "nt" else 0


def parse(text):
    """'v1.2.3' → (1, 2, 3); anything else → ()."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", (text or "").strip())
    return tuple(int(x) for x in m.groups()) if m else ()


def current():
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"


def _wipe(path):
    """Remove a folder of ours, also git's read-only files in it."""
    import stat

    def again(func, p, *_):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    if Path(path).exists():
        shutil.rmtree(path, onerror=again)


def window_program(app):
    """The file that opens the app in its own window, or None: beside the app's other files (the setup and the zip put it
    there), or where it's built. Its last name is from when the app was called Music Downloader."""
    built = Path(app) / "desktop" / "target" / "release"
    return next((p for p in (Path(app) / "Nightsung.exe", built / "Nightsung.exe", built / "music-downloader-desktop.exe") if p.is_file()), None)


def plain(tag):
    return (tag or "").lstrip("v")


REFUSED = "That update didn't pass the app's own check, so it wasn't used. You're still on version %s."


class Trouble(Exception):
    """Something to tell the person, in plain words."""


class Updater:
    def __init__(self, app, log=print):
        self.app, self.lock, self.changed, self.log = app, app.lock, app.changed, log
        self.dev = (APP_DIR / ".git").exists()
        self.now = current()
        self.status, self.latest, self.told, self.checked = "idle", "", "", 0
        self.staged, self.restart, self.closing = "", False, False
        self.public, self.asked, self.keep = [], 0, None         # the versions on GitHub, when that was asked, and who copies your files first
        self._busy = threading.Lock()
        self.staged = self._waiting()
        self.told = self._failure()
        if not self.dev:
            threading.Thread(target=self._by_itself, daemon=True).start()

    # ---- for the screen ------------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {"status": self.status, "now": self.now, "latest": self.latest, "told": self.told,
                    "checked": self.checked, "staged": self.staged, "dev": self.dev,
                    "newer": bool(parse(self.latest) > parse(self.now))}

    def _say(self, **values):
        with self.lock:
            for k, v in values.items():
                setattr(self, k, v)
        self.changed()

    # ---- where versions come from ---------------------------------------------
    @staticmethod
    def _test_folder():
        """The local folder named in update_test_from.txt (test copies only), or "". Only an existing folder on this PC counts:
        never an address, and never a text that git could read as an option."""
        try:
            text = TEST_FROM.read_text(encoding="utf-8").strip().strip('"')
        except OSError:
            return ""
        if not text or text.startswith("-"):
            return ""
        folder = Path(text)
        return str(folder.resolve()) if folder.is_dir() else ""

    @classmethod
    def _source(cls):
        return cls._test_folder() or ("git@github.com:%s.git" % REPO if KEY.is_file() else "https://github.com/%s.git" % REPO)

    @staticmethod
    def _git_env():
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
        env.pop("GIT_DIR", None)
        if KEY.is_file():
            known = (HOME / "known_hosts").as_posix()
            env["GIT_SSH_COMMAND"] = ('ssh -i "%s" -o IdentitiesOnly=yes -o BatchMode=yes '
                                      '-o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="%s"' % (KEY.as_posix(), known))
        return env

    def _git(self, *args, timeout=120):
        git = shutil.which("git")
        if not git:
            raise FileNotFoundError("git")
        done = subprocess.run([git, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=self._git_env(), timeout=timeout, creationflags=NO_WINDOW, cwd=str(HOME if HOME.is_dir() else APP_DIR))
        if done.returncode:
            raise Trouble(self._why(done.stderr))
        return done.stdout

    @staticmethod
    def _why(text):
        if re.search(r"could not resolve|unable to access|timed out|network|connection", text, re.I):
            return "Couldn't reach GitHub. Check the internet and try again."
        if re.search(r"permission denied|repository not found|authentication|could not read", text, re.I):
            return "Updates are private for now, and this PC doesn't have the key to read them."
        return "Couldn't look for updates just now."

    def _newest_tag(self):
        if shutil.which("git"):
            out = self._git("ls-remote", "--tags", "--refs", self._source(), timeout=60)
            tags = [line.rsplit("refs/tags/", 1)[-1] for line in out.splitlines() if "refs/tags/" in line]
        else:                                                    # no git: only a public repository can be read
            try:
                with urllib.request.urlopen("https://api.github.com/repos/%s/tags?per_page=100" % REPO, timeout=30) as r:
                    tags = [t["name"] for t in json.load(r)]
            except Exception:
                raise Trouble("Couldn't reach GitHub, or updates are still private.")
        tags = [t for t in tags if parse(t)]
        return max(tags, key=parse) if tags else ""

    def _fetch(self, tag):
        """The version `tag`, in .update/<tag>, checked. Returns its folder."""
        self._say(staged="")                       # the folder that was waiting is wiped next: "Update now" must not point at it
        _wipe(STAGE)
        where = STAGE / tag
        STAGE.mkdir(parents=True, exist_ok=True)
        if shutil.which("git"):
            self._git("-c", "advice.detachedHead=false", "clone", "--quiet", "--depth", "1", "--branch", tag, self._source(), str(where), timeout=300)
        else:
            url = "https://codeload.github.com/%s/zip/refs/tags/%s" % (REPO, tag)
            with urllib.request.urlopen(url, timeout=120) as r:
                pack = zipfile.ZipFile(io.BytesIO(r.read()))
            wanted = []
            for item in pack.infolist():
                rel = item.filename.split("/", 1)[-1]
                if not rel or item.is_dir():
                    continue
                target = self.inside(where, rel)
                if target is None or (item.external_attr >> 16) & 0o170000 == 0o120000:     # outside the folder, or a symlink
                    self.log("update %s refused: a file named %r would leave the update folder" % (tag, item.filename))
                    raise Trouble(REFUSED % self.now)
                wanted.append((item, target))
            for item, target in wanted:                                  # only now: nothing is written if one name was bad
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(pack.read(item))
        try:
            self._check(where, tag)
        except Trouble as exc:
            self.log("update %s refused: %s" % (tag, exc))      # the file's name is for the log; the person gets a plain sentence
            raise Trouble(REFUSED % self.now) from None
        (where / ".ready").write_text(tag, encoding="utf-8")
        return where

    inside = staticmethod(_finish_update.inside)

    @staticmethod
    def _check(where, tag):
        """A version that wouldn't start is never put in."""
        for here, folders, files in os.walk(where):
            if ".git" in folders:
                folders.remove(".git")
            for name in folders + files:
                path = os.path.join(here, name)
                if os.path.islink(path) or getattr(os.path, "isjunction", lambda p: False)(path):
                    raise Trouble("That version holds a link to somewhere else, so it wasn't used.")
        if not (where / "music_downloader.py").is_file():
            raise Trouble("That version looks incomplete, so it wasn't used.")
        try:
            said = (where / "version.txt").read_text(encoding="utf-8").strip()
        except OSError:
            said = ""
        if parse(said) != parse(tag):
            raise Trouble("That version's number doesn't match, so it wasn't used.")
        for py in where.glob("*.py"):
            try:
                compile(py.read_text(encoding="utf-8"), str(py), "exec")
            except (SyntaxError, ValueError, UnicodeDecodeError):
                raise Trouble("That version has a broken file (%s), so it wasn't used." % py.name)

    @staticmethod
    def _failure():
        """What to tell the person when the last update couldn't be put in (said once, at the next start)."""
        try:
            said = json.loads(FAILED.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        try:
            FAILED.unlink()
        except OSError:
            pass
        return "The last update couldn't be put in. Press the button to try again." if isinstance(said, dict) else ""

    def _ready_words(self, tag):
        if self.app.option("auto_update"):
            return "Version %s is ready. Press Restart to update, or it goes in when you close Nightsung." % plain(tag)
        return "Version %s is ready. Press Restart to update." % plain(tag)

    def _waiting(self):
        """A version fetched before that's still waiting to go in."""
        try:
            for ready in STAGE.glob("*/.ready"):
                tag = ready.read_text(encoding="utf-8").strip()
                if parse(tag) > parse(self.now) and ready.parent.name == tag:
                    return tag
        except OSError:
            pass
        return ""

    # ---- what the page asks for ------------------------------------------------
    def check(self, fetch=False, wait=False):
        """Look for a newer version; with `fetch`, also get it ready. Runs on its own thread."""
        if not (self._busy.acquire(timeout=600) if wait else self._busy.acquire(blocking=False)):
            return
        try:
            self._say(status="checking", told="")
            tag = self._newest_tag()
            with self.lock:
                self.latest, self.checked = tag, time.time()
            if not tag or parse(tag) <= parse(self.now):
                self._say(status="idle", told="That's the newest.")
                return
            if self.staged == tag:
                self._say(status="ready", told=self._ready_words(tag))
                return
            if not fetch:
                self._say(status="idle", told="Version %s is out." % plain(tag) + ("" if self.dev else " Update now closes Nightsung and opens it again in a few seconds. Your music and settings stay."))
                return
            self._say(status="fetching", told="Getting version %s…" % plain(tag))
            self._fetch(tag)
            self._say(status="ready", staged=tag, told=self._ready_words(tag))
            self.log("update %s fetched" % tag)
        except Trouble as exc:
            self._say(status="idle", told=str(exc))
        except Exception:
            self.log("update check failed: " + traceback.format_exc())
            self._say(status="idle", told="Couldn't look for updates just now.")
        finally:
            self._busy.release()

    def update_now(self):
        """Get the newest version, then close and start again with it."""
        if self.dev:
            raise Trouble("This is the copy the app is built from, so it doesn't update itself. The installed app does.")
        app = self.app
        with app.lock:
            busy = app.current is not None or any(it["status"] == "waiting" for it in app.queue)
        if busy:
            raise Trouble("Songs are downloading. Update when they're done.")

        def work():
            self.check(fetch=True, wait=True)
            if not self.staged:
                return
            self.restart = True
            self._say(status="restarting", told="Putting in version %s. The app opens again in a few seconds." % plain(self.staged))
            ok, why = app.quit()
            if not ok:
                self.restart = False
                self._say(status="ready", told=why)

        threading.Thread(target=work, daemon=True).start()

    # ---- every version there is, and going to one of them ------------------------
    def versions(self, again=False):
        """Every version that's public on GitHub, the newest first: [{"tag", "date", "name", "notes"}]."""
        if self.public and time.time() - self.asked < (60 if again else 3600):
            return self.public
        if self._test_folder():
            out = [{"tag": line.rsplit("refs/tags/", 1)[-1], "date": "", "name": "", "notes": ""} for line in self._git("ls-remote", "--tags", "--refs", self._source()).splitlines()]
        else:
            try:
                ask = urllib.request.Request("https://api.github.com/repos/%s/releases?per_page=100" % REPO, headers={"Accept": "application/vnd.github+json", "User-Agent": "Nightsung"})
                with urllib.request.urlopen(ask, timeout=20) as r:
                    out = [{"tag": x["tag_name"], "date": str(x.get("published_at") or "")[:10], "name": str(x.get("name") or "")[:120], "notes": str(x.get("body") or "")[:6000]}
                           for x in json.load(r) if not x.get("draft") and not x.get("prerelease")]
            except Exception:
                raise Trouble("The list of versions couldn't be read from GitHub. Check your internet connection, then try again.") from None
        out = sorted((v for v in out if parse(v["tag"]) >= OLDEST), key=lambda v: parse(v["tag"]), reverse=True)
        with self.lock:
            self.public, self.asked = out, time.time()
            if out and parse(out[0]["tag"]) > parse(self.latest):
                self.latest = out[0]["tag"]
        return out

    def go_to(self, tag):
        """Put in the version `tag`, an older one too, then start again with it."""
        if self.dev:
            raise Trouble("This is the copy the app is built from, so it doesn't change itself. The installed app does.")
        if tag not in [v["tag"] for v in self.versions()] or parse(tag) < OLDEST:
            raise Trouble("That version isn't on GitHub.")
        if parse(tag) == parse(self.now):
            raise Trouble("That's the version you have.")
        app = self.app
        with app.lock:
            busy = app.current is not None or any(it["status"] == "waiting" for it in app.queue)
        if busy:
            raise Trouble("Songs are downloading. Change the version when they're done.")
        back = parse(tag) < parse(self.now)

        def work():
            if not self._busy.acquire(timeout=600):
                return
            try:
                self._say(status="fetching", told="Getting version %s…" % plain(tag))
                self._fetch(tag)
                if back:
                    if self.keep:
                        self.keep(self.now)                     # an older version may not know everything in them
                    ok, why = app.choose({"auto_update": False})        # or it would update itself again within two minutes
                    if not ok:
                        raise Trouble(why)
                self.restart = True
                self._say(status="restarting", staged=tag, told="Putting in version %s. The app opens again in a few seconds." % plain(tag))
                self.log("going from %s to %s" % (self.now, tag))
                ok, why = app.quit()
                if not ok:
                    self.restart = False
                    self._say(status="idle", staged="", told=why)
            except Trouble as exc:
                self._say(status="idle", staged="", told=str(exc))
            except Exception:
                self.log("changing the version failed: " + traceback.format_exc())
                self._say(status="idle", staged="", told="That version couldn't be put in. You're still on version %s." % self.now)
            finally:
                self._busy.release()

        threading.Thread(target=work, daemon=True).start()

    def _by_itself(self):
        wait = FIRST
        while not self.closing:
            for _ in range(wait):
                if self.closing:
                    return
                time.sleep(1)
            wait = EVERY
            try:
                if self.app.option("auto_update"):
                    self.check(fetch=True)
            except Exception:
                traceback.print_exc()

    # ---- when the app closes ---------------------------------------------------
    def at_exit(self):
        """Put a waiting version in, and start again if that was asked for. The server has stopped by now."""
        self.closing = True
        if self.dev or not self.staged or not (self.restart or self.app.option("auto_update")):
            return
        try:
            where = STAGE / self.staged
            self._check(where, self.staged)                          # again: nothing ties a waiting folder to what was checked when it was fetched
            n = self.apply(where)
            self.log("updated to %s (%d files)" % (self.staged, n))
        except Exception as exc:
            if isinstance(exc, Trouble):
                self.log("waiting update refused: %s" % exc)
                _wipe(STAGE)                                         # a folder that fails its check is never tried again
            else:
                self.log("update couldn't be put in: " + traceback.format_exc())
            try:                                                     # the next start says so; nothing else tells the person
                FAILED.write_text(json.dumps({"version": self.staged, "was": self.now}), encoding="utf-8")
            except OSError:
                pass
        if self.restart:                                             # the page promised the app would open again: it does, with what it has
            self._start_again()

    @staticmethod
    def apply(where):
        """Copy the version's files over the app's: all of them, or none (OSError). Only changed files; never the person's own."""
        n = _finish_update.put_in(APP_DIR, STAGE, where)
        _wipe(STAGE)
        return n

    @staticmethod
    def _start_again():
        """A tiny helper waits for this copy to be gone (and its window to close), then starts the app."""
        code = ("import subprocess,sys,time;time.sleep(6);"
                "subprocess.Popen([sys.argv[1],sys.argv[2]],cwd=sys.argv[3],creationflags=%d)" % NO_WINDOW)
        exe = sys.executable
        # MD_SHELL=1 means "the desktop window started this engine and is already open". The window is closed by
        # now, so the new engine must not be told that: it would open no window at all. The helper (and so the new
        # engine) gets the environment without it. "-I": the helper reads no PYTHON* variable and no file from the app folder.
        env = {k: v for k, v in os.environ.items() if k != "MD_SHELL"}
        subprocess.Popen([exe, "-I", "-c", code, exe, str(APP_DIR / "music_downloader.py"), str(APP_DIR)], cwd=str(APP_DIR), env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=NO_WINDOW | DETACHED, close_fds=True)
