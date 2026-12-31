"""Listens to a piece of every song, so songs that sound alike can be found.

    python sounds.py <job.json>      {"root", "files", "store"}

Writes {"root", "songs": {file: [when it was changed, numbers]}} and prints "@@SOUND@@{json}".
The songs are only read.
"""

import concurrent.futures
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

import places
import copies

MARK, RATE, SIZE, HOP = "@@SOUND@@", 11025, 1024, 512
BANDS = 20


def bands():
    """Which parts of the sound belong to which band, spaced the way ears hear."""
    edges = np.geomspace(60, RATE / 2, BANDS + 1)
    at = np.fft.rfftfreq(SIZE, 1 / RATE)
    out = np.zeros((BANDS, len(at)))
    for i in range(BANDS):
        inside = (at >= edges[i]) & (at < edges[i + 1])
        if not inside.any():
            inside[np.argmin(abs(at - edges[i]))] = True
        out[i, inside] = 1 / inside.sum()
    return out


FILTERS, WINDOW = bands(), np.hanning(SIZE)


def describe(path, ffmpeg):
    """A song as a short list of numbers: how bright, loud, busy and fast it is."""
    for skip in ("40", "0"):                 # past the quiet beginning; short songs from the start
        raw = subprocess.run([ffmpeg, "-v", "error", "-ss", skip, "-t", "40", "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", str(RATE),
                              "-f", "s16le", "-"], stdin=subprocess.DEVNULL, capture_output=True,
                             creationflags=0x08000000 if sys.platform == "win32" else 0).stdout
        sound = np.frombuffer(raw[:len(raw) // 2 * 2], dtype="<i2").astype("float32") / 32768
        if len(sound) > RATE * 8:
            break
    if len(sound) < RATE * 3:
        return None
    n = 1 + (len(sound) - SIZE) // HOP
    frames = sound[np.arange(SIZE)[None, :] + HOP * np.arange(n)[:, None]] * WINDOW
    power = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    heard = np.log10(power @ FILTERS.T + 1e-7)
    loud = heard.mean(axis=1)
    shape = heard - loud[:, None]             # what it sounds like, however loud it is
    rise = np.maximum(0, np.diff(heard, axis=0)).mean(axis=1)
    rise = rise - rise.mean()
    beat = np.correlate(rise, rise, "full")[len(rise) - 1:]
    per = RATE / HOP * 60
    lags = np.arange(int(per / 180), min(int(per / 60), len(beat) - 1))
    strong = beat[lags] / (beat[0] + 1e-9)
    tempo = per / lags[int(np.argmax(strong))] if len(lags) else 0
    out = list(shape.mean(axis=0)) + list(shape.std(axis=0)) + [loud.mean(), loud.std(), rise.std(), tempo / 40, float(strong.max()) if len(lags) else 0]
    return [round(float(x), 3) for x in out]


def main(job):
    store, root = Path(job["store"]), Path(job["root"])
    places.use(job.get("places"))
    try:
        kept = json.loads(store.read_text(encoding="utf-8"))
        songs = kept["songs"] if kept.get("root") == job["root"] else {}
    except (OSError, ValueError, KeyError):
        songs = {}
    lock, done, wrote = threading.Lock(), [0], [time.time()]
    ffmpeg, files = copies.ffmpeg(), job["files"]

    def save():
        tmp = store.with_suffix(".tmp")
        tmp.write_text(json.dumps({"root": job["root"], "songs": songs}), encoding="utf-8")
        os.replace(tmp, store)

    def one(file):
        try:
            when = int(places.at(root, file).stat().st_mtime)
            if (songs.get(file) or [None])[0] != when:
                told = describe(str(places.at(root, file)), ffmpeg)
                if told:
                    with lock:
                        songs[file] = [when, told]
        except Exception:
            pass
        with lock:
            done[0] += 1
            if done[0] % 10 == 0 or done[0] == len(files):
                sys.stdout.write("\n%s%s\n" % (MARK, json.dumps({"done": done[0], "total": len(files)})))
                sys.stdout.flush()
            if time.time() - wrote[0] > 30:
                wrote[0] = time.time()
                save()

    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(one, files))
    save()


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
