"""Finding out by itself how many songs to download at the same time.

It starts with a few, and every few seconds looks at how fast music really comes in. If one more song at a time
made it faster, it adds another; if it didn't, it goes back and waits a while before it tries again. A song that
fails takes one away. (How fast YouTube may be asked is a separate matter: gentle.py.)
"""

import threading
import time

FIRST, LEAST, MOST = 4, 2, 10
LOOK = 8                        # seconds between two looks at the speed
BETTER = 1.08                   # this much faster makes one more worth it
PATIENCE = 4                    # looks to wait after one more didn't help


class Lanes:
    """Songs go in with enter() and out with leave(); no more than `now` at once."""

    def __init__(self, first=FIRST, most=MOST, clock=time.monotonic, tell=None):
        self.now, self.most, self.clock, self.tell = min(first, most), most, clock, tell
        self.cond, self.inside = threading.Condition(), 0
        self.sizes, self.bytes = {}, 0
        self.looked, self.before, self.tried, self.rest, self.full = clock(), 0.0, False, 0, False

    def enter(self):
        with self.cond:
            while self.inside >= self.now:
                self.full = True                 # somebody is waiting: one more could help
                self.cond.wait(1)
            self.inside += 1

    def leave(self):
        with self.cond:
            self.inside -= 1
            self.cond.notify_all()

    def heard(self, song, got):
        """This much of a song has come in by now."""
        with self.cond:
            self.bytes += max(0, got - self.sizes.get(song, 0))
            self.sizes[song] = got
            if self.clock() - self.looked >= LOOK:
                self._look()

    def failed(self):
        with self.cond:
            self._set(self.now - 1)
            self.tried, self.rest = False, PATIENCE

    def _look(self):
        now = self.clock()
        speed = self.bytes / (now - self.looked)
        self.bytes, self.looked = 0, now
        if self.tried and speed < self.before * BETTER:          # one more didn't help
            self._set(self.now - 1)
            self.tried, self.rest = False, PATIENCE
            return
        self.tried = False
        if self.rest:
            self.rest -= 1
        elif self.full and self.now < self.most:
            self._set(self.now + 1)
            self.tried = True
        self.full = self.inside >= self.now
        self.before = speed

    def _set(self, n):
        n = max(LEAST if self.most >= LEAST else 1, min(self.most, n))
        if n != self.now:
            self.now = n
            self.cond.notify_all()
            if self.tell:
                self.tell(n)
