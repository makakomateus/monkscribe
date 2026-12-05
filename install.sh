#!/usr/bin/env bash
# Adds MonkScribe to your app launcher. Run with --uninstall to remove it.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP_FILE="${XDG_DATA_HOME:-$HOME/.local/share}/applications/monkscribe.desktop"

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$DESKTOP_FILE"
    echo "Removed $DESKTOP_FILE"
    exit 0
fi

if ! command -v uv >/dev/null 2>&1; then
    echo "MonkScribe needs uv (https://docs.astral.sh/uv/)." >&2
    echo "Arch/Omarchy:  sudo pacman -S uv      Others:  curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
    exit 1
fi

chmod +x "$APP_DIR/monkscribe.py"
mkdir -p "$(dirname "$DESKTOP_FILE")"
cat > "$DESKTOP_FILE" <<DESKTOP
[Desktop Entry]
Type=Application
Name=MonkScribe
Comment=Save YouTube transcripts as Markdown
Exec=uv run --script "$APP_DIR/monkscribe.py"
Icon=$APP_DIR/assets/icon.svg
Terminal=false
Categories=Utility;AudioVideo;
StartupWMClass=monkscribe
DESKTOP

echo "Installed. Look for \"MonkScribe\" in your app launcher."
echo "The first launch downloads its dependencies (about a minute), after that it opens instantly."
