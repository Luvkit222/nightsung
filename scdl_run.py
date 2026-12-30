"""Runs scdl (https://github.com/scdl-org/scdl), the SoundCloud downloader, with what it's given.

scdl has no `python -m scdl`, so this starts it the way its own command does.
If it isn't installed, this says so with MISSING and stops.
"""

import os
import sys
from pathlib import Path

MISSING = "@@SCDL@@missing"

here = Path(__file__).resolve().parent
# none of the app's own files may stand in for a part of scdl or yt-dlp
sys.path = [p for p in sys.path if p and Path(p).resolve() != here]

try:
    from scdl.scdl import _main
except ImportError:
    print(MISSING, flush=True)
    sys.exit(3)

if __name__ == "__main__":
    sys.argv[0] = "scdl"
    if sys.argv[1:] == ["--check"]:
        try:
            import importlib.metadata
            print("@@SCDL@@version " + importlib.metadata.version("scdl"), flush=True)
        except Exception:
            pass
        print("@@SCDL@@ok", flush=True)
        sys.exit(0)
    if "--path" in sys.argv[1:-1]:                  # scdl leaves a playlist's cover where it stands: stand where it downloads to
        try:
            os.chdir(sys.argv[sys.argv.index("--path") + 1])
        except OSError:
            pass
    _main()
