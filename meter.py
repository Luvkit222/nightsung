"""How far along the downloads are, how fast, and how long is left.

Every figure is worked out from what the download engine reports: nothing moves by itself.
Times left are estimates, and are left out until there's something to base them on.
"""

import collections
import time

RECENT = 90         # seconds of progress the time left is based on
SPEED_OVER = 6      # ...and the download speed


class Meter:
    """One run of the queue, from the first song until nothing is waiting."""

    def __init__(self, pace=0, clock=time.time):
        self.pace = pace              # seconds per song in earlier downloads, 0 if there weren't any
        self.clock = clock
        self.began = clock()
        self.total = self.settled = self.saved = 0
        self.known = False            # is the current link's list of songs known?
        self.retrying = 0             # songs that failed and are being tried again
        self.active = {}              # song -> what it's doing
        self.took = collections.deque(maxlen=12)         # seconds each finished song took
        self.old_bytes = 0            # of songs no longer active
        self.track = collections.deque()                 # (when, songs' worth of work done, bytes)
        self.ended = None

    # ---- what happened ------------------------------------------------------
    def link(self):
        """The next link has started; its songs aren't known yet."""
        self._clear()
        self.known, self.retrying = False, 0

    def songs(self, n):
        self.total += n
        self.known = True

    def again(self, n):
        """Songs that failed are being tried again."""
        self._clear()
        self.settled, self.retrying = max(0, self.settled - n), n

    def step(self, key, facts, event):
        now = self.clock()
        s = self.active.get(key)
        if s is None:
            s = self.active[key] = dict(facts, id=key, p=0, doing="", speed=0, left=None, got=0, size=0,
                                        began=now, heard=now)
        s["p"] = max(s["p"], min(1.0, float(event.get("p") or 0)))
        s["doing"] = str(event.get("doing") or s["doing"])
        if s["doing"] == "Downloading":
            s["speed"], s["left"] = event.get("speed") or 0, event.get("left")
            s["got"], s["size"] = max(s["got"], event.get("got") or 0), event.get("size") or s["size"]
        else:
            s["speed"], s["left"] = 0, None
            if s["doing"] in ("Converting", "Adding details"):
                s["got"] = max(s["got"], s["size"])
        s["heard"] = now
        self._mark(now)

    def settle(self, key, saved):
        s = self.active.pop(key, None)
        now = self.clock()
        if s:
            self.old_bytes += s["got"]
            if saved:
                self.took.append(now - s["began"])
        self.settled = min(self.total, self.settled + 1) if self.total else self.settled + 1
        self.saved += bool(saved)
        self._mark(now)

    def link_over(self, left):
        """The link has ended, perhaps with songs that were never reached."""
        self._clear()
        self.total = max(self.settled, self.total - max(0, left))
        self.known, self.retrying = True, 0

    def end(self):
        self._clear()
        self.ended = self.clock()

    def new_pace(self):
        """Seconds per song this time, to estimate with next time."""
        if self.saved < 3 or self.ended is None:
            return 0
        pace = (self.ended - self.began) / max(1, self.settled)
        return round((pace + self.pace) / 2 if self.pace else pace, 1)

    # ---- inside -----------------------------------------------------------------
    def _clear(self):
        self.old_bytes += sum(s["got"] for s in self.active.values())
        self.active.clear()

    def _work(self):
        return self.settled + sum(s["p"] for s in self.active.values())

    def _bytes(self):
        return self.old_bytes + sum(s["got"] for s in self.active.values())

    def _mark(self, now):
        if not self.track or now - self.track[-1][0] >= 0.5:
            self.track.append((now, self._work(), self._bytes()))
        while len(self.track) > 2 and now - self.track[1][0] > RECENT:
            self.track.popleft()

    def _speed(self, now):
        past = next((t for t in self.track if now - t[0] <= SPEED_OVER), None)
        if not past or now - past[0] < 1:
            return 0
        return max(0, (self._bytes() - past[2]) / (now - past[0]))

    def seconds_per_song(self, now):
        """From the last minute and a half; before that, from earlier downloads; else 0."""
        if self.track:
            when, work, _ = self.track[0]
            done = self._work() - work
            if now - when >= 8 and done >= 1:
                return (now - when) / done
        return self.pace

    def _song_left(self, s, now):
        usual = sum(self.took) / len(self.took) if self.took else 0
        spent = now - s["began"]
        if s["doing"] == "Downloading" and s["left"] is not None:
            return s["left"] + (usual * 0.2 if usual else 3)     # converting comes after it
        if usual:
            return max(1, usual * (1 - s["p"]))
        if s["p"] >= 0.5 and spent >= 2:
            return max(1, spent * (1 - s["p"]) / s["p"])
        return None

    # ---- for the screen -----------------------------------------------------------
    def snapshot(self, waiting=0, uncounted=0):
        """`waiting`: songs in links that haven't started. `uncounted`: links whose songs
        can't be counted yet."""
        now = self.ended or self.clock()
        total = self.total + waiting
        each = self.seconds_per_song(now)
        rest = total - self._work()
        started = self.known and total > 0
        return {
            "ended": self.ended is not None, "known": self.known, "done": self.settled, "total": total,
            "saved": self.saved, "uncounted": uncounted, "retrying": self.retrying,
            "share": max(0, min(1, self._work() / total)) if started else None,
            "left": round(max(1, rest * each)) if started and each and rest > 0 else None,
            "each": round(each, 1), "elapsed": round(now - self.began),
            "speed": round(self._speed(now)) if not self.ended else 0, "bytes": self._bytes(),
            "songs": [{"id": s["id"], "title": s.get("title") or "Song", "artist": s.get("artist") or "",
                       "seconds": s.get("seconds") or 0, "p": round(s["p"], 3), "doing": s["doing"],
                       "speed": round(s["speed"]) if now - s["heard"] < 4 else 0,
                       "left": None if (left := self._song_left(s, now)) is None else round(max(1, left))}
                      for s in list(self.active.values())[:12]]}
