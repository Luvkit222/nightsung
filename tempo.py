"""Each song's tempo (beats a minute), worked out on this PC from the sound. Nothing is sent anywhere,
and nothing is written into your music files: the numbers are kept in the app's tempo.json.

    python tempo.py <job.json>     {"files": [full paths], "engine": folder with numpy, or ""}

Prints "@@TEMPO@@{json}" for each song: {"file", "bpm"} (0 when it couldn't be told).

How: 90 seconds from the middle of the song are read at low quality, the moments where the sound
suddenly gets louder are found, and the gap that repeats most between them is the beat.
"""

import json
import math
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

MARK = "@@TEMPO@@"
RATE = 11025
LOW, HIGH = 60.0, 200.0


def report(**event):
    sys.stdout.write("\n" + MARK + json.dumps(event) + "\n")
    sys.stdout.flush()


def gentle():
    """Run below normal priority (ffmpeg too), so the PC stays quick."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x4000)      # -1 is this program itself. (What GetCurrentProcess() gives back loses half its bits on the way)
        except Exception:
            pass
    else:
        try:
            os.nice(10)
        except Exception:
            pass


def read(ffmpeg, file):
    """Up to 90 seconds of the song, mono, as raw 32-bit floats."""
    for start in (30, 0):
        raw = subprocess.run([ffmpeg, "-v", "error", "-ss", str(start), "-t", "90", "-i", file, "-map", "0:a:0", "-ac", "1", "-ar", str(RATE),
                              "-f", "f32le", "-"], stdin=subprocess.DEVNULL, capture_output=True,
                             creationflags=0x08000000 if sys.platform == "win32" else 0).stdout
        if len(raw) >= RATE * 4 * 12:
            return raw[:len(raw) // 4 * 4]
    return b""


def prior(bpm):
    """Most songs are between 80 and 160: a gentle nudge away from half or double the real tempo."""
    return math.exp(-0.5 * (math.log2(bpm / 120.0)) ** 2)


def tempo_numpy(np, raw):
    x = np.frombuffer(raw, dtype="<f4").astype("float32")
    hop, size = 64, 1024
    if len(x) < size * 8:
        return 0
    frames = 1 + (len(x) - size) // hop
    idx = np.arange(size)[None, :] + hop * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(x[idx] * np.hanning(size).astype("float32"), axis=1))
    spec = np.log1p(100 * spec)
    flux = np.maximum(0, np.diff(spec, axis=0)).sum(axis=1)
    fps = RATE / hop
    k = max(1, int(fps * .4))
    flux = np.maximum(0, flux - np.convolve(flux, np.ones(k) / k, mode="same"))
    if not flux.any():
        return 0
    flux = flux - flux.mean()
    n = 1 << int(math.ceil(math.log2(len(flux) * 2)))
    f = np.fft.rfft(flux, n)
    ac = np.fft.irfft(f * np.conj(f), n)[:len(flux)]
    return pick(list(ac), fps)


def tempo_plain(raw):
    """The same without numpy: loudness in small steps instead of a full spectrum."""
    import array
    from operator import mul
    x = array.array("f")
    x.frombytes(raw)
    if sys.byteorder != "little":
        x.byteswap()
    step = 64                                   # about 172 steps a second
    fps = RATE / step
    energy = []
    for i in range(0, len(x) - step, step):
        piece = x[i:i + step]
        energy.append(math.log1p(1000 * sum(map(mul, piece, piece))))
    flux = [max(0.0, b - a) for a, b in zip(energy, energy[1:])]
    if len(flux) < 200:
        return 0
    k = max(1, int(fps * .4))
    run, out, half = 0.0, [], k // 2
    sums = [0.0]
    for v in flux:
        sums.append(sums[-1] + v)
    for i, v in enumerate(flux):
        a, b = max(0, i - half), min(len(flux), i + half + 1)
        out.append(max(0.0, v - (sums[b] - sums[a]) / (b - a)))
    mean = sum(out) / len(out)
    out = [v - mean for v in out]
    lo, hi = int(60 * fps / HIGH) - 2, int(60 * fps / LOW) + 3
    ac = [0.0] * (2 * hi + 4)
    ac[0] = sum(map(mul, out, out))
    for lag in list(range(max(1, lo - 1), min(hi + 2, len(out) - 1))) + list(range(max(hi + 2, 2 * lo - 2), min(2 * hi + 4, len(out) - 1))):
        ac[lag] = sum(map(mul, out[:-lag], out[lag:]))
    return pick(ac, fps)


# ---- the key ------------------------------------------------------------------------------------
# How strongly each of the twelve notes sounds, compared with how strong they are in each key (Krumhansl's numbers, from
# listening tests). Counted as 0 to 11 for C, C#, D… major and 12 to 23 for C, C#, D… minor. -1: it couldn't be told.

MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
LOWEST, NOTES = 45, 42                         # from A2, three and a half octaves up


def key(raw):
    """Which key the song is in. Without numpy: each note is looked for by itself (Goertzel), in pieces of a third of a second."""
    import array
    x = array.array("f")
    x.frombytes(raw)
    if sys.byteorder != "little":
        x.byteswap()
    x = [a + b for a, b in zip(x[::2], x[1::2])]                 # half the rate is plenty for these notes
    rate, size = RATE / 2, 2048
    if len(x) < size * 12:
        return -1
    window = [.5 - .5 * math.cos(2 * math.pi * i / size) for i in range(size)]
    strong = [0.0] * 12
    hop = max(size, len(x) // 90)
    for start in range(0, len(x) - size, hop):
        piece = [a * w for a, w in zip(x[start:start + size], window)]
        if sum(map(abs, piece)) < size * .001:
            continue
        found = []
        for n in range(NOTES):
            turn = 2 * math.cos(2 * math.pi * 440 * 2 ** ((LOWEST + n - 69) / 12) / rate)
            a = b = 0.0
            for v in piece:
                a, b = v + turn * a - b, a
            found.append(math.sqrt(max(0.0, a * a + b * b - turn * a * b)))
        # only what stands out from its neighbours is a note; the rest is drums and the like
        most = max(found) or 1
        for n, v in enumerate(found):
            low, high = found[n - 1] if n else 0, found[n + 1] if n + 1 < NOTES else 0
            if v >= low and v >= high:
                strong[(LOWEST + n) % 12] += (v / most) ** .7
    if not any(strong):
        return -1
    best = sorted(((like([strong[(i + root) % 12] for i in range(12)], shape), root + 12 * minor)
                   for minor, shape in enumerate((MAJOR, MINOR)) for root in range(12)), reverse=True)
    return best[0][1] if best[0][0] > .45 else -1


def like(a, b):
    ma, mb = sum(a) / 12, sum(b) / 12
    top = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return top / (math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) or 1)


def pick(ac, fps):
    """The strongest repeating gap between 60 and 200 beats a minute."""
    lo, hi = max(2, int(60 * fps / HIGH)), min(len(ac) - 3, int(60 * fps / LOW) + 1)
    if hi <= lo or ac[0] <= 0:
        return 0
    # a beat that falls between two steps shows up half in each: blur them together
    ac = [ac[0]] + [.25 * ac[i - 1] + .5 * ac[i] + .25 * ac[i + 1] for i in range(1, len(ac) - 1)] + [ac[-1]]
    best, at = None, 0
    for lag in range(lo, hi + 1):
        if ac[lag] >= ac[lag - 1] and ac[lag] >= ac[lag + 1] and ac[lag] > 0:
            score = ac[lag] * prior(60 * fps / lag)
            # a beat that also repeats at twice the gap is more likely the real one
            if 2 * lag + 1 < len(ac):
                score += .5 * max(0.0, ac[2 * lag - 1], ac[2 * lag], ac[2 * lag + 1]) * prior(60 * fps / lag)
            if best is None or score > best:
                best, at = score, lag
    if not at:
        return 0
    a, b, c = ac[at - 1], ac[at], ac[at + 1]
    shift = .5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) else 0
    bpm = 60 * fps / (at + max(-.5, min(.5, shift)))
    return int(round(bpm)) if LOW - 1 <= bpm <= HIGH + 1 else 0


def main(job):
    gentle()
    if job.get("engine"):
        sys.path.append(job["engine"])          # numpy comes with lyric sync, when that's set up
    try:
        import numpy as np
    except Exception:
        np = None
    import copies
    ffmpeg = copies.ffmpeg()
    for file in job.get("files") or []:
        bpm, note = 0, -1
        try:
            raw = read(ffmpeg, file)
            if raw:
                bpm = tempo_numpy(np, raw) if np is not None else tempo_plain(raw)
                note = key(raw)
        except Exception as exc:
            sys.stderr.write("%s: %s\n" % (type(exc).__name__, exc))
        report(file=file, bpm=bpm, key=note)


# ---- the app's side: which songs still need one, kept in tempo.json -----------------------

class Tempos:
    """Works through the library a batch at a time, only while the app is otherwise quiet."""

    BATCH = 60

    def __init__(self, app, extras):
        self.app, self.extras, self.lock = app, extras, app.lock
        self.file = extras.folder / "tempo.json"
        import organizer
        self._load, self._write = organizer.Organizer._load, organizer.Organizer._write
        kept = self._load(self.file)
        self.known = {k: v for k, v in (kept.get("songs") or {}).items() if isinstance(v, int)}
        self.keys = {k: v for k, v in (kept.get("keys") or {}).items() if isinstance(v, int)}
        self.n, self.on, self.proc, self.stopping, self.told_at = 0, False, None, False, 0.0
        self.since_save = 0

    def snapshot(self):
        with self.lock:
            return {"n": self.n, "on": self.on, "done": len(self.known)}

    def all(self):
        with self.lock:
            return {f: b for f, b in self.known.items() if b}

    def all_keys(self):
        with self.lock:
            return {f: k for f, k in self.keys.items() if k >= 0}

    def follow(self, moved):
        with self.lock:
            for old, new in moved.items():
                for kept in (self.known, self.keys):
                    if old in kept:
                        kept[new] = kept.pop(old)
        self.save()

    def save(self):
        with self.lock:
            data = {"songs": dict(self.known), "keys": dict(self.keys)}
        try:
            self._write(self.file, data)
        except Exception:
            traceback.print_exc()

    def wanted(self):
        with self.lock:
            return [s["file"] for s in self.extras.book.songs if not s["review"] and (s["file"] not in self.known or s["file"] not in self.keys)]

    def by_itself(self):
        if self.on or self.stopping or not self.app.option("auto_tempo"):
            return
        if not self.wanted():
            return
        self.on = True
        threading.Thread(target=self._work, daemon=True).start()

    def stop(self):
        self.stopping = True
        proc = self.proc
        if proc:
            self.extras.kill(proc)

    def _work(self):
        try:
            while not self.stopping and self.app.option("auto_tempo") and self.extras._idle():
                files = self.wanted()[:self.BATCH]
                if not files:
                    break
                self._batch(files)
        except Exception:
            traceback.print_exc()
        finally:
            self.on = False
            self.save()
            self._tell(True)

    def _batch(self, files):
        paths = {}
        for f in files:
            p = self.extras.book.path(f)
            if p is None:
                with self.lock:
                    self.known[f], self.keys[f] = 0, -1
            else:
                paths[str(p)] = f
        if not paths:
            return
        got = set()

        def on_line(line):
            if line.startswith(MARK):
                event = json.loads(line[len(MARK):])
                f = paths.get(event.get("file"))
                if f:
                    got.add(f)
                    with self.lock:
                        self.known[f], self.keys[f] = int(event.get("bpm") or 0), int(event.get("key", -1))
                    self._tell()

        job = self.extras.folder / ("tempo_job_%d.json" % (time.time() * 1000))
        engine = self.extras.engines / "lyrics"
        job.write_text(json.dumps({"files": list(paths), "engine": str(engine) if engine.is_dir() else ""}), encoding="utf-8")
        try:
            self.extras.run("tempo.py", [str(job)], on_line, self._started)
        finally:
            self.proc = None
            job.unlink(missing_ok=True)
        if not got and not self.stopping:
            with self.lock:                     # nothing came back: don't try these again and again
                for f in paths.values():
                    self.known.setdefault(f, 0)
                    self.keys.setdefault(f, -1)
        self.save()

    def _started(self, proc):
        self.proc = proc

    def _tell(self, now=False):
        """The page fetches the tempos again when n changes: at most every 20 seconds."""
        if now or time.time() - self.told_at > 20:
            self.told_at = time.time()
            with self.lock:
                self.n += 1
            self.extras.changed()


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
