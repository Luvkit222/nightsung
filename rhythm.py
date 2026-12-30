"""How a song moves: where the singing is, how loud it gets, and where the beats are. The lyrics page uses it to keep the
words with the song (insync.js). It's worked out on this PC from the sound. Nothing is sent anywhere, and nothing is
written into your music files.

    python rhythm.py <song>     prints "@@RHYTHM@@{json}": {"step", "voice", "beats", "bpm"}, or {"error"}

How: ffmpeg splits the sound in three: what's low (the drum and the bass), the middle of the rest (where a voice nearly
always is) and its sides (where most of the instruments are). How much louder the middle gets than its sides says when
there's singing. The moments where the sound suddenly gets louder, and that keep coming back evenly, are the beats.
"""

import array
import collections
import hashlib
import json
import math
import os
import subprocess
import sys
import threading
import traceback
from operator import mul
from pathlib import Path

import tempo

MARK = "@@RHYTHM@@"
RATE, HOP = 8000, 80                 # samples a second, and in each step: 100 steps a second
STEP = 5                             # of those to one value for the page: 20 a second
LONGEST = 20 * 60                    # longer is a mix or a whole album
LEVELS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"      # how loud, one letter each: 0 to 61
KEPT = 400                           # songs remembered
VERSION = 1
SPLIT = ("[0:a:0]aformat=channel_layouts=stereo,asplit=3[a][b][c];[a]pan=mono|c0=.5*c0+.5*c1,lowpass=f=140[l];"
         "[b]pan=mono|c0=.5*c0+.5*c1,highpass=f=250,lowpass=f=3600[m];[c]pan=mono|c0=.5*c0-.5*c1,highpass=f=250,lowpass=f=3600[s];"
         "[l][m][s]amerge=inputs=3,aresample=%d[o]" % RATE)


def read(ffmpeg, file):
    """How loud the low, the middle and the sides are, 100 times a second."""
    raw = subprocess.run([ffmpeg, "-v", "error", "-t", str(LONGEST), "-i", file, "-filter_complex", SPLIT, "-map", "[o]", "-f", "s16le", "-"],
                         stdin=subprocess.DEVNULL, capture_output=True, creationflags=0x08000000 if sys.platform == "win32" else 0).stdout
    x = array.array("h")
    x.frombytes(raw[:len(raw) // 6 * 6])
    if sys.byteorder != "little":
        x.byteswap()
    out = []
    for k in range(3):
        one = x[k::3]
        out.append([math.sqrt(sum(map(mul, p, p)) / HOP) for p in (one[i:i + HOP] for i in range(0, len(one) - HOP + 1, HOP))])
    return out


def smooth(v, k):
    """The average of the k steps around each one."""
    sums, half, n = [0.0], k // 2, len(v)
    for a in v:
        sums.append(sums[-1] + a)
    return [(sums[min(n, i + half + 1)] - sums[max(0, i - half)]) / (min(n, i + half + 1) - max(0, i - half)) for i in range(n)]


def steady(v, reach):
    """Without what's over in a moment, like a drum: the middle one of those within `reach` steps."""
    v = [v[0]] * reach + v + [v[-1]] * reach if v else v
    return [sorted(v[i - reach:i + reach + 1])[reach] for i in range(reach, len(v) - reach)]


def around(v, reach, best):
    """The highest (or lowest) of everything within `reach` steps of each one."""
    out, line, n = [], collections.deque(), len(v)
    better = (lambda a, b: a >= b) if best is max else (lambda a, b: a <= b)
    for i in range(n + reach):
        if i < n:
            while line and better(v[i], v[line[-1]]):
                line.pop()
            line.append(i)
        if i >= reach:
            while line[0] < i - 2 * reach:
                line.popleft()
            out.append(v[line[0]])
    return out


def voice(mid, side):
    """How much singing there is, 0 to 1: how far the middle stands out, next to the quietest and loudest of a few seconds around it."""
    out = smooth(steady([max(0.0, m - .8 * s) for m, s in zip(mid, side)], 6), 3)
    if not out:
        return []
    calm = smooth(out, 21)
    low, high, most = smooth(around(calm, 500, min), 301), smooth(around(out, 500, max), 301), max(out)
    if most < 20:
        return [0.0] * len(out)
    return [min(1.0, max(0.0, (v - a) / max(b - a, .18 * most))) for v, a, b in zip(out, low, high)]


def beats(low, mid, side):
    """([when each beat is, in seconds], beats a minute). Empty when there's no steady beat."""
    def jumps(v):
        v = [math.log1p(a / 8) for a in v]
        return [0.0, 0.0] + [max(0.0, b - a) for a, b in zip(v, v[2:])]

    sharp = [a + .7 * b for a, b in zip(jumps(low), jumps([m + s for m, s in zip(mid, side)]))]
    fast = [max(sharp[i:i + 2]) for i in range(0, len(sharp) - 1, 2)]              # 50 a second is enough to find them
    fast = [max(0.0, a - b) for a, b in zip(fast, smooth(fast, 51))]
    if len(fast) < 500 or not any(fast):
        return [], 0
    mean = sum(fast) / len(fast)
    even = [a - mean for a in fast]
    ac = [sum(map(mul, even, even))] + [0.0] * 116
    for lag in range(1, 117):
        ac[lag] = sum(map(mul, even[:-lag], even[lag:]))
    bpm = tempo.pick(ac, 50)
    if not bpm or max(ac[max(1, round(3000 / bpm) - 1):round(3000 / bpm) + 2]) < .06 * ac[0]:
        return [], 0
    # the best walk through the song in steps of about one beat, landing on the sharpest moments
    gap = 3000 / bpm
    spread = math.sqrt(sum(a * a for a in even) / len(even)) or 1
    near, far = max(1, int(gap * .6)), int(gap * 1.6) + 1
    cost = [-90 * math.log(t / gap) ** 2 for t in range(near, far + 1)]
    score, came = [], []
    for i, a in enumerate(fast):
        best, at = 0.0, -1
        for k, c in enumerate(cost[:max(0, i - near + 1)]):
            s = score[i - near - k] + c
            if s > best:
                best, at = s, i - near - k
        score.append(a / spread + best)
        came.append(at)
    i = max(range(max(0, len(score) - far), len(score)), key=score.__getitem__)
    out = []
    while i >= 0:
        j = max(range(max(0, 2 * i - 2), min(len(sharp), 2 * i + 4)), key=sharp.__getitem__)      # to the nearest hundredth
        out.append(j / 100)
        i = came[i]
    out.reverse()
    gaps = sorted(b - a for a, b in zip(out, out[1:]))
    return out, round(60 / gaps[len(gaps) // 2]) if gaps and gaps[len(gaps) // 2] else 0


def look(ffmpeg, file):
    low, mid, side = read(ffmpeg, file)
    if len(mid) < 300:
        return {"error": "the song couldn't be read"}
    v = voice(mid, side)
    told = "".join(LEVELS[round(61 * sum(p) / len(p))] for p in (v[i:i + STEP] for i in range(0, len(v), STEP)))
    when, bpm = beats(low, mid, side)
    return {"step": STEP / 100, "voice": told, "beats": when, "bpm": bpm}


# ---- the app's side: worked out once for each song, and remembered -------------------------------

class Rhythms:
    def __init__(self, extras):
        self.x, self.folder = extras, extras.folder / "rhythm"
        self.lock, self.busy = threading.Lock(), {}

    def _place(self, path):
        s = path.stat()
        name = "%s|%d|%d|%d" % (path, s.st_size, int(s.st_mtime), VERSION)
        return self.folder / (hashlib.sha1(name.encode("utf-8", "surrogatepass")).hexdigest() + ".json")

    def of(self, path):
        """What's known about this song, worked out now when it's the first time. {} when it can't be."""
        try:
            place = self._place(path)
        except OSError:
            return {}
        kept = self._kept(place)
        if kept is not None:
            return kept
        with self.lock:                                  # two pages may ask for the same song at once
            mine = place.name not in self.busy
            done = self.busy.setdefault(place.name, threading.Event())
        if not mine:
            done.wait(60)
            return self._kept(place) or {}
        try:
            return self._work(path, place)
        finally:
            with self.lock:
                self.busy.pop(place.name, None)
            done.set()

    def _kept(self, place):
        try:
            data = json.loads(place.read_text(encoding="utf-8"))
            os.utime(place)
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def _work(self, path, place):
        got = {}

        def on_line(line):
            if line.startswith(MARK):
                got.update(json.loads(line[len(MARK):]))

        try:
            self.x.run("rhythm.py", [str(path)], on_line, lambda proc: None)
            if got.get("voice"):
                self.folder.mkdir(exist_ok=True)
                part = place.with_suffix(".part")
                part.write_text(json.dumps(got, separators=(",", ":")), encoding="utf-8")
                os.replace(part, place)
                self._tidy()
                return got
        except Exception:
            traceback.print_exc()
        return {}

    def _tidy(self):
        files = sorted(self.folder.glob("*.json"), key=lambda p: p.stat().st_mtime)
        for p in files[:-KEPT]:
            p.unlink(missing_ok=True)


if __name__ == "__main__":
    tempo.gentle()
    try:
        import copies
        told = look(copies.ffmpeg(), sys.argv[1])
    except Exception as exc:
        told = {"error": "%s: %s" % (type(exc).__name__, exc)}
    sys.stdout.write("\n" + MARK + json.dumps(told) + "\n")
