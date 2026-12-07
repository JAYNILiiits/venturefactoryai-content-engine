#!/bin/bash
# Removes the VentureFactory.AI Content Engine from this Mac: the folder and the models it downloaded (only those).
# --with-ollama also removes Ollama and ALL its models.
# One paste:  curl -fsSL https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/uninstall.sh | bash
YES=0; WITH=0
for a in "$@"; do [ "$a" = "--yes" ] && YES=1; [ "$a" = "--with-ollama" ] && WITH=1; done
if [ -f "$(dirname "$0")/content_engine.py" ] 2>/dev/null; then DIR="$(cd "$(dirname "$0")" && pwd)"; else DIR="$HOME/venturefactoryai-content-engine"; fi
PULLED=""
[ -f "$DIR/state/pulled.json" ] && PULLED="$(python3 -c "import json,sys;print(' '.join(json.load(open(sys.argv[1]))))" "$DIR/state/pulled.json" 2>/dev/null)"
echo "This will delete:"
echo "  - $DIR (including generated output in out/)"
echo "  - models this tool downloaded: ${PULLED:-none recorded}"
[ "$WITH" = 1 ] && echo "  - Ollama itself and EVERYTHING in ~/.ollama (all models, including ones for other projects)"
if [ "$YES" = 0 ]; then printf "Type YES to continue: "; read -r a </dev/tty; [ "$a" = "YES" ] || { echo "Cancelled."; exit 0; }; fi
cd "$HOME" || exit 1
if command -v ollama >/dev/null && [ -n "$PULLED" ]; then
  curl -s -m 2 http://127.0.0.1:11434/api/tags >/dev/null || { (ollama serve >/dev/null 2>&1 &); sleep 4; }
  for m in $PULLED; do ollama rm "$m"; done
fi
rm -rf "$DIR"
if [ "$WITH" = 1 ]; then
  pkill -f "ollama" 2>/dev/null
  command -v brew >/dev/null && brew uninstall ollama 2>/dev/null
  rm -rf "$HOME/.ollama"
fi
echo "Removed. Storage is free again."
