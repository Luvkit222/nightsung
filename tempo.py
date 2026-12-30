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
        bpm = 0
        try:
            raw = read(ffmpeg, file)
            if raw:
                bpm = tempo_numpy(np, raw) if np is not None else tempo_plain(raw)
        except Exception as exc:
            sys.stderr.write("%s: %s\n" % (type(exc).__name__, exc))
        report(file=file, bpm=bpm)


# ---- the app's side: which songs still need one, kept in tempo.json -----------------------

class Tempos:
    """Works through the library a batch at a time, only while the app is otherwise quiet."""

    BATCH = 60

    def __init__(self, app, extras):
        self.app, self.extras, self.lock = app, extras, app.lock
        self.file = extras.folder / "tempo.json"
        import organizer
        self._load, self._write = organizer.Organizer._load, organizer.Organizer._write
        self.known = {k: v for k, v in (self._load(self.file).get("songs") or {}).items() if isinstance(v, int)}
        self.n, self.on, self.proc, self.stopping, self.told_at = 0, False, None, False, 0.0
        self.since_save = 0

    def snapshot(self):
        with self.lock:
            return {"n": self.n, "on": self.on, "done": len(self.known)}

    def all(self):
        with self.lock:
            return {f: b for f, b in self.known.items() if b}

    def follow(self, moved):
        with self.lock:
            for old, new in moved.items():
                if old in self.known:
                    self.known[new] = self.known.pop(old)
        self.save()

    def save(self):
        with self.lock:
            data = {"songs": dict(self.known)}
        try:
            self._write(self.file, data)
        except Exception:
            traceback.print_exc()

    def wanted(self):
        with self.lock:
            return [s["file"] for s in self.extras.book.songs if not s["review"] and s["file"] not in self.known]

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
                    self.known[f] = 0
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
                        self.known[f] = int(event.get("bpm") or 0)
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
