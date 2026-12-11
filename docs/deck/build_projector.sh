#!/bin/bash
# Projector version of the deck: renders docs/deck/slides.html into docs/deck/ScriptCoach_deck_projector.pdf
# (8 pages, 16:9) with headless Chrome, plus PNG previews in docs/deck/pages_projector/.
# Fresh screenshots of the running v2 app (http://localhost:8765): node shots.mjs "$PWD/img2"
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-$HERE/ScriptCoach_deck_projector.pdf}"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
URL="file://$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$HERE/slides.html")"
"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --virtual-time-budget=15000 \
  --print-to-pdf="$OUT" "$URL" 2>/dev/null
echo "pdf: $OUT"
if command -v pdftoppm >/dev/null; then
  mkdir -p "$HERE/pages_projector"
  rm -f "$HERE"/pages_projector/p-*.png
  pdftoppm -png -r 72 "$OUT" "$HERE/pages_projector/p"
fi
