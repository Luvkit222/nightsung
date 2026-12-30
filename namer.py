"""How song files are named: the ready-made styles, your own style, and tidier titles."""

import re

# (id, the style). The page shows each with an example.
STYLES = (
    ("number-title", "{track} - {title}"),
    ("number-dot", "{track}. {title}"),
    ("title", "{title}"),
    ("artist-title", "{artist} - {title}"),
    ("number-artist-title", "{track} - {artist} - {title}"),
    ("artist-album", "{artist} - {album} - {track} - {title}"),
)
NORMAL = STYLES[0][1]
PARTS = ("track", "title", "artist", "album")
CAPS = ("keep", "words", "lower")

_JUNK = re.compile(
    r"\s*[(\[]\s*(?:official\s+)?(?:(?:music|lyrics?|hd|4k)\s+)?(?:video|audio|visuali[sz]er|lyrics?|hd|hq|4k)"
    r"(?:\s+(?:video|hd|hq|4k))?\s*[)\]]", re.I)
# How good the sound is: "song - 320", "song (320kbps)", "320 - song"
_RATE = re.compile(r"\s*[(\[]\s*(?:128|192|256|320)\s*(?:k|kbps|kbs|kb/?s)?\s*[)\]]"
                   r"|(?:\s*[-_~]\s*|\s+)(?:128|192|256|320)\s*(?:kbps|kbs|kb/s)\b"
                   r"|(?:\s*[-_~]\s*)(?:128|192|256|320)k?\s*$|\s+320k?\s*$|^\s*320\s*(?:kbps)?\s*[-_~]\s*", re.I)
_FEAT = re.compile(r"\s*[(\[]\s*(?:feat\.?|ft\.?|featuring)\s[^)\]]*[)\]]|\s+(?:feat\.?|ft\.?|featuring)\s.*$", re.I)


def without_rate(title):
    """"song - 320" -> "song". Never leaves nothing."""
    return _RATE.sub("", title).strip(" -_~") or title


def check_style(style):
    """Why a style can't be used, or "" when it can."""
    if "{title}" not in style:
        return "The name needs the song's title in it."
    unknown = [p for p in re.findall(r"\{(.*?)\}", style) if p not in PARTS]
    if unknown:
        return "“{%s}” isn't something I can fill in." % unknown[0]
    bare = re.sub(r"\{\w+\}", "", style)
    bad = re.findall(r'[<>:"/\\|?*{}]', bare)
    if bad:
        return "File names can't have a %s in them." % bad[0]
    return "That's too long." if len(style) > 100 else ""


def tidy_title(title, junk=True, feat=False, spaces=True, caps="keep"):
    """"my_song (Official Video)" -> "my song". Never leaves nothing."""
    new = title
    if junk:
        new = without_rate(_JUNK.sub("", new))
    if feat:
        new = _FEAT.sub("", new)
    if spaces:
        if " " not in new.strip():          # "my_song_name": the _ are spaces
            new = re.sub(r"(?<=\w)_+(?=\w)", " ", new)
        new = re.sub(r"\s+", " ", new)
    new = new.strip()
    if caps == "words":
        new = re.sub(r"(^|[\s(\[\-/])([^\W\d_])", lambda m: m.group(1) + m.group(2).upper(), new)
    elif caps == "lower":
        new = new.lower()
    return new or title


def file_stem(style, track=0, title="", artist="", album=""):
    """The file's name without its ending. Parts that aren't known are left out."""
    values = {"track": "%02d" % track if track else "", "title": title, "artist": artist, "album": album}
    for part, value in values.items():
        if not value:
            style = re.sub(r"\{%s\}[\s.\-_)]*" % part, "", style)
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), ""), style).strip()
