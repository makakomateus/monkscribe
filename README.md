# TubeScribe

Queue up YouTube links, hit **START MISSION**, and get every video's full transcript saved as its own clean Markdown file. Your guide is Momo, a monkey with glasses who levels up with you.

![TubeScribe screenshot](assets/screenshot.png)

## Features

- **Mission queue**: add as many videos as you like with **＋ Add another video**, or paste a whole list of links at once (into any row, or with **📋 Paste links**). Duplicates and bad links are flagged.
- Every video becomes its own `<Video Title>.md` in one folder, with the channel and link at the top and the transcript in readable paragraphs.
- Works with `watch?v=`, `youtu.be`, Shorts, live and embed links.
- Optional plain `[mm:ss]` timestamps per paragraph (off by default).
- Picks your preferred caption language (e.g. `en` or `pt, en`), human-made captions first, auto-generated as fallback.
- **Game mode**: earn XP for every transcript (bonus XP for long videos and multi-video combos), level up through ten monkey ranks, keep a daily streak, and unlock 9 achievements. Confetti included.
- Remembers your save folder, settings and progress.

**Shortcuts:** `Enter` in the last row adds a new row · `Ctrl+Enter` starts the mission.

## Download (Windows)

Grab **TubeScribe.exe** from the [latest release](https://github.com/makakomateus/tubescribe/releases/latest) and double-click it. No install needed.

Windows may show a SmartScreen warning because the app isn't code-signed. Click **More info → Run anyway**.

## Run from source (Linux, macOS, Windows)

### Requirements

- Linux, macOS or Windows
- [uv](https://docs.astral.sh/uv/) — it installs Python and the dependencies (PySide6, youtube-transcript-api) automatically on first run

### Run it

```bash
git clone https://github.com/makakomateus/tubescribe.git
cd tubescribe
uv run --script tubescribe.py
```

On Linux you can add it to your app launcher (Omarchy, GNOME, KDE…):

```bash
./install.sh            # add to launcher
./install.sh --uninstall
```

## Output example

```markdown
# Me at the zoo

- **Channel:** jawed
- **Video:** <https://www.youtube.com/watch?v=jNQXAC9IVRw>
- **Transcript:** English (manual)

## Transcript

All right, so here we are, in front of the elephants...
```

## Limitations

- It uses the video's captions. Videos with captions disabled (and no auto-generated ones) can't be transcribed.
- YouTube sometimes rate-limits or blocks transcript requests from cloud/VPN IPs. If that happens, try again later or from another connection.

## Tests

```bash
uv run --with pytest --with youtube-transcript-api pytest
```

## License

MIT
