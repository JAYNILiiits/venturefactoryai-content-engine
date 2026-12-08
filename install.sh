#!/bin/bash
# One-paste installer for macOS:
#   curl -fsSL https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/install.sh | bash
set -e
DEST="$HOME/venturefactoryai-content-engine"
command -v python3 >/dev/null || { echo "Python 3 not found. Run: xcode-select --install   or   brew install python@3.12"; exit 1; }
if ! command -v ollama >/dev/null; then
  if command -v brew >/dev/null; then echo "Installing Ollama..."; brew install ollama
  else echo "Ollama not found. Install it from https://ollama.com/download then run this again."; exit 1; fi
fi
if ! command -v ffmpeg >/dev/null && command -v brew >/dev/null; then echo "Installing ffmpeg..."; brew install ffmpeg; fi
echo "Downloading the Content Engine..."
TMP="$(mktemp -d)"
curl -fsSL https://github.com/JAYNILiiits/venturefactoryai-content-engine/archive/refs/heads/main.zip -o "$TMP/r.zip"
unzip -q -o "$TMP/r.zip" -d "$TMP"
mkdir -p "$DEST"
cp -R "$TMP"/venturefactoryai-content-engine-main/. "$DEST"/
rm -rf "$TMP"
cd "$DEST"
chmod +x run.sh dashboard.sh uninstall.sh
echo "Installed in $DEST"
echo "Opening the dashboard in your browser. Choose a model there; nothing downloads until you press Download."
echo "Later:  cd ~/venturefactoryai-content-engine && bash dashboard.sh"
python3 -m pip install --quiet --user pillow numpy imageio-ffmpeg pypdf 2>/dev/null || python3 -m pip install --quiet --user --break-system-packages pillow numpy imageio-ffmpeg pypdf
python3 dashboard.py
