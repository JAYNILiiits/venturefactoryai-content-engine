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
chmod +x run.sh uninstall.sh
echo "Choose a model for this Mac (Enter accepts the suggestion):"
python3 content_engine.py --setup </dev/tty
echo
echo "Installed in $DEST"
echo "Run:  cd ~/venturefactoryai-content-engine && bash run.sh \"your raw idea\""
