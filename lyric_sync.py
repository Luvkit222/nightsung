"""Works out when each line of a song is sung, on this PC. Nothing is sent anywhere.

    python lyric_sync.py <job.json>

    {"do": "models", "engine", "models"}                        gets the two models
    {"do": "sync", "engine", "models", "file", "lines": [...]}  with the words known, or none

1. The voice is taken out of the music (a model called UVR-MDX-NET). 2. What's sung is written
down, with the time of every word (Whisper). 3. The words you have are laid alongside that, so
each line gets its time. Prints "@@SYNC@@{json}": {"p", "step"}, then {"synced", "plain",
"matched"} or {"error"}.

    {"do": "words", "engine", "models", "file", "lines": [[seconds, words], ...], "hard"}
                                                                {"words", "late", "sure"}: when each word of lines that have their times is sung
    {"do": "hear", "engine", "models", "file", "seconds"}       {"text"}: some of what's sung
    {"do": "ears", "engine", "models", "files": [...]}           {"file", "heard": [[word, start, end, n, guess]]}
                                                                 or {"file", "error"} for each song
                                                                 (guess: 1 when its sentence wasn't understood at the first go)
"""

import difflib
import json
import os
import re
import subprocess
import sys
import unicodedata
import urllib.request
from pathlib import Path

MARK = "@@SYNC@@"
VOICE = ("voice.onnx", "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR-MDX-NET-Voc_FT.onnx", 66_762_490)
WHISPER = "https://huggingface.co/Systran/faster-whisper-small/resolve/main/"
WHISPER_FILES = ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")
RATE, FFT, HOP, BINS, FRAMES = 44100, 7680, 1024, 3072, 256      # how the voice model wants its sound
KEPT = {}                                                         # models already loaded, for many songs in a row
UNREADABLE = "the song couldn't be read"                          # it's the song itself; any other error may be the PC


def report(**event):
    sys.stdout.write("\n" + MARK + json.dumps(event) + "\n")
    sys.stdout.flush()


# ---- getting the models --------------------------------------------------------------

def fetch(url, to, told):
    part = to.with_name(to.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "MusicLibraryHelper/1.0"})
    with urllib.request.urlopen(request, timeout=60) as reply, open(part, "wb") as out:
        while True:
            piece = reply.read(1 << 20)
            if not piece:
                break
            out.write(piece)
            told(len(piece))
    size = int(reply.headers.get("Content-Length") or 0)
    if size and part.stat().st_size != size:
        raise RuntimeError("the download was cut short")
    os.replace(part, to)


def models(job):
    home = Path(job["models"])
    (home / "whisper").mkdir(parents=True, exist_ok=True)
    got, last, total = [0], [0.0], 552_500_000

    def told(n):
        got[0] += n
        at = min(1, got[0] / total)
        if at - last[0] > .01:
            last[0] = at
            report(p=round(at, 2), step="Getting the models…")

    wanted = [(VOICE[1], home / VOICE[0])] + [(WHISPER + f, home / "whisper" / f) for f in WHISPER_FILES]
    for url, to in wanted:
        if not to.is_file():
            fetch(url, to, told)
    report(done=True)


# ---- the voice, without the music -------------------------------------------------------

def load(file, rate, channels, at=0, long=0, through=()):
    import copies
    import numpy as np
    raw = subprocess.run([copies.ffmpeg(), "-v", "error"] + (["-ss", "%.1f" % at, "-t", str(long)] if long else []) + ["-i", file, "-map", "0:a:0", *through, "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"],
                         stdin=subprocess.DEVNULL, capture_output=True, creationflags=0x08000000 if sys.platform == "win32" else 0)
    sound = np.frombuffer(raw.stdout[:len(raw.stdout) // (4 * channels) * 4 * channels], dtype="<f4")
    if len(sound) < rate:
        raise RuntimeError(UNREADABLE)
    return sound.reshape(-1, channels).T.copy()


def voice(mix, model, tell):
    """(2, n) sound -> the same, with only the singing."""
    import numpy as np
    import onnxruntime
    session = KEPT.get(str(model))
    if session is None:
        choices = onnxruntime.SessionOptions()
        choices.intra_op_num_threads = max(1, (os.cpu_count() or 4) - 2)   # leave the PC usable
        session = KEPT[str(model)] = onnxruntime.InferenceSession(str(model), choices, providers=["CPUExecutionProvider"])
    name = session.get_inputs()[0].name
    window = np.hanning(FFT + 1)[:-1].astype("float32")
    size, trim = HOP * (FRAMES - 1), FFT // 2
    step, n = size - 2 * trim, mix.shape[1]
    pad = step + trim - (n % step)
    padded = np.concatenate([np.zeros((2, trim), "float32"), mix, np.zeros((2, pad), "float32")], axis=1)
    squares = np.zeros(size + FFT, "float32")
    for f in range(FRAMES):
        squares[f * HOP:f * HOP + FFT] += window ** 2
    out, starts = [], list(range(0, n + pad - trim, step))
    at = np.arange(FFT)[None, :] + HOP * np.arange(FRAMES)[:, None]
    for k, start in enumerate(starts):
        piece = padded[:, start:start + size]
        if piece.shape[1] < size:
            piece = np.concatenate([piece, np.zeros((2, size - piece.shape[1]), "float32")], axis=1)
        grown = np.pad(piece, ((0, 0), (trim, trim)), mode="reflect")
        spectrum = np.fft.rfft(grown[:, at] * window, axis=2)[:, :, :BINS].transpose(0, 2, 1)
        spectrum[:, :3] = 0
        given = np.stack([spectrum[0].real, spectrum[0].imag, spectrum[1].real, spectrum[1].imag])[None].astype("float32")
        said = session.run(None, {name: given})[0][0]
        full = np.zeros((2, FRAMES, FFT // 2 + 1), "complex64")
        full[0, :, :BINS] = (said[0] + 1j * said[1]).T
        full[1, :, :BINS] = (said[2] + 1j * said[3]).T
        frames = np.fft.irfft(full, n=FFT, axis=2).astype("float32") * window
        sound = np.zeros((2, size + FFT), "float32")
        for f in range(FRAMES):
            sound[:, f * HOP:f * HOP + FFT] += frames[:, f]
        sound = sound[:, trim:trim + size] / np.maximum(squares[trim:trim + size], 1e-8)
        out.append(sound[:, trim:size - trim])
        tell((k + 1) / len(starts))
    return np.concatenate(out, axis=1)[:, :n]


# ---- what's sung, and when -----------------------------------------------------------------

def fewer(singing):
    """One channel, and from 44,100 samples a second down to the 16,000 Whisper hears. None when it's as good as silent."""
    import copies
    import numpy as np
    mono = singing.mean(axis=0)
    loud = float(np.abs(mono).max())
    if loud < .01:
        return None
    done = subprocess.run([copies.ffmpeg(), "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-f", "f32le", "-ar", "16000", "-"],
                          input=(mono / loud * .9).astype("<f4").tobytes(), capture_output=True, creationflags=0x08000000 if sys.platform == "win32" else 0)
    return np.frombuffer(done.stdout, dtype="<f4")


def whisper(folder, threads=0):
    model = KEPT.get(str(folder))
    if model is None:
        from faster_whisper import WhisperModel
        model = KEPT[str(folder)] = WhisperModel(str(folder), device="cpu", compute_type="int8", cpu_threads=threads or max(1, (os.cpu_count() or 4) - 2), local_files_only=True)
    return model


def listen(singing, folder, tell, guesses=None):
    """[(word, start, end, which sentence)]. `guesses`, when it's given, gets the sentences that weren't understood
    at the first go: the model then tries again more loosely, and of music alone it writes down anything."""
    sound = fewer(singing)
    if sound is None:
        return []
    model = whisper(folder)
    said, _ = model.transcribe(sound, word_timestamps=True, vad_filter=True, vad_parameters={"min_silence_duration_ms": 700, "threshold": .3},
                               beam_size=5, condition_on_previous_text=False)
    out = []
    for n, part in enumerate(said):
        tell(min(1, part.end / (len(sound) / 16000)))
        if part.no_speech_prob > .85 and part.avg_logprob < -1:
            continue
        if guesses is not None and part.temperature:
            guesses.add(n)
        out += [(w.word.strip(), float(w.start), float(w.end), n) for w in part.words or [] if w.word.strip()]
    return out


# ---- laying the words alongside ---------------------------------------------------------------

def bare(word):
    return re.sub(r"[\W_]+", "", word.casefold())


def align(lines, heard):
    """([when each line starts], how much of it was recognised from 0 to 1)"""
    mine = [(bare(w), i) for i, line in enumerate(lines) for w in re.sub(r"[-–—/]", " ", line).split() if bare(w)]
    theirs = [(bare(w), start) for w, start, _, _ in heard if bare(w)]
    if not mine or not theirs:
        return [], 0.0
    known = {}

    def like(a, b):
        if a == b:
            return 1.0
        key = (a, b)
        if key not in known:
            r = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if min(len(a), len(b)) > 2 else 0
            known[key] = r if r >= .7 else -1.0
        return known[key]

    # the best way to walk through both at once, skipping what doesn't fit
    skip = -.25
    above = [skip * j * .2 for j in range(len(theirs) + 1)]
    ways = []
    for i, (a, _) in enumerate(mine):
        row, way = [skip * (i + 1) * .2], bytearray(len(theirs) + 1)
        for j, (b, _) in enumerate(theirs):
            s = like(a, b)
            best, w = above[j] + (2 * s if s > 0 else -.8), 0
            if above[j + 1] + skip > best:
                best, w = above[j + 1] + skip, 1
            if row[j] + skip > best:
                best, w = row[j] + skip, 2
            row.append(best)
            way[j + 1] = w
        above = row
        ways.append(way)
    at, i, j = {}, len(mine), len(theirs)
    while i and j:
        w = ways[i - 1][j]
        if w == 0:
            if like(mine[i - 1][0], theirs[j - 1][0]) > 0:
                at[i - 1] = theirs[j - 1][1]
            i, j = i - 1, j - 1
        elif w == 1:
            i -= 1
        else:
            j -= 1
    starts, sizes, first = [None] * len(lines), [0] * len(lines), {}
    for n, (_, line) in enumerate(mine):
        first.setdefault(line, n)
        sizes[line] += 1
    found = [0] * len(lines)
    for n, when in sorted(at.items()):
        line = mine[n][1]
        found[line] += 1
        if starts[line] is None:
            starts[line] = max(0.0, when - .28 * (n - first[line]))
    for i, line in enumerate(lines):           # one word of a long line may be luck
        if starts[i] is not None and sizes[i] >= 5 and found[i] < 2:
            starts[i] = None
    last = -1.0                                # time only goes forward
    for i, when in enumerate(starts):
        if when is not None:
            if when <= last:
                starts[i] = None
            else:
                last = when
    sure = [i for i, when in enumerate(starts) if when is not None]
    real = [i for i in range(len(lines)) if sizes[i]]
    if not sure:
        return [], 0.0
    usual = sorted((starts[b] - starts[a]) / (b - a) for a, b in zip(sure, sure[1:]))
    usual = min(6.0, max(1.5, usual[len(usual) // 2])) if usual else 3.0
    for i in range(len(lines)):                # the lines in between are spread over the gap
        if starts[i] is None:
            before = max((k for k in sure if k < i), default=None)
            after = min((k for k in sure if k > i), default=None)
            if before is not None and after is not None:
                starts[i] = starts[before] + (starts[after] - starts[before]) * (i - before) / (after - before)
            elif after is not None:
                starts[i] = max(0.0, starts[after] - usual * (after - i))
            else:
                starts[i] = starts[before] + usual * (i - before)
    return starts, len([i for i in sure if sizes[i]]) / max(1, len(real))


# ---- when each word is sung ---------------------------------------------------------------------
# For lines whose times are known, more or less. The model doesn't have to make out the words then: it says where in the
# sound each one fits best, and how well. That goes for unclear singing too, and it's quick: 10 to 20 seconds for a song.

PIECE, AROUND = 25.0, 1.4            # seconds: how much of a song is looked at in one go (the model hears 30), and how much around that
SURE = .3                            # how well the words of a line have to fit, from 0 to 1, for their times to count
BLOCK = "\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af"      # Japanese, Chinese and Korean: no spaces between words, so it goes by the letter
_BITS = re.compile("[%s][^%s]*|[^%s]+" % (BLOCK, BLOCK, BLOCK))


def parts(text):
    """The parts of a line that light up one by one: [(part, whether a space comes before it)]. insync.js has the same."""
    out = []
    for n, word in enumerate(text.split()):
        for k, bit in enumerate(_BITS.findall(word) if re.search("[%s]" % BLOCK, word) else [word]):
            out.append((bit, n > 0 and k == 0))
    return out


def long_for(part):
    """How long a word takes to sing, next to others: its syllables, and a little."""
    blocks = len(re.findall("[%s]" % BLOCK, part))
    letters = re.sub("[^a-z]", "", unicodedata.normalize("NFD", part.casefold()))
    letters = re.sub("([^aeiouyl])e$|([^aeiouysxz])es$|([^aeiouytd])ed$", lambda m: m.group(1) or m.group(2) or m.group(3), letters)      # "time", "times", "timed": one
    return .3 + (blocks or (max(1, len(re.findall("[aeiouy]+", letters))) if letters else max(1, round(len(bare(part)) / 2.5))))


def pieces(lines, by):
    """The lines in pieces that the model can hear in one go: [(the first, the last, from, how long)]."""
    ends = [min(lines[i + 1][0] if i + 1 < len(lines) else t + 9, t + max(3.0, .55 * len(parts(x)) + 2)) for i, (t, x) in enumerate(lines)]
    out, i = [], 0
    while i < len(lines):
        j = i
        while j + 1 < len(lines) and ends[j + 1] - lines[i][0] < PIECE:
            j += 1
        start = max(0.0, lines[i][0] + by - AROUND)
        out.append((i, j, start, min(29.9, ends[j] + by + AROUND - start)))
        i = j + 1
    return out


def hears(model, sound, start, long):
    """What the model makes of a piece of the sound (16,000 samples a second)."""
    import numpy as np
    piece, cut = np.zeros(480000, "float32"), sound[int(start * 16000):int((start + long) * 16000)]
    piece[:len(cut)] = cut
    return model.encode(np.pad(model.feature_extractor(piece)[:, :3000], ((0, 0), (0, 1)))[:, :3000])


def place(model, sound, lines, language, by, tell):
    """Where each part of each line fits best: {(line, part): (from, to, how well)}. `by`: how much later than written to look."""
    letters, found, todo = model.hf_tokenizer, {}, pieces(lines, by)
    ask = [letters.token_to_id(t) for t in ("<|startoftranscript|>", language, "<|transcribe|>")]
    for n, (first, last, start, long) in enumerate(todo):
        ids, edges, which = [], [0], []
        for i in range(first, last + 1):
            for k, (part, space) in enumerate(parts(lines[i][1])):
                more = letters.encode((" " if space or not k else "") + part, add_special_tokens=False).ids
                if more:
                    ids += more
                    edges.append(len(ids))
                    which.append((i, k))
        if ids and len(ids) <= 400 and long > 1 and start < len(sound) / 16000:
            got, at = model.model.align(hears(model, sound, start, long), ask, [ids], int(long * 100), median_filter_width=7)[0], {}
            for token, step in got.alignments:
                at.setdefault(token, step)
            for key, a, b in zip(which, edges, edges[1:]):
                if a in at:
                    fits = got.text_token_probs[a:b]
                    found[key] = (start + at[a] * .02, start + at.get(b, at[a]) * .02, sum(fits) / max(1, len(fits)))
        tell((n + 1) / len(todo))
    return found


def settle(lines, found):
    """([[start, end, [when each part starts]], or [start] where the words didn't fit, for each line], how many seconds later
    than written this song is sung, how much of it could be placed from 0 to 1)

    The places touch each other, so a pause belongs to the word after it or before it: the first word of a line would light up
    much too early (by a second, half the time) and the last one would last much too long. So a first word goes by the second
    one, by how long such words take in this song, and by the time that was written. Measured next to where the voice alone
    really sets in, half of the lines start within .11 s that way, and nine in ten within .32 s."""
    rows, paces = [], []
    for i, (t, text) in enumerate(lines):
        its = [p for p, _ in parts(text)]
        spots = [found.get((i, k)) for k in range(len(its))]
        good = bool(its) and all(spots) and sum(s[2] for s in spots) / len(spots) >= SURE
        rows.append((t, its, spots if good else None))
        if good:
            paces += [(b - a) / long_for(p) for p, (a, b, fits) in list(zip(its, spots))[1:-1] if fits >= SURE]
    pace = min(.6, max(.1, sorted(paces)[len(paces) // 2])) if paces else .25
    late = sorted(spots[1][0] - long_for(its[0]) * pace - t for t, its, spots in rows if spots and len(spots) > 1)
    late = late[len(late) // 2] if len(late) >= 4 else 0.0
    out = []
    for n, (t, its, spots) in enumerate(rows):
        if not spots:
            out.append([round(max(0.0, t + late), 2)])
            continue
        starts, usual, last = [a for a, _, _ in spots], long_for(its[0]) * pace, long_for(its[-1]) * pace
        after = starts[1] if len(starts) > 1 else spots[0][1]
        starts[0] = max(starts[0], min(after - max(.1, usual * .45), max(after - usual * 1.5, t + late + .1)))
        end = min(max(spots[-1][1], starts[-1] + .1), starts[-1] + max(.4, last * 2.2))
        out.append([round(starts[0], 2), round(end, 2), [round(a, 2) for a in starts]])
    # time only goes forward: a line that couldn't be placed stays between the ones around it
    after = float("inf")
    for row in reversed(out):
        if len(row) == 1:
            row[0] = round(max(0.0, min(row[0], after - .1)), 2)
        after = row[0]
    before = -1.0
    for row in out:
        if len(row) == 1:
            row[0] = round(max(row[0], before + .05), 2)
        before = row[0]
    real = sum(1 for _, its, _ in rows if its)
    return out, round(late, 2), round(sum(1 for r in rows if r[2]) / max(1, real), 2)


def language(model, sound, lines):
    """The language it's most likely sung in, such as "<|en|>": three places in the song have a say."""
    say = {}
    for part in (.2, .5, .8):
        start = max(0.0, lines[int((len(lines) - 1) * part)][0] - 2)
        if start < len(sound) / 16000 - 5:
            for name, chance in model.model.detect_language(hears(model, sound, start, 28))[0][:5]:
                say[name] = say.get(name, 0) + chance
    return max(say, key=say.get) if say else "<|en|>"


def timing(model, sound, lines, tell):
    """When each word of these lines is sung: what settle() says. Lines without words are left as they are."""
    real = [i for i, (_, text) in enumerate(lines) if parts(text)]
    own = [lines[i] for i in real]
    if not own:
        return [None] * len(lines), 0.0, 0.0
    tongue = language(model, sound, own)
    tell(.1)
    out, late, sure = settle(own, place(model, sound, own, tongue, 0.0, lambda p: tell(.1 + .5 * p)))
    if abs(late) > .5:                     # the words were made for another cut of this song: look again, in the right places now
        again = settle(own, place(model, sound, own, tongue, late, lambda p: tell(.6 + .4 * p)))
        if again[2] >= sure:
            out, late, sure = again
    every = [None] * len(lines)
    for i, row in zip(real, out):
        every[i] = row
    return every, late, sure


def sentences(heard):
    """Lines made out of what was heard, when there are no words to go by."""
    out, line, start, end, part = [], [], 0.0, 0.0, -1
    for word, a, b, n in heard:
        if line and (a - end > .8 or n != part or len(line) >= 11 or sum(map(len, line)) > 46):
            out.append((start, " ".join(line)))
            line = []
        if not line:
            start = a
        line.append(word)
        end, part = b, n
    if line:
        out.append((start, " ".join(line)))
    return out


def stamp(seconds):
    hundredths = round(seconds * 100)
    return "[%02d:%02d.%02d]" % (hundredths // 6000, hundredths // 100 % 60, hundredths % 100)


def sync(job):
    try:
        import tempo
        tempo.gentle()                         # it may do this by itself while you listen: the PC stays quick
    except Exception:
        pass
    report(p=.02, step="Reading the song…")
    mix = load(job["file"], RATE, 2)
    report(p=.05, step="Taking the voice out of the music…")
    singing = voice(mix, Path(job["models"]) / VOICE[0], lambda p: report(p=round(.05 + .55 * p, 3), step="Taking the voice out of the music…"))
    report(p=.6, step="Listening to the words…")
    heard = listen(singing, Path(job["models"]) / "whisper", lambda p: report(p=round(.6 + .37 * p, 3), step="Listening to the words…"))
    lines = [l.strip() for l in job.get("lines") or [] if l.strip() and not re.fullmatch(r"\[.*\]", l.strip())]
    if not heard:
        return report(error="silent")
    if lines:
        starts, share = align(lines, heard)
        if share < .3:
            return report(error="unsure", matched=round(share, 2))
        pairs = list(zip(starts, lines))
    else:
        share, pairs = 1.0, sentences(heard)
    each, sure = None, 0.0
    try:                                       # and now each word of it. The lines have their times whatever comes of this
        each, late, sure = timing(whisper(Path(job["models"]) / "whisper"), fewer(singing), pairs, lambda p: report(p=round(.97 + .03 * p, 3), step="Timing every word…"))
        if sure >= .35:
            pairs = [(row[0] if row else t, l) for row, (t, l) in zip(each, pairs)]
    except Exception:
        pass
    report(synced="\n".join(stamp(t) + l for t, l in pairs), plain="\n".join(l for _, l in pairs), matched=round(share, 2), guessed=not lines,
           words=each if sure >= .35 else None)


def words(job):
    """When each word is sung, for lines that have their times. In the song as it is, which is quick. "hard": in the voice alone,
    taken out of the music first. That takes minutes, and finds more when the singing is drowned by the music."""
    try:
        import tempo
        tempo.gentle()                         # it does this while you listen to the song: the PC stays quick
    except Exception:
        pass
    home, lines = Path(job["models"]), [(max(0.0, float(t)), str(x)) for t, x in job.get("lines") or []]
    if not lines:
        return report(error="unsure")
    if job.get("hard"):
        report(p=.05, step="Taking the voice out of the music…")
        singing = voice(load(job["file"], RATE, 2), home / VOICE[0], lambda p: report(p=round(.05 + .7 * p, 3), step="Taking the voice out of the music…"))
        sound = fewer(singing)
        if sound is None:
            return report(error="silent")
    else:
        sound = load(job["file"], 16000, 1, through=("-af", "highpass=f=120"))[0]
    start = .75 if job.get("hard") else .1
    report(p=start, step="Listening to every word…")
    found, late, sure = timing(whisper(home / "whisper", min(4, max(1, (os.cpu_count() or 4) // 2))), sound, lines, lambda p: report(p=round(start + (1 - start) * p, 3), step="Listening to every word…"))
    if sure < .35:
        return report(error="unsure", sure=sure)
    report(words=found, late=late, sure=sure)


def hear(job):
    """Some of the words of a song nobody knows the name of."""
    long = job.get("seconds") or 0
    mix = load(job["file"], RATE, 2, max(0, long * .3 - 10), 80)
    singing = voice(mix, Path(job["models"]) / VOICE[0], lambda p: None)
    report(text=" ".join(w.strip() for w, _, _, _ in listen(singing, Path(job["models"]) / "whisper", lambda p: None)))


def ears(job):
    """What's sung in many songs, one after another, with the models loaded once."""
    try:
        import tempo
        tempo.gentle()                         # a long job: the PC stays quick
    except Exception:
        pass
    home = Path(job["models"])
    for file in job.get("files") or []:
        try:
            mix = load(file, RATE, 2)
            guesses = set()
            heard = listen(voice(mix, home / VOICE[0], lambda p: None), home / "whisper", lambda p: None, guesses)
            report(file=file, heard=[[w, round(a, 2), round(b, 2), n, int(n in guesses)] for w, a, b, n in heard])
        except Exception as exc:
            report(file=file, error="%s: %s" % (type(exc).__name__, exc))


if __name__ == "__main__":
    task = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    sys.path.insert(0, task["engine"])
    try:
        {"models": models, "sync": sync, "words": words, "hear": hear, "ears": ears}[task["do"]](task)
    except Exception as exc:
        report(error="%s: %s" % (type(exc).__name__, exc))
