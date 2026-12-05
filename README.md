# TubeScribe

Paste a YouTube link, get the whole transcript saved as a clean Markdown file named after the video.

![TubeScribe screenshot](assets/screenshot.png)

## Features

- Works with any YouTube link: `watch?v=`, `youtu.be`, Shorts, live, embeds, or a bare video ID
- Saves `<Video Title>.md` with the channel, link and the full transcript in readable paragraphs
- Optional clickable `[mm:ss]` timestamps that jump to that moment in the video
- Picks your preferred caption language (e.g. `en` or `pt, en`), human-made captions first, auto-generated as fallback
- Thumbnail, word count and length preview, copy-to-clipboard, open file/folder
- Remembers your save folder and settings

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

[00:01](https://youtu.be/jNQXAC9IVRw?t=1) All right, so here we are, in front of the elephants...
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
