# Third-party notices

Nightsung itself is under the [GPL-3.0](LICENSE). This page says what else is involved.

## In the setup and the zip

- **The window program**, `Nightsung.exe`, is built from [`desktop/`](https://github.com/Luvkit222/nightsung/tree/main/desktop) and the Rust packages in [THIRD-PARTY-LICENSES.txt](THIRD-PARTY-LICENSES.txt), with their licenses.
- **The setup file** is made with [Inno Setup](https://jrsoftware.org/isinfo.php), under the Inno Setup License.

## What the app gets when you ask for it

These aren't in the setup, the zip or this repository. The app gets them from their own official places the first time you set up the part that needs them. Each one brings its own license along.

| When | What | License |
|---|---|---|
| **Set up**, under Download engine | [spotDL](https://github.com/spotDL/spotify-downloader) and what it needs, such as [yt-dlp](https://github.com/yt-dlp/yt-dlp), [mutagen](https://github.com/quodlibet/mutagen), [ytmusicapi](https://github.com/sigma67/ytmusicapi), [spotipy](https://github.com/spotipy-dev/spotipy) and [syncedlyrics](https://github.com/moehmeni/syncedlyrics) | MIT, Unlicense, GPL-2.0 or later |
| | [FFmpeg](https://ffmpeg.org/) | LGPL-2.1 or later, some builds GPL |
| | [Deno](https://github.com/denoland/deno) | MIT |
| The first SoundCloud link | [scdl](https://github.com/scdl-org/scdl) | GPL-2.0 |
| **What is this song?** | [ShazamIO](https://github.com/shazamio/ShazamIO) and what it needs: aiohttp, pydantic, yarl, multidict and others | MIT, Apache-2.0, BSD-3-Clause, PSF-2.0 |
| **Play on another device** | [PyChromecast](https://github.com/home-assistant-libs/pychromecast) and what it needs | MIT and others |
| **Lyric sync** | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and what it needs: CTranslate2, ONNX Runtime, NumPy, PyAV, tokenizers and others | MIT, Apache-2.0, BSD-3-Clause, MPL-2.0 |
| | The speech model [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small) | MIT |
| | The voice model UVR-MDX-NET-Voc_FT, by [Ultimate Vocal Remover](https://github.com/Anjok07/ultimatevocalremovergui) and its developers | MIT, with credit to them |
| **Split into parts** | [ONNX Runtime](https://github.com/microsoft/onnxruntime) and [NumPy](https://numpy.org), when lyric sync hasn't brought them already | MIT, BSD-3-Clause |
| | The same voice model, and the models kuielab_a_drums and kuielab_a_bass by [KUIELab](https://github.com/kuielab/mdx-net), from Ultimate Vocal Remover's collection | MIT |

## From the internet while it runs

The app's letters are [Figtree](https://fonts.google.com/specimen/Figtree) (SIL Open Font License 1.1), loaded from Google Fonts. Without internet it uses the letters of your PC.
