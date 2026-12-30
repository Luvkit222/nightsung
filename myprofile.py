"""Your own profile, and the pictures you chose for artists.

Kept on this PC only: profile.json and the "pictures" folder, next to the app's other notes.
Nothing here touches your music files.
"""
import base64
import re
import secrets
import threading
from pathlib import Path

import organizer

KINDS = ("pic", "banner")
LIMIT = 4_000_000                      # bytes per picture; the page shrinks them long before this
TYPES = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}
NAME = re.compile(r"^(pic|banner)-[0-9a-f]{16}\.(jpg|png|webp)$")


def kind_of(raw):
    for magic, ext in TYPES.items():
        if raw.startswith(magic):
            return ext
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    return ""


class Profiles:
    def __init__(self, folder, changed=lambda: None):
        self.folder = Path(folder)
        self.dir, self.file = self.folder / "pictures", self.folder / "profile.json"
        self.changed, self.lock = changed, threading.Lock()
        data = organizer.Organizer._load(self.file)
        me, artists = data.get("me"), data.get("artists")
        self.me = me if isinstance(me, dict) else {}
        self.artists = artists if isinstance(artists, dict) else {}

    # ---- reading -----------------------------------------------------------------------
    def snapshot(self):
        with self.lock:
            return {"me": dict(self.me), "artists": {k: dict(v) for k, v in self.artists.items()}}

    def path(self, name):
        """The file for a picture's name, or None for anything that isn't one of ours."""
        name = str(name or "")
        return self.dir / name if NAME.match(name) and (self.dir / name).is_file() else None

    # ---- your profile --------------------------------------------------------------------
    def save_me(self, data):
        name = " ".join(str(data.get("name") or "").split())[:60]
        bio = str(data.get("bio") or "").strip()[:400]
        shown = [str(x)[:80] for x in (data.get("shown") or []) if isinstance(x, (str, int))][:50]
        with self.lock:
            self.me.update({"name": name, "bio": bio, "shown": shown, "liked": bool(data.get("liked"))})
        self._save()
        return self.snapshot()

    # ---- pictures ------------------------------------------------------------------------
    def _slot(self, who):
        """("me", None) or ("artist", key); the key is the artist's plain name, as the page writes it."""
        who = str(who or "")
        if who == "me":
            return self.me
        if who.startswith("artist:") and 7 < len(who) <= 207:
            return self.artists.setdefault(who[7:], {})
        return None

    def set_picture(self, who, kind, data_url):
        if kind not in KINDS:
            return False, "That isn't a picture spot."
        head, _, body = str(data_url or "").partition(",")
        if not head.startswith("data:image/") or ";base64" not in head:
            return False, "That file isn't a picture."
        try:
            raw = base64.b64decode(body, validate=True)
        except ValueError:
            return False, "That picture couldn't be read."
        ext = kind_of(raw)
        if not ext:
            return False, "Use a JPG, PNG or WebP picture."
        if len(raw) > LIMIT:
            return False, "That picture is too big."
        name = "%s-%s.%s" % (kind, secrets.token_hex(8), ext)
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            (self.dir / name).write_bytes(raw)
        except OSError:
            return False, "The picture couldn't be saved."
        with self.lock:
            slot = self._slot(who)
            if slot is None:
                (self.dir / name).unlink(missing_ok=True)
                return False, "Whose picture is it?"
            old, slot[kind] = slot.get(kind), name
        self._drop(old)
        self._save()
        return True, name

    def reset_picture(self, who, kind):
        who = str(who or "")
        with self.lock:
            slot = self._slot(who)
            old = slot.pop(kind, None) if slot is not None and kind in KINDS else None
            if who.startswith("artist:") and slot == {}:
                self.artists.pop(who[7:], None)
        self._drop(old)
        self._save()

    def _drop(self, name):
        path = self.path(name)
        if path:
            try:
                path.unlink()
            except OSError:
                pass

    def _save(self):
        with self.lock:
            data = {"me": self.me, "artists": {k: v for k, v in self.artists.items() if v}}
        organizer.Organizer._write(self.file, data)
        self.changed()
