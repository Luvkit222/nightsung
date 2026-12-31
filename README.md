<p align="center"><img src="docs/images/icon.png" width="112" height="112" alt=""></p>

<h1 align="center">Nightsung</h1>

<p align="center">A music player for the songs you own, on your Windows PC.<br>Lyrics that light up as they're sung, big covers, and a library that sorts itself.</p>

<p align="center"><b><a href="https://github.com/Luvkit222/nightsung/releases/latest">Download for Windows</a></b> · <a href="docs/GUIDE.md">Guide</a> · <a href="https://luvkit222.github.io/">Made by Luvkit</a></p>

<p align="center"><img src="docs/images/moving.webp" alt="Nightsung at work: covers fill in while songs download, a black hole pulls them into their folders, and lyrics light up word by word"></p>

## What it does

**Plays your music.** Albums, artists, playlists and likes, with a big view of the song that's playing, speed, sound presets, crossfade and your keyboard's media keys. Everything stays on your PC. It isn't a streaming service.

<p align="center"><img src="docs/images/home.webp" alt="The Home page: covers of the songs played last and the new ones of this week"></p>

**Shows the words as they're sung.** Word by word, with six presets, from "sing along" to "read ahead". The app can listen to a song and work out when each word is sung.

<p align="center"><img src="docs/images/lyrics.webp" alt="The lyrics page: the words that have been sung are bright, the rest of the line is dim"></p>

**Brings in new songs.** Paste a link to a song, an album, a playlist or an artist, or just type a name. The covers join up into one picture that fills in as the songs land.

<p align="center"><img src="docs/images/download.webp" alt="The Download page: the covers of five releases joined into one picture, half of it still grey"></p>

**Sorts them for you.** Each song goes to its artist, under Albums, EPs or Singles. You can watch that happen as a tornado, a black hole, two portals, a crate of vinyl or plain lists, for Spotify and SoundCloud.

<p align="center"><img src="docs/images/live.webp" alt="Live sort: album covers circle a black hole and fall into their folders"></p>

**Keeps your library tidy.** It finds duplicates, missing songs of an album, messy names, blurry covers and empty genres. It shows what it would change first, and Undo puts it back.

**Moves with the music.** Six 3D visualizers beat along: a black hole, a record, a tunnel of your covers, a city of sound, stardust and rings of light. Covers get depth, too.

**Lets you play with the sound.** A ten-band equalizer, gapless playback, songs that mix well by key and tempo, loops and clips, and splitting a song into its voice, drums and bass. A line you love becomes a picture or a short film.

**Your Wrapped, any day of the year.** Your top songs, artists and days as a show with your own music. Add your Spotify history, and it goes back years.

**Has YouTube on the side.** Watch a music video next to your library, or small in the corner. Your music waits for it, and one click gets you the song.

**Knows all your music folders.** Add as many as you like, on any drive. They're one library, and Nightsung remembers them.

**Takes what you drag in.** Drop songs or folders on the window and look through them first: which ones are new, which ones you have already and which copy sounds better. Then they file themselves.

**Brings your playlists along.** Paste a link to a Spotify playlist or your profile, and they're here: same songs, same order. Design your own covers for them, or for any album.

**Comes along on your phone.** Open your library on your phone, over your home Wi-Fi.

<p align="center"><img src="docs/images/phone.webp" alt="Three phones: Home, the song that's playing with its words, and an artist's page"></p>

<details>
<summary><b>More pictures</b></summary>
<p align="center"><img src="docs/images/albums.webp" alt="All albums as big covers"></p>
<p align="center"><img src="docs/images/light.webp" alt="An artist's page in the light look"></p>
<p align="center"><img src="docs/images/artwork.webp" alt="The song that's playing, with only its cover"></p>
</details>

The songs, artists and covers in these pictures are made up.

## Install it

You need Windows 10 or 11 (64-bit) and **Python 3.11 or newer**, free from the Microsoft Store: search there for Python 3.13 and click Get.

1. Download **Nightsung-Setup-1.6.0.exe** from the [Releases page](https://github.com/Luvkit222/nightsung/releases/latest) and double-click it.
2. Open Nightsung from its desktop icon or the Start menu.
3. The first time, five short screens set everything up: where your music is, the free helper programs that read albums and covers and download music, and how it looks. Skipped the helpers? Click **Needs setup** at the bottom left, then **Set up**.

**Rather not install anything?** Take **Nightsung-1.6.0.zip** instead, unpack all of it, and double-click **Nightsung** in the folder.

**Windows may warn you** that it doesn't know this program, because it isn't signed. That costs money every year. To make sure you have the real file, compare its SHA-256 with the one on the Releases page (`Get-FileHash Nightsung-Setup-1.6.0.exe` in PowerShell shows it). Then choose **More info** and **Run anyway**.

To remove it, go to **Settings > Apps** in Windows, or delete the zip's folder. Your music stays.

## Your privacy

- Your music files are never uploaded. Playlists, likes and settings stay on your PC. There's no account and no tracking.
- To find lyrics, covers, genres and albums, the app asks websites such as LRCLIB, YouTube Music, Spotify and MusicBrainz about a song's title and artist.
- Listening to a song for its words happens on your PC.
- The page's letters come from Google Fonts, so Google can see that your PC asked for them.
- **Update by itself** is on to start with: new versions of this project are put in when you close the app. You can switch it off in Settings > About, and go back to an older version there.
- **Ask AI** is off until you choose a helper. It then gets names of songs, artists, playlists and files, lyrics, your rules and what you type, never your music. A helper on your own PC sends nothing out. It suggests, and you say yes first. Only the assistant works by itself: it does the jobs you ask for or schedule, and follows your rules. It asks before changing more than 20 songs in one go, except when it fills in empty genres, adds missing lyrics or files new downloads. It never sends songs to the Recycle Bin.
- The phone page is off until you switch it on. Use this only on Wi-Fi you trust. The connection isn't encrypted.

## Good to know

- This is the first public version, made by one person. Expect rough edges, and please [say what's wrong](https://github.com/Luvkit222/nightsung/issues).
- Not every song can be found. YouTube sometimes asks for a break, and the app then tries again later.
- Tidal, Amazon Music and Audiomack links don't work, and neither do private or paid songs on SoundCloud.
- Playing on a Chromecast or TV is built, but hasn't been tried on a real one yet.
- Timing every word needs **Lyric sync**, one download of about 840 MB. Until then the app works the words out from the times of the lines.

**Only download music you have the right to.** That's up to you, and it depends on where you live and on each site's rules. Nightsung isn't made by, or connected to, Spotify, SoundCloud, YouTube, Apple or Deezer.

## For developers

The app is plain Python (standard library first) with a page in HTML, CSS and JavaScript, and a small window program in Rust. There's no build step for the app itself.

```
git clone https://github.com/Luvkit222/nightsung
cd nightsung
python music_downloader.py
```

- `python test_auto_sort.py` runs the checks, with made-up files in a temporary folder. They're written for Windows.
- [desktop/README.md](desktop/README.md) says how the window, the setup and the zip are built.
- The main file is still called `music_downloader.py`: Nightsung's first name was Music Downloader.

## License

[GPL-3.0](LICENSE). You can use, change and share it; what you share has to stay open under the same license.

It stands on the work of many free projects, spotDL, yt-dlp, mutagen, Whisper and Tauri among them: [CREDITS.md](CREDITS.md) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
