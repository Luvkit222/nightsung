# Nightsung: the guide

Everything the app does, page by page. New here? Start with the [front page](../README.md).

## What's in here

- [How it looks](#how-it-looks)
- [Install it](#install-it)
- [Updates](#updates)
- [Start it](#start-it)
- [Download music](#download-music)
- [Download from SoundCloud](#download-from-soundcloud)
- [Play your music](#play-your-music)
- [Visualizer and moving covers](#visualizer-and-moving-covers)
- [Music in more than one place](#music-in-more-than-one-place)
- [Drag songs in](#drag-songs-in)
- [Copy your Spotify playlists](#copy-your-spotify-playlists)
- [Make covers your own](#make-covers-your-own)
- [Mix, split and share a song](#mix-split-and-share-a-song)
- [Edit a song](#edit-a-song)
- [Lyrics that follow along](#lyrics-that-follow-along)
- [Your profile, and artist pictures](#your-profile-and-artist-pictures)
- [Where your music goes](#where-your-music-goes)
- [Choose how much it does by itself](#choose-how-much-it-does-by-itself)
- [See how long it will take](#see-how-long-it-will-take)
- [Get the music videos](#get-the-music-videos)
- [Finish incomplete albums](#finish-incomplete-albums)
- [Fix file names and titles](#fix-file-names-and-titles)
- [Keep your library healthy](#keep-your-library-healthy)
- [Ask AI](#ask-ai)
- [Music match: see what you have](#music-match-see-what-you-have)
- [Watch it work](#watch-it-work)
- [If something goes wrong](#if-something-goes-wrong)
- [While you sleep, and more](#while-you-sleep-and-more)
- [The assistant](#the-assistant)
- [On your phone](#on-your-phone)
- [Home](#home)
- [YouTube next to your music](#youtube-next-to-your-music)
- [Your Wrapped](#your-wrapped)
- [Listening](#listening)
- [Music that comes by itself](#music-that-comes-by-itself)
- [Take it with you](#take-it-with-you)
- [Other buttons](#other-buttons)
- [Who made it](#who-made-it)

## How it looks

It looks like a music app: dark, with a menu down the left side (Home, Search, Library, Tools, your playlists), big album covers, and the player in a bar along the bottom. The bottom of the menu has the sun/moon button (light or dark, remembered), **Settings** and the heart (who made it, and where to follow). In a narrow window the menu shrinks to a strip of icons.

- The three lines at the top of the menu make it a thin strip of icons, and open it again. It stays the way you left it.
- On Windows 11, the bar at the top of the window has the same colour as the menu, and changes along with it.
- Click **Library**, **Tools** or **Playlists** in the menu to fold that group away; click again to open it.

The app remembers your songs and their covers, so when you start it again they show at once instead of loading all over. It still looks for new or changed songs in the background.

## Install it

There are two downloads on the [Releases page](https://github.com/Luvkit222/nightsung/releases). Both hold the same app.

- **The setup** (`Nightsung-Setup-1.6.1.exe`): double-click it, pick the folder you want, tick **Put a shortcut on the desktop** if you want one, and click **Install**. To remove the app, use **Settings > Apps** in Windows. Your music, settings and playlists stay.
- **The zip** (`Nightsung-1.6.1.zip`): nothing is installed. Unpack all of it into a folder of your own and double-click **Nightsung** in there. To remove it, delete the folder.

It needs Python 3.11 or newer; if that's missing, the setup tells you how to get it from the Microsoft Store.

You can run a newer setup over an older one. It closes Nightsung first, and your settings, playlists and likes stay.

**Windows says it doesn't know this program?** That's because it isn't signed, which costs money every year. If the file came from the Releases page above, click **More info**, then **Run anyway**. When Windows 11 blocks it without that choice, **Smart App Control** is on: it lets no unsigned program run that it doesn't know yet. Switching that off lowers your protection for every program, so think twice.

**It says that the WebView2 Runtime is missing?** That draws the app's window. Windows 11 has it; for Windows 10 it's a free download from Microsoft, and the message shows where.

## Updates

**Settings > About** shows which version you have and what's new in each one. Click **Check for updates**. If there's a newer version, the button turns into **Update now**: the app closes, puts the new version in and opens again. With **Update by itself** on, new versions download quietly and go in the next time you close the app. Switch it off if you'd rather choose when. Your music, settings, playlists and likes stay.

**Going back.** Under **What's new**, click **Go back to this** next to an older version. Updating by itself is then switched off, so the app stays there until you update again. Your settings, playlists and likes are copied first, to `%APPDATA%\Nightsung\Before going back`.

New versions come from this project's page on GitHub. A copy with a `.git` folder in it, like the one you get when you clone the code, never updates itself.

## Start it

Open **Nightsung** from its desktop icon or the Start menu. No icon yet? Go to **Settings** and click **Add icon**: you get one on your desktop.

The first time, five short screens help you set it up. You can skip each of them, and closing the app halfway is fine: it goes on where you were. To see them again: **Settings > General > Opening the app > The setup screens**.

Does the bottom of the menu say **Needs setup**? Click that, then **Set up** under Download engine, and wait a few minutes. That gets the free helper programs that download and tag music.

There's also **Start Nightsung** in the app's folder. It does the same, for when the window program isn't there.

**The animation at the start.** When Nightsung opens, a 3D animation of about three seconds plays. Pick yours in **Settings > General > Launch animation**: Event Horizon, Turntable, Your covers (a tunnel of your own albums), Sound city, Stardust or Rings of light. **Surprise me** takes another one each time, **Simple** only shows the logo, and **Off** goes straight to the app, which is quickest. The small play button on each card shows it full size. To skip it, click it or press any key.

## Download music

Everything starts in one box, **Get music**, at the top of the Download page.

1. In Spotify, right-click a song, album, playlist or artist and choose **Share**, then **Copy link**.
2. Click **Paste** (or drop the link on the box) and click **Download**. You can add several links, one per line.
3. For a link with many songs, the app first shows what's there. Pick what you want, then click **Download**.
4. You can close the window: downloading carries on, and the app closes itself when it's done.

Under the box, the tabs show **All**, **Downloading**, **Needs you** (songs that failed and wait for you) and **Done**. While a download runs, the covers of its albums are joined up into one picture: each song is a piece of it, grey until it's there. A download stays in the list until you click **Clear finished**. **Play** on a row lets you listen while the rest still comes in: each new song joins the queue as it lands.

You don't need a Spotify link. Type a song's name or an artist in the same box and it looks on Spotify, Apple Music, Deezer, YouTube Music, YouTube, SoundCloud, Audius, hearthis.at and the Internet Archive at once. **Ask AI** lets you describe what you want instead. The Add music box also takes a link from those sites, or just a name. Apple Music and Deezer only say what the song is; the song itself then comes from a site that gives it out. Tidal, Amazon Music and Audiomack aren't possible: they need a sign-in.

The line under the box (such as **MP3, automatic speed**) opens the choices. With the speed on **Automatic**, the app picks how many songs download at once, and slows down by itself when your internet or YouTube can't keep up.

- **Offer links I copied** (Settings): copy a Spotify or SoundCloud link, open Nightsung, and it asks if you want it.
- **Tell me when music is ready** (Settings): a Windows message with a Play button when a download finishes while you're doing something else. For this, the app adds one small entry to Windows' registry: its name and icon for messages.
- If the drive is unplugged or nearly full, downloads wait and carry on by themselves when it's back.

The **genre** of each new song is looked up and saved by itself. If nobody knows it, it stays blank. Switch it off in Settings.

## Download from SoundCloud

A SoundCloud link in the **Get music** box gets songs straight from SoundCloud, using the free [scdl](https://github.com/scdl-org/scdl) helper.

1. Paste a link to a song, a playlist or album, or somebody's profile.
2. For a profile, choose what to get: **Uploads**, **Likes**, **Playlists**, **Reposts** or **Everything**.
3. Click **Download**. Each song goes into your library, sorted like every other song, as soon as it's finished. **Stop** keeps the songs that are already done.

**Best quality** gets the artist's own file when they allow downloads; otherwise it's SoundCloud's usual stream. With it on, **Keep lossless originals lossless** saves WAV or AIFF originals as FLAC. **Skip songs I already got from SoundCloud** remembers what came before, so a playlist or a profile can be topped up later with only the new songs. That list (`soundcloud_got.txt`) is kept with the app's other notes, not in your music folder.

Click **Watch them land** to see the songs in the Live sort, with their covers: a song, a playlist, or a profile's uploads, likes and reposts. A long list comes in waves. Songs that can't be downloaded say why.

If scdl isn't on this PC yet, the app offers to add it. It's added once, in about a minute. Settings > Downloads shows it under **Download engine**, next to spotDL, with an **Update** button. Private songs, songs SoundCloud plays in full only for people who pay, and songs SoundCloud keeps locked can't be downloaded. The app says so.

## Play your music

Click **Library** in the menu on the left, then click any song to hear it. The player stays in a bar along the bottom on every page.

- **Audio | Video** switches between the song and its music video, from the same spot. If you don't have the video, click **Get the music video**.
- The arrows at the end of the player show the song big, without the menu on the left. Pick what to show: **Artwork**, **Lyrics**, **Queue** or **Visualizer** (keys 1 to 4). **Fill the whole screen** takes the whole screen, and **Leave now playing** (or Esc) goes back. A video can be big, small in the corner, or full screen.
- The **side buttons of your mouse** go back and forward through the pages you were on, as in a browser. Back also closes the big song.
- **Ctrl+K**, or **Search** in the menu, opens a quick search from any page: type a few letters to find a song, a page or a setting, and press Enter.
- **Play on another device**, on the player, sends the song to a Chromecast, a TV or Google speakers on your Wi-Fi. The first time, the app gets one free extra for it (PyChromecast, a few MB). If Windows asks whether Python may use your home network, choose **Allow**. The song still comes from this PC, so it has to stay on. **Bring the sound back here** ends it. This was built with a stand-in device and hasn't been tried on a real Chromecast yet.
- **Colours from the cover** (Settings): the app softly takes on the colours of the album that's playing.
- Click an album's name anywhere (in a list, in the player, or when the song is big) to open that album.
- Show your music as songs, albums or artists, and as a list, details, or pictures you can make bigger. Each view has its own order (name, artist, newest, most songs...), and Albums can show only albums, EPs or singles. Artists are grouped by the folder their music is in, so songs by several artists stay with the artist they're filed under.
- Click an artist, or an artist's name anywhere (in a list, or in the player), to open their page: the songs you play most of theirs, their albums, EPs and singles, unreleased songs, music videos and songs they're on. **Check Spotify**, under **Everything they've released**, lists every release they have on Spotify, which ones you have, and gets the missing ones.
- Right-click a song (or click its dots) for the player things first: play, play next, add to the queue, like it, add it to a playlist, songs like this, go to its artist. Everything else (show it in its folder, edit it, fix it, move it to the Recycle Bin) is under **Edit & organize**. Right-click works on songs and lists everywhere else too.
- Settings > General > **Right-click menu** has a switch for each item, so you can hide the ones you never use.
- **Liked songs** (in the menu, and first on the Playlists page) holds every song you gave a heart.
- **Fix or check this song...**, in that menu, does any of the Organize jobs on that one song, right there: check its title is a real song, look it up on the web and pick the right name, find its cover, words or genre, name it by listening, find its other copies and recycle them, and more. Nothing changes until you click **Use it**, and Clean up can undo it.
- Words are looked up when a song plays, and saved with it. Show the song big to see them. More about them under [Lyrics that follow along](#lyrics-that-follow-along).
- Showing the song big also shows a full set of controls under the cover: the song's progress, shuffle, back and forward 10 seconds, previous and next, repeat, a heart, **Speed** (0.75x to 2x, voices keep their pitch), **Sound** (Normal, More bass, Clear voices, Brighter, Warm, Late night) and the volume. Speed and Sound are also in the sliders button, and are remembered.
- Keys: Space plays and pauses, the left and right arrows skip 5 seconds, Ctrl with the left or right arrow goes to the previous or next song, Ctrl with the up or down arrow changes the volume, M mutes, L likes, [ and ] slow down and speed up. The mouse wheel over the volume changes it.

Some file types, such as WMA, can't be played here. The app says so.

## Visualizer and moving covers

Show the song big and choose **Visualizer** (key 4). Pick a scene at the bottom: Event Horizon, Turntable, Your covers, Sound city, Stardust or Rings of light. **Take turns** changes it every 45 seconds. It listens to the music as it plays, so it stands still while the music plays on another device.

The cover on the big player has depth: it drifts slowly and follows your mouse. **Settings > Playback & lyrics > Moving covers** switches that off.

## Music in more than one place

In **Settings > Library & files**, under **Music library**, click **Add another folder**, as often as you like: a USB drive, another disk, an old collection. Nightsung remembers them. Their songs show up in your library with everything else: albums, search, playlists, likes, and "you have this already".

- New music goes to your **main folder**, the one at the top. Only that one is sorted and tidied. In the others, nothing is moved around.
- A drive that isn't plugged in says **Not connected**. Its songs come back when you plug it in again.
- The dots next to a folder can make it the main one, or take it off the list. That never deletes a file. Add it again later, and your playlists and likes fit again.
- **Backup** copies all of them.

## Drag songs in

Drag songs or whole folders onto the window, on any page. (Or click the arrow next to Refresh in your library.) Nothing is added yet: first you get to look through them.

- **On the left** are the artists. The tabs show what's **New**, what you **Have already**, and what **Needs a name**.
- **Listen** to a song before you add it. The pen changes its name, artist or album, also for all the others that came with it.
- **Songs you have already** show yours next to the new one, with length and quality. Skip it, swap yours for the new one, or keep both. **Swap mine for the better ones** does that for every song that sounds better than yours.
- **Goes to** says which folder each song ends up in. Choose **Keep my folders** to leave them in the folders they came in.
- Put them in a playlist right away, an old or a new one.
- With the keyboard: arrow keys move, Space ticks, Enter listens.

Nightsung works with copies, so your own files stay where they are. What you added can be undone under **Organize, Clean up**. When you swap a song, your old copy goes to the Recycle Bin.

## Copy your Spotify playlists

On the **Playlists** page, click **Copy from Spotify**. You get the same songs in the same order, with the picture the playlist has on Spotify.

- **One playlist**: in Spotify, choose **···**, **Share**, **Copy link to playlist**, and paste it.
- **All your public ones**: open your Spotify profile, choose **···**, **Copy link to profile**, and paste that. Tick the ones you want.
- **Private ones and your Liked Songs**: Nightsung doesn't sign in to Spotify, so it can't see these by a link. Ask Spotify for your account data (on its website, under Account, then Privacy). They email you a .zip; click **Choose the data file** and pick it.

Songs you don't have yet keep their place. Get them right away with **Copy it and get the missing**, or later: right-click the playlist. **Keep it the same as on Spotify** checks every 6 hours while the app is open: songs you add there download by themselves, and what you take out there leaves the playlist here (the file stays). What you change in the playlist here stays changed, and nothing is ever changed on Spotify.

## Make covers your own

**One cover**: right-click an album, a song or a playlist and choose **Design a cover**. Start with a ready-made look (Night, Old film, Two colours, Big title, Instant photo, Record and more) or your own picture, then change the colours, the frame and the words. Drag things on the cover to move them. For songs, the cover is saved in the files themselves, so other players show it too; undo is under Organize, Clean up. **Save as a picture** keeps a copy in your Downloads folder.

**All covers**: in **Settings > General > Album covers**, choose their shape, what's around them, their colours, what they do when you point at them, and whether the big player shows the cover, a spinning record, a CD or an instant photo. This only changes how they look in the app.

## Mix, split and share a song

Right-click a song and choose **Mix, split & share**. The sliders button on the big player has the same.

- **Mixes well with…** lists songs in a matching key and close in tempo. **Play a set that flows** lines up 25 of them, each in tune with the one before. The app works out keys and tempos by itself while it's quiet, so a big library takes a while. It gets some keys wrong, as every program does.
- **Split into parts…** takes a song apart: voice and music, or voice, drums, bass and the rest. The first time it fetches what it needs (up to about 170 MB). After that a song takes a few minutes on your PC. Turn each part up or down, hear one alone, or click **Karaoke**. The parts are WAV files in a folder called **Nightsung splits**. It works for songs up to 15 minutes, and some of the other sounds always stay behind in each part.
- **Loop and clip…** repeats a piece of a song, slower if you like. **Save this piece** makes an MP3, a WAV or an iPhone ringtone in **Nightsung clips**.
- **Lyric card…** makes a picture of up to six lines, tall, for a post or square. With words that light up in time, **Save as a film** makes a short film with the music.

Your own files stay as they are.

## Edit a song

Right-click a song and choose **Edit**.

- **It's a mix** (under **Edit**) moves a song to its artist's own **Mixes** folder, next to Albums, EPs and Singles, after showing where it goes. Choose several songs and right-click for **They're mixes…**. Tidying never moves them back, the artist's page lists them under **Mixes**, and **Undo** puts them back.
- **Swap for another version** lists copies on YouTube Music, YouTube and SoundCloud. Listen to any of them and click **Use this one**. Your old copy goes to the Recycle Bin, after you say yes.
- **Choose the music video** lists official, fan-made, lyric and live videos. Get one or several, and switch between them.
- You can also change the details, the cover, the file name and the words, or move it to another release.

The words are in that window too. **Type or paste the words** puts in your own. **Sync to the singing** makes them light up in time, also when they had no times at all; it needs the same one-time download of about 840 MB. **Sync by hand** needs nothing: press Space as each line starts.

## Lyrics that follow along

Show the song big and choose **Lyrics**. Click a line to jump there. The **Sync** button under the words opens these choices; they're also in **Settings > Playback & lyrics**.

| Preset | What it does |
|---|---|
| **Natural** | Each word lights up as it's sung |
| **Sing along** | The next line is ready early, and colour runs through every word |
| **On the beat** | The words bounce with the beat |
| **With the voice** | The louder the singing, the brighter the words |
| **Read ahead** | Whole lines, a second before they're sung |
| **Calm** | Whole lines, with slow and soft moves |

- Words from the internet only say when each line starts, and sometimes they were made for another cut of the song. Until the app knows better, it works out the words in between by their syllables. That's a good guess, not more.
- For words that light up when they're really sung, set up **Lyric sync** once (Settings, a download of about 840 MB). From then on the app listens to a song when you open its lyrics, for about 20 seconds, and remembers when each word is sung. That also puts right lyrics that are seconds off. It happens on your PC, and your files aren't changed. **Time every word**, in Settings, switches it off.
- **Earlier** and **Later** move the words of one song, for good.
- **Wireless headphones or speaker** (Settings): they play a little late, so the words come too early. Add time until it fits.
- **How the words move** (Settings) is the look: Liquid, Fade in, Slide, Fill with colour, One line at a time or Simple. It goes with every preset.

## Your profile, and artist pictures

- **Your profile** is at the top of the menu on the left. Give it your name, a few words, a round picture and a wide banner (**Edit profile**, or click the picture). **Choose playlists** picks which of your playlists, and your Liked songs, show on it.
- **Artist pictures:** on an artist's page, point at the top and click the picture button (or use **⋯ › Change their picture or banner…**). Choose a picture to use instead of their album art, and a banner for behind their name. **Use the album art** puts it back.
- Everything stays on this PC, in the app's own folder. Your music files aren't changed.

## Where your music goes

Choose your folder once with **Change folder...** under Music library. After that, every song files itself:

    Your library > Artist > Albums / EPs / Singles > Release > Release (Audio)
                                                             > Release (Video)

A release you already have without those two folders stays together. To rearrange everything, click **Organize**, **Clean up**, **Compare before and after**. Nothing moves until you tick it, and **Undo** puts it back. If you don't get music videos, switch off **Audio and Video apart** there.

- 1 to 3 tracks is a Single. 10 or more is an Album.
- 4 to 9 tracks: "EP" in the title means EP. Otherwise the app looks it up on MusicBrainz, a free music encyclopedia. If it can't find out, it guesses and the row says **Check type**.
- If you already have the artist or release folder, it's used, whatever the upper or lower case.
- Songs wait in a folder called **_Incoming** until they're finished. If you already own one, your copy stays put and the new one goes to **_Incoming > Already in library**.
- A song you already have isn't downloaded again, whatever folder it's in. The row says so.
- Nothing is ever overwritten. A song only goes to the Recycle Bin when you say so. Files the app didn't download are only renamed or moved when you tick them under **Organize**.

To save songs straight into the folder without sorting, switch off **File into my library automatically**.

## Choose how much it does by itself

Click **Settings** in the menu on the left.

- **Automatic**: downloads, files, tries failed songs again, compares with Spotify and gets what's missing. When more songs are missing than your folder holds (a new folder, or an unplugged drive), it waits for your click instead.
- **Ask me**: songs wait under **Waiting for your OK** on the Download page until you say where they go.
- **My mix**: any switches you like. Every choice saves itself.

You can also choose how folders and Singles work, what counts as the same song, how files are named, and whether to get the music videos.

## See how long it will take

While songs download, the Download page shows the share that's done, the time left and the speed. The time left is a guess, so it moves around at first.

**Activity** (in the menu) lists everything the app is doing: downloads with a bar for each song, sorting, scans, lyrics, backups. It shows how far each one is, what's next and what has finished, and you can stop a job there. A small card at the bottom of the menu shows the same from any page.

## Get the music videos

Switch on **Also get the music videos** under Settings. They're saved in the release's **(Video)** folder, or the artist's **Videos** folder if there isn't one. Only official videos are used, so many songs won't have one.

## Finish incomplete albums

Click **Organize**, then **Incomplete**.

- **Check** compares an artist's releases on Spotify with your library. Tick the ones you want and download the missing songs.
- **Grid or List** (top right of the results): the grid shows one box per release with its songs inside. A green edge means complete, amber means songs are missing. **Get all missing** gets every one.
- **Check them all** does that for every artist in your library. Select the ones you want, or all of them.
- **Find artists with gaps** looks for skipped track numbers in your folders. It needs no internet.

## Fix file names and titles

Click **Organize**, then **Clean up**.

1. Pick a name style, or make your own with the **+ Number**, **+ Title**, **+ Artist** and **+ Album** buttons.
2. Click **Scan my library**. Scanning changes nothing.
3. Look through the lists, tick what you want, and confirm.
4. **Undo** puts the last change back.

It never deletes or replaces a file. If a name is already taken, that file is left alone and listed.

## Keep your library healthy

Click **Health** to see how your library is doing, with a button to fix each thing. These are under **Organize**:

- **Progress over time**: your score and number of songs, day by day, with the songs added each week and what's been tidied.
- **Duplicates**: songs you have more than once. **Scan for duplicates** looks through your library again. Choose which copy stays, or a rule for all of them. **Recycle all extra copies** does every song at once (tick **Doubtful ones too** to include the uncertain ones), and **Recycle the other one** does one song; both show what would go first. **Preview** shows what would go before anything does, **Try it on one song** does just one, **Compare** puts the copies side by side, and the extras can be set aside in a folder instead of going to the Recycle Bin.
- **New releases** (under Organize): what your artists put out lately that you don't have. That checks everyone. For one artist, open their page and click **Check for new releases**, or right-click them. To keep the app from checking everyone by itself, switch off **Tell me about new music**.
- **Folder check-up**: goes through your folders, Quarantine too, for anything that isn't music, or that you already have.
- **Smart sort**: **Title check** makes sure every title is a real song, with the music websites and the AI helper, and lists broken files; songs it can't confirm go in **To review**, where **Look it up** shows what the web has and lets you pick. It also works out messy names, finds covers and words, and fills in YouTube mixes (the YouTuber as the artist, and the day the video came out). It only suggests.
- **Unreleased**: finds songs an artist never put out. They get "(Unreleased)" in their name. **Has anything come out?** takes it off again once they're out.
- **Lyrics**: **Lyrics for everything** gets words that light up in time for every song you have, not just the one that's playing. Songs that have timed words already are left as they are. For the others it looks online first; if there are no timed words there, it takes the voice out of the song, writes down what's sung and checks that against the words it found. The words are saved beside the song, and words you already have are never replaced. The page counts what happened (for example **From online**, **Written by ear** or **No words found**), and **Worth a look** lists the songs where the words may be wrong. It runs on this PC, a few songs at a time, so a big library can take days. It needs lyric sync (a one-time download of about 840 MB) and about 3 GB of free memory while it listens. If you've chosen an AI helper, it's asked once for every song with singing, and that uses your allowance with that helper. **Stop** keeps everything that's done: **Carry on** goes on from there, also after you close the app.

## Ask AI

Choose a helper under **Settings**, **AI helper**: one on this PC, your Claude subscription, or a key from another service. Then ask for music, let it DJ, or tell it what to tidy. It suggests, and you say yes first. Only the assistant works by itself: it does the jobs you ask for or schedule, and follows your rules. It asks before changing more than 20 songs in one go, except when it fills in empty genres, adds missing lyrics or files new downloads. It never sends songs to the Recycle Bin.

The helper gets the names of songs, artists, albums, playlists, files and folders, lyrics, your rules, what you type, a few facts about your library (like how many songs you have) and pictures you add. Stills from a video go along only if you switch that on. Your music files are never sent, and a helper on this PC sends nothing out.

## Music match: see what you have

The **Music match** box (Organize, at the top) takes a Spotify, SoundCloud or Apple Music link, or just a typed name like an artist or a song. It shows what's **on this PC**, what's **missing** (click **Get all missing**) and any **close match?** to check. Apple Music songs come from Spotify when the same song is there, otherwise from YouTube Music or another site.

1. Click **Organize** in the menu on the left, then **Music match** at the top.
2. Paste links to your Spotify playlists or albums (they must be public) and click **Compare**.
3. You'll see these lists:
   - **Missing from this PC**: click **Download these songs** to get them all.
   - **Please check**: songs that look alike, such as a live version. Say whether they're the same. It remembers.
   - **On both**: these match.
   - **Not wanted**: missing songs you said you don't want.
   - **Only on this PC**: not in those Spotify lists. That's fine, so they're checked off and never count against the match.

Comparing only reads your files. It never moves, renames or changes them.

The app doesn't sign in to Spotify: the shared sign-in it could use is overloaded, and Spotify refused it. For your **Liked Songs**, either add them all to a new public playlist and paste its link, or ask Spotify for your account data (on its website, under Account, then Privacy) and click **Use my Spotify data file**.

Some songs can't be found on YouTube, so they can stay in the Missing list.

**SoundCloud** works the same way, on the same page: paste a link to your likes, a playlist or your profile. It has to be public.

## Watch it work

While something downloads, **Live sort**, on the **Activity** page, shows where each song goes, with its album cover, its title and its artist. A song only lands once its file has really been moved. Pick how you want to watch:

- **Tornado**: the covers spin until their songs are done, and then drop into their folders.
- **Black hole**: they circle it, and fall in.
- **Portal**: they go into one ring of light and come out of the other, over their folder. The rings take the colour of each cover.
- **Vinyl crate**: the easiest one to read. The songs still to come stand in a crate of records and flip past, with the name of the one in front on the crate. The ones coming in are held up while their record slides out, and then drop into the crate of their folder.
- **Simple**: three plain lists, **Found**, **Folders** and **Failed**.

Click **Watch a demo** to see it with made-up songs, or switch it off. If Windows is set to show less movement, it starts with **Simple**.

## If something goes wrong

Failed songs are tried a few more times by themselves, then from other places. Any that still fail wait under **Needs you** on the Download page, each with the reason:

- **Fix them all** tries them again, except the ones that say when they'll be tried by themselves. **Try now** does one song right away, also one of those.
- **Sort by album** (or the failed icon on the Activity page) opens **What failed**: the songs by album. Tick the ones you want and try just those now, or try them all.
- **Is it one of these?** shows the closest copies it found, with a warning on any that look live, sped up or like a cover. Nothing downloads until you pick one.
- Or paste a YouTube link for one song, to say exactly which version to use.

Some songs just aren't on YouTube, SoundCloud or Bandcamp, so not every one can be fixed. After a lot of downloads, YouTube may ask for a break and turn songs down for a while. The app then goes slower. With **Try failed songs again** on, it looks for those songs on SoundCloud and Bandcamp, and tries them on YouTube again by itself a few hours later. With it off, they wait under **Needs you** until you try them again. When YouTube wants proof you're not a robot, **Show YouTube it's you** opens YouTube in a small window inside the app. Do the puzzle or tick box there yourself and press **I'm done**; the downloads carry on. The app never signs in for you: if YouTube asks you to sign in, that's your choice, and a spare account is best. Downloads use your visit until Nightsung closes. If songs keep failing, click **Update** under Download engine: YouTube changes often, and an update usually fixes it. **Show details** shows exactly what happened.

## While you sleep, and more

- **Overnight mode** (Organize, Smart sort): does the slow jobs one after the other and keeps the PC awake. In the morning there's a short report. What it finds still waits for your OK.
- **Stuck songs** (Download): songs that never reached their folder, or never finished. It suggests a place; you say yes.
- **To review** (Organize): right-click any song and choose **Review later**.
- **What is this?** (right-click): listens with Shazam, then to the words, then, if you switch it on, shows Claude a few stills of a video.
- **MP3 or MPEG-4?** (Organize, Duplicates): songs you have as both. Right-click one song to check just that one.
- **Music videos and loose songs** (Organize, Folder check-up): moves them to their artist's Singles, EPs or Albums. Empty folders are removed by themselves.
- **Get the rest, a few at a time** (Organize, Music match): downloads what's missing in small batches.
- **Playlists that build themselves** (Ask AI) and **Your music story** (Health). Both count what you play from now on.
- **Backup** (Settings): copies new songs to another drive. It only adds.

## The assistant

**Organize, Assistant.** Talk to it like a person: "what's new this week?", "play everything by this artist", "download their new album". It needs an AI helper (Settings); its rules and schedule don't.

- **My rules**: say "always" or "never" and it remembers, such as "always put slowed versions in Singles". You can read, change and remove them there.
- **Schedule**: pick the days, the time and the jobs. The app has to be running then. If it wasn't, it catches up when you next start it. **Wake the PC for it** works best with the charger plugged in, and not on every laptop.
- It does the jobs you ask for or schedule, and follows your rules, by itself. It asks before changing more than 20 songs in one go, except when it fills in empty genres, adds missing lyrics or files new downloads. It asks before downloading songs you name if there are more than 10, or if it isn't sure of one. It never sends songs to the Recycle Bin. Songs it moved can be put back with **Undo**. It never touches Unreleased folders.

## On your phone

Switch on **Use it on your phone** in Settings, then point your phone's camera at the square. It opens already signed in. A square works once; the passcode works too.

- Your PC does the work, so it has to be on, with the app open, and your phone on the same Wi-Fi.
- On the phone, add it to your home screen to open it like an app.
- Use this only on Wi-Fi you trust. The connection isn't encrypted.
- On another network, say a hotel's, the phone page stays shut until you choose **Use it here too** in Settings. At home it comes back by itself.
- After many wrong passcodes nobody can use the passcode for a while. The square still works, and phones that are in stay in.
- **Sign out every phone** (Settings, on the PC) locks them all out and makes a new passcode.

## Home

The app opens on **Home**: the songs you played last, songs that came in this week, your top artists, new releases from your artists, **On this day** (what you played a year ago) and your **Liked songs**. Click the heart on the player, or right-click a song, to like it. In the Library, **Liked** shows only those, and **Find by words** finds a song from a line you remember (it reads the words saved with your songs).

When a new month starts, Home offers **Your month as a picture**: your top songs and artists of the month before, in a tall shape for stories or a post. **Copy picture** or **Save picture** (it lands in your Downloads folder). It's drawn on this PC and only goes somewhere if you share it.

## YouTube next to your music

Click **YouTube** in the menu, or press **Ctrl+Y**, and YouTube opens on the right side of the window, next to your library. It's the real YouTube: search, watch, and sign in if you want your own videos (you type your password on Google's own page; Nightsung never sees it). YouTube shows its ads there, as it does everywhere.

- **The note** at the top looks for the song that's playing, such as its music video.
- **Get** puts the video's link in the Download box, so you can check that it's the right song and add it to your library.
- **The small picture** shrinks the video into the corner, so the whole app is there again. Click it once more to get back to the side.
- Drag the left edge to make it wider or narrower. It remembers how wide it was, and carries on with the video you were watching while the app stays open.
- When a video starts, your music pauses, and goes on when the video stops. Start your music yourself, and the video pauses.
- **Look on YouTube**, on any song, opens here too.

This needs the window program of version 1.6.0 or newer. If you got it through the update inside the app, download the setup once and run it over your copy; your songs and settings stay. Without it, links open in your browser as before.

## Your Wrapped

Click **Wrapped** in the menu, and choose a year, a month, this week or all time. It's a show with your own music: how long you listened, your top songs and artists, your biggest day, your longest run of days, and what kind of listener you are. The ring you see is drawn from your real listening: every line is a day.

Click on the right to go on and on the left to go back, or use the arrow keys. Space pauses, and Esc closes. At the end there's a picture to save or copy, and a playlist of your top songs.

Nightsung counts from the day you first use it. To add what you played before, ask Spotify for your history on its [privacy page](https://www.spotify.com/account/privacy/):

- **Account data** has the last year, and takes a few days.
- **Extended streaming history** has all of it, and can take up to 30 days.

When the .zip arrives, choose it under **Wrapped**. You can add both; nothing counts twice. Only the songs, the times and how long you listened are kept, on your PC.

## Listening

The sliders button on the player has **Even volume** (loud songs are turned down to match the others; quiet ones can't be turned up past your volume), **Crossfade**, a **Sleep timer** and a **Mini player** that stays on top of other windows. Drag it by its cover, double-click it to go back to the app. Your keyboard's play, pause, next and back keys work, and the song shows in Windows' volume pop-up. Settings > Listening has the same, plus **Measure them all now**.

**Gapless** (Settings > Playback & lyrics) lets one song run into the next without a silence. It's on from the start, and steps aside for Crossfade or another speed. **Equalizer** has ten bands and eleven ready-made sounds, and you can save your own.

**Discord** (Settings > General) shows the song you're playing in your Discord status. It's off until you switch it on, and needs the Discord program open on the same PC.

## Music that comes by itself

On the Download page, paste a **Spotify playlist** link and click **Follow**: songs added to it later download by themselves (checked every 6 hours while the app is open). YouTube playlists can't be followed, because the app downloads through Spotify links. Switch on **New releases download by themselves** to get your artists' new music without clicking.

## Take it with you

Settings > **Take your music with you** copies everything, your liked songs, some playlists or some artists to a USB stick, an SD card or a phone that shows up as a drive, keeping the folders. Songs already there are skipped; nothing there is replaced or deleted. **Playlists as files** saves .m3u8 files that VLC, Windows Media Player and car stereos open.

On the Health page, **Space your music takes** shows which artists and kinds of files take the most room, and **Copies that aren't the quality they say** listens for files that say 320 kbps or lossless but were made from a low-quality copy. **Find a better copy** looks for another one. Smart sort's **Missing or blurry covers** now also swaps covers smaller than 500 pixels for sharper ones, after you say yes.

## Other buttons

- The sun or moon switches between light and dark.
- **Clear filed** tidies the list. Your music stays where it is.
- There's no Quit button: close the window and the app closes by itself half a minute later, after any downloads are done. To keep it going without its window (for your phone, say), switch on **Keep the app running when I close its window** in Settings.

## Who made it

Nightsung is made by **Luvkit**: [luvkit222.github.io](https://luvkit222.github.io/). Questions, ideas or just want to talk about it? Come to the [Discord server](https://discord.gg/cEKeZqtp22).

In the app, the heart button at the bottom of the menu says the same. Now and then (at most once every two weeks, never in your first few uses) a small card shows it in the corner; **Don't show this again** turns that off for good.

The free projects it's built on are in [CREDITS.md](../CREDITS.md).
