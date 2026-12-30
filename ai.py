"""The AI helper: one that runs on this PC, one online (with your key), or your Claude plan.

It's only ever sent names of songs, never the songs. Keys are locked with Windows' own
protection, so only your Windows account on this PC can read them, and no page ever sees them.
"""

import base64
import ctypes
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import _finish_update
_finish_update.at_start()       # before anything else of the app: of the files that version 1.0.0 loads, this is the first it swaps (see catalog.py)

import keep

NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# id: (name, where it runs, its address, how it's spoken to, needs a key, a model to start with)
PROVIDERS = {
    "claude": ("My Claude subscription, through Claude Code", "plan", "", "claude", False, "haiku"),
    "ollama": ("Ollama", "local", "http://127.0.0.1:11434", "ollama", False, ""),
    "lmstudio": ("LM Studio", "local", "http://127.0.0.1:1234/v1", "openai", False, ""),
    "anthropic": ("Claude, with an API key", "key", "https://api.anthropic.com/v1", "anthropic", True, "claude-haiku-5-5"),
    "openai": ("OpenAI", "key", "https://api.openai.com/v1", "openai", True, ""),
    "gemini": ("Google Gemini", "key", "https://generativelanguage.googleapis.com/v1beta/openai", "openai", True, ""),
    "openrouter": ("OpenRouter", "key", "https://openrouter.ai/api/v1", "openai", True, ""),
    "other": ("Another service", "key", "", "openai", False, ""),
}
CLAUDE_MODELS = ["haiku", "sonnet", "opus"]


class Trouble(Exception):
    """Why the AI couldn't answer, in plain words."""


# --------------------------------------------------------------------------
# Keeping keys safe
# --------------------------------------------------------------------------

def _guard(data, lock):
    """Lock or unlock some bytes with the Windows account's own key."""
    if os.name != "nt":
        return data
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    given, out = Blob(len(data), buf), Blob()
    call = ctypes.windll.crypt32.CryptProtectData if lock else ctypes.windll.crypt32.CryptUnprotectData
    if not call(ctypes.byref(given), None, None, None, None, 1, ctypes.byref(out)):
        raise OSError("Windows couldn't %s the key" % ("lock" if lock else "unlock"))
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(out.data)


class Keys:
    def __init__(self, store):
        self.store = Path(store)

    def _read(self):
        return keep.read(self.store) or {}

    def names(self):
        return sorted(self._read())

    def get(self, name):
        try:
            return _guard(base64.b64decode(self._read()[name]), False).decode("utf-8")
        except (KeyError, OSError, ValueError):
            return ""

    def set(self, name, key):
        """The old copies of a removed key that couldn't be deleted (their names)."""
        data = self._read()
        if self.store in keep._UNREAD:          # another program holds the file: a save now could lose the other keys
            raise OSError("not read")
        was = data.pop(name, None)
        if key:
            data[name] = base64.b64encode(_guard(key.encode("utf-8"), True)).decode("ascii")
            if not was:
                keep.write(self.store, data)
                return []
        return keep.replace(self.store, data)


# --------------------------------------------------------------------------
# Talking to it
# --------------------------------------------------------------------------

class _NoTurns(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):      # a key must never follow a redirect somewhere else
        return None


def _fetch(url, body=None, headers=None, timeout=20):
    request = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode("utf-8"),
                                     headers=dict({"Content-Type": "application/json"}, **(headers or {})))
    try:
        with urllib.request.build_opener(_NoTurns).open(request, timeout=timeout) as reply:
            return json.loads(reply.read(20_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        text = exc.read(4000).decode("utf-8", "replace")
        if exc.code in (401, 403):
            raise Trouble("It didn't accept the key. Check it in Settings.")
        if exc.code == 404:
            raise Trouble("It doesn't have that model. Choose another in Settings.")
        if exc.code == 429:
            raise Trouble("It's refusing more questions for now: a limit was reached, or there's no credit left.")
        error = Trouble("It answered with an error (%d)." % exc.code)
        error.code, error.text = exc.code, text
        raise error
    except (TimeoutError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(exc, TimeoutError) or isinstance(reason, TimeoutError):
            raise Trouble("It took too long to answer.")
        raise Trouble("It couldn't be reached.")


def _json_in(text):
    """The answer inside whatever else it said."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    try:
        return json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        try:
            return json.loads(text[start:end + 1])
        except ValueError:
            raise Trouble("Its answer made no sense. A bigger model may do better.")


class AI:
    """`option(name)` gives ai, ai_model and ai_address."""

    def __init__(self, folder, option, log=lambda text: None):
        self.option, self.log = option, log
        self.keys = Keys(Path(folder) / "ai_keys.json")
        self.lock, self.started, self.proc = threading.Lock(), None, None
        self.picture = ""

    @property
    def on(self):
        return self.option("ai") in PROVIDERS

    def snapshot(self):
        name = self.option("ai")
        return {"providers": [{"id": k, "name": v[0], "where": v[1], "key": v[1] == "key"} for k, v in PROVIDERS.items()],
                "keys": self.keys.names(), "on": self.on, "plan": bool(self._claude_path()), "name": PROVIDERS[name][0] if self.on else ""}

    def _setup(self):
        ident = self.option("ai")
        if ident not in PROVIDERS:
            raise Trouble("Choose an AI helper in Settings first.")
        name, where, address, speaks, needs_key, normal = PROVIDERS[ident]
        address = (self.option("ai_address") if ident == "other" else address).rstrip("/")
        if ident == "other" and not re.match(r"^https://|^http://(127\.0\.0\.1|localhost)(:|/|$)", address):
            raise Trouble("Type the service's address in Settings. It starts with https://")
        key = self.keys.get(ident) if where == "key" else ""
        if needs_key and not key:
            raise Trouble("Paste your %s key in Settings first." % name)
        return ident, address, speaks, key, self.option("ai_model") or normal

    def models(self):
        """The models to choose from."""
        ident, address, speaks, key, _ = self._setup()
        if speaks == "claude":
            if not self._claude():
                raise Trouble("Claude Code isn't on this PC yet.")
            return CLAUDE_MODELS
        if speaks == "ollama":
            self._wake_ollama(address)
            return sorted(m["name"] for m in _fetch(address + "/api/tags").get("models") or [])
        head = {"x-api-key": key, "anthropic-version": "2023-06-01"} if speaks == "anthropic" else self._head(key)
        found = [m.get("id", "").replace("models/", "") for m in _fetch(address + "/models", headers=head).get("data") or []]
        skip = re.compile(r"embed|whisper|tts|audio|image|dall|moderation|realtime|transcri|vision-preview|veo|imagen|aqa", re.I)
        return sorted(m for m in found if m and not skip.search(m))

    @staticmethod
    def _head(key):
        return {"Authorization": "Bearer " + key} if key else {}

    def ask(self, system, question, schema, timeout=240, picture=""):
        """Ask for an answer shaped like `schema`. Returns it as a dict; raises Trouble.

        picture: a "data:image/png;base64,..." to look at as well.
        """
        with self.lock:                     # one question at a time
            ident, address, speaks, key, model = self._setup()
            self.picture = picture
            answer = getattr(self, "_" + speaks)(address, key, model, system, question, schema, timeout)
        if not isinstance(answer, dict):
            raise Trouble("Its answer made no sense. A bigger model may do better.")
        return answer

    # ---- Ollama, on this PC ----------------------------------------------------
    def _wake_ollama(self, address):
        try:
            _fetch(address + "/api/version", timeout=3)
            return
        except Trouble:
            pass
        exe = shutil.which("ollama") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe")
        if not Path(exe).is_file():
            raise Trouble("Ollama isn't on this PC yet. Get it free from ollama.com, then try again.")
        if self.proc is None or self.proc.poll() is not None:
            self.proc = subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        for _ in range(40):
            time.sleep(0.5)
            try:
                _fetch(address + "/api/version", timeout=3)
                return
            except Trouble:
                pass
        raise Trouble("Ollama didn't start. Open it yourself, then try again.")

    def _ollama(self, address, key, model, system, question, schema, timeout):
        self._wake_ollama(address)
        if not model:
            found = [m["name"] for m in _fetch(address + "/api/tags").get("models") or []]
            if not found:
                raise Trouble("Ollama has no model yet. In Ollama, download one (qwen3.5:4b works well), then try again.")
            model = found[0]
        body = {"model": model, "stream": False, "think": False, "format": schema, "options": {"temperature": 0},
                "messages": [{"role": "system", "content": system}, dict({"role": "user", "content": question}, **(
                    {"images": [self.picture.partition(",")[2]]} if self.picture else {}))]}
        for _ in range(2):
            try:
                reply = _fetch(address + "/api/chat", body, timeout=max(timeout, 420))
                return _json_in((reply.get("message") or {}).get("content"))
            except Trouble as exc:
                if "think" not in getattr(exc, "text", "") or "think" not in body:
                    raise
                body.pop("think")           # an older model that can't be told not to
        raise Trouble("It couldn't answer.")

    # ---- online, with a key ------------------------------------------------------
    def _openai(self, address, key, model, system, question, schema, timeout):
        if not model:
            found = self.models()
            if not found:
                raise Trouble("Choose a model in Settings first.")
            model = next((m for m in found if re.search(r"mini|flash|haiku", m)), found[0])
        body = {"model": model, "messages": [
            {"role": "system", "content": system + "\nAnswer with JSON only, shaped like this schema: " + json.dumps(schema)},
            {"role": "user", "content": [{"type": "text", "text": question}, {"type": "image_url", "image_url": {"url": self.picture}}]
             if self.picture else question}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}}
        try:
            reply = _fetch(address + "/chat/completions", body, self._head(key), timeout)
        except Trouble as exc:
            if getattr(exc, "code", 0) not in (400, 422):
                raise
            body.pop("response_format")     # it doesn't know that trick: go by the words alone
            reply = _fetch(address + "/chat/completions", body, self._head(key), timeout)
        choices = reply.get("choices") or [{}]
        return _json_in((choices[0].get("message") or {}).get("content"))

    def _anthropic(self, address, key, model, system, question, schema, timeout):
        reply = _fetch(address + "/messages", {
            "model": model, "max_tokens": 8000, "system": system, "messages": [{"role": "user", "content": question if not self.picture else [
                {"type": "image", "source": {"type": "base64", "media_type": self.picture[5:].partition(";")[0], "data": self.picture.partition(",")[2]}},
                {"type": "text", "text": question}]}],
            "tools": [{"name": "answer", "description": "Give the answer.", "input_schema": schema}],
            "tool_choice": {"type": "tool", "name": "answer"}},
            {"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout)
        for part in reply.get("content") or []:
            if part.get("type") == "tool_use":
                return part.get("input")
        raise Trouble("It gave no answer.")

    # ---- a Claude plan, through Claude Code --------------------------------------------
    @staticmethod
    def _claude_path():
        own = Path.home() / ".local" / "bin" / "claude.exe"
        return shutil.which("claude") or (str(own) if own.is_file() else "")

    def _claude_args(self, exe, model, system, schema):
        # no tools, no files, no settings: it can only answer the question
        args = ["-p", "--output-format", "json", "--model", model if model in CLAUDE_MODELS else "haiku", "--tools", "",
                "--strict-mcp-config", "--safe-mode", "--no-session-persistence", "--system-prompt", system,
                "--json-schema", json.dumps(schema)]
        return [exe] + args

    def _claude(self, *given):
        exe = self._claude_path()
        if not given:
            return exe
        _, _, model, system, question, schema, timeout = given
        if not exe:
            raise Trouble("Claude Code isn't on this PC yet. Get it from claude.com/claude-code and sign in, then try again.")
        args, asked = self._claude_args(exe, model, system, schema), question
        if self.picture:                     # a picture has to be handed over as a message of its own
            args[args.index("json")] = "stream-json"
            args += ["--input-format", "stream-json", "--verbose"]
            asked = json.dumps({"type": "user", "message": {"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": self.picture[5:].partition(";")[0], "data": self.picture.partition(",")[2]}},
                {"type": "text", "text": question}]}}) + "\n"
        # your plan, not a key or a session that happens to be lying around
        env = {k: v for k, v in os.environ.items() if not re.match(r"^(CLAUDE|ANTHROPIC)", k)}
        with tempfile.TemporaryDirectory(prefix="MusicDownloader-", ignore_cleanup_errors=True) as empty:
            try:
                done = subprocess.run(args, input=asked.encode("utf-8"),
                                      capture_output=True, cwd=empty, env=env, timeout=timeout, creationflags=NO_WINDOW)
            except subprocess.TimeoutExpired:
                raise Trouble("It took too long to answer.")
            except OSError:
                raise Trouble("Claude Code couldn't be started.")
        try:
            said = done.stdout.decode("utf-8", "replace").strip()
            reply = json.loads(said.splitlines()[-1] if self.picture else said)
        except (ValueError, IndexError):
            self.log("Claude Code said: " + (done.stderr or done.stdout).decode("utf-8", "replace")[-400:])
            raise Trouble("Claude Code couldn't answer. Open it once to sign in, or update it, then try again.")
        if reply.get("is_error"):
            words = str(reply.get("result") or "")
            raise Trouble("Your Claude plan's limit is used up for now." if re.search(r"limit", words, re.I) else
                          "Claude Code isn't signed in. Open it once to sign in, then try again."
                          if re.search(r"log ?in|auth", words, re.I) else "Claude Code couldn't answer.")
        return reply.get("structured_output") or _json_in(str(reply.get("result") or ""))

    # ---- trying it, and stopping it --------------------------------------------------------
    def test(self):
        """Does it work? (ok, what to say)"""
        started = time.time()
        try:
            answer = self.ask("You sort music files. Answer only from what you're given.",
                              "The file is called: Nova Hale - Paper Skies (slowed).mp3. Who is the artist?",
                              {"type": "object", "properties": {"artist": {"type": "string"}}, "required": ["artist"],
                               "additionalProperties": False})
        except Trouble as exc:
            return False, str(exc)
        if "nova" not in str(answer.get("artist", "")).casefold():
            return False, "It answered, but got a simple question wrong. A bigger model may do better."
        return True, "It works. It answered in %d second%s." % (max(1, round(time.time() - started)),
                                                             "" if round(time.time() - started) <= 1 else "s")

    def stop(self):
        """Close Ollama again, if it was this app that started it."""
        if self.proc is not None and self.proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
            else:
                self.proc.kill()
