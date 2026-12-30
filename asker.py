"""Ask your library: turns "sad lofi songs under 3 minutes" into a list of songs."""

import random
import re

import ai as ai_helper
import organizer
from smart import MOODS

LIKE = {"happy": "happy feelgood upbeat cheerful fun joyful", "sad": "sad crying heartbreak depressing melancholy emotional lonely",
        "chill": "chill relaxing calm mellow study sleep soft peaceful relaxed lofi", "energetic": "energetic hype workout gym party pumped fast dance",
        "angry": "angry rage aggressive mad", "romantic": "romantic love lovely", "dark": "dark moody eerie night", "dreamy": "dreamy ethereal spacey floaty"}
MOOD_WORDS = {w: m for m, words in LIKE.items() for w in words.split()}
SMALL = set("a an and the me my i some songs song music tracks track playlist make give show find play want need with that are is of for to in on "
            "from by please all every any something stuff list which what who like feel feeling very really under over less more than minutes "
            "minute min mins long short seconds sec hour hours new about good best no not without but only just have got vibe vibes".split())
NUMBER = r"(\d+(?:[.:]\d+)?)"


def _seconds(text):
    if ":" in text:
        m, s = text.split(":")
        return int(m) * 60 + int(s)
    return round(float(text) * 60)


def parse(text, songs):
    """What was asked for, from the words alone."""
    t = " " + organizer.plain(text).casefold() + " "
    want = {"moods": [], "genres": [], "artists": [], "words": [], "versions": [], "not_versions": [], "min": 0, "max": 0,
            "years": [], "count": 0, "total": 0, "sort": ""}

    def take(pattern, use):
        nonlocal t
        m = re.search(pattern, t)
        if m:
            use(m)
            t = t[:m.start()] + " " + t[m.end():]

    unit = r"\s*-?\s*min(?:ute)?s?\b"
    take(r"between %s and %s%s" % (NUMBER, NUMBER, unit), lambda m: want.update(min=_seconds(m[1]), max=_seconds(m[2])))
    take(r"\b(?:under|below|less than|shorter than|at most|up to)\s+%s(?:%s)" % (NUMBER, unit), lambda m: want.update(max=_seconds(m[1])))
    take(r"\b(?:over|above|more than|longer than|at least)\s+%s(?:%s)" % (NUMBER, unit), lambda m: want.update(min=_seconds(m[1])))
    take(r"\b(?:an?|%s) hours?(?: of| long)?\b" % NUMBER, lambda m: want.update(total=round(float(m[1] or 1) * 3600)))
    take(r"\b(\d+)%s (?:of|playlist|mix)\b" % unit, lambda m: want.update(total=int(m[1]) * 60))
    take(r"\b(?:top |only |just )?(\d{1,3})\s+(?:\w+\s+){0,3}?(?=songs?\b|tracks?\b)", lambda m: want.update(count=int(m[1])))
    take(r"\b(?:the )?(19|20)?(\d)0'?s\b", lambda m: want.update(years=list(map(str, range(
        int((m[1] or ("20" if m[2] in "012" else "19")) + m[2] + "0"), int((m[1] or ("20" if m[2] in "012" else "19")) + m[2] + "0") + 10)))))
    take(r"\b(?:from|in|year|of) ((?:19|20)\d\d)\b", lambda m: want.update(years=[m[1]]))
    take(r"\b(shuffled?|random(?:ly)?)\b", lambda m: want.update(sort="shuffle"))
    take(r"\b(longest|shortest|newest|oldest)\b", lambda m: want.update(sort=m[1]))
    for m in list(re.finditer(r"\b(no|not|without|except)?\s*\b(nightcore|slowed|reverb|sped[\s-]?up|live|acoustic|instrumentals?|remix(?:es)?|covers?|demos?)\b", t)):
        label = organizer.version_of("x (%s)" % re.sub(r"(remix)es$|s$", r"\1", m[2]))
        if label:
            want["not_versions" if m[1] else "versions"].append(label)
            t = t.replace(m[0], " ")
    names = {}
    for s in songs:
        for n in (s["artist"], s["home"]):
            key = re.sub(r"\s+", " ", re.sub(r"[^\w\s$&.-]", "", organizer.plain(n).casefold())).strip()
            if len(key) >= 2:
                names[key] = n
    for key in sorted(names, key=len, reverse=True):
        if key in SMALL or key in MOOD_WORDS or len(key) < 3:
            continue
        if re.search(r"(?<!\w)%s(?:'s)?(?!\w)" % re.escape(key), t):
            want["artists"].append(names[key])
            t = re.sub(r"(?<!\w)%s(?:'s)?(?!\w)" % re.escape(key), " ", t)
    genres = {g.casefold() for s in songs for g in (s["genre"], s["style"]) if g}
    for g in sorted(genres, key=len, reverse=True):
        if len(g) > 2 and re.search(r"(?<!\w)%s(?!\w)" % re.escape(g).replace("\\-", "[- ]?"), t):
            want["genres"].append(g)
            t = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(g), " ", t)
    for w in re.findall(r"[\w$'-]+", t):
        if w in MOOD_WORDS:
            want["moods"].append(MOOD_WORDS[w])
            if w == "lofi":
                want["words"].append(w)
        elif w not in SMALL and len(w) > 1 and not w.isdigit():
            want["words"].append(w)
    want["moods"] = list(dict.fromkeys(want["moods"]))
    return want


def ask_ai(helper, text, songs):
    """What was asked for, as the AI helper understands it."""
    count = lambda key: [k for k, _ in sorted(__import__("collections").Counter(s[key] for s in songs if s[key]).items(), key=lambda x: -x[1])]
    strings = {"type": "array", "items": {"type": "string"}}
    number = {"type": "integer"}
    props = {"moods": {"type": "array", "items": {"type": "string", "enum": list(MOODS)}}, "genres": strings, "artists": strings, "words": strings,
             "versions": strings, "not_versions": strings, "min": number, "max": number, "years": strings, "count": number, "total": number,
             "sort": {"type": "string", "enum": ["", "shuffle", "longest", "shortest", "newest", "oldest"]}}
    got = helper.ask(
        "You turn a request for music into a search of the person's own songs. min and max are song lengths in seconds, total is the whole "
        "playlist's length in seconds, count is how many songs; 0 or [] when not asked for. versions are like Slowed, Live, Remix, Cover. "
        "Only use artists and genres from the lists. words must appear in a title or album: use them only for a word the person really named.",
        "Artists: %s\nGenres: %s\nRequest: %s" % (", ".join(count("home")[:250]), ", ".join((count("style") + count("genre"))[:80]), text[:300]),
        {"type": "object", "properties": props, "required": list(props), "additionalProperties": False})
    base = parse("", [])
    for key, normal in base.items():
        v = got.get(key)
        if isinstance(normal, list):
            base[key] = [str(x) for x in v if x] if isinstance(v, list) else []
        elif isinstance(normal, int):
            base[key] = v if isinstance(v, int) and v > 0 else 0
        else:
            base[key] = v if v in props["sort"]["enum"] else ""
    return base


def search(want, songs):
    """The songs that fit."""
    out = []
    people = {organizer.simple(a) for a in want["artists"]}
    genres = [g.casefold() for g in want["genres"]]
    words = [organizer.plain(w).casefold() for w in want["words"]]
    known = any(s["mood"] for s in songs)
    for s in songs:
        if people and not people & ({organizer.simple(s["home"]), organizer.simple(s["artist"])} | organizer.artist_keys([s["artist"]])):
            continue
        if want["min"] and s["seconds"] < want["min"] or want["max"] and (not s["seconds"] or s["seconds"] > want["max"]):
            continue
        if want["years"] and s["year"] not in want["years"]:
            continue
        if want["versions"] and s["version"] not in want["versions"] or s["version"] and s["version"] in want["not_versions"]:
            continue
        style = (s["genre"] + " " + s["style"]).casefold()
        if genres and not any(g in style for g in genres):
            continue
        if want["moods"] and known and s["mood"] not in want["moods"]:
            continue
        text = organizer.plain(" ".join((s["title"], s["album"], s["artist"], style, s["version"]))).casefold()
        if want["moods"] and not known and not any(w in text for m in want["moods"] for w in LIKE[m].split()):
            continue
        if words and not all(w in text for w in words):
            continue
        out.append(s)
    how = want["sort"]
    if how in ("longest", "shortest"):
        out.sort(key=lambda s: s["seconds"], reverse=how == "longest")
    elif how in ("newest", "oldest"):
        out = [s for s in out if s["year"]]
        out.sort(key=lambda s: s["year"], reverse=how == "newest")
    elif how == "shuffle" or want["count"] or want["total"]:
        random.shuffle(out)
    if want["total"]:
        short, length = [], 0
        for s in out:
            if s["seconds"] and length + s["seconds"] <= want["total"] + 60:
                short.append(s)
                length += s["seconds"]
        out = short
    return out[:want["count"]] if want["count"] else out


def describe(want):
    clock = organizer._clock
    parts = want["moods"] + want["genres"] + [w for w in want["words"] if w not in want["genres"]] + want["versions"]
    parts += ["no " + v.lower() for v in want["not_versions"]] + ["by " + a for a in want["artists"]]
    if want["years"]:
        parts.append(want["years"][0] if len(want["years"]) == 1 else want["years"][0] + "–" + want["years"][-1])
    if want["min"]:
        parts.append("over " + clock(want["min"]))
    if want["max"]:
        parts.append("under " + clock(want["max"]))
    if want["total"]:
        parts.append("about %d minutes in all" % (want["total"] // 60))
    if want["sort"]:
        parts.append({"shuffle": "shuffled"}.get(want["sort"], want["sort"] + " first"))
    return " · ".join(parts)


def ask(text, songs, helper=None):
    """({"files", "said", "note"}) for a question."""
    note, want = "", None
    if helper is not None and helper.on:
        try:
            want = ask_ai(helper, text, songs)
        except ai_helper.Trouble as exc:
            note = "The AI helper couldn't answer (%s) so I went by the words alone." % str(exc).rstrip(".")
    want = want or parse(text, songs)
    found = search(want, songs)
    if not found and want["words"] and (want["moods"] or want["artists"] or want["genres"]):
        looser = dict(want, words=[])
        found = search(looser, songs)
        if found:
            note = (note + " Nothing has “%s” in its name, so I left that out." % " ".join(want["words"])).strip()
            want = looser
    if want["moods"] and not any(s["mood"] for s in songs):
        note = (note + " I don't know your songs' moods yet. Run Moods and genres under Organize > Smart sort for better answers.").strip()
    return {"files": [s["file"] for s in found], "said": describe(want), "note": note}
