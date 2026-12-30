"""Not asking YouTube for too much.

YouTube lets a guest play roughly 300 songs an hour. After that it wants proof that it's not talking to a robot,
and then it refuses nearly everything from this PC for some hours. Trying harder only makes that last longer. So:

    - the first 240 songs of an hour download at full speed, the ones after that at YouTube's own pace
    - once YouTube asks for proof, nothing more is asked of it for an hour, then 3, then 6, then a day
    - for a day after that, two songs at a time with a pause in between, whatever "at once" is set to
    - the same for as long as your own visit to YouTube is used (tube.py)

spotdl_live.py does the waiting (Gate), the app remembers it between downloads (Gentle).
"""

import threading
import time
from pathlib import Path

import keep

HOUR = 3600
FULL_SPEED = 240                # songs in an hour before it slows down
PACE = 12.5                     # seconds between songs after that: just under 300 an hour
CAREFUL_PACE = 7                # ...and for a day after YouTube asked for proof
IN_A_ROW = 4                    # this many refusals one after the other: stop asking
WAITS = (1, 3, 6, 24)           # hours
REFUSED = "Sign in to confirm you're not a bot. (YouTube said so for the songs before this one, so it wasn't asked again.)"


class Gentle:
    """What the app remembers: when YouTube said no, and when to ask again."""

    def __init__(self, store, clock=time.time):
        self.store, self.clock, self.lock = Path(store), clock, threading.Lock()
        self.until, self.times, self.last, self.starts = 0, 0, 0, []
        self.known = False                 # you showed YouTube who you are (tube.py): always take it slowly then
        try:
            kept = keep.read(self.store) or {}
            self.until, self.times, self.last = (int(kept.get(k) or 0) for k in ("until", "times", "last"))
            self.starts = [float(t) for t in kept.get("starts") or []][-1000:]
        except (OSError, ValueError, AttributeError, TypeError):
            pass

    def _save(self):
        try:
            keep.write(self.store, {"until": self.until, "times": self.times, "last": self.last,
                                    "starts": [int(t) for t in self.starts]})
        except OSError:
            pass

    def started(self):
        """One more song was asked for."""
        with self.lock:
            now = self.clock()
            self.starts = [t for t in self.starts if now - t < HOUR] + [now]

    def refused(self):
        """YouTube asked for proof. Returns when to try again."""
        with self.lock:
            now = self.clock()
            if now >= self.until:              # a try of yours in between doesn't make the wait longer
                self.times += 1
                self.until = int(now + WAITS[min(self.times, len(WAITS)) - 1] * HOUR)
            self.last = int(now)
            self._save()
            return self.until

    def worked(self):
        """YouTube is fine again."""
        with self.lock:
            self.until = self.times = 0
            self._save()

    def let_in(self):
        """You passed YouTube's check yourself: ask again now, but slowly."""
        with self.lock:
            self.until = self.times = 0
            self.last = int(self.clock())
            self._save()

    def resting(self):
        """When YouTube will be asked again, or 0."""
        return self.until if self.until > self.clock() else 0

    def careful(self):
        return self.known or bool(self.last) and self.clock() < max(self.last, self.until) + 24 * HOUR

    def at_once(self, wanted):
        return min(wanted, 2) if self.careful() else wanted

    def note(self):
        """What Gate needs to know."""
        with self.lock:
            return {"careful": self.careful(), "starts": list(self.starts)}


class Gate:
    """Lets songs through to YouTube one by one, no faster than it likes."""

    def __init__(self, careful=False, starts=(), clock=time.time, sleep=time.sleep):
        self.careful, self.starts, self.clock, self.sleep = careful, list(starts), clock, sleep
        self.lock, self.free, self.no = threading.Lock(), 0.0, 0

    def closed(self):
        return self.no >= IN_A_ROW

    def turn(self):
        """Wait for your turn. False: YouTube has said no often enough."""
        with self.lock:
            now = self.clock()
            self.starts = [t for t in self.starts if now - t < HOUR]
            gap = CAREFUL_PACE if self.careful else 0
            if len(self.starts) >= FULL_SPEED:
                gap = PACE
            at = max(now, self.free) if gap else now
            self.free = at + gap
            self.starts.append(at)
        while not self.closed() and self.clock() < at:
            self.sleep(min(0.5, max(0.01, at - self.clock())))
        return not self.closed()

    def answer(self, refused):
        with self.lock:
            self.no = self.no + 1 if refused else 0


def words(when, now=None):
    """"at 2:10 PM", "tomorrow at 9:00 AM" or "on Dec 23"."""
    now = time.time() if now is None else now
    t, today = time.localtime(when), time.localtime(now)
    clock = time.strftime("%I:%M %p", t).lstrip("0")
    if t[:3] == today[:3]:
        return "at " + clock
    if t[:3] == time.localtime(now + 86400)[:3]:
        return "tomorrow at " + clock
    return "on " + time.strftime("%b %d", t).replace(" 0", " ")
