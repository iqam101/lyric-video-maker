# Lyric Video Maker

Double-click `LyricVideoMaker.exe`, drop a song (or paste a link), pick a style, press **Make lyric video**.

## What it does

1. Reads the audio (mp3, wav, m4a, flac, ogg, or the audio of a video file). A pasted link is downloaded as MP3 into `downloads/` with yt-dlp.
2. Finds the beat, isolates the vocals (Demucs) and times every sung word (faster-whisper). English only.
3. Lays the lyrics out as animated cards and renders them with HyperFrames. A 3-minute song takes roughly 30 minutes on this laptop.
4. Saves `<song name> - lyric video.mp4` next to the song, or in the folder you choose (links go to `output/`).

## Styles

36 templates in `app/templates.json`, each a different mix of palette, fonts, layouts, transitions, background shapes, camera moves and word entrances. **Auto** gives every song its own style (the same song always gets the same one); **Surprise me** picks at random. Choosing a named template fills the fine-tune controls so you can adjust them:

- video shape: landscape 16:9, portrait 9:16 (Reels, Shorts, TikTok) or post 4:5 (Instagram feed); the shape is added to the file name
- colour palette (24), film grain (capped at 6% in the templates to keep files small), flashes and light leaks (off / gentle / full)
- 3D camera moves, beat pulse, corner labels
- quiet cinematic intro (seconds) with cinema bars
- vocal isolation, listening model, video quality, output folder
- artist, title and tagline (guessed from the file name)

Add your own template, palette or font set by editing `app/templates.json`; the app reads it at start.

## Setup on a new PC

1. Install Python 3.10+, Node.js and ffmpeg so that `python`, `npm` and `ffmpeg` work in a terminal.
2. Download this repository (Code > Download ZIP) and unzip it. Put `LyricVideoMaker.exe` from the latest release in that folder.
3. Run `powershell -ExecutionPolicy Bypass -File setup.ps1` once. It installs the Python packages, a local Node and the HyperFrames renderer (a few GB).

## Updates

**More options > App > Check for updates** compares your version with the latest release of this repository. If a newer one exists it downloads the new app files and EXE and asks you to reopen the app. Your songs, videos and settings are not touched.

## Fixing a wrong lyric

Each song gets a folder in `projects/<song>/work/`. `cards.txt` lists every card with word numbers. Put corrections in `fixes.json` there, tick **Reuse lyric timings from the last run**, and make the video again:

```json
{ "replace": { "120": "right" }, "drop": [45], "break_after": [33], "no_break_after": [] }
```

## Limits

- The EXE is a launcher, not a standalone program: it needs the `app/` folder beside it plus Python, ffmpeg, a local Node and the HyperFrames skills. `setup.ps1` installs those on a new PC (see Setup).
- Lyrics are transcribed by a model, so check them, especially on fast or heavily produced songs.
- Only download and publish music you have the rights to use.
