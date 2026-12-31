"""Working with a song's sound: splitting it into its parts, cutting a piece out of it, drawing its shape, and the piece that
joins two songs without a gap. All on this PC; your own files are only read.

    python studio.py <job.json>

Prints "@@STUDIO@@{json}" lines, like lyric_sync.py. The split is done by small models that were trained to hear one thing
(the voice, the drums, the bass). What none of them takes is "the rest", so all the parts together are the song again.
"""

import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import wave
from pathlib import Path

MARK = "@@STUDIO@@"
RATE = 44100
MODELS = "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/"
PARTS = {                                     # name of the file, where it comes from, its size, the window it listens through
    "Voice": ("voice.onnx", "UVR-MDX-NET-Voc_FT.onnx", 66_762_490, 7680),
    "Drums": ("drums.onnx", "kuielab_a_drums.onnx", 29_703_204, 4096),
    "Bass": ("bass.onnx", "kuielab_a_bass.onnx", 29_703_204, 16384),
}
LONGEST = 15 * 60                             # seconds: a longer one doesn't fit in the memory of a normal PC
HIDE = 0x08000000 if sys.platform == "win32" else 0


def report(**event):
    sys.stdout.write("\n" + MARK + json.dumps(event) + "\n")
    sys.stdout.flush()


# ---- splitting --------------------------------------------------------------------------------

def get_models(home, names):
    import lyric_sync
    home.mkdir(parents=True, exist_ok=True)
    need = [PARTS[n] for n in names if not (home / PARTS[n][0]).is_file() or (home / PARTS[n][0]).stat().st_size != PARTS[n][2]]
    total, got = sum(p[2] for p in need), [0]

    def told(n):
        got[0] += n
        report(p=round(min(1, got[0] / total), 2), step="Getting what listens for each part…")

    for name, there, size, _ in need:
        lyric_sync.fetch(MODELS + there, home / name, told)
        if (home / name).stat().st_size != size:
            (home / name).unlink()
            raise RuntimeError("the download isn't what it should be")


def part(mix, model, fft, tell):
    """(2, n) sound -> only what this model listens for."""
    import numpy as np
    import onnxruntime
    choices = onnxruntime.SessionOptions()
    choices.intra_op_num_threads = max(1, (os.cpu_count() or 4) - 2)            # leave the PC usable
    session = onnxruntime.InferenceSession(str(model), choices, providers=["CPUExecutionProvider"])
    given = session.get_inputs()[0]
    bins, frames, hop = given.shape[2], given.shape[3], 1024
    window = np.hanning(fft + 1)[:-1].astype("float32")
    size, trim = hop * (frames - 1), fft // 2
    step, n = size - 2 * trim, mix.shape[1]
    pad = step + trim - n % step
    padded = np.concatenate([np.zeros((2, trim), "float32"), mix, np.zeros((2, pad), "float32")], axis=1)
    squares = np.zeros(size + fft, "float32")
    for f in range(frames):
        squares[f * hop:f * hop + fft] += window ** 2
    at = np.arange(fft)[None, :] + hop * np.arange(frames)[:, None]
    out, starts = [], list(range(0, n + pad - trim, step))
    for k, start in enumerate(starts):
        piece = padded[:, start:start + size]
        if piece.shape[1] < size:
            piece = np.concatenate([piece, np.zeros((2, size - piece.shape[1]), "float32")], axis=1)
        grown = np.pad(piece, ((0, 0), (trim, trim)), mode="reflect")
        seen = np.fft.rfft(grown[:, at] * window, axis=2)[:, :, :bins].transpose(0, 2, 1)
        said = session.run(None, {given.name: np.stack([seen[0].real, seen[0].imag, seen[1].real, seen[1].imag])[None].astype("float32")})[0][0]
        full = np.zeros((2, frames, fft // 2 + 1), "complex64")
        full[0, :, :bins], full[1, :, :bins] = (said[0] + 1j * said[1]).T, (said[2] + 1j * said[3]).T
        back = np.fft.irfft(full, n=fft, axis=2).astype("float32") * window
        sound = np.zeros((2, size + fft), "float32")
        for f in range(frames):
            sound[:, f * hop:f * hop + fft] += back[:, f]
        sound = sound[:, trim:trim + size] / np.maximum(squares[trim:trim + size], 1e-8)
        out.append(sound[:, trim:size - trim])
        tell((k + 1) / len(starts))
    return np.concatenate(out, axis=1)[:, :n]


def write(file, sound):
    import numpy as np
    whole = (np.clip(sound.T, -1, 1) * 32767).round().astype("<i2").tobytes()
    with wave.open(str(file), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes(whole)


def split(job):
    import lyric_sync
    names = ["Voice", "Drums", "Bass"] if job.get("four") else ["Voice"]
    get_models(Path(job["models"]), names)
    report(p=0, step="Reading the song…")
    mix = lyric_sync.load(job["file"], RATE, 2)
    if mix.shape[1] > LONGEST * RATE:
        raise RuntimeError("too long")
    out = Path(job["out"])
    out.mkdir(parents=True, exist_ok=True)
    rest, words = mix.copy(), {"Voice": "Listening for the voice…", "Drums": "Listening for the drums…", "Bass": "Listening for the bass…"}
    for i, name in enumerate(names):
        sound = part(mix, Path(job["models"]) / PARTS[name][0], PARTS[name][3], lambda k: report(p=round((i + k) / len(names), 2), step=words[name]))
        write(out / (name + ".wav"), sound)
        rest -= sound
        if name == "Voice":
            write(out / "Music.wav", rest)
    if job.get("four"):
        write(out / "Other.wav", rest)
    report(done=True)


# ---- the app's side -----------------------------------------------------------------------------

def tidy_name(text):
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(text or "")).strip(" .")
    return re.sub(r"\s+", " ", text)[:90] or "Song"


class Studio:
    ORDER = ("Voice", "Music", "Drums", "Bass", "Other")

    def __init__(self, app, extras):
        import organizer
        self.app, self.extras, self.lock = app, extras, app.lock
        self.file = extras.folder / "studio.json"
        self._write = organizer.Organizer._write
        self.made = {k: v for k, v in (organizer.Organizer._load(self.file).get("split") or {}).items() if isinstance(v, str)}
        self.state = {"status": "idle", "file": "", "p": 0, "step": "", "told": "", "n": 0}
        self.proc = None

    # -- where things go
    def home(self, what):
        """Beside your music, never in it: the parts of a song aren't songs of your library."""
        library, music = Path(self.extras.book.library()), Path.home() / "Music"
        try:
            inside = music.resolve() == library.resolve() or library.resolve() in music.resolve().parents
        except OSError:
            inside = True
        return (Path.home() if inside or not music.is_dir() else music) / ("Nightsung " + what)

    # -- what's needed for the split
    def engine(self):
        """The folder with onnxruntime and numpy: lyric sync's, when that's set up, or one of its own."""
        for name in ("lyrics", "split"):
            home = self.extras.engines / name
            if (home / "onnxruntime").is_dir() and (home / "numpy").is_dir():
                made = [p.name for p in (home / "onnxruntime" / "capi").glob("onnxruntime_pybind11_state*") if ".cp" in p.name]
                if not made or any(re.search(r"\.cp(ython-)?%d%d-" % sys.version_info[:2], n) for n in made):
                    return home
        return None

    def missing(self, four):
        """How many MB have to be fetched first."""
        models = self.extras.engines / "models"
        names = ["Voice", "Drums", "Bass"] if four else ["Voice"]
        need = sum(PARTS[n][2] for n in names if not (models / PARTS[n][0]).is_file())
        return round(need / 1e6 + (0 if self.engine() else 45))

    def snapshot(self):
        return dict(self.state)

    def tell(self, **news):
        with self.lock:
            self.state.update(news)
        self.extras.changed()

    def stop(self):
        proc = self.proc
        if proc:
            self.extras.kill(proc)

    def follow(self, moved):
        with self.lock:
            hit = {f for f in moved if f in self.made}
            for f in hit:
                self.made[moved[f]] = self.made.pop(f)
        if hit:
            self.save()

    def save(self):
        with self.lock:
            data = {"split": dict(self.made)}
        self._write(self.file, data)

    def parts(self, file):
        """{"Voice": path, …} for a song that has been split, as long as the files are still there."""
        with self.lock:
            home = self.made.get(file)
        return {n: Path(home) / (n + ".wav") for n in self.ORDER if home and (Path(home) / (n + ".wav")).is_file()}

    def start(self, file, song, path, four):
        with self.lock:
            if self.state["status"] != "idle":
                return "It's still splitting another song."
            self.state.update(status="running", file=file, p=0, step="Starting…", told="")
        self.extras.changed()
        threading.Thread(target=self._run, args=(file, song, path, four), daemon=True).start()

    def _run(self, file, song, path, four):
        told, job, out = "That didn't work. Try again.", None, None
        try:
            engine = self.engine()
            if not engine:
                self.tell(step="Getting what's needed, once…")
                engine = self.extras.engines / "split"
                new = self.extras.engines / "split.new"
                import shutil
                shutil.rmtree(new, ignore_errors=True)
                self.extras.engines.mkdir(parents=True, exist_ok=True)
                self.extras.run("-m", ["pip", "install", "--only-binary", ":all:", "--no-warn-script-location", "--disable-pip-version-check", "--target", str(new),
                                       "onnxruntime", "numpy"], lambda line: None, self._started)
                if not (new / "onnxruntime").is_dir():
                    told = "What it needs couldn't be fetched. Check your internet connection and try again."
                    return
                shutil.rmtree(engine, ignore_errors=True)
                os.rename(new, engine)
            name = tidy_name(" - ".join(x for x in (song.get("artist"), song.get("title")) if x) or Path(file).stem)
            out, answer = self.home("splits") / name, {}

            def on_line(line):
                if line.startswith(MARK):
                    event = json.loads(line[len(MARK):])
                    if "step" in event:
                        self.tell(p=event["p"], step=event["step"])
                    else:
                        answer.update(event)

            job = self.extras.engines / ("split-%d.json" % (time.time() * 1000))
            job.write_text(json.dumps({"do": "split", "file": str(path), "out": str(out), "four": four, "engine": str(engine), "models": str(self.extras.engines / "models")}), encoding="utf-8")
            self.extras.run("studio.py", [str(job)], on_line, self._started)
            if answer.get("done"):
                with self.lock:
                    self.made[file] = str(out)
                self.save()
                told = "Done."
            elif answer.get("error"):
                told = answer["error"]
        except Exception:
            traceback.print_exc()
        finally:
            self.proc = None
            if job:
                job.unlink(missing_ok=True)
            self.tell(status="idle", step="", p=0, told=told, n=self.state["n"] + 1)

    def _started(self, proc):
        self.proc = proc

    # -- pieces of a song
    @staticmethod
    def _ffmpeg(*args, give=None):
        import copies
        return subprocess.run([copies.ffmpeg(), "-v", "error", "-nostdin", *args], capture_output=True, stdin=subprocess.DEVNULL, creationflags=HIDE, timeout=120)

    def shape(self, path, points=1400):
        """How loud the song is from start to end, as numbers from 0 to 100, and how long it is."""
        import array
        raw = self._ffmpeg("-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", "4000", "-f", "s16le", "-").stdout
        x = array.array("h")
        x.frombytes(raw[:len(raw) // 2 * 2])
        if sys.byteorder != "little":
            x.byteswap()
        if len(x) < 4000:
            return None
        step = len(x) / points
        tops = []
        for i in range(points):
            piece = x[int(i * step):max(int(i * step) + 1, int((i + 1) * step))]
            tops.append(max(max(piece), -min(piece)))
        most = max(tops) or 1
        return {"seconds": round(len(x) / 4000, 2), "shape": [round(100 * t / most) for t in tops]}

    KINDS = {"mp3": ["-c:a", "libmp3lame", "-b:a", "320k"], "wav": ["-c:a", "pcm_s16le"], "m4r": ["-c:a", "aac", "-b:a", "256k", "-f", "ipod"]}

    def clip(self, path, song, start, end, kind, speed, soft):
        long = end - start
        name = tidy_name("%s (%s)" % (song.get("title") or Path(path).stem, "%d.%02d-%d.%02d" % (start // 60, start % 60, end // 60, end % 60)))
        home = self.home("clips")
        home.mkdir(parents=True, exist_ok=True)
        out, n = home / ("%s.%s" % (name, kind)), 2
        while out.exists():
            out, n = home / ("%s %d.%s" % (name, n, kind)), n + 1
        through = []
        if speed != 1:
            through.append("atempo=%.3f" % speed)
        if soft:
            real = long / speed
            through += ["afade=t=in:d=%.3f" % min(.4, real / 4), "afade=t=out:st=%.3f:d=%.3f" % (max(0, real - min(.8, real / 4)), min(.8, real / 4))]
        new = out.with_name(out.name + ".part")
        done = self._ffmpeg("-ss", "%.3f" % start, "-t", "%.3f" % long, "-i", str(path), "-map", "0:a:0", "-map_metadata", "-1", "-metadata", "title=" + name, "-metadata", "artist=" + str(song.get("artist") or ""),
                            *(["-af", ",".join(through)] if through else []), *self.KINDS[kind], *([] if kind == "m4r" else ["-f", kind]), "-y", str(new))
        if done.returncode or not new.is_file() or new.stat().st_size < 500:
            new.unlink(missing_ok=True)
            return None
        os.replace(new, out)
        return out

    def join(self, first, second, rate, last=12, start=20):
        """The end of one song and the beginning of the next as one piece of sound (WAV): (bytes, seconds of the first)."""
        import mutagen
        try:
            long = float(mutagen.File(str(first)).info.length)
        except Exception:
            return None
        as_sound = ["-map", "0:a:0", "-ac", "2", "-ar", str(rate), "-f", "s16le", "-"]
        a = self._ffmpeg("-ss", "%.3f" % max(0, long - last), "-i", str(first), *as_sound).stdout
        b = self._ffmpeg("-t", str(start), "-i", str(second), *as_sound).stdout
        a, b = a[:len(a) // 4 * 4], b[:len(b) // 4 * 4]
        if len(a) < rate * 4 * 5 or len(b) < rate * 4 * 10:
            return None
        head = b"RIFF" + (36 + len(a) + len(b)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (2).to_bytes(2, "little") \
            + rate.to_bytes(4, "little") + (rate * 4).to_bytes(4, "little") + (4).to_bytes(2, "little") + (16).to_bytes(2, "little") + b"data" + (len(a) + len(b)).to_bytes(4, "little")
        return head + a + b, len(a) / 4 / rate


def number(value, low, high):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and low <= value <= high else None


def main(job):
    import tempo
    tempo.gentle()
    sys.path.insert(0, job["engine"])
    try:
        split(job)
    except Exception as exc:
        traceback.print_exc()
        import lyric_sync
        words = {"too long": "This one is too long to split. It works for songs up to 15 minutes.", lyric_sync.UNREADABLE: "This song couldn't be read."}
        report(error=words.get(str(exc)) or ("There isn't enough memory free for this song." if isinstance(exc, MemoryError) else "There isn't enough room on the drive." if getattr(exc, "errno", 0) == 28 else "That didn't work. Check your internet connection and try again."))


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
