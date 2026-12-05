# MonkScribe

Paste a pile of YouTube links, press **Transcribe**, and get every video's full transcript saved as its own clean Markdown file. Retro pixel look, starring Momo.

![MonkScribe screenshot](assets/monkscribe-screenshot.png)

## Features

- Queue as many videos as you like with **+ Add video**, or paste a whole list of links at once (into any row, or with **Paste links**). Duplicates and bad links are flagged.
- Every video becomes its own `<Video Title>.md` in one folder, with the channel and link at the top and the transcript in readable paragraphs.
- Works with `watch?v=`, `youtu.be`, Shorts, live and embed links.
- Optional plain `[mm:ss]` timestamps per paragraph (off by default).
- Picks your preferred caption language (e.g. `en` or `pt, en`), human-made captions first, auto-generated as fallback.
- Remembers your save folder and settings.

**Shortcuts:** `Enter` in the last row adds a new row · `Ctrl+Enter` starts transcribing.

## Download (Windows)

Grab **MonkScribe.exe** from the [latest release](https://github.com/makakomateus/monkscribe/releases/latest) and double-click it. No install needed.

Windows may show a SmartScreen warning because the app isn't code-signed. Click **More info → Run anyway**.

## Run from source (Linux, macOS, Windows)

### Requirements

- Linux, macOS or Windows
- [uv](https://docs.astral.sh/uv/) — it installs Python and the dependencies (PySide6, youtube-transcript-api) automatically on first run

### Run it

```bash
git clone https://github.com/makakomateus/monkscribe.git
cd monkscribe
uv run --script monkscribe.py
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

MIT. Bundled fonts: [VT323](https://fonts.google.com/specimen/VT323) and [Silkscreen](https://fonts.google.com/specimen/Silkscreen), both under the SIL Open Font License (see `assets/fonts`).
